"""Offline credential validation and directory failure tests.

All files and addresses used here are fictional. The real credential loader,
Directory API builder and network are never needed.
"""

from contextlib import ExitStack, redirect_stdout
from datetime import date
from io import StringIO
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from google.auth.exceptions import RefreshError, TransportError
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error

from src import config, console, google_workspace as workspace, group_catalog
from src.employee import Employee


SUBJECT = f"fictional-reviewer@{config.GOOGLE_DOMAIN}"
FICTIONAL_KEY = {
    "type": "service_account",
    "client_email": "fictional@sample-project.iam.gserviceaccount.com",
    "private_key": "-----BEGIN PRIVATE KEY-----\nfictional\n-----END PRIVATE KEY-----\n",
    "private_key_id": "fictional-key-id",
    "project_id": "sample-project",
    "token_uri": "https://oauth2.googleapis.com/token",
}


class TestWorkspaceCredentialHardening(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(TemporaryDirectory()))
        self.directory = root / "credentials"
        self.directory.mkdir()
        self.path = self.directory / "fictional.json"
        self.stack.enter_context(patch.object(workspace, "CREDENTIALS_FILE", self.path))
        self.stack.enter_context(patch.dict(os.environ, {workspace.DELEGATED_ADMIN_ENV: SUBJECT}))
        self.credentials = MagicMock()
        self.loader = self.stack.enter_context(patch.object(
            workspace.service_account.Credentials, "from_service_account_info",
            return_value=self.credentials,
        ))
        self.file_loader = self.stack.enter_context(patch.object(
            workspace.service_account.Credentials, "from_service_account_file",
            side_effect=AssertionError("Unvalidated file loading is forbidden."),
        ))
        self.builder = self.stack.enter_context(patch.object(workspace, "build"))
        self.write_key()

    def write_key(self, data=FICTIONAL_KEY):
        self.path.write_text(json.dumps(data), encoding="utf-8")

    def assert_no_initialization(self):
        self.loader.assert_not_called()
        self.file_loader.assert_not_called()
        self.builder.assert_not_called()

    def test_domain_is_shared_with_identity_and_catalog(self):
        self.assertEqual(workspace.GOOGLE_DOMAIN, config.GOOGLE_DOMAIN)
        self.assertEqual(group_catalog.DOMAIN, config.GOOGLE_DOMAIN)

    def test_valid_credential_is_loaded_once_without_rereading_path(self):
        self.write_key({
            **FICTIONAL_KEY,
            "universe_domain": "googleapis.com",
            "client_id": "1234567890",
            "auth_uri": "fictional-ignored-field",
            "trust_boundary": "fictional-ignored-field",
            "scopes": ["fictional-write-scope"],
        })
        result = workspace.create_directory_service()
        self.assertIs(result, self.builder.return_value)
        self.loader.assert_called_once_with(FICTIONAL_KEY, scopes=(
            "https://www.googleapis.com/auth/admin.directory.user.readonly",
            "https://www.googleapis.com/auth/admin.directory.group.readonly",
        ))
        self.file_loader.assert_not_called()
        self.credentials.with_subject.assert_called_once_with(SUBJECT)
        self.builder.assert_called_once_with(
            "admin", "directory_v1",
            credentials=self.credentials.with_subject.return_value,
            cache_discovery=False,
        )

    def test_legacy_service_account_suffix_and_optional_metadata(self):
        info = {key: value for key, value in FICTIONAL_KEY.items()
                if key not in {"private_key_id", "project_id"}}
        info["client_email"] = "fictional@developer.gserviceaccount.com"
        self.write_key(info)
        workspace.create_directory_service()
        self.loader.assert_called_once_with(info, scopes=workspace.SCOPES)

    def test_requires_explicit_same_domain_subject_before_reading_key(self):
        for subject in ("", "bad-address", "reviewer@example.org",
                        f"reviewer@{config.GOOGLE_DOMAIN}.example.org",
                        f"reviewer\n@{config.GOOGLE_DOMAIN}"):
            with self.subTest(subject=subject):
                with (
                    patch.dict(os.environ, {workspace.DELEGATED_ADMIN_ENV: subject}),
                    patch.object(workspace, "_load_service_account_info") as read,
                ):
                    with self.assertRaises(workspace.CredentialConfigurationError):
                        workspace.create_directory_service()
                    read.assert_not_called()
                self.assert_no_initialization()

    def test_missing_subject_has_no_hardcoded_fallback(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(workspace.CredentialConfigurationError, "Configure"):
                workspace.create_directory_service()
        self.assert_no_initialization()

    def test_subject_normalizes_case_and_outer_spaces(self):
        with patch.dict(os.environ, {workspace.DELEGATED_ADMIN_ENV: f" {SUBJECT.upper()} "}):
            workspace.create_directory_service()
        self.credentials.with_subject.assert_called_once_with(SUBJECT)

    def test_rejects_wrong_credential_type_or_shape(self):
        for invalid in ([], None, {}, {**FICTIONAL_KEY, "type": "authorized_user"}):
            with self.subTest(invalid=invalid):
                self.write_key(invalid)
                with self.assertRaises(workspace.CredentialConfigurationError):
                    workspace.create_directory_service()
                self.assert_no_initialization()

    def test_rejects_unapproved_oauth_endpoint_and_universe(self):
        for changes in (
            {"token_uri": "http://oauth2.googleapis.com/token"},
            {"token_uri": "https://oauth2.googleapis.com/token?alternate=true"},
            {"token_uri": "https://example.org/token"},
            {"token_uri": None},
            {"universe_domain": "example.org"},
            {"universe_domain": None},
        ):
            with self.subTest(changes=changes):
                self.write_key({**FICTIONAL_KEY, **changes})
                with self.assertRaises(workspace.CredentialConfigurationError):
                    workspace.create_directory_service()
                self.assert_no_initialization()

    def test_rejects_wrong_identity_private_key_and_optional_metadata(self):
        for changes in (
            {"client_email": "invalid"},
            {"client_email": "user@example.org"},
            {"client_email": "fake@gserviceaccount.com.example.org"},
            {"private_key": None},
            {"private_key": "fictional secret"},
            {"private_key": "-----BEGIN PRIVATE KEY-----\nfictional"},
            {"private_key_id": ""},
            {"private_key_id": 12},
            {"project_id": "sample\nproject"},
            {"project_id": "é"},
        ):
            with self.subTest(changes=changes):
                self.write_key({**FICTIONAL_KEY, **changes})
                with self.assertRaises(workspace.CredentialConfigurationError):
                    workspace.create_directory_service()
                self.assert_no_initialization()

    def test_missing_required_key_field_is_rejected(self):
        for field in ("client_email", "private_key", "token_uri"):
            with self.subTest(field=field):
                self.write_key({key: value for key, value in FICTIONAL_KEY.items() if key != field})
                with self.assertRaises(workspace.CredentialConfigurationError):
                    workspace.create_directory_service()
                self.assert_no_initialization()

    def test_rejects_empty_oversized_and_ambiguous_credential_json(self):
        for data in (
            b"",
            b" " * (workspace.MAX_CREDENTIAL_BYTES + 1),
            b"\xff",
            b'{"type":"service_account","type":"authorized_user"}',
            b'{"type":NaN}',
            b"{" + b"[" * 2000,
            b"[" * 2000 + b"]" * 2000,
        ):
            with self.subTest(size=len(data)):
                self.path.write_bytes(data)
                with self.assertRaises(workspace.CredentialConfigurationError):
                    workspace.create_directory_service()
                self.assert_no_initialization()

    def test_credential_read_error_is_sanitized(self):
        with patch.object(Path, "open", side_effect=PermissionError("fictional sensitive path")):
            with self.assertRaises(workspace.CredentialConfigurationError) as caught:
                workspace.create_directory_service()
        self.assertNotIn("fictional sensitive path", str(caught.exception))
        self.assert_no_initialization()

    def test_missing_credential_is_reported_without_path(self):
        self.path.unlink()
        with self.assertRaisesRegex(FileNotFoundError, "credentials were not found") as caught:
            workspace.create_directory_service()
        self.assertNotIn(str(self.path), str(caught.exception))
        self.assert_no_initialization()

    def test_refuses_directory_as_key_and_detected_reparse_metadata(self):
        self.path.unlink()
        self.path.mkdir()
        with self.assertRaises(workspace.CredentialConfigurationError):
            workspace.create_directory_service()
        self.path.rmdir()
        self.write_key()
        real_lstat = Path.lstat

        def lstat(path, *args, **kwargs):
            if path == self.directory:
                return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
            return real_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", lstat):
            with self.assertRaises(workspace.CredentialConfigurationError):
                workspace.create_directory_service()
        self.assert_no_initialization()

    def test_rejects_hard_linked_key(self):
        other = self.directory / "hard-link.json"
        try:
            os.link(self.path, other)
        except (OSError, NotImplementedError):
            self.skipTest("Hard links unavailable.")
        with self.assertRaises(workspace.CredentialConfigurationError):
            workspace.create_directory_service()
        self.assert_no_initialization()

    def test_rejects_symbolic_linked_key(self):
        other = self.directory / "other.json"
        self.path.rename(other)
        try:
            self.path.symlink_to(other)
        except (OSError, NotImplementedError):
            self.skipTest("File symbolic links unavailable.")
        with self.assertRaises(workspace.CredentialConfigurationError):
            workspace.create_directory_service()
        self.assert_no_initialization()

    def test_library_credential_and_delegation_errors_are_redacted(self):
        secret = "fictional-sensitive-details"
        for error in (ValueError(secret), RefreshError(secret), TypeError(secret), KeyError(secret)):
            with self.subTest(error=type(error).__name__):
                self.loader.side_effect = error
                with self.assertRaises(workspace.CredentialConfigurationError) as caught:
                    workspace.create_directory_service()
                self.assertNotIn(secret, str(caught.exception))
                self.assertTrue(caught.exception.__suppress_context__)
                self.builder.assert_not_called()
        self.loader.side_effect = None
        self.credentials.with_subject.side_effect = RefreshError(secret)
        with self.assertRaises(workspace.CredentialConfigurationError) as caught:
            workspace.create_directory_service()
        self.assertNotIn(secret, str(caught.exception))
        self.builder.assert_not_called()

    def test_offline_configuration_diagnostic_never_builds_directory_service(self):
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(workspace.main(["--validate-config"]), 0)
        self.loader.assert_called_once()
        self.credentials.with_subject.assert_called_once_with(SUBJECT)
        self.builder.assert_not_called()
        self.assertIn("configuration validated", output.getvalue())
        self.assertIn("NOT tested", output.getvalue())
        self.assertNotIn(SUBJECT, output.getvalue())

    def test_offline_diagnostic_fails_for_invalid_and_missing_keys(self):
        for missing in (False, True):
            with self.subTest(missing=missing):
                if missing:
                    self.path.unlink()
                else:
                    self.write_key({"type": "authorized_user"})
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(workspace.main(["--validate-config"]), 1)
                self.assertNotIn(str(self.path), output.getvalue())
                self.assert_no_initialization()

    def test_configuration_diagnostic_never_prints_raw_error(self):
        with (
            patch.object(workspace, "get_workspace_usernames",
                         side_effect=workspace.CredentialConfigurationError("fictional sensitive detail")),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertFalse(workspace.test_google_workspace_connection())
        self.assertIn(workspace.DELEGATED_ADMIN_ENV, output.getvalue())
        self.assertNotIn("fictional sensitive detail", output.getvalue())


class TestWorkspaceLookupHardening(TestCase):
    def make_service(self, name, responses):
        service = MagicMock()
        resource = getattr(service, name).return_value
        resource.list.return_value.execute.side_effect = responses
        return service, resource

    def test_malformed_directory_responses_fail_without_partial_results(self):
        for getter, resource, primary in (
            (workspace.get_workspace_usernames, "users", "primaryEmail"),
            (workspace.get_workspace_group_usernames, "groups", "email"),
        ):
            valid = {resource: [{primary: f"fictional@{config.GOOGLE_DOMAIN}"}],
                     "nextPageToken": "next"}
            for invalid in (
                [], {resource: None}, {resource: {}}, {resource: [None]},
                {resource: [{primary: 7}]},
                {resource: [{primary: f"fictional@{config.GOOGLE_DOMAIN}", "aliases": "invalid"}]},
                {resource: [{"nonEditableAliases": [None]}]},
                {"nextPageToken": 3},
            ):
                with self.subTest(resource=resource, invalid=invalid):
                    service, endpoint = self.make_service(resource, [valid, invalid])
                    with patch.object(workspace, "create_directory_service", return_value=service):
                        with self.assertRaises(ValueError):
                            getter()
                    self.assertEqual(endpoint.list.call_count, 2)

    def test_repeated_page_token_terminates_lookup(self):
        for getter, resource in ((workspace.get_workspace_usernames, "users"),
                                 (workspace.get_workspace_group_usernames, "groups")):
            with self.subTest(resource=resource):
                service, endpoint = self.make_service(resource, [
                    {"nextPageToken": "one"},
                    {"nextPageToken": "two"},
                    {"nextPageToken": "one"},
                ])
                with patch.object(workspace, "create_directory_service", return_value=service):
                    with self.assertRaisesRegex(ValueError, "repeated"):
                        getter()
                self.assertEqual(endpoint.list.call_count, 3)

    def test_explicit_empty_page_token_is_terminal(self):
        service, endpoint = self.make_service("users", [{"nextPageToken": ""}])
        with patch.object(workspace, "create_directory_service", return_value=service):
            self.assertEqual(workspace.get_workspace_usernames(), set())
        endpoint.list.assert_called_once()

    def test_authentication_and_transport_errors_have_sanitized_diagnostics(self):
        for error in (RefreshError("fictional token"), TransportError("fictional url"),
                      HttpLib2Error("fictional transport detail")):
            with self.subTest(error=type(error).__name__):
                with (
                    patch.object(workspace, "get_workspace_usernames", side_effect=error),
                    patch.object(workspace, "get_workspace_group_usernames") as groups,
                    redirect_stdout(StringIO()) as output,
                ):
                    self.assertFalse(workspace.test_google_workspace_connection())
                groups.assert_not_called()
                self.assertIn("authentication or transport error", output.getvalue())
                self.assertNotIn(str(error), output.getvalue())

    def test_non_numeric_and_out_of_range_http_status_are_not_printed(self):
        for status in ("fictional secret", 900, None):
            with self.subTest(status=status):
                response = MagicMock()
                response.status = 403
                response.reason = "fictional reason"
                error = HttpError(resp=response, content=b'{"error":{"message":"fictional"}}')
                response.status = status
                with (
                    patch.object(workspace, "get_workspace_usernames", side_effect=error),
                    redirect_stdout(StringIO()) as output,
                ):
                    self.assertFalse(workspace.test_google_workspace_connection())
                self.assertIn("HTTP unknown", output.getvalue())
                self.assertNotIn("fictional", output.getvalue())

    def test_console_marks_authentication_failure_incomplete_and_preserves_reservations(self):
        employee = Employee(
            first_name="Avery", last_name="Example", job_title="Teacher",
            program="Sample", location="Test Campus", supervisor="Test Supervisor",
            start_date=date(2027, 1, 10), personal_email="avery@example.org",
            device_needs=["Chromebook"],
        )
        for error in (RefreshError("fictional token"), HttpLib2Error("fictional transport")):
            with self.subTest(error=type(error).__name__):
                with (
                    patch.object(console, "get_existing_usernames", return_value={"aexample"}),
                    patch.object(console, "get_workspace_usernames", side_effect=error),
                    patch.object(console, "get_workspace_group_usernames", return_value={"aexample1"}),
                    redirect_stdout(StringIO()) as output,
                ):
                    username, _, verified, results = console._resolve_employee_email_with_details(employee)
                self.assertEqual(username, "aexample2")
                self.assertFalse(verified)
                self.assertEqual(results, {"users": "failed", "groups": "success"})
                self.assertNotIn(str(error), output.getvalue())
                self.assertIn("NOT verified", output.getvalue())
