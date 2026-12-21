"""Security and connection diagnostics tests for Google Workspace."""

import runpy
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError

from src import google_workspace as workspace


@pytest.fixture(autouse=True)
def prevent_real_google_api_access(monkeypatch):
    """Prevent accidental credential loading or API initialization."""
    credential_loader = MagicMock(
        side_effect=AssertionError(
            "Real service-account credential loading is prohibited."
        )
    )

    api_builder = MagicMock(
        side_effect=AssertionError(
            "Real Google Workspace API initialization is prohibited."
        )
    )

    monkeypatch.setattr(
        workspace.service_account.Credentials,
        "from_service_account_file",
        credential_loader,
    )

    monkeypatch.setattr(
        workspace,
        "build",
        api_builder,
    )

    monkeypatch.setattr(
        "googleapiclient.discovery.build",
        api_builder,
    )


def make_http_error(status):
    """Create a simulated Google Directory API error."""
    response = MagicMock()
    response.status = status
    response.reason = "Simulated API error"

    return HttpError(
        resp=response,
        content=b'{"error": {"message": "Simulated API error"}}',
    )


def test_directory_service_rejects_missing_credentials(
    tmp_path,
    monkeypatch,
):
    """Missing credentials must prevent service initialization."""
    credentials_file = tmp_path / "missing-credentials.json"

    monkeypatch.setattr(
        workspace,
        "CREDENTIALS_FILE",
        credentials_file,
    )

    with pytest.raises(
        FileNotFoundError,
        match="service-account credentials were not found",
    ):
        workspace.create_directory_service()

    workspace.service_account.Credentials.from_service_account_file \
        .assert_not_called()

    workspace.build.assert_not_called()


def test_directory_service_uses_read_only_delegated_credentials(
    tmp_path,
    monkeypatch,
):
    """Verify read-only scopes and domain-wide delegation."""
    credentials_file = tmp_path / "fictional-credentials.json"
    credentials_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        workspace,
        "CREDENTIALS_FILE",
        credentials_file,
    )

    credentials = MagicMock()
    delegated_credentials = MagicMock()
    directory_service = MagicMock()

    credentials.with_subject.return_value = delegated_credentials

    expected_scopes = (
        "https://www.googleapis.com/auth/admin.directory.user.readonly",
        "https://www.googleapis.com/auth/admin.directory.group.readonly",
    )

    with (
        patch.object(
            workspace.service_account.Credentials,
            "from_service_account_file",
            return_value=credentials,
        ) as credential_loader,
        patch.object(
            workspace,
            "build",
            return_value=directory_service,
        ) as api_builder,
    ):
        result = workspace.create_directory_service()

    assert result is directory_service
    assert workspace.SCOPES == expected_scopes

    credential_loader.assert_called_once_with(
        str(credentials_file),
        scopes=expected_scopes,
    )

    credentials.with_subject.assert_called_once_with(
        workspace.DELEGATED_ADMIN,
    )

    api_builder.assert_called_once_with(
        "admin",
        "directory_v1",
        credentials=delegated_credentials,
        cache_discovery=False,
    )


def test_directory_service_propagates_invalid_credentials(
    tmp_path,
    monkeypatch,
):
    """Invalid credentials must not initialize an API service."""
    credentials_file = tmp_path / "invalid-credentials.json"
    credentials_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        workspace,
        "CREDENTIALS_FILE",
        credentials_file,
    )

    with patch.object(
        workspace.service_account.Credentials,
        "from_service_account_file",
        side_effect=ValueError("Invalid credentials"),
    ):
        with pytest.raises(
            ValueError,
            match="Invalid credentials",
        ):
            workspace.create_directory_service()

    workspace.build.assert_not_called()


