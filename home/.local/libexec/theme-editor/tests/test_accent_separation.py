import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


THEME_DIR = Path.home() / ".config/theme"


def set_toml_value(text, section, key, value):
    section_re = re.compile(
        rf"(?ms)^(\[{re.escape(section)}\]\n)(.*?)(?=^\[|\Z)"
    )
    match = section_re.search(text)
    if not match:
        raise AssertionError(f"missing TOML section [{section}]")
    body = match.group(2)
    body, count = re.subn(
        rf"(?m)^({re.escape(key)}\s*=\s*).*$",
        lambda found: found.group(1) + value,
        body,
        count=1,
    )
    if count != 1:
        raise AssertionError(f"missing TOML key {section}.{key}")
    return text[:match.start(2)] + body + text[match.end(2):]


class AccentSeparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        theme = self.home / ".config/theme"
        shutil.copytree(THEME_DIR / "templates", theme / "templates")
        shutil.copy2(THEME_DIR / "generate.py", theme / "generate.py")
        shutil.copy2(THEME_DIR / "theme_schema.py", theme / "theme_schema.py")
        self.config = theme / "theme.toml"
        shutil.copy2(THEME_DIR / "theme.toml", self.config)

    def tearDown(self):
        self.temp.cleanup()

    def render(self, config_text, name, component):
        config = self.config.with_name(name + ".toml")
        config.write_text(config_text, encoding="utf-8")
        output = self.home / ".local/state/theme" / name
        env = {**os.environ, "HOME": str(self.home)}
        subprocess.run(
            [
                "python3", str(self.home / ".config/theme/generate.py"),
                "--config", str(config), "--output", str(output),
                "--only", component, "--quiet-conflicts",
            ],
            check=True, env=env, capture_output=True, text=True,
        )
        return output

    def test_ui_and_shell_accents_render_independently_in_temporary_home(self):
        original = self.config.read_text(encoding="utf-8")
        changed_ui = original.replace(
            '[ui]\naccent = "#b4befe"', '[ui]\naccent = "#ee6677"', 1
        )
        baseline_ui = self.render(original, "baseline-ui", "gtk")
        changed_ui_dir = self.render(changed_ui, "changed-ui", "gtk")
        self.assertNotEqual(
            (baseline_ui / "gtk-3.css").read_bytes(),
            (changed_ui_dir / "gtk-3.css").read_bytes(),
        )
        baseline_shell = self.render(original, "baseline-shell", "wofi-apps")
        changed_ui_shell = self.render(changed_ui, "changed-ui-shell", "wofi-apps")
        self.assertEqual(
            (baseline_shell / "wofi-apps.css").read_bytes(),
            (changed_ui_shell / "wofi-apps.css").read_bytes(),
        )

        changed_shell = original.replace(
            '[shell]\naccent = "#b4befe"', '[shell]\naccent = "#44aa88"', 1
        )
        baseline_ui = self.render(original, "baseline-ui-shell", "gtk")
        changed_shell_dir = self.render(changed_shell, "changed-shell-ui", "gtk")
        self.assertEqual(
            (baseline_ui / "gtk-3.css").read_bytes(),
            (changed_shell_dir / "gtk-3.css").read_bytes(),
        )
        baseline_shell = self.render(original, "baseline-shell-shell", "wofi-apps")
        changed_shell_dir = self.render(changed_shell, "changed-shell-shell", "wofi-apps")
        self.assertNotEqual(
            (baseline_shell / "wofi-apps.css").read_bytes(),
            (changed_shell_dir / "wofi-apps.css").read_bytes(),
        )
        baseline_waybar = self.render(original, "baseline-waybar", "waybar")
        changed_waybar = self.render(changed_shell, "changed-shell-waybar", "waybar")
        self.assertNotEqual(
            (baseline_waybar / "style.css").read_bytes(),
            (changed_waybar / "style.css").read_bytes(),
        )

    def test_explicit_ui_selection_and_palette_colors_remain_authoritative(self):
        original = self.config.read_text(encoding="utf-8")
        overridden = original.replace(
            '[ui]\naccent = "#b4befe"',
            '[ui]\naccent = "#ee6677"',
            1,
        ).replace('selection = "global"', 'selection = "#123456"', 1)
        output = self.render(overridden, "explicit-overrides", "gtk")
        gtk = (output / "gtk-3.css").read_text(encoding="utf-8")
        self.assertIn("#123456", gtk)

        output = self.render(overridden, "explicit-palette", "wofi-apps")
        wofi = (output / "wofi-apps.css").read_text(encoding="utf-8")
        self.assertIn("@define-color sapphire #74c7ec;", wofi)

    def test_shell_shape_and_font_do_not_cross_into_apps_and_vice_versa(self):
        original = self.config.read_text(encoding="utf-8")
        shell_changed = set_toml_value(
            original, "shell", "radius_panel_px", "20"
        )
        shell_changed = set_toml_value(
            shell_changed, "shell", "font", '"Noto Sans"'
        )
        ui_changed = set_toml_value(original, "ui", "font", '"Serif"')
        ui_changed = set_toml_value(
            ui_changed, "ui", "font_size_base_px", "15"
        )
        ui_changed = set_toml_value(
            ui_changed, "ui", "font_size_apps_px", "12.5"
        )
        for key, new in (
            ("radius_panel_px", "24"),
            ("radius_dunst_px", "22"),
            ("radius_control_px", "20"),
            ("radius_wofi_window_px", "18"),
            ("radius_apps_panel_px", "25.5"),
            ("radius_apps_input_px", "18.5"),
        ):
            ui_changed = set_toml_value(ui_changed, "ui", key, new)

        baseline_apps = self.render(original, "shape-baseline-apps", "gtk")
        changed_apps = self.render(shell_changed, "shape-shell-apps", "gtk")
        for name in ("gtk-3.css", "gtk-4.css"):
            self.assertEqual(
                (baseline_apps / name).read_bytes(),
                (changed_apps / name).read_bytes(),
            )
        baseline_qt = self.render(original, "shape-baseline-qt", "qt")
        changed_qt = self.render(shell_changed, "shape-shell-qt", "qt")
        for name in (
            "qt6ct.conf", "qt6ct-colors.conf", "qt6ct-app-text.qss",
            "kdeglobals", "kde-colors.colors", "kvantum-selection.conf",
            "kvantum-mocha.kvconfig", "kvantum-mocha.svg",
        ):
            self.assertEqual(
                (baseline_qt / name).read_bytes(),
                (changed_qt / name).read_bytes(),
            )
        baseline_shell = self.render(original, "shape-baseline-shell", "waybar")
        changed_shell_dir = self.render(
            shell_changed, "shape-shell-changed", "waybar"
        )
        self.assertNotEqual(
            (baseline_shell / "style.css").read_bytes(),
            (changed_shell_dir / "style.css").read_bytes(),
        )

        for component, name in (
            ("waybar", "style.css"),
            ("wofi-apps", "wofi-apps.css"),
            ("dunst", "dunstrc"),
            ("desktop-icons", "desktop-icons.css"),
            ("wlogout", "wlogout.css"),
            ("power_panel", "power-panel-style.css"),
        ):
            before = self.render(original, f"ui-baseline-{component}", component)
            after = self.render(ui_changed, f"ui-changed-{component}", component)
            self.assertEqual(
                (before / name).read_bytes(),
                (after / name).read_bytes(),
                component,
            )

        ui_apps_before = self.render(original, "ui-baseline-apps", "gtk")
        ui_apps_after = self.render(ui_changed, "ui-changed-apps", "gtk")
        self.assertNotEqual(
            (ui_apps_before / "gtk-3.css").read_bytes(),
            (ui_apps_after / "gtk-3.css").read_bytes(),
        )
        ui_qt_before = self.render(original, "ui-baseline-qt-font", "qt")
        ui_qt_after = self.render(ui_changed, "ui-changed-qt-font", "qt")
        self.assertNotEqual(
            (ui_qt_before / "kde-colors.colors").read_bytes(),
            (ui_qt_after / "kde-colors.colors").read_bytes(),
        )


if __name__ == "__main__":
    unittest.main()
