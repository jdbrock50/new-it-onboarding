"""Read-only access to Shore's Google Workspace user and group directories."""

import argparse
import os
from pathlib import Path

from google.auth.exceptions import GoogleAuthError
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error

from src.config import GOOGLE_DOMAIN
from src.input_validation import validate_email
from src.local_storage import regular_file_exists, strict_json_loads

DELEGATED_ADMIN_ENV = "SHORE_GOOGLE_DELEGATED_ADMIN"
TOKEN_URI = "https://oauth2.googleapis.com/token"
MAX_CREDENTIAL_BYTES = 64 * 1024

SCOPES = (
    "https://www.googleapis.com/auth/admin.directory.user.readonly",
    "https://www.googleapis.com/auth/admin.directory.group.readonly",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CREDENTIALS_FILE = PROJECT_ROOT / "credentials" / "shore-service-account.json"


class CredentialConfigurationError(ValueError):
    """A safe, local credential/configuration validation error."""


def _delegated_subject() -> str:
    """Require an explicitly configured, same-domain delegated mailbox."""
    try:
        subject = validate_email(os.environ.get(DELEGATED_ADMIN_ENV, "")).lower()
    except ValueError:
        raise CredentialConfigurationError(
            "Configure an authorized delegated Workspace account."
        ) from None
    if subject.rsplit("@", 1)[1] != GOOGLE_DOMAIN.lower():
        raise CredentialConfigurationError(
            "The delegated Workspace account must belong to the configured domain."
        )
    return subject


def _load_service_account_info() -> dict[str, str]:
    """Read and validate one bounded snapshot from the trusted credential path.

    Non-following checks protect against ordinary unsafe links, not concurrent
    path substitution. The installation and credential directory must remain
    under authorized operator control.
    """
    try:
        if not regular_file_exists(CREDENTIALS_FILE):
            raise FileNotFoundError()
        with CREDENTIALS_FILE.open("rb") as handle:
            raw = handle.read(MAX_CREDENTIAL_BYTES + 1)
    except FileNotFoundError:
        raise FileNotFoundError(
            "Google Workspace service-account credentials were not found."
        ) from None
    except OSError:
        raise CredentialConfigurationError(
            "Google Workspace credential file could not be safely read."
        ) from None

    if not raw or len(raw) > MAX_CREDENTIAL_BYTES:
        raise CredentialConfigurationError("Invalid credential file size.")
    try:
        info = strict_json_loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise CredentialConfigurationError("Invalid credential JSON.") from None
    if not isinstance(info, dict) or info.get("type") != "service_account":
        raise CredentialConfigurationError("Expected a service-account JSON key.")
    if info.get("token_uri") != TOKEN_URI:
        raise CredentialConfigurationError("Unapproved OAuth token endpoint.")
    if info.get("universe_domain", "googleapis.com") != "googleapis.com":
        raise CredentialConfigurationError("Unapproved Google API universe.")
    try:
        client_email = validate_email(info.get("client_email", ""))
    except ValueError:
        raise CredentialConfigurationError("Invalid service-account identity.") from None
    if not client_email.rsplit("@", 1)[1].lower().endswith(".gserviceaccount.com"):
        raise CredentialConfigurationError("Invalid service-account identity.")

    private_key = info.get("private_key")
    if (
        not isinstance(private_key, str)
        or not private_key.startswith("-----BEGIN PRIVATE KEY-----\n")
        or not private_key.rstrip().endswith("-----END PRIVATE KEY-----")
    ):
        raise CredentialConfigurationError("Invalid service-account private key format.")

    # Only required, validated fields reach google-auth. In particular, arbitrary
    # credential metadata cannot select a token endpoint, universe, or claim.
    sanitized = {
        "type": "service_account",
        "client_email": client_email,
        "private_key": private_key,
        "token_uri": TOKEN_URI,
    }
    for key in ("private_key_id", "project_id"):
        if key in info:
            value = info[key]
            if not isinstance(value, str) or not value or not value.isascii() or not all(
                char.isalnum() or char in "-_" for char in value
            ):
                raise CredentialConfigurationError("Invalid service-account metadata.")
            sanitized[key] = value
    return sanitized


def _create_delegated_credentials():
    """Validate local configuration and initialize credentials without networking."""
    subject = _delegated_subject()
    info = _load_service_account_info()
    try:
        credentials = service_account.Credentials.from_service_account_info(
            info, scopes=SCOPES,
        )
        delegated_credentials = credentials.with_subject(subject)
    except (GoogleAuthError, OSError, ValueError, TypeError, KeyError):
        # Library errors can include key material or raw credential metadata.
        raise CredentialConfigurationError(
            "Google Workspace credentials could not be initialized."
        ) from None
    return delegated_credentials


def create_directory_service():
    """Create an authenticated, read-only Directory API service."""
    return build(
        "admin",
        "directory_v1",
        credentials=_create_delegated_credentials(),
        cache_discovery=False,
    )


def _add_domain_addresses(
    usernames: set[str], addresses: list[str],
) -> None:
    """Add local parts of addresses belonging to Shore's domain."""
    suffix = f"@{GOOGLE_DOMAIN.lower()}"
    for address in addresses:
        if not isinstance(address, str):
            raise ValueError("Invalid directory address.")
        normalized_address = address.strip().lower()
        if normalized_address.endswith(suffix):
            username = normalized_address[: -len(suffix)]
            if username:
                usernames.add(username)


def _collect_directory_addresses(
    resource_name: str, primary_field: str, page_size: int,
) -> set[str]:
    """Collect addresses only after all pages have been read successfully."""
    service = create_directory_service()
    usernames: set[str] = set()
    page_token = None
    seen_tokens: set[str] = set()
    while True:
        response = (
            getattr(service, resource_name)()
            .list(
                domain=GOOGLE_DOMAIN,
                maxResults=page_size,
                pageToken=page_token,
                fields=f"nextPageToken,{resource_name}({primary_field},aliases,nonEditableAliases)",
            )
            .execute()
        )
        if not isinstance(response, dict):
            raise ValueError("Invalid directory response.")
        entries = response.get(resource_name, [])
        if not isinstance(entries, list):
            raise ValueError("Invalid directory entry collection.")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Invalid directory entry.")
            addresses = [entry.get(primary_field, "")]
            for field in ("aliases", "nonEditableAliases"):
                aliases = entry.get(field)
                if aliases is None:
                    continue
                if not isinstance(aliases, list):
                    raise ValueError("Invalid directory alias collection.")
                addresses.extend(aliases)
            _add_domain_addresses(usernames, addresses)

        page_token = response.get("nextPageToken")
        if page_token is None or page_token == "":
            return usernames
        if not isinstance(page_token, str) or page_token in seen_tokens:
            raise ValueError("Invalid or repeated directory page token.")
        seen_tokens.add(page_token)


def get_workspace_usernames() -> set[str]:
    """Retrieve user addresses and aliases across all directory pages."""
    return _collect_directory_addresses("users", "primaryEmail", 500)


def get_workspace_group_usernames() -> set[str]:
    """Retrieve group addresses and aliases across all directory pages."""
    return _collect_directory_addresses("groups", "email", 200)


def test_google_workspace_connection() -> bool:
    """Test both directories without displaying credentials or identities."""
    try:
        usernames = get_workspace_usernames()
        group_usernames = get_workspace_group_usernames()

        print("Google Workspace connection successful.")
        print("Directory API access: READ ONLY")
        print(f"Domain: {GOOGLE_DOMAIN}")
        print(f"Reserved user addresses found: {len(usernames)}")
        print(f"Reserved group addresses found: {len(group_usernames)}")
        print(f"Unique reserved addresses: {len(usernames | group_usernames)}")
        return True

    except FileNotFoundError:
        print("ERROR: Service-account credentials file was not found.")

    except HttpError as exc:
        status = getattr(exc.resp, "status", None)
        # Don't render arbitrary status values or the API response body.
        if type(status) is not int or not 100 <= status <= 599:
            status = "unknown"
        print(f"Google Workspace API error (HTTP {status}).")

    except CredentialConfigurationError:
        print("Credential configuration error: review the authorized key and "
              f"{DELEGATED_ADMIN_ENV} setting.")

    except (GoogleAuthError, HttpLib2Error):
        print("Google Workspace authentication or transport error.")

    except (OSError, ValueError) as exc:
        print(f"Credential configuration error: {type(exc).__name__}")

    return False


def validate_google_workspace_configuration() -> bool:
    """Validate and parse the local key without contacting the Directory API."""
    try:
        _create_delegated_credentials()
    except FileNotFoundError:
        print("ERROR: Service-account credentials file was not found.")
    except CredentialConfigurationError:
        print("Credential configuration error: review the authorized key and "
              f"{DELEGATED_ADMIN_ENV} setting.")
    else:
        print("Local Google Workspace credential configuration validated.")
        print("Directory API access was NOT tested.")
        return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--validate-config", action="store_true",
        help="Validate local credentials and delegated subject without live API requests.",
    )
    args = parser.parse_args(argv)
    if args.validate_config:
        return 0 if validate_google_workspace_configuration() else 1
    return 0 if test_google_workspace_connection() else 1


if __name__ == "__main__":
    raise SystemExit(main())
