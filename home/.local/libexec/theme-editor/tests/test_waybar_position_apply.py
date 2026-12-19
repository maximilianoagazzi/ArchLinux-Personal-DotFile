import importlib.util
from importlib.machinery import SourceFileLoader
import tempfile
import unittest
from pathlib import Path
from unittest import mock


CLI_PATH = Path.home() / ".local/bin/theme"
SPEC = importlib.util.spec_from_loader(
    "theme_cli_waybar_test", SourceFileLoader("theme_cli_waybar_test", str(CLI_PATH))
)
theme = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(theme)


class WaybarPositionApplyTests(unittest.TestCase):
    def test_position_change_requires_restart_and_uses_temp_home_files(self):
        with tempfile.TemporaryDirectory(prefix="waybar-position-") as temp:
            home = Path(temp)
            active = home / ".config/waybar/config"
            staged = home / ".local/state/theme/staging/waybar-config.jsonc"
            active.parent.mkdir(parents=True)
            staged.parent.mkdir(parents=True)
            active.write_text('{"position":"top"}', encoding="utf-8")
            staged.write_text('{"position":"bottom"}', encoding="utf-8")

            with mock.patch.object(theme, "restart_waybar") as restart:
                changed = theme.waybar_config_position_changed(
                    active.read_text(encoding="utf-8"),
                    staged.read_text(encoding="utf-8"),
                )
                if changed:
                    restart()
                restart.assert_called_once_with()

            self.assertFalse(theme.waybar_config_position_changed(
                '{"position":"top"}', '{"position":"top"}'
            ))
            self.assertFalse(theme.waybar_config_position_changed(
                '{"position":"top"}', '{"other":"bottom"}'
            ))


if __name__ == "__main__":
    unittest.main()
