"""Tests for the application entry point and logging initialization."""

import logging
import runpy
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

from src import console
from src import main as entrypoint

START_MESSAGE = "Shore IT Onboarding application started."
STOP_MESSAGE = "Shore IT Onboarding application stopped."
EXPECTED_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
ENTRYPOINT_PATH = Path(entrypoint.__file__).resolve()


class TestApplicationEntryPoint(TestCase):
    """Exercise startup with isolated logging and no live console access."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.log_dir = self.workspace / "logs"
        self.log_file = self.log_dir / "app.log"

        log_dir_patch = patch.object(entrypoint, "LOG_DIR", self.log_dir)
        log_file_patch = patch.object(entrypoint, "LOG_FILE", self.log_file)
        console_patch = patch.object(entrypoint, "run_console")
        basic_config_patch = patch.object(
            logging,
            "basicConfig",
            side_effect=self.capture_logging_configuration,
        )

        for patcher in (log_dir_patch, log_file_patch):
            patcher.start()
            self.addCleanup(patcher.stop)

        self.run_console = console_patch.start()
        self.addCleanup(console_patch.stop)
        self.basic_config = basic_config_patch.start()
        self.addCleanup(basic_config_patch.stop)

    def capture_logging_configuration(self, **kwargs):
        """Close real file handlers without modifying the root logger.

        basicConfig is intercepted because installing global logging handlers
        would interfere with pytest and other tests. File creation remains real.
        """
        for handler in kwargs.get("handlers", []):
            self.addCleanup(handler.close)

    def assert_expected_logging_configuration(self):
        self.basic_config.assert_called_once()
        self.assertEqual(self.basic_config.call_args.args, ())
        configuration = self.basic_config.call_args.kwargs

        self.assertEqual(configuration["level"], logging.INFO)
        self.assertEqual(configuration["format"], EXPECTED_LOG_FORMAT)

        handlers = configuration["handlers"]
        self.assertEqual(len(handlers), 2)
        file_handler, stream_handler = handlers

        self.assertIsInstance(file_handler, logging.FileHandler)
        self.assertTrue(self.log_file.is_file())
        # Windows may represent the same file by its 8.3 short path or
        # its expanded long path. Compare file identity, not path spelling.
        self.assertTrue(
            Path(file_handler.baseFilename).samefile(self.log_file),
            f"Log handler targets {file_handler.baseFilename}, "
            f"expected {self.log_file}",
        )
        self.assertIs(type(stream_handler), logging.StreamHandler)
        return file_handler

    def test_configure_logging_creates_directory_and_log_file(self):
        self.assertFalse(self.log_dir.exists())

        entrypoint.configure_logging()

        self.assertTrue(self.log_dir.is_dir())
        self.assert_expected_logging_configuration()
        self.run_console.assert_not_called()

    def test_configure_logging_supports_existing_directory_and_log(self):
        self.log_dir.mkdir()
        self.log_file.write_text("Previous log entry\n", encoding="utf-8")

        entrypoint.configure_logging()

        file_handler = self.assert_expected_logging_configuration()
        self.assertEqual(file_handler.mode, "a")
        self.assertEqual(
            self.log_file.read_text(encoding="utf-8"),
            "Previous log entry\n",
        )

    def test_configure_logging_file_handler_writes_log_records(self):
        entrypoint.configure_logging()
        file_handler = self.assert_expected_logging_configuration()

        record = logging.LogRecord(
            name="test_entrypoint",
            level=logging.INFO,
            pathname=str(ENTRYPOINT_PATH),
            lineno=1,
            msg="Fictional startup diagnostic",
            args=(),
            exc_info=None,
        )
        file_handler.handle(record)
        file_handler.flush()

        self.assertIn(
            "Fictional startup diagnostic",
            self.log_file.read_text(encoding="utf-8"),
        )

    def test_configure_logging_directory_failure_propagates(self):
        # A file in place of the logging directory fails portably.
        self.log_dir.write_text("Not a directory", encoding="utf-8")

        with self.assertRaises(OSError):
            entrypoint.configure_logging()

        self.basic_config.assert_not_called()
        self.run_console.assert_not_called()
        self.assertEqual(
            self.log_dir.read_text(encoding="utf-8"), "Not a directory"
        )

    def test_main_configures_logging_before_launch_and_logs_shutdown(self):
        operations = Mock()
        with (
            patch.object(entrypoint, "configure_logging") as configure,
            patch.object(entrypoint.logger, "info") as log_info,
        ):
            operations.attach_mock(configure, "configure")
            operations.attach_mock(log_info, "info")
            operations.attach_mock(self.run_console, "console")

            result = entrypoint.main()

        self.assertIsNone(result)
        self.assertEqual(
            operations.mock_calls,
            [
                call.configure(),
                call.info(START_MESSAGE),
                call.console(),
                call.info(STOP_MESSAGE),
            ],
        )

    def test_main_creates_log_file_before_console_is_called(self):
        def verify_logging_exists():
            self.assertTrue(self.log_dir.is_dir())
            self.assertTrue(self.log_file.is_file())
            self.basic_config.assert_called_once()

        self.run_console.side_effect = verify_logging_exists
        with patch.object(entrypoint.logger, "info") as log_info:
            entrypoint.main()

        self.assert_expected_logging_configuration()
        self.run_console.assert_called_once_with()
        self.assertEqual(
            log_info.call_args_list, [call(START_MESSAGE), call(STOP_MESSAGE)]
        )

    def test_main_does_not_launch_console_if_logging_initialization_fails(self):
        error = OSError("Fictional logging failure")
        with (
            patch.object(
                entrypoint, "configure_logging", side_effect=error
            ) as configure,
            patch.object(entrypoint.logger, "info") as log_info,
            self.assertRaises(OSError) as caught,
        ):
            entrypoint.main()

        self.assertIs(caught.exception, error)
        configure.assert_called_once_with()
        log_info.assert_not_called()
        self.run_console.assert_not_called()
        self.basic_config.assert_not_called()

    def test_main_propagates_console_failure_without_normal_stop_message(self):
        error = RuntimeError("Fictional console failure")
        self.run_console.side_effect = error

        with (
            patch.object(entrypoint, "configure_logging") as configure,
            patch.object(entrypoint.logger, "info") as log_info,
            self.assertRaises(RuntimeError) as caught,
        ):
            entrypoint.main()

        self.assertIs(caught.exception, error)
        configure.assert_called_once_with()
        self.run_console.assert_called_once_with()
        log_info.assert_called_once_with(START_MESSAGE)

    def test_importing_entrypoint_does_not_start_application(self):
        # Execute in a fresh namespace to test the false side of the
        # __main__ guard, regardless of existing module import state.
        with (
            chdir(self.workspace),
            patch.object(console, "run_console") as fresh_console,
            patch.object(
                logging.getLogger("shore_entrypoint_import_test"), "info"
            ) as log_info,
        ):
            namespace = runpy.run_path(
                str(ENTRYPOINT_PATH),
                run_name="shore_entrypoint_import_test",
            )

        self.assertTrue(callable(namespace["main"]))
        self.assertEqual(namespace["__name__"], "shore_entrypoint_import_test")
        fresh_console.assert_not_called()
        log_info.assert_not_called()
        self.basic_config.assert_not_called()
        self.assertFalse(self.log_dir.exists())

    def test_running_entrypoint_as_main_launches_application_once(self):
        # run_path executes the actual script and its __main__ guard.
        # Its relative log paths are confined to the temporary workspace.
        with (
            chdir(self.workspace),
            patch.object(console, "run_console") as fresh_console,
            patch.object(logging.getLogger("__main__"), "info") as log_info,
        ):
            namespace = runpy.run_path(
                str(ENTRYPOINT_PATH),
                run_name="__main__",
            )

        self.assertEqual(namespace["__name__"], "__main__")
        fresh_console.assert_called_once_with()
        self.assertEqual(
            log_info.call_args_list, [call(START_MESSAGE), call(STOP_MESSAGE)]
        )
        self.assertTrue(self.log_dir.is_dir())
        self.assert_expected_logging_configuration()
        self.run_console.assert_not_called()
