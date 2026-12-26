import contextlib
import io
import unittest
from unittest.mock import patch

from disk_view.cli import build_parser


class CommandLineTests(unittest.TestCase):
    def test_help_describes_application_and_options(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                build_parser().parse_args(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("interactive terminal interface", output.getvalue())
        self.assertIn("--version", output.getvalue())

    def test_version_option_exits_successfully(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as raised:
                build_parser().parse_args(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("disk-view", output.getvalue())

    def test_unknown_option_is_rejected(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                build_parser().parse_args(["--not-an-option"])
        self.assertEqual(raised.exception.code, 2)

    def test_no_arguments_launches_interactive_application(self):
        with patch("disk_view.disk_tui.DiskTuiApp") as app:
            from disk_view.cli import main

            self.assertEqual(main([]), 0)
            app.return_value.run.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
