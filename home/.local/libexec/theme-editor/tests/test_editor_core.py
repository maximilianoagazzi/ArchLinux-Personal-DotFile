import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from controls import (  # noqa: E402
    CONSOLE_CONTROL_KEYS, CONSOLE_CONTROLS, CONTROLS, WINDOW_CONTROLS,
)
from dependency_map import DEPENDENCIES, components_for_key  # noqa: E402
from editor_core import destinations_for_components, update_theme  # noqa: E402


class EditorCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="theme-editor-test-")
        self.home = Path(self.temp.name)
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".config/theme").mkdir(parents=True)
        self.config = self.home / ".config/theme/theme.toml"
        self.config.write_text(
            '[ui]\napp_background="#211e2a"\napp_text="#ffffff"\nalpha_window=0.9\n'
            '[system_dialog]\nbackground="global"\n',
            encoding="utf-8",
        )
        components = sorted({name for entries in DEPENDENCIES.values() for name in entries})
        targets = {
            name: [(f"{name}.out", str(self.home / f".generated/{name}.out"))]
            for name in components
        }
        target_repr = repr(targets)
        # Target rows use string paths so AST evaluation remains literal-only.
        (self.home / ".local/bin/theme").write_text(
            f"from pathlib import Path\nHOME = Path({str(self.home)!r})\nTARGETS = {target_repr}\n",
            encoding="utf-8",
        )
        (self.home / ".local/state/theme").mkdir(parents=True)
        for marker in ("pending-profile-backup", "last-apply"):
            (self.home / ".local/state/theme" / marker).write_text(
                f"before-{marker}", encoding="utf-8"
            )
        self.before = self.capture_known_paths()

    def tearDown(self):
        self.temp.cleanup()

    def capture_known_paths(self):
        paths = set(destinations_for_components(
            self.home, {name for values in DEPENDENCIES.values() for name in values}
        ))
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(f"original:{path.name}", encoding="utf-8")
        return {path: path.read_bytes() for path in paths}

    def assert_restored(self):
        for path, original in self.before.items():
            self.assertTrue(path.exists(), str(path))
            self.assertEqual(path.read_bytes(), original, str(path))

    def runner_factory(self, fail_at=None):
        state = {"apply": [], "sets": [], "hypr": [], "timeouts": []}

        def runner(command, **_kwargs):
            state["timeouts"].append((command, _kwargs["timeout"]))
            if command[0].endswith("/theme") and command[1] == "set":
                state["sets"].append(command[2:])
                self.config.write_text(
                    self.config.read_text(encoding="utf-8") + f"# set {command[2]}\n",
                    encoding="utf-8",
                )
                step = f"set:{len(state['sets'])}"
            elif command[0].endswith("/theme") and command[1] == "apply":
                state["apply"].append(command)
                components = command[command.index("--only") + 1].split(",")
                self.mutate_targets(components)
                step = "apply"
            elif command[0] == "hyprctl":
                state["hypr"].append(command[-1])
                self.mutate_targets(("hyprland",))
                step = command[-1]
            else:
                raise AssertionError(command)
            if fail_at == step:
                return SimpleNamespace(returncode=1, stdout=f"mock failure: {step}")
            return SimpleNamespace(returncode=0, stdout="[]")

        return runner, state

    def mutate_targets(self, components):
        for path in self.before:
            if path.parent == self.home / ".generated" and path.stem in components:
                path.write_text(f"mutated:{path.name}", encoding="utf-8")

    def test_single_key_and_one_apply(self):
        runner, state = self.runner_factory()
        backup, components, _ = update_theme(
            {"ui.app_background": "#334455"}, home=self.home, runner=runner, stamp="one"
        )
        self.assertEqual(len(state["sets"]), 1)
        self.assertEqual(len(state["apply"]), 1)
        self.assertEqual(
            state["apply"][0][state["apply"][0].index("--only") + 1],
            ",".join(components),
        )
        self.assertTrue((backup / "manifest.json").is_file())

    def test_multiple_keys_union_and_single_apply(self):
        runner, state = self.runner_factory()
        _, components, _ = update_theme(
            {"ui.app_background": "#334455", "ui.alpha_window": 0.73},
            home=self.home, runner=runner, stamp="many",
        )
        expected = set(DEPENDENCIES["ui.app_background"]) | set(
            DEPENDENCIES["ui.alpha_window"]
        )
        self.assertEqual(set(components), expected)
        self.assertEqual(len(state["sets"]), 2)
        self.assertEqual(len(state["apply"]), 1)

    def test_global_value_is_forwarded(self):
        runner, state = self.runner_factory()
        update_theme(
            {"system_dialog.background": "global"},
            home=self.home, runner=runner, stamp="global",
        )
        self.assertEqual(state["sets"], [["system_dialog.background", "global"]])

    def test_inherited_output_from_live_child_does_not_block(self):
        pid_file = self.home / "mock-child.pid"
        child_code = (
            "import pathlib, subprocess, sys; "
            "child = subprocess.Popen([sys.executable, '-c', "
            "'import time; time.sleep(10); print(\\\"late child output\\\")']); "
            "pathlib.Path(sys.argv[1]).write_text(str(child.pid)); "
            "print('mock parent finished', flush=True)"
        )
        child_pids = []
        timeouts = []

        def runner(command, **kwargs):
            self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
            self.assertIs(kwargs["stderr"], subprocess.STDOUT)
            self.assertTrue(kwargs["start_new_session"])
            self.assertIsNotNone(kwargs["timeout"])
            self.assertIsNot(kwargs["stdout"], subprocess.PIPE)
            timeouts.append(kwargs["timeout"])
            if command[0].endswith("/theme") and command[1] == "set":
                result = subprocess.run(
                    [sys.executable, "-c", child_code, str(pid_file)], **kwargs
                )
            else:
                text = (
                    b"[]\n"
                    if command[0] == "hyprctl" and command[-1] == "configerrors"
                    else b"mock command finished\n"
                )
                kwargs["stdout"].write(text)
                return SimpleNamespace(returncode=0, stdout=None)
            child_pids.append(int(pid_file.read_text(encoding="utf-8")))
            return result

        try:
            _, _, output = update_theme(
                {"ui.app_background": "#334455"},
                home=self.home, runner=runner, stamp="live-child",
            )
            self.assertIn("mock parent finished", output)
            self.assertEqual(len(child_pids), 1)
            os.kill(child_pids[0], 0)
            self.assertEqual(timeouts, [30, 120, 30, 30])
        finally:
            for pid in child_pids:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass

    def test_timeout_preserves_snapshot_without_rollback(self):
        original = self.config.read_text(encoding="utf-8")

        def runner(command, **kwargs):
            if command[1] == "set":
                self.assertEqual(kwargs["timeout"], 30)
                self.config.write_text("partial profile change\n", encoding="utf-8")
                kwargs["stdout"].write(b"mock set completed\n")
                return SimpleNamespace(returncode=0, stdout=None)
            self.assertEqual(kwargs["timeout"], 120)
            kwargs["stdout"].write(b"mock apply still running\n")
            raise subprocess.TimeoutExpired(command, timeout=kwargs["timeout"])

        with self.assertRaises(RuntimeError) as caught:
            update_theme(
                {"ui.app_background": "#334455"},
                home=self.home, runner=runner, stamp="timeout",
            )

        message = str(caught.exception)
        backup = self.home / "src/theme-editor/backups/apply-timeout"
        self.assertIn(
            "La aplicación tardó demasiado; el resultado puede estar incompleto",
            message,
        )
        self.assertIn("No se intentó rollback", message)
        self.assertIn(str(backup), message)
        self.assertTrue((backup / "manifest.json").is_file())
        self.assertEqual(self.config.read_text(encoding="utf-8"), "partial profile change\n")
        self.assertEqual(
            (backup / ".config/theme/theme.toml").read_text(encoding="utf-8"),
            original,
        )

    def test_pre_reload_failures_restore_and_reload_failure_keeps_applied_state(self):
        self.tearDown()
        for fail_at in ("set:1", "set:2", "apply"):
            with self.subTest(fail_at=fail_at):
                self.setUp()
                runner, _ = self.runner_factory(fail_at)
                values = {"ui.app_background": "#334455"}
                if fail_at == "set:2":
                    values["ui.alpha_window"] = 0.7
                with self.assertRaises(RuntimeError):
                    update_theme(
                        values, home=self.home, runner=runner, stamp="failure-" + fail_at
                    )
                self.assert_restored()
                self.tearDown()

        self.setUp()
        runner, state = self.runner_factory("reload")
        _, components, output = update_theme(
            {"hyprland.border_size": 3},
            home=self.home, runner=runner, stamp="reload-warning",
            components_override=("hyprland",),
        )
        self.assertEqual(components, ("hyprland",))
        self.assertEqual(state["apply"][0][state["apply"][0].index("--only") + 1],
                         "hyprland")
        self.assertEqual(state["hypr"], ["reload"])
        self.assertIn("No se hizo rollback automático", output)
        self.assertFalse(any(
            path.read_text(encoding="utf-8").startswith("original:")
            for path in self.before
            if path.parent == self.home / ".generated"
            and path.stem == "hyprland"
        ))
        self.tearDown()

    def test_reload_timeout_is_mocked_and_does_not_rollback(self):
        observed = []

        def runner(command, **kwargs):
            if command[0].endswith("/theme") and command[1] == "set":
                return SimpleNamespace(returncode=0, stdout="set mocked")
            if command[0].endswith("/theme") and command[1] == "apply":
                observed.append(command)
                self.assertEqual(kwargs["timeout"], 30)
                self.mutate_targets(("hyprland",))
                return SimpleNamespace(returncode=0, stdout="apply mocked")
            if command == ["hyprctl", "reload"]:
                self.assertEqual(kwargs["timeout"], 30)
                raise subprocess.TimeoutExpired(command, 30)
            raise AssertionError(command)

        backup, components, output = update_theme(
            {"hyprland.border_size": 4},
            home=self.home, runner=runner, stamp="reload-timeout",
            components_override=("hyprland",),
        )
        self.assertEqual(components, ("hyprland",))
        self.assertEqual(observed[0][observed[0].index("--only") + 1], "hyprland")
        self.assertIn("hyprctl reload", output)
        self.assertIn("tardó demasiado", output)
        self.assertIn("No se hizo rollback automático", output)
        self.assertTrue((backup / "manifest.json").is_file())
        hyprland_target = self.home / ".generated/hyprland.out"
        self.assertEqual(hyprland_target.read_text(encoding="utf-8"),
                         "mutated:hyprland.out")

    def test_group_one_failure_restores_all_snapshotted_paths(self):
        runner, _ = self.runner_factory("apply")
        with self.assertRaises(RuntimeError):
            update_theme(
                {
                    "ui.control_bg": "#334455",
                    "system_dialog.button_alpha": 0.4,
                    "qt.style": "Fusion",
                },
                home=self.home, runner=runner, stamp="group-one-failure",
            )
        self.assert_restored()

    def test_console_targets_require_explicit_confirmation(self):
        for key, value in (
            ("terminal.background", "#334455"),
            ("btop.background", "#334455"),
        ):
            runner, state = self.runner_factory()
            with self.assertRaises(PermissionError):
                update_theme({key: value}, home=self.home, runner=runner)
            self.assertEqual(state["sets"], [])
            self.assertEqual(state["apply"], [])

    def test_console_target_applies_only_after_confirmation(self):
        runner, state = self.runner_factory()
        _, components, _ = update_theme(
            {"terminal.background": "#334455"},
            home=self.home, runner=runner, confirm_console=True, stamp="console",
        )
        self.assertIn("foot", components)
        self.assertEqual(len(state["apply"]), 1)

    def test_console_confirmation_is_limited_to_console_keys(self):
        runner, _ = self.runner_factory()
        with self.assertRaises(PermissionError):
            update_theme(
                {"ui.app_background": "#334455", "terminal.background": "#456789"},
                home=self.home, runner=runner, confirm_console=True,
            )

    def test_console_background_is_scoped_and_reloads_hyprland_after_apply(self):
        runner, state = self.runner_factory()
        expected_components = ("foot", "hyprland")
        backup, components, _ = update_theme(
            {"terminal.background": "#334455"},
            home=self.home, runner=runner, confirm_console=True,
            components_override=expected_components, stamp="console-bg",
        )
        self.assertEqual(components, expected_components)
        applied = state["apply"][0]
        self.assertEqual(
            applied[applied.index("--only") + 1], "foot,hyprland"
        )
        self.assertNotIn("--all", applied)
        self.assertEqual(state["hypr"], ["reload"])
        self.assertEqual(
            next(timeout for command, timeout in state["timeouts"]
                 if command == ["hyprctl", "reload"]),
            30,
        )
        self.assertTrue((backup / "manifest.json").is_file())

    def test_console_reload_failure_keeps_applied_state_without_rollback(self):
        runner, state = self.runner_factory("reload")
        backup, components, output = update_theme(
            {"ui.alpha_terminal": 0.75},
            home=self.home, runner=runner, confirm_console=True,
            components_override=("foot", "hyprland"), stamp="console-reload-fail",
        )
        self.assertEqual(components, ("foot", "hyprland"))
        self.assertIn("No se hizo rollback automático", output)
        self.assertIn("hyprctl reload", output)
        self.assertTrue((backup / "manifest.json").is_file())
        self.assertEqual(
            next(timeout for command, timeout in state["timeouts"]
                 if command == ["hyprctl", "reload"]),
            30,
        )
        self.assertEqual(state["apply"][0][state["apply"][0].index("--only") + 1],
                         "foot,hyprland")

    def test_console_btop_apply_is_explicit_and_does_not_reload_hyprland(self):
        runner, state = self.runner_factory()
        backup, components, _ = update_theme(
            {"btop.background": ""},
            home=self.home, runner=runner, confirm_console=True,
            components_override=("btop",), stamp="console-btop",
        )
        self.assertEqual(components, ("btop",))
        self.assertEqual(
            state["apply"][0][state["apply"][0].index("--only") + 1], "btop"
        )
        self.assertEqual(state["hypr"], [])
        self.assertTrue((backup / "manifest.json").is_file())

    def test_each_btop_box_key_is_an_explicit_btop_only_console_target(self):
        keys = (
            "btop.cpu_box", "btop.mem_box", "btop.net_box",
            "btop.proc_box", "btop.div_line",
        )
        for key in keys:
            with self.subTest(key=key):
                self.assertEqual(
                    components_for_key(key, confirm_console=True), ("btop",)
                )
                with self.assertRaises(PermissionError):
                    components_for_key(key)

        runner, state = self.runner_factory()
        backup, components, _ = update_theme(
            {"btop.proc_box": "#aabbcc"},
            home=self.home, runner=runner, confirm_console=True,
            components_override=("btop",), stamp="btop-proc-box",
        )
        self.assertEqual(components, ("btop",))
        self.assertEqual(
            state["apply"][0][state["apply"][0].index("--only") + 1], "btop"
        )
        self.assertEqual(state["hypr"], [])
        self.assertTrue((backup / "manifest.json").is_file())

    def test_console_mixed_keys_are_rejected_even_with_confirmation(self):
        runner, state = self.runner_factory()
        with self.assertRaises(PermissionError):
            update_theme(
                {
                    "terminal.font": "monospace:size=9",
                    "ui.app_background": "#334455",
                },
                home=self.home, runner=runner, confirm_console=True,
            )
        self.assertEqual(state["sets"], [])
        self.assertEqual(state["apply"], [])

    def test_terminal_alpha_is_a_confirmed_console_dependency(self):
        self.assertEqual(
            components_for_key("ui.alpha_terminal", confirm_console=True),
            ("foot", "hyprland"),
        )
        with self.assertRaises(PermissionError):
            components_for_key("ui.alpha_terminal")

    def test_control_table_includes_requested_controls(self):
        self.assertEqual(
            len(CONTROLS),
            45 + len(WINDOW_CONTROLS) + len(CONSOLE_CONTROLS),
        )
        self.assertEqual(
            {control.key for control in CONTROLS},
            {
                "shell.accent", "shell.background", "shell.alpha_window", "shell.alpha_input",
                "shell.alpha_hover", "shell.alpha_tooltip",
                "shell.radius_panel_px", "shell.radius_dunst_px",
                "shell.radius_control_px", "shell.radius_wofi_window_px",
                "shell.radius_apps_panel_px", "shell.radius_apps_input_px",
                "shell.font", "shell.font_size_apps_px", "shell.font_size_dunst_px",
                "waybar.position", "waybar.taskbar_style",
                "ui.accent", "ui.app_background", "ui.app_text", "ui.alpha_window",
                "ui.control_bg", "ui.muted_text", "ui.selection",
                "ui.selection_text", "ui.hover", "ui.border",
                "ui.alpha_input", "ui.alpha_hover", "ui.font",
                "ui.font_size_base_px", "ui.font_size_apps_px",
                "qt.style", "qt.icon_theme",
                "system_dialog.background", "system_dialog.polkit_background",
                "system_dialog.text", "system_dialog.alpha",
                "system_dialog.entry_alpha", "system_dialog.button_alpha",
                "system_dialog.radius_px", "system_dialog.control_radius_px",
                "system_dialog.font_size_px", "system_dialog.font",
                "system_dialog.font_fallback",
                *{control.key for control in WINDOW_CONTROLS},
                *CONSOLE_CONTROL_KEYS,
            },
        )
        alpha = next(control for control in CONTROLS if control.key == "ui.alpha_window")
        self.assertTrue(alpha.validate(0.0))
        self.assertTrue(alpha.validate(1.0))
        self.assertFalse(alpha.validate(1.01))
        self.assertTrue(all(DEPENDENCIES.get(control.key) for control in CONTROLS))
        self.assertTrue(all(
            control.validate("ee") and not control.validate("eee")
            for control in WINDOW_CONTROLS
            if control.type == "hex_alpha"
        ))

    def test_system_app_controls_have_expected_component_consumers(self):
        expected = {
            "ui.app_background": {"gtk", "hyprland", "qt", "system-dialogs"},
            "ui.app_text": {"gtk", "qt", "system-dialogs", "wlogout"},
            "ui.alpha_window": {"gtk", "hyprland", "qt", "system-dialogs"},
            "shell.background": {
                "desktop-icons", "dunst", "power_panel", "user-panel",
                "waybar", "wlogout", "wofi-apps", "wofi-context-menu",
                "wofi-style",
            },
            "shell.alpha_window": {
                "desktop-icons", "dunst", "power_panel", "user-panel",
                "waybar", "wlogout", "wofi-apps", "wofi-context-menu",
                "wofi-style",
            },
            "ui.control_bg": {"gtk", "qt", "system-dialogs"},
            "ui.muted_text": {"gtk", "qt", "system-dialogs"},
            "ui.selection": {"gtk", "qt", "system-dialogs"},
            "ui.selection_text": {"gtk", "qt", "system-dialogs"},
            "ui.hover": {"gtk", "qt", "system-dialogs"},
            "ui.border": {"gtk", "qt", "system-dialogs"},
            "ui.alpha_input": {"system-dialogs"},
            "ui.alpha_hover": {"system-dialogs"},
            "ui.alpha_tooltip": set(),
            "shell.alpha_input": {"wofi-apps"},
            "shell.alpha_hover": {
                "power_panel", "user-panel", "wlogout", "wofi-apps",
                "wofi-style",
            },
            "shell.alpha_tooltip": {"waybar", "user-panel", "wofi-apps"},
            "shell.background": {
                "desktop-icons", "dunst", "power_panel", "user-panel",
                "waybar", "wlogout", "wofi-apps", "wofi-context-menu",
                "wofi-style",
            },
            "shell.alpha_window": {
                "desktop-icons", "dunst", "power_panel", "user-panel",
                "waybar", "wlogout", "wofi-apps", "wofi-context-menu",
                "wofi-style",
            },
            "ui.font": {
                "gtk", "qt",
            },
            "ui.font_size_base_px": {"qt"},
            "ui.font_size_apps_px": {"gtk"},
            "ui.radius_control_px": set(),
            "shell.radius_panel_px": {"power_panel", "waybar", "wlogout"},
            "shell.radius_dunst_px": {"desktop-icons", "dunst"},
            "shell.radius_control_px": {
                "desktop-icons", "power_panel", "waybar", "wlogout",
                "wofi-apps", "wofi-style",
            },
            "shell.radius_wofi_window_px": {"desktop-icons"},
            "shell.radius_apps_panel_px": {"wofi-apps", "wofi-style"},
            "shell.radius_apps_input_px": {"wofi-apps", "wofi-style"},
            "shell.font": {
                "desktop-icons", "dunst", "power_panel", "waybar",
                "wofi-apps", "wofi-context-menu", "wofi-style",
            },
            "shell.font_size_apps_px": {
                "desktop-icons", "waybar", "wofi-apps", "wofi-context-menu",
                "wofi-style",
            },
            "shell.font_size_dunst_px": {"dunst"},
            "qt.style": {"qt"},
            "qt.icon_theme": {"qt"},
            "system_dialog.background": {"system-dialogs"},
            "system_dialog.polkit_background": {"system-dialogs"},
            "system_dialog.text": {"system-dialogs"},
            "system_dialog.alpha": {"system-dialogs"},
            "system_dialog.entry_alpha": {"system-dialogs"},
            "system_dialog.button_alpha": {"system-dialogs"},
            "system_dialog.radius_px": {"system-dialogs"},
            "system_dialog.control_radius_px": {"system-dialogs"},
            "system_dialog.font_size_px": {"system-dialogs"},
            "system_dialog.font": {"system-dialogs"},
            "system_dialog.font_fallback": {"system-dialogs"},
        }
        for key, components in expected.items():
            with self.subTest(key=key):
                self.assertEqual(set(components_for_key(key)), components)

    def test_group_one_component_union_is_applied_once(self):
        runner, state = self.runner_factory()
        _, components, _ = update_theme(
            {
                "ui.control_bg": "#334455",
                "system_dialog.button_alpha": 0.4,
                "qt.style": "Fusion",
            },
            home=self.home, runner=runner, stamp="group-one-union",
        )
        self.assertEqual(set(components), {"gtk", "qt", "system-dialogs"})
        self.assertEqual(len(state["apply"]), 1)

    def test_shell_component_union_is_exact_and_excludes_console_targets(self):
        runner, state = self.runner_factory()
        _, components, _ = update_theme(
            {
                "shell.background": "#202030",
                "shell.alpha_window": 0.85,
                "shell.alpha_input": 0.75,
                "shell.alpha_hover": 0.7,
                "shell.alpha_tooltip": 0.95,
            },
            home=self.home, runner=runner, stamp="shell-group",
        )
        expected = {
            "desktop-icons", "dunst", "power_panel", "user-panel", "waybar",
            "wlogout", "wofi-apps", "wofi-context-menu", "wofi-style",
        }
        self.assertEqual(set(components), expected)
        self.assertFalse({"foot", "btop"} & set(components))
        self.assertEqual(len(state["apply"]), 1)
        self.assertEqual(
            state["apply"][0][state["apply"][0].index("--only") + 1],
            ",".join(sorted(expected)),
        )


if __name__ == "__main__":
    unittest.main()
