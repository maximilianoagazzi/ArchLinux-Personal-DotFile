import importlib.util
from importlib.machinery import SourceFileLoader
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


CLI_PATH = Path.home() / ".local/bin/theme"
SPEC = importlib.util.spec_from_loader(
    "theme_cli_under_test", SourceFileLoader("theme_cli_under_test", str(CLI_PATH))
)
theme = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(theme)


class DesktopIconsRestartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="desktop-icons-restart-test-")
        self.home = Path(self.temp.name)
        self.state = self.home / ".local/state/theme"
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".local/bin/desktop-icons").touch()
        (self.home / ".local/bin/desktop-icons-instance").touch()
        (self.home / ".config/desktop-icons").mkdir(parents=True)
        (self.home / ".config/desktop-icons/style.css").write_text("installed")
        self.staging = self.state / "staging"
        self.staging.mkdir(parents=True)
        self.staged_css = self.staging / "desktop-icons.css"
        self.patchers = [
            mock.patch.object(theme, "HOME", self.home),
            mock.patch.object(theme, "STATE", self.state),
        ]
        for patcher in self.patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.temp.cleanup()

    def test_css_change_detection_compares_installed_and_staged_bytes(self):
        self.staged_css.write_text("installed")
        self.assertFalse(theme.desktop_icons_css_changed(self.staging))
        self.staged_css.write_text("changed")
        self.assertTrue(theme.desktop_icons_css_changed(self.staging))

    def test_does_not_restart_when_css_is_unchanged(self):
        with mock.patch.object(theme, "restart_desktop_icons") as restart:
            self.assertFalse(theme.restart_desktop_icons_if_css_changed(False))
        restart.assert_not_called()

    def test_changed_css_requests_restart(self):
        with mock.patch.object(theme, "restart_desktop_icons", return_value=True) as restart:
            self.assertTrue(theme.restart_desktop_icons_if_css_changed(True))
        restart.assert_called_once_with()

    def test_no_running_supervisor_is_a_nonblocking_noop(self):
        with (
            mock.patch.object(theme, "desktop_icons_pid_snapshot", return_value=[]),
            mock.patch.object(theme.os, "kill") as kill,
            mock.patch.object(theme.subprocess, "Popen") as popen,
        ):
            self.assertFalse(theme.restart_desktop_icons())
        kill.assert_not_called()
        popen.assert_not_called()

    def test_restarts_supervisor_and_waits_for_both_instances(self):
        child = mock.Mock(pid=222, returncode=None)
        child.poll.return_value = None
        with (
            mock.patch.object(
                theme, "desktop_icons_pid_snapshot",
                side_effect=[[111], [], [222]],
            ),
            mock.patch.object(theme, "process_ids", side_effect=[[211, 212], []]),
            mock.patch.object(theme.os, "kill") as kill,
            mock.patch.object(theme.subprocess, "Popen", return_value=child) as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            self.assertTrue(theme.restart_desktop_icons())

        kill.assert_called_once_with(111, signal.SIGTERM)
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [str(self.home / ".local/bin/desktop-icons")])
        self.assertTrue(kwargs["start_new_session"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        self.assertIs(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"].name, str(self.state / "logs/desktop-icons.log"))

    def test_timeout_does_not_launch_a_second_supervisor(self):
        with (
            mock.patch.object(theme, "desktop_icons_pid_snapshot", return_value=[111]),
            mock.patch.object(theme, "process_ids", return_value=[211, 212]),
            mock.patch.object(theme.os, "kill") as kill,
            mock.patch.object(theme.subprocess, "Popen") as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "no terminó dentro del timeout"):
                theme.restart_desktop_icons()
        kill.assert_called_once_with(111, signal.SIGTERM)
        popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