def test_directory_service_propagates_builder_failure(
    tmp_path,
    monkeypatch,
):
    """API initialization failures must reach the caller."""
    credentials_file = tmp_path / "fictional-credentials.json"
    credentials_file.write_text("{}", encoding="utf-8")

    monkeypatch.setattr(
        workspace,
        "CREDENTIALS_FILE",
        credentials_file,
    )

    credentials = MagicMock()

    with (
        patch.object(
            workspace.service_account.Credentials,
            "from_service_account_file",
            return_value=credentials,
        ),
        patch.object(
            workspace,
            "build",
            side_effect=OSError("Service initialization failed"),
        ),
    ):
        with pytest.raises(
            OSError,
            match="Service initialization failed",
        ):
            workspace.create_directory_service()


def test_domain_address_processing_rejects_empty_local_part():
    """An address without a username must not reserve an empty value."""
    usernames = {"existing"}

    workspace._add_domain_addresses(
        usernames,
        [
            f"@{workspace.GOOGLE_DOMAIN}",
            f"  @{workspace.GOOGLE_DOMAIN.upper()}  ",
            "",
            "external@example.org",
            f"valid@{workspace.GOOGLE_DOMAIN}",
        ],
    )

    assert usernames == {"existing", "valid"}
    assert "" not in usernames


@pytest.mark.parametrize(
    ("lookup_name", "resource_name", "primary_field"),
    [
        ("get_workspace_usernames", "users", "primaryEmail"),
        ("get_workspace_group_usernames", "groups", "email"),
    ],
)
def test_directory_lookup_handles_missing_and_null_fields(
    lookup_name,
    resource_name,
    primary_field,
):
    """Missing addresses and null alias collections are safe."""
    service = MagicMock()
    resource = getattr(service, resource_name).return_value

    resource.list.return_value.execute.return_value = {
        resource_name: [
            {},
            {
                primary_field: f"valid@{workspace.GOOGLE_DOMAIN}",
                "aliases": None,
                "nonEditableAliases": None,
            },
        ],
    }

    with patch.object(
        workspace,
        "create_directory_service",
        return_value=service,
    ):
        result = getattr(workspace, lookup_name)()

    assert result == {"valid"}


@pytest.mark.parametrize(
    ("lookup_name", "resource_name"),
    [
        ("get_workspace_usernames", "users"),
        ("get_workspace_group_usernames", "groups"),
    ],
)
def test_empty_directory_returns_empty_set(
    lookup_name,
    resource_name,
):
    """A successful empty directory response is handled safely."""
    service = MagicMock()
    resource = getattr(service, resource_name).return_value

    resource.list.return_value.execute.return_value = {}

    with patch.object(
        workspace,
        "create_directory_service",
        return_value=service,
    ):
        result = getattr(workspace, lookup_name)()

    assert result == set()
    resource.list.assert_called_once()


def test_user_second_page_failure_propagates():
    """An incomplete user lookup must never return partial results."""
    service = MagicMock()
    resource = service.users.return_value

    error = make_http_error(503)

    resource.list.return_value.execute.side_effect = [
        {
            "users": [
                {
                    "primaryEmail": (
                        f"reserved@{workspace.GOOGLE_DOMAIN}"
                    ),
                },
            ],
            "nextPageToken": "second-page",
        },
        error,
    ]

    with patch.object(
        workspace,
        "create_directory_service",
        return_value=service,
    ):
        with pytest.raises(HttpError) as exc_info:
            workspace.get_workspace_usernames()

    assert exc_info.value is error
    assert resource.list.call_count == 2

    assert (
        resource.list.call_args_list[1].kwargs["pageToken"]
        == "second-page"
    )


