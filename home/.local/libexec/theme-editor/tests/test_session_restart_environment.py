import importlib.util
from importlib.machinery import SourceFileLoader
import tempfile
import unittest
from pathlib import Path
from unittest import mock


CLI_PATH = Path.home() / ".local/bin/theme"
SPEC = importlib.util.spec_from_loader(
    "theme_cli_session_environment_test",
    SourceFileLoader("theme_cli_session_environment_test", str(CLI_PATH)),
)
theme = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(theme)


class SessionRestartEnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="session-restart-env-")
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.state = self.home / ".local/state/theme"
        self.logs = self.state / "logs"
        self.logs.mkdir(parents=True)
        self.patches = [
            mock.patch.object(theme, "HOME", self.home),
            mock.patch.object(theme, "STATE", self.state),
        ]
        for patcher in self.patches:
            patcher.start()
            self.addCleanup(patcher.stop)

        self.session_values = {
            "HYPRLAND_INSTANCE_SIGNATURE": "session-live",
            "XDG_RUNTIME_DIR": "/run/user/1000",
            "WAYLAND_DISPLAY": "wayland-1",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
            "XDG_SESSION_TYPE": "wayland",
            "XDG_CURRENT_DESKTOP": "Hyprland",
            "PATH": "/session/bin:/usr/bin",
        }
        self.current_values = {
            "HOME": str(self.home),
            "PATH": "/apply/bin",
            "DISPLAY": ":0",
            "HYPRLAND_INSTANCE_SIGNATURE": "stale-or-missing",
            "WAYBAR_POWER_PANEL_DEBUG": "1",
        }

    def tearDown(self):
        self.temp.cleanup()

    def fake_proc(self, process_name, env):
        proc_root = self.root / "proc"
        proc = proc_root / "1234"
        proc.mkdir(parents=True)
        executable = self.root / "bin" / process_name
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.touch()
        (proc / "exe").symlink_to(executable)
        data = b"\0".join(
            f"{key}={value}".encode() for key, value in env.items()
        ) + b"\0"
        (proc / "environ").write_bytes(data)
        return proc_root

    def test_live_waybar_environment_overrides_apply_and_falls_back_per_key(self):
        proc_root = self.fake_proc("waybar", {
            **self.session_values,
            # DISPLAY is absent from the live Waybar environment on purpose.
        })
        with mock.patch.dict(theme.os.environ, self.current_values, clear=True):
            env = theme.session_environment(
                "power_panel", proc_root=proc_root,
                current_env=dict(theme.os.environ),
                log_path=self.logs / "power-panel.log",
            )

        self.assertEqual(env["HYPRLAND_INSTANCE_SIGNATURE"], "session-live")
        self.assertEqual(env["XDG_RUNTIME_DIR"], "/run/user/1000")
        self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
        self.assertEqual(env["PATH"], "/session/bin:/usr/bin")
        self.assertEqual(env["DISPLAY"], ":0")
        self.assertEqual(env["HOME"], str(self.home))
        self.assertFalse((self.logs / "power-panel.log").exists())

    def test_hyprland_is_used_when_waybar_is_not_live(self):
        proc_root = self.fake_proc("Hyprland", self.session_values)
        source, env = theme.session_process_environment(proc_root)
        self.assertEqual(source, "hyprland")
        self.assertEqual(
            env["HYPRLAND_INSTANCE_SIGNATURE"],
            self.session_values["HYPRLAND_INSTANCE_SIGNATURE"],
        )

    def test_missing_critical_values_are_logged_to_component_log(self):
        proc_root = self.root / "proc-empty"
        proc_root.mkdir()
        log_path = self.logs / "desktop-icons.log"
        with mock.patch.dict(
            theme.os.environ, {"HOME": str(self.home), "PATH": "/usr/bin"},
            clear=True,
        ):
            env = theme.session_environment(
                "desktop-icons", proc_root=proc_root,
                current_env=dict(theme.os.environ), log_path=log_path,
            )

        self.assertNotIn("WAYLAND_DISPLAY", env)
        text = log_path.read_text(encoding="utf-8")
        self.assertIn("WARNING desktop-icons", text)
        self.assertIn("HYPRLAND_INSTANCE_SIGNATURE", text)
        self.assertIn("XDG_RUNTIME_DIR", text)
        self.assertIn("WAYLAND_DISPLAY", text)

    def install_live_session_source(self):
        return mock.patch.object(
            theme, "session_process_environment",
            return_value=("waybar", self.session_values),
        )

    def test_power_panel_popen_receives_merged_session_environment(self):
        child = mock.Mock(pid=550, returncode=None)
        child.poll.return_value = None
        with (
            mock.patch.dict(theme.os.environ, self.current_values, clear=True),
            self.install_live_session_source(),
            mock.patch.object(theme, "process_ids", side_effect=[[], [42], [550]]),
            mock.patch.object(theme.subprocess, "Popen", return_value=child) as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            theme.restart_power_panel("waybar.position nueva")

        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["HYPRLAND_INSTANCE_SIGNATURE"], "session-live")
        self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
        self.assertEqual(env["DISPLAY"], ":0")
        self.assertNotIn("WAYBAR_POWER_PANEL_DEBUG", env)
        self.assertIs(popen.call_args.kwargs["stdout"], theme.subprocess.DEVNULL)
        self.assertNotIn(popen.call_args.kwargs["stderr"], {
            theme.subprocess.DEVNULL, theme.subprocess.STDOUT,
        })
        self.assertEqual(
            popen.call_args.kwargs["stderr"].name,
            str(self.logs / "power-panel.log"),
        )
        panel_log = (self.logs / "power-panel.log").read_text(encoding="utf-8")
        self.assertIn("power-panel launch reason='waybar.position nueva' waybar_running=true", panel_log)
        apply_log = (self.logs / "apply.log").read_text(encoding="utf-8")
        self.assertIn("Power Panel reinicio-solicitado", apply_log)
        self.assertIn("waybar_running=true", apply_log)
        self.assertIn("Power Panel reiniciado pid=550", apply_log)

    def test_desktop_icons_popen_receives_merged_session_environment(self):
        child = mock.Mock(pid=660, returncode=None)
        child.poll.return_value = None
        with (
            mock.patch.dict(theme.os.environ, self.current_values, clear=True),
            self.install_live_session_source(),
            mock.patch.object(
                theme, "desktop_icons_pid_snapshot",
                side_effect=[[111], [], [660]],
            ),
            mock.patch.object(theme, "process_ids", side_effect=[[], []]),
            mock.patch.object(theme.os, "kill"),
            mock.patch.object(theme.subprocess, "Popen", return_value=child) as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            self.assertTrue(theme.restart_desktop_icons())

        self.assertEqual(
            popen.call_args.kwargs["env"]["HYPRLAND_INSTANCE_SIGNATURE"],
            "session-live",
        )
        self.assertEqual(popen.call_args.kwargs["env"]["WAYLAND_DISPLAY"], "wayland-1")

    def test_user_panel_launch_uses_session_values_and_keeps_extra_state(self):
        child = mock.Mock(pid=770, returncode=None)
        child.poll.return_value = None
        state = {
            "pid": 123,
            "argv": [str(self.home / ".local/bin/waybar-user-panel"), "--calendar"],
            "env": {"PANEL_PRIVATE_SETTING": "keep"},
        }
        with (
            mock.patch.dict(theme.os.environ, self.current_values, clear=True),
            self.install_live_session_source(),
            mock.patch.object(theme, "process_ids", return_value=[770]),
            mock.patch.object(theme.subprocess, "Popen", return_value=child) as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            theme.launch_user_panel(
                self.home / ".local/bin/waybar-user-panel", state
            )

        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["HYPRLAND_INSTANCE_SIGNATURE"], "session-live")
        self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
        self.assertEqual(env["PANEL_PRIVATE_SETTING"], "keep")

    def test_waybar_restart_uses_session_environment(self):
        child = mock.Mock(pid=880, returncode=None)
        child.poll.return_value = None
        with (
            mock.patch.dict(theme.os.environ, self.current_values, clear=True),
            self.install_live_session_source(),
            mock.patch.object(theme, "process_ids", side_effect=[[111], [], [880]]),
            mock.patch.object(
                theme, "read_process_command_line",
                return_value=["/usr/bin/waybar", "--config", "/tmp/config"],
            ),
            mock.patch.object(theme, "read_process_environment", return_value={
                "WAYLAND_DISPLAY": "stale-display",
            }),
            mock.patch.object(theme.os, "kill"),
            mock.patch.object(theme.subprocess, "Popen", return_value=child) as popen,
            mock.patch.object(theme.time, "sleep"),
        ):
            theme.restart_waybar()

        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["HYPRLAND_INSTANCE_SIGNATURE"], "session-live")
        self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
        self.assertEqual(env["DISPLAY"], ":0")


if __name__ == "__main__":
    unittest.main()
