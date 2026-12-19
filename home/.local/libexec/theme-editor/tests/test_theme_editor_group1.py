import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from unittest.mock import patch

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from controls import (  # noqa: E402
    CONSOLE_CONTROLS, CONSOLE_CONTROL_KEYS, CONTROLS, WINDOW_CONTROLS,
)
import theme_editor  # noqa: E402
from dependency_map import DEPENDENCIES  # noqa: E402
from editor_core import update_theme  # noqa: E402


GTK_AVAILABLE = Gtk.init_check([])[0]


def group_one_values():
    return {
        "color.text": "#cdd6f4",
        "shell.accent": "#b4befe",
        "shell.background": "#1e1e2e",
        "shell.radius_panel_px": 14,
        "shell.radius_dunst_px": 12,
        "shell.radius_control_px": 10,
        "shell.radius_wofi_window_px": 8,
        "shell.radius_apps_panel_px": 15.5,
        "shell.radius_apps_input_px": 8.5,
        "shell.font": "Adwaita Sans",
        "shell.font_size_apps_px": 11.7,
        "shell.font_size_dunst_px": 11,
        "shell.alpha_window": 0.9,
        "shell.alpha_input": 0.8,
        "shell.alpha_hover": 0.8,
        "shell.alpha_tooltip": 0.98,
        "waybar.position": "top",
        "waybar.taskbar_style": 1,
        "ui.app_background": "#211e2a",
        "ui.accent": "#b4befe",
        "ui.app_text": "#ffffff",
        "ui.alpha_window": 0.9,
        "ui.control_bg": "#313244",
        "ui.muted_text": "global",
        "ui.selection": "global",
        "ui.selection_text": "global",
        "ui.hover": "global",
        "ui.border": "global",
        "ui.alpha_input": 0.96,
        "ui.alpha_hover": 0.62,
        "ui.font": "Adwaita Sans",
        "ui.font_size_base_px": 13,
        "ui.font_size_apps_px": 11.7,
        "ui.radius_control_px": 10,
        "qt.style": "kvantum",
        "qt.icon_theme": "breeze",
        "system_dialog.background": "global",
        "system_dialog.polkit_background": "global",
        "system_dialog.text": "#e4e5e8",
        "system_dialog.alpha": "global",
        "system_dialog.entry_alpha": "global",
        "system_dialog.button_alpha": "global",
        "system_dialog.radius_px": 12,
        "system_dialog.control_radius_px": 8,
        "system_dialog.font_size_px": 11.7,
        "system_dialog.font": "Adwaita Sans",
        "system_dialog.font_fallback": "Noto Sans",
        "window_border.active_start": "#7fd6ff",
        "window_border.active_end": "#a9b8ff",
        "window_border.active_alpha": "ee",
        "window_border.inactive": "#45506c",
        "window_border.inactive_alpha": "aa",
        "hyprland.border_size": 2,
        "hyprland.border_angle": 45,
        "hyprland.rounding": 10,
        "hyprland.rounding_power": 2,
        "blur.blur_enabled": True,
        "blur.blur_size": 3,
        "blur.blur_passes": 1,
        "hyprland.bar_blur": True,
        "hyprland.bar_height": 20,
        "hyprland.bar_title_enabled": False,
        "hyprland.bar_text_size": 10,
        "hyprland.bar_text_font": "Sans",
        "hyprland.bar_buttons_alignment": "right",
        "hyprland.bar_padding": 6,
        "hyprland.bar_button_padding": 7,
        "hyprland.button_size": 14,
        "hyprland.bar_part_of_window": True,
        "hyprland.bar_precedence_over_border": True,
        "terminal.palette": "Mocha Purple Neutral",
        "terminal.background": "#211e2a",
        "terminal.foreground": "#ffffff",
        "terminal.cursor": "#bea3d2",
        "terminal.selection": "#493953",
        "terminal.selection_text": "#ffffff",
        "terminal.ansi_follow_accent": False,
        "terminal.font": "monospace:size=8",
        "terminal.pad": "0x0 center-when-maximized-and-fullscreen",
        "terminal.blur": True,
        "terminal.ansi_regular0": "#242424",
        "terminal.ansi_regular1": "#f62b5a",
        "terminal.ansi_regular2": "#47b413",
        "terminal.ansi_regular3": "#e3c401",
        "terminal.ansi_regular4": "#24acd4",
        "terminal.ansi_regular5": "#b18cc8",
        "terminal.ansi_regular6": "#13c299",
        "terminal.ansi_regular7": "#e6e6e6",
        "terminal.ansi_bright0": "#616161",
        "terminal.ansi_bright1": "#ff4d51",
        "terminal.ansi_bright2": "#35d450",
        "terminal.ansi_bright3": "#e9e836",
        "terminal.ansi_bright4": "#5dc5f8",
        "terminal.ansi_bright5": "#cba9df",
        "terminal.ansi_bright6": "#24dfc4",
        "terminal.ansi_bright7": "#ffffff",
        "ui.alpha_terminal": 0.9,
        "btop.background": "",
        "btop.cpu_box": "global",
        "btop.mem_box": "global",
        "btop.net_box": "global",
        "btop.proc_box": "global",
        "btop.div_line": "global",
    }


