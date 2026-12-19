import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HOME = Path.home()
THEME = HOME / ".config/theme"


class GtkSurfaceGenerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gtk-surfaces-home-")
        self.home = Path(self.temp.name)
        self.theme = self.home / ".config/theme"
        self.theme.mkdir(parents=True)
        shutil.copy2(THEME / "generate.py", self.theme / "generate.py")
        shutil.copy2(THEME / "theme_schema.py", self.theme / "theme_schema.py")
        shutil.copytree(THEME / "templates", self.theme / "templates")
        shutil.copy2(THEME / "theme.toml", self.theme / "theme.toml")
        self.generator = self.theme / "generate.py"
        self.config = self.theme / "theme.toml"
        self.env = {**os.environ, "HOME": str(self.home)}

    def tearDown(self):
        self.temp.cleanup()

    def generate(self):
        subprocess.run(
            [
                sys.executable, str(self.generator), "--only", "gtk",
                "--config", str(self.config),
            ],
            cwd=self.home,
            env=self.env,
            check=True,
            capture_output=True,
            text=True,
        )
        staging = self.home / ".local/state/theme/staging"
        return {
            "gtk-3.css": (staging / "gtk-3.css").read_text(encoding="utf-8"),
            "gtk-4.css": (staging / "gtk-4.css").read_text(encoding="utf-8"),
        }

    @staticmethod
    def button_fill(css):
        match = re.search(r"button\s*\{\s*background-color:\s*(#[0-9a-fA-F]{6})", css)
        if not match:
            raise AssertionError("no se encontró el color base de botón")
        return match.group(1).lower()

    def test_nonreference_background_retones_surfaces_only(self):
        baseline = self.generate()
        text = self.config.read_text(encoding="utf-8")
        background = re.search(
            r'^app_background\s*=\s*"(#[0-9a-fA-F]{6})"\s*$',
            text,
            re.MULTILINE,
        )
        self.assertIsNotNone(background)
        self.assertNotEqual(background.group(1).lower(), "#d12b36")
        self.config.write_text(
            text[:background.start(1)] + "#d12b36" + text[background.end(1):],
            encoding="utf-8",
        )
        changed = self.generate()

        for filename in ("gtk-3.css", "gtk-4.css"):
            with self.subTest(filename=filename):
                self.assertNotEqual(
                    self.button_fill(baseline[filename]),
                    self.button_fill(changed[filename]),
                )
                self.assertIn("@define-color theme_selected_bg_color #b4befe;"
                              if filename == "gtk-3.css"
                              else "@define-color accent_bg_color #b4befe;",
                              changed[filename])
                self.assertIn("rgba(209, 43, 54, 0.90)", changed[filename])

    def test_explicit_control_hover_and_border_colors_override_anchors(self):
        text = self.config.read_text(encoding="utf-8")
        replacements = {
            'control_bg = "global"': 'control_bg = "#123456"',
            'hover = "global"': 'hover = "#234567"',
            'border = "global"': 'border = "#345678"',
        }
        for old, new in replacements.items():
            self.assertIn(old, text)
            text = text.replace(old, new, 1)
        self.config.write_text(text, encoding="utf-8")
        generated = self.generate()

        gtk4 = generated["gtk-4.css"]
        self.assertIn("button {\n  background-color: #123456;", gtk4)
        self.assertIn("border-color: #345678;", gtk4)
        self.assertIn("button:hover {\n  background-color: #234567;", gtk4)
        self.assertIn("button:active,\nbutton:checked {\n  background-color: #123456;", gtk4)
        self.assertIn("entry {\n  background-color: #123456;", gtk4)


if __name__ == "__main__":
    unittest.main()