def test_connection_diagnostics_success(capsys):
    """Successful diagnostics report counts without exposing addresses."""
    users = {"fictional-user", "shared-reservation"}
    groups = {"fictional-group", "shared-reservation"}

    with (
        patch.object(
            workspace,
            "get_workspace_usernames",
            return_value=users,
        ) as user_lookup,
        patch.object(
            workspace,
            "get_workspace_group_usernames",
            return_value=groups,
        ) as group_lookup,
    ):
        result = workspace.test_google_workspace_connection()

    output = capsys.readouterr().out

    assert result is True

    user_lookup.assert_called_once_with()
    group_lookup.assert_called_once_with()

    assert "Google Workspace connection successful." in output
    assert "Directory API access: READ ONLY" in output
    assert f"Domain: {workspace.GOOGLE_DOMAIN}" in output
    assert f"Delegated account: {workspace.DELEGATED_ADMIN}" in output
    assert "Reserved user addresses found: 2" in output
    assert "Reserved group addresses found: 2" in output
    assert "Unique reserved addresses: 3" in output

    for username in users | groups:
        assert username not in output


def test_connection_diagnostics_missing_credentials(capsys):
    """Missing credentials produce a controlled failure."""
    with (
        patch.object(
            workspace,
            "get_workspace_usernames",
            side_effect=FileNotFoundError("Sensitive file path"),
        ),
        patch.object(
            workspace,
            "get_workspace_group_usernames",
        ) as group_lookup,
    ):
        result = workspace.test_google_workspace_connection()

    output = capsys.readouterr().out

    assert result is False
    assert "Service-account credentials file was not found" in output
    assert "Sensitive file path" not in output

    group_lookup.assert_not_called()


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_connection_diagnostics_api_errors(status, capsys):
    """API errors are reported without exposing raw error content."""
    with patch.object(
        workspace,
        "get_workspace_usernames",
        side_effect=make_http_error(status),
    ):
        result = workspace.test_google_workspace_connection()

    output = capsys.readouterr().out

    assert result is False
    assert f"Google Workspace API error (HTTP {status})." in output
    assert "Simulated API error" not in output


def test_connection_diagnostics_group_lookup_failure(capsys):
    """Successful user access cannot hide a failed group lookup."""
    with (
        patch.object(
            workspace,
            "get_workspace_usernames",
            return_value={"fictional-user"},
        ),
        patch.object(
            workspace,
            "get_workspace_group_usernames",
            side_effect=make_http_error(403),
        ),
    ):
        result = workspace.test_google_workspace_connection()

    output = capsys.readouterr().out

    assert result is False
    assert "Google Workspace API error (HTTP 403)." in output
    assert "connection successful" not in output.lower()
    assert "fictional-user" not in output


@pytest.mark.parametrize(
    "error",
    [
        OSError("Sensitive operating system details"),
        ValueError("Sensitive credential configuration details"),
    ],
)
def test_connection_diagnostics_configuration_errors(error, capsys):
    """Credential errors expose their type but not sensitive details."""
    with patch.object(
        workspace,
        "get_workspace_usernames",
        side_effect=error,
    ):
        result = workspace.test_google_workspace_connection()

    output = capsys.readouterr().out

    assert result is False

    assert (
        f"Credential configuration error: {type(error).__name__}"
        in output
    )

    assert str(error) not in output


@pytest.mark.parametrize(
    ("connection_successful", "expected_exit_code"),
    [
        (True, 0),
        (False, 1),
    ],
)
def test_command_line_connection_exit_codes(
    connection_successful,
    expected_exit_code,
):
    """Command-line diagnostics return appropriate process exit codes."""
    service = MagicMock()

    if connection_successful:
        service.users.return_value.list.return_value.execute.return_value = {}
        service.groups.return_value.list.return_value.execute.return_value = {}
    else:
        service.users.return_value.list.return_value.execute.side_effect = (
            make_http_error(403)
        )

    credentials = MagicMock()

    with (
        patch("pathlib.Path.is_file", return_value=True),
        patch(
            "google.oauth2.service_account.Credentials."
            "from_service_account_file",
            return_value=credentials,
        ),
        patch(
            "googleapiclient.discovery.build",
            return_value=service,
        ),
    ):
        with pytest.raises(SystemExit) as exc_info:
            runpy.run_path(
                workspace.__file__,
                run_name="__main__",
            )

    assert exc_info.value.code == expected_exit_code