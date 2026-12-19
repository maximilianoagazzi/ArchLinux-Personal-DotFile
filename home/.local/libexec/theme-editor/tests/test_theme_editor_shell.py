import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from controls import CONTROL_BY_KEY, SHELL_CONTROLS  # noqa: E402
from dependency_map import DEPENDENCIES  # noqa: E402


class ThemeEditorShellControlTests(unittest.TestCase):
    def test_accent_dependencies_are_split_by_component_group(self):
        self.assertTrue(
            {"waybar", "power_panel", "user-panel", "wofi-apps"}
            <= set(DEPENDENCIES["shell.accent"])
        )
        self.assertEqual(
            set(DEPENDENCIES["ui.accent"]),
            {"gtk", "qt", "system-dialogs"},
        )

    def test_shell_controls_are_grouped_and_have_spanish_metadata(self):
        self.assertEqual(
            [(control.key, control.section) for control in SHELL_CONTROLS],
            [
                ("shell.accent", "Colores"),
                ("shell.background", "Colores"),
                ("shell.radius_panel_px", "Aspecto"),
                ("shell.radius_dunst_px", "Aspecto"),
                ("shell.radius_control_px", "Aspecto"),
                ("shell.radius_wofi_window_px", "Aspecto"),
                ("shell.radius_apps_panel_px", "Aspecto"),
                ("shell.radius_apps_input_px", "Aspecto"),
                ("shell.font", "Tipografía"),
                ("shell.font_size_apps_px", "Tipografía"),
                ("shell.font_size_dunst_px", "Tipografía"),
                ("shell.alpha_window", "Transparencias"),
                ("shell.alpha_input", "Transparencias"),
                ("shell.alpha_hover", "Transparencias"),
                ("shell.alpha_tooltip", "Transparencias"),
                ("waybar.position", "Waybar"),
                ("waybar.taskbar_style", "Waybar"),
            ],
        )
        for control in SHELL_CONTROLS:
            with self.subTest(key=control.key):
                self.assertTrue(control.title)
                self.assertTrue(control.description)
                self.assertIn(control.key, CONTROL_BY_KEY)

    def test_waybar_controls_expose_real_scope_and_choices(self):
        position = CONTROL_BY_KEY["waybar.position"]
        style = CONTROL_BY_KEY["waybar.taskbar_style"]
        self.assertEqual(position.choices, ("top", "bottom"))
        self.assertEqual(position.choice_labels, ("Arriba", "Abajo"))
        self.assertEqual(style.choices, ("1", "2"))
        self.assertEqual(style.choice_labels, ("Modo 1", "Modo 2"))
        self.assertIn("paneles de energía y usuario", position.description)
        self.assertIn("no cambia Dunst", position.description)
        self.assertEqual(
            set(DEPENDENCIES["waybar.position"]),
            {"waybar", "power_panel", "user-panel"},
        )
        self.assertEqual(set(DEPENDENCIES["waybar.taskbar_style"]), {"waybar"})
        self.assertIn("glifos", style.description)
        self.assertIn("iconos de aplicaciones", style.description)

    def test_shell_descriptions_match_dependency_map_scope(self):
        expected = {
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
            "shell.alpha_input": {"wofi-apps"},
            "shell.alpha_hover": {
                "power_panel", "user-panel", "wlogout", "wofi-apps",
                "wofi-style",
            },
            "shell.alpha_tooltip": {"user-panel", "waybar", "wofi-apps"},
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
        }
        for key, components in expected.items():
            with self.subTest(key=key):
                self.assertEqual(set(DEPENDENCIES[key]), components)
                self.assertFalse({"foot", "btop"} & set(DEPENDENCIES[key]))

        background = CONTROL_BY_KEY["shell.background"].description.lower()
        self.assertIn("waybar", background)
        self.assertIn("wofi", background)
        self.assertIn("dunst", background)
        self.assertIn("gtk/qt", background)
        self.assertIn("foot", background)
        self.assertIn("fijo", CONTROL_BY_KEY["shell.alpha_input"].description)

    def test_application_background_scope_description_is_current(self):
        for key in ("ui.app_background", "ui.alpha_window"):
            description = CONTROL_BY_KEY[key].description.lower()
            with self.subTest(key=key):
                self.assertIn("gtk3/4", description)
                self.assertIn("qt", description)
                self.assertIn("hyprland", description)
                self.assertIn("no afecta waybar", description)
                self.assertIn("ni los paneles", description)

    def test_application_typography_descriptions_are_app_only(self):
        for key in ("ui.font", "ui.font_size_apps_px", "ui.font_size_base_px"):
            description = CONTROL_BY_KEY[key].description.lower()
            with self.subTest(key=key):
                self.assertNotIn("waybar", description)
                self.assertNotIn("wofi", description)
                self.assertNotIn("dunst", description)


if __name__ == "__main__":
    unittest.main()
