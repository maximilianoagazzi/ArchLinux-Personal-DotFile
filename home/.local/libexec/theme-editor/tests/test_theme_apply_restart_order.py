import importlib.util
from importlib.machinery import SourceFileLoader
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock


CLI_PATH = Path.home() / ".local/bin/theme"
SPEC = importlib.util.spec_from_loader(
    "theme_cli_apply_restart_order_test",
    SourceFileLoader("theme_cli_apply_restart_order_test", str(CLI_PATH)),
)
theme = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(theme)


class ThemeApplyRestartOrderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="theme-apply-order-")
        self.home = Path(self.temp.name)
        self.state = self.home / ".local/state/theme"
        self.staging = self.state / "staging"
        self.staging.mkdir(parents=True)
        self.config = self.home / ".config/theme/theme.toml"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("[waybar]\nposition='bottom'\n", encoding="utf-8")

        def target(relative, name, contents):
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(contents, encoding="utf-8")
            return name, path

        self.targets = {
            "waybar": [
                target(".config/waybar/config", "waybar-config.jsonc",
                       '{"position":"top"}'),
                target(".config/waybar/popup-position.conf", "popup-position.conf",
                       "WAYBAR_POSITION=top\n"),
                target(".config/waybar/taskbar-style.conf", "taskbar-style.conf",
                       "STYLE=1\n"),
            ],
            "power_panel": [
                target(".config/waybar/power-panel/style.css",
                       "power-panel-style.css", "same power css\n"),
            ],
            "user-panel": [
                target(".config/waybar/user-panel/style.css",
                       "user-panel.css", "same user css\n"),
            ],
            "desktop-icons": [
                target(".config/desktop-icons/style.css",
                       "desktop-icons.css", "old desktop css\n"),
            ],
        }
        self.staged = {
            "waybar-config.jsonc": '{"position":"bottom"}',
            "popup-position.conf": "WAYBAR_POSITION=bottom\n",
            "taskbar-style.conf": "STYLE=1\n",
            "power-panel-style.css": "same power css\n",
            "user-panel.css": "same user css\n",
            "desktop-icons.css": "new desktop css\n",
        }
        for name, contents in self.staged.items():
            (self.staging / name).write_text(contents, encoding="utf-8")

        self.patches = [
            mock.patch.object(theme, "HOME", self.home),
            mock.patch.object(theme, "STATE", self.state),
            mock.patch.object(theme, "CONFIG", self.config),
            mock.patch.object(theme, "TARGETS", self.targets),
            mock.patch.object(theme, "load_config", return_value={
                "waybar": {"position": "bottom"},
            }),
            mock.patch.object(theme, "validate"),
            mock.patch.object(theme, "warn_schema_conflicts"),
            mock.patch.object(theme, "stamp", return_value="test-order"),
        ]
        for patcher in self.patches:
            patcher.start()
            self.addCleanup(patcher.stop)

        def generator(check, *_args, **_kwargs):
            if not check:
                for name, contents in self.staged.items():
                    (self.staging / name).write_text(contents, encoding="utf-8")
            return subprocess.CompletedProcess([], 0, "")

        self.generator_patch = mock.patch.object(
            theme, "call_generator", side_effect=generator
        )
        self.generator_patch.start()
        self.addCleanup(self.generator_patch.stop)

    def tearDown(self):
        self.temp.cleanup()

    def assert_all_outputs_installed(self):
        for component, files in self.targets.items():
            for name, path in files:
                self.assertEqual(path.read_text(encoding="utf-8"), self.staged[name])

    def test_all_selected_files_install_before_any_process_refresh(self):
        callbacks = []

        def after_install(name):
            def callback(*_args, **_kwargs):
                self.assert_all_outputs_installed()
                callbacks.append(name)
                theme.log_apply_event(name, "reinicio-solicitado")
            return callback

        with (
            mock.patch.object(theme, "restart_waybar",
                              side_effect=after_install("waybar")) as waybar,
            mock.patch.object(theme, "restart_power_panel",
                              side_effect=after_install("power_panel")) as power,
            mock.patch.object(theme, "restart_user_panel",
                              side_effect=after_install("user-panel")) as user,
            mock.patch.object(
                theme, "restart_desktop_icons_if_css_changed",
                side_effect=lambda changed: (
                    self.assert_all_outputs_installed(),
                    callbacks.append("desktop-icons"),
                ) if changed else False,
            ) as desktop,
            mock.patch.object(theme, "refresh_taskbar_slots") as refresh_slots,
        ):
            theme.apply(
                "waybar,power_panel,user-panel,desktop-icons",
                False, True,
            )

        self.assertEqual(
            callbacks,
            ["waybar", "power_panel", "user-panel", "desktop-icons"],
        )
        waybar.assert_called_once_with()
        power.assert_called_once_with("waybar.position nueva")
        user.assert_called_once()
        desktop.assert_called_once_with(True)
        refresh_slots.assert_not_called()
        apply_log = (self.state / "logs/apply.log").read_text(encoding="utf-8")
        events = [line.split()[1] for line in apply_log.splitlines()]
        self.assertEqual(
            events,
            ["waybar", "power_panel", "user-panel"],
        )

    def test_unchanged_components_do_not_restart_processes(self):
        for component, files in self.targets.items():
            for name, path in files:
                path.write_text(self.staged[name], encoding="utf-8")

        with (
            mock.patch.object(theme, "restart_waybar") as waybar,
            mock.patch.object(theme, "reload_waybar") as reload_waybar,
            mock.patch.object(theme, "restart_power_panel") as power,
            mock.patch.object(theme, "restart_user_panel") as user,
            mock.patch.object(theme, "restart_desktop_icons") as desktop,
            mock.patch.object(theme, "restart_desktop_icons_if_css_changed") as desktop_if_changed,
        ):
            theme.apply(
                "waybar,power_panel,user-panel,desktop-icons",
                False, True,
            )

        waybar.assert_not_called()
        reload_waybar.assert_not_called()
        power.assert_not_called()
        user.assert_not_called()
        desktop.assert_not_called()
        desktop_if_changed.assert_called_once_with(False)

    def test_waybar_only_position_change_refreshes_both_panel_consumers(self):
        installed_checks = []

        def after_install(*_args, **_kwargs):
            self.assertEqual(
                (self.home / ".config/waybar/config").read_text(
                    encoding="utf-8"
                ),
                self.staged["waybar-config.jsonc"],
            )
            self.assertEqual(
                (self.home / ".config/waybar/popup-position.conf").read_text(
                    encoding="utf-8"
                ),
                self.staged["popup-position.conf"],
            )
            installed_checks.append(True)

        with (
            mock.patch.object(theme, "restart_waybar",
                              side_effect=after_install) as waybar,
            mock.patch.object(theme, "restart_power_panel",
                              side_effect=after_install) as power,
            mock.patch.object(theme, "restart_user_panel",
                              side_effect=after_install) as user,
            mock.patch.object(theme, "restart_desktop_icons") as desktop,
        ):
            theme.apply("waybar", False, True)

        self.assertEqual(len(installed_checks), 3)
        waybar.assert_called_once_with()
        power.assert_called_once_with("waybar.position nueva")
        user.assert_called_once()
        desktop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