def write_config(path, values):
    sections = {}
    for dotted, value in values.items():
        section, key = dotted.split(".", 1)
        sections.setdefault(section, []).append((key, value))
    chunks = []
    for section, entries in sections.items():
        chunks.append(f"[{section}]")
        chunks.extend(
            f"{key} = {json.dumps(value, ensure_ascii=False)}"
            for key, value in entries
        )
        chunks.append("")
    path.write_text("\n".join(chunks), encoding="utf-8")


@unittest.skipUnless(GTK_AVAILABLE, "GTK tests require a display")
class ThemeEditorGroupOneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="theme-editor-group1-")
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/theme/theme.toml"
        self.config.parent.mkdir(parents=True)
        write_config(self.config, group_one_values())

        bin_dir = self.home / ".local/bin"
        bin_dir.mkdir(parents=True)
        targets = {
            component: [
                (f"{component}.out", str(self.home / ".generated" / f"{component}.out"))
            ]
            for component in sorted(
                {name for values in DEPENDENCIES.values() for name in values}
            )
        }
        (bin_dir / "theme").write_text(
            "from pathlib import Path\n"
            f"HOME = Path({str(self.home)!r})\n"
            f"TARGETS = {targets!r}\n",
            encoding="utf-8",
        )
        self.config_patch = patch.object(theme_editor, "CONFIG", self.config)
        self.config_patch.start()
        self.window = theme_editor.ThemeEditor()

    def tearDown(self):
        with patch.object(Gtk, "main_quit"):
            self.window.destroy()
        self.config_patch.stop()
        self.temp.cleanup()

    def test_navigation_and_controls_are_built(self):
        self.assertEqual(len(self.window.controls), len(CONTROLS))
        self.assertEqual(
            {item.key for item in self.window.controls},
            {item.key for item in CONTROLS},
        )
        self.assertEqual(
            self.window.stack.get_child_by_name("system-applications") is not None,
            True,
        )
        self.assertEqual(
            self.window.stack.get_child_by_name("shell") is not None, True
        )
        self.assertEqual(
            set(self.window.rows) & {control.key for control in CONTROLS
                                     if control.key.startswith("shell.")},
            {control.key for control in CONTROLS
             if control.key.startswith("shell.")},
        )
        for control in CONTROLS:
            if control.key.startswith("shell."):
                self.assertEqual(
                    self.window.rows[control.key]["technical_key"].get_text(),
                    control.key,
                )
                self.assertIn(
                    "dim-label",
                    self.window.rows[control.key]["technical_key"]
                    .get_style_context().list_classes(),
                )
        self.assertIsNotNone(self.window.stack.get_child_by_name("ventanas"))
        self.assertIsNotNone(self.window.stack.get_child_by_name("consola"))
        self.assertIsNotNone(self.window.rows["hyprland.bar_blur"])
        self.assertNotIn("hyprland.bar_overrides.enabled", self.window.rows)
        self.assertEqual(
            {control.key for control in WINDOW_CONTROLS},
            set(self.window.rows) & {control.key for control in WINDOW_CONTROLS},
        )
        self.assertTrue(all(
            DEPENDENCIES[control.key] == ("hyprland",)
            or control.key == "blur.blur_enabled"
            for control in WINDOW_CONTROLS
        ))
        self.assertTrue(all(
            self.window.rows[control.key]["technical_key"].get_text() == control.key
            for control in WINDOW_CONTROLS
        ))
        self.assertIn(
            "también afecta el blur de terminales",
            self.window.rows["blur.blur_enabled"]["control"].description,
        )
        self.assertIn(
            "barra del escritorio",
            self.window.rows["hyprland.bar_height"]["control"].description,
        )
        self.assertEqual(
            {control.key for control in CONSOLE_CONTROLS},
            set(self.window.rows) & CONSOLE_CONTROL_KEYS,
        )
        expected_btop_titles = {
            "btop.cpu_box": "Recuadro de CPU",
            "btop.mem_box": "Recuadro de memoria",
            "btop.net_box": "Recuadro de red",
            "btop.proc_box": "Recuadro de procesos",
            "btop.div_line": "Línea divisoria",
        }
        for key, title in expected_btop_titles.items():
            control = self.window.rows[key]["control"]
            self.assertEqual(control.title, title)
            self.assertEqual(control.section, "btop")
            self.assertTrue(control.allow_global)
            self.assertTrue(control.validate("global"))
            self.assertTrue(control.validate("#a1b2c3"))
            self.assertFalse(control.validate("nada"))
        self.assertNotIn("terminal.palette", self.window.rows)
        self.assertIn("transparencia de la barra de título", self.window.rows[
            "ui.alpha_terminal"
        ]["control"].description)
        self.assertIn(
            "fallback del color de selección Qt",
            self.window.rows["terminal.selection"]["control"].description,
        )
        self.assertTrue(all(DEPENDENCIES.get(control.key) for control in CONTROLS))
        self.assertEqual(self.window.draft_value("ui.font_size_apps_px"), 12)
        self.assertEqual(
            self.window.rows["shell.background"]["control"].description,
            next(c.description for c in CONTROLS if c.key == "shell.background"),
        )

    def test_shell_background_shows_contrast_warning(self):
        self.window.set_draft_value("shell.background", "#ffffff")
        self.assertTrue(any(
            warning.startswith("Fondo Shell: contraste bajo")
            for warning in self.window.contrast_warnings()
        ))

    def test_shell_draft_and_restore_initial(self):
        self.window.set_draft_value("shell.alpha_hover", 0.35)
        self.assertEqual(
            self.window.changed_values()["shell.alpha_hover"], 0.35
        )
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.on_restore_initial(None)
        self.assertEqual(self.window.draft_value("shell.alpha_hover"), 0.8)
        self.assertNotIn("shell.alpha_hover", self.window.changed_values())

    def test_windows_draft_restore_and_contrast_warning(self):
        self.window.set_draft_value("window_border.active_alpha", "a0")
        self.assertEqual(
            self.window.changed_values()["window_border.active_alpha"], "a0"
        )
        self.window.set_draft_value("blur.blur_enabled", False)
        self.assertFalse(self.window.draft_value("blur.blur_enabled"))
        self.window.set_draft_value(
            "window_border.inactive",
            self.window.draft_value("ui.app_background"),
        )
        self.assertTrue(any(
            warning.startswith("Borde inactivo: contraste bajo")
            for warning in self.window.contrast_warnings()
        ))
        self.window.on_restore_initial(None)
        self.assertEqual(self.window.draft_value("window_border.active_alpha"), "ee")
        self.assertTrue(self.window.draft_value("blur.blur_enabled"))

    def test_windows_apply_is_scoped_to_hyprland(self):
        self.window.set_draft_value("hyprland.border_size", 3)
        with patch.object(self.window, "start_apply") as start_apply:
            self.window.on_apply(None, False)
        args = start_apply.call_args
        self.assertEqual(args.args[0], {"hyprland.border_size": 3})
        self.assertEqual(args.kwargs["components_override"], ("hyprland",))
        self.assertIn(
            "Las ventanas ya abiertas pueden necesitar cerrarse y abrirse",
            " ".join(self.window.short_notices(("hyprland",), {})),
        )

    def test_console_draft_restore_optional_background_and_contrast(self):
        self.window.set_draft_value("terminal.ansi_follow_accent", True)
        self.window.set_draft_value("btop.background", "#ffffff")
        self.window.set_draft_value("terminal.background", "#ffffff")
        self.assertTrue(self.window.draft_value("terminal.ansi_follow_accent"))
        self.assertTrue(any(
            warning.startswith("Fondo de Foot: contraste bajo")
            for warning in self.window.contrast_warnings()
        ))
        self.window.set_draft_value("btop.background", "")
        self.assertEqual(self.window.draft_value("btop.background"), "")
        self.window.on_restore_initial(None)
        self.assertFalse(self.window.draft_value("terminal.ansi_follow_accent"))
        self.assertEqual(self.window.draft_value("btop.background"), "")

    def test_btop_box_colors_keep_global_and_accept_independent_drafts(self):
        self.window.set_draft_value("btop.cpu_box", "#aabbcc")
        self.window.set_draft_value("btop.proc_box", "global")
        self.assertEqual(self.window.draft_value("btop.cpu_box"), "#aabbcc")
        self.assertEqual(self.window.draft_value("btop.proc_box"), "global")
        self.assertEqual(
            self.window.changed_values(),
            {"btop.cpu_box": "#aabbcc"},
        )
        self.window.on_restore_initial(None)
        for key in (
            "btop.cpu_box", "btop.mem_box", "btop.net_box",
            "btop.proc_box", "btop.div_line",
        ):
            self.assertEqual(self.window.draft_value(key), "global")

    def test_console_apply_uses_explicit_scope_and_confirmation(self):
        self.window.set_draft_value("terminal.background", "#334455")
        with (
            patch.object(self.window, "show_console_confirmation",
                         return_value=True) as confirm,
            patch.object(self.window, "start_apply") as start_apply,
        ):
            self.window.on_apply(None, False)
        components = set(DEPENDENCIES["terminal.background"])
        confirm.assert_called_once()
        self.assertEqual(
            start_apply.call_args.kwargs["components_override"],
            tuple(sorted(components)),
        )
        self.assertTrue(start_apply.call_args.args[2])

    def test_console_confirmation_explains_reference_and_reload(self):
        dialog = mock.Mock()
        dialog.run.return_value = Gtk.ResponseType.ACCEPT
        with patch.object(
            theme_editor.Gtk, "MessageDialog", return_value=dialog
        ):
            accepted = self.window.show_console_confirmation(
                {"foot", "hyprland"}, {"terminal.background": "#334455"}
            )
        self.assertTrue(accepted)
        message = dialog.format_secondary_text.call_args.args[0]
        self.assertIn("aspecto de referencia", message)
        self.assertIn("terminales nuevas", message)
        self.assertIn("hyprctl reload (timeout 30 s)", message)
        self.assertIn("No se combinará con otros grupos ni con --all", message)

    def test_console_changes_cannot_be_applied_with_other_groups(self):
        self.window.set_draft_value("terminal.font", "monospace:size=10")
        self.window.set_draft_value("ui.app_background", "#334455")
        with (
            patch.object(self.window, "show_error") as show_error,
            patch.object(self.window, "start_apply") as start_apply,
        ):
            self.window.on_apply(None, False)
        show_error.assert_called_once()
        start_apply.assert_not_called()

    def test_global_and_inherit_round_trip_and_mocked_save(self):
        self.window.set_draft_value("ui.control_bg", "global")
        self.assertTrue(self.window.rows["ui.control_bg"]["inherit"].get_active())
        self.assertEqual(self.window.draft_value("ui.control_bg"), "global")
        self.assertEqual(
            self.window.changed_values()["ui.control_bg"], "global"
        )

        self.window.set_draft_value("ui.control_bg", "#223344")
        self.assertFalse(self.window.rows["ui.control_bg"]["inherit"].get_active())
        self.assertEqual(self.window.draft_value("ui.control_bg"), "#223344")
        self.window.set_draft_value("ui.control_bg", "global")

        captured = []

        def runner(command, **_kwargs):
            captured.append(command)
            return SimpleNamespace(returncode=0, stdout="mock ok")

        update_theme(
            {"ui.control_bg": self.window.draft_value("ui.control_bg")},
            home=self.home, runner=runner, stamp="inherit",
        )
        set_command = next(command for command in captured if command[1] == "set")
        self.assertEqual(set_command[2:], ["ui.control_bg", "global"])

        alpha = "system_dialog.alpha"
        self.assertTrue(self.window.rows[alpha]["inherit"].get_active())
        self.assertEqual(self.window.draft_value(alpha), "global")
        self.window.set_draft_value(alpha, 0.7)
        self.assertFalse(self.window.rows[alpha]["inherit"].get_active())
        self.assertEqual(self.window.draft_value(alpha), 0.7)
        self.window.set_draft_value(alpha, "global")
        self.assertEqual(self.window.draft_value(alpha), "global")


if __name__ == "__main__":
    unittest.main()
