import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import theme_editor  # noqa: E402
from controls import CONTROLS  # noqa: E402


GTK_AVAILABLE = Gtk.init_check([])[0]


@unittest.skipUnless(GTK_AVAILABLE, "GTK tests require a display")
class ThemeEditorCloseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="theme-editor-close-")
        self.home = Path(self.temp.name)
        self.config = self.home / ".config/theme/theme.toml"
        self.config.parent.mkdir(parents=True)
        sections = {}
        for control in CONTROLS:
            if control.allow_global:
                value = "global"
            elif control.type == "color":
                value = "#211e2a"
            elif control.type == "optional_color":
                value = ""
            elif control.type == "hex_alpha":
                value = "ee"
            elif control.type == "alpha":
                value = 0.9
            elif control.type == "integer":
                value = 12
            elif control.type == "number":
                value = 11.7
            elif control.type == "list":
                value = control.choices[0]
            elif control.type == "boolean":
                value = True
            else:
                value = "Test Font"
            section, key = control.key.split(".", 1)
            sections.setdefault(section, []).append((key, value))
        chunks = []
        for section, entries in sections.items():
            chunks.append(f"[{section}]")
            chunks.extend(
                f"{key} = {json.dumps(value)}" for key, value in entries
            )
            chunks.append("")
        self.config.write_text("\n".join(chunks), encoding="utf-8")
        self.config_patch = patch.object(theme_editor, "CONFIG", self.config)
        self.config_patch.start()
        self.window = theme_editor.ThemeEditor()

    def tearDown(self):
        if self.window:
            self.window.destroy()
        self.config_patch.stop()
        self.temp.cleanup()

    def assert_closes_main_loop(self, action, expected_status=0):
        with patch.object(Gtk, "main_quit") as main_quit:
            action()
        main_quit.assert_called_once_with()
        self.assertEqual(self.window.exit_status, expected_status)

    def test_cancel_closes_and_quits_main(self):
        self.assert_closes_main_loop(lambda: self.window.on_cancel(None))

    def test_window_x_delete_event_closes_and_quits_main(self):
        with patch.object(Gtk, "main_quit") as main_quit:
            handled = self.window.emit("delete-event", None)
        self.assertTrue(handled)
        main_quit.assert_called_once_with()
        self.assertEqual(self.window.exit_status, 0)

    def test_save_and_close_success_quits_with_zero(self):
        self.assert_closes_main_loop(
            lambda: self.window.finish_apply(
                {}, True, self.home / "backup", (), True, "mock success"
            )
        )

    def test_save_and_close_failure_quits_nonzero(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assert_closes_main_loop(
                lambda: self.window.finish_apply(
                    {}, True, None, None, False, "mock failure"
                ),
                expected_status=1,
            )

    def test_save_and_close_timeout_quits_nonzero_without_claiming_rollback(self):
        timeout = (
            "La aplicación tardó demasiado; el resultado puede estar incompleto\n"
            "Respaldo conservado en: /tmp/mock-backup\n"
            "No se intentó rollback porque el resultado es incierto."
        )
        with contextlib.redirect_stderr(io.StringIO()):
            self.assert_closes_main_loop(
                lambda: self.window.finish_apply(
                    {}, True, None, None, False, timeout
                ),
                expected_status=1,
            )

    def test_main_returns_status_after_gtk_main_quits(self):
        with patch.object(theme_editor, "ThemeEditor", return_value=self.window):
            with patch.object(Gtk, "main", side_effect=lambda: self.window.close_editor(1)):
                with patch.object(Gtk, "main_quit"):
                    self.assertEqual(theme_editor.main(), 1)


if __name__ == "__main__":
    unittest.main()
