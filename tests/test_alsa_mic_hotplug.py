import importlib.util
from importlib.machinery import SourceFileLoader
import contextlib
import io
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "home/.local/bin/alsa-mic-hotplug"
)
LOADER = SourceFileLoader("alsa_mic_hotplug", str(SCRIPT))
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
hotplug = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(hotplug)

RESTORE_SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "home/.local/bin/restore-alsa-mic-controls"
)
RESTORE_LOADER = SourceFileLoader("restore_alsa_mic_controls", str(RESTORE_SCRIPT))
RESTORE_SPEC = importlib.util.spec_from_loader(RESTORE_LOADER.name, RESTORE_LOADER)
restore = importlib.util.module_from_spec(RESTORE_SPEC)
RESTORE_SPEC.loader.exec_module(restore)


class HotplugDebounceTests(unittest.TestCase):
    def run_events(self, rows):
        events = queue.Queue()
        stop = threading.Event()
        restores = []

        def produce():
            for delay, line in rows:
                time.sleep(delay)
                events.put(line)
            events.put(None)

        producer = threading.Thread(target=produce)
        producer.start()
        hotplug.consume_events(
            events, lambda: restores.append(time.monotonic()), stop,
            debounce_seconds=0.06,
        )
        producer.join(timeout=1)
        self.assertFalse(producer.is_alive())
        return restores

    def test_jack_burst_is_coalesced_and_capture_events_do_not_loop(self):
        restores = self.run_events([
            (0.0, "numid=40,iface=CARD,name='Front Headphone Jack'"),
            (0.02, "numid=40,iface=CARD,name='Front Headphone Jack'"),
            (0.01, "numid=1,name='Capture Volume'"),
            (0.01, "numid=2,name='Front Mic Boost Volume'"),
            (0.15, "numid=40,iface=CARD,name='Front Headphone Jack'"),
        ])
        self.assertEqual(len(restores), 2)

    def test_capture_and_boost_events_alone_do_not_restore(self):
        restores = self.run_events([
            (0.0, "numid=1,name='Capture Volume'"),
            (0.01, "numid=2,name='Front Mic Boost Volume'"),
            (0.10, "numid=3,name='Capture Switch'"),
        ])
        self.assertEqual(restores, [])

    def test_restore_invokes_only_now_option_and_reports_result(self):
        completed = type("Result", (), {"returncode": 0, "stdout": "restored"})()
        with (
            patch.object(hotplug.subprocess, "run", return_value=completed) as run,
            patch.object(hotplug, "log") as log,
        ):
            self.assertEqual(hotplug.restore_now(), 0)
        self.assertEqual(run.call_args.args[0][-1], "--now")
        self.assertNotIn("set-volume", run.call_args.args[0])
        self.assertTrue(any("exit=0" in call.args[0] for call in log.call_args_list))


class MicrophoneProfileTests(unittest.TestCase):
    def test_profile_is_primary_source_and_state_is_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / ".config/alsa-mic/profile.conf"
            state = root / "asound.state"
            with (
                patch.object(restore, "PROFILE_FILE", profile),
                patch.object(restore, "STATE_FILE", state),
            ):
                profile.parent.mkdir(parents=True)
                profile.write_text("capture=53\nboost=2\n", encoding="utf-8")
                targets, source = restore.targets_and_source()
                self.assertEqual(source, profile)
                self.assertEqual(targets["Capture Volume"], (53, 53))
                self.assertEqual(targets["Front Mic Boost Volume"], (2, 2))

                profile.unlink()
                state.write_text(
                    "state.Generic_1 {\n"
                    "\tcontrol.1 {\n\t\tname 'Capture Volume'\n\t\tindex 0\n"
                    "\t\tvalue.0 49,49\n\t\tvalue.1 49,49\n\t}\n"
                    "\tcontrol.2 {\n\t\tname 'Front Mic Boost Volume'\n\t\tindex 0\n"
                    "\t\tvalue.0 1,1\n\t\tvalue.1 1,1\n\t}\n}\n",
                    encoding="utf-8",
                )
                targets, source = restore.targets_and_source()
                self.assertEqual(source, state)
                self.assertEqual(targets["Capture Volume"], (49, 49))
                self.assertEqual(targets["Front Mic Boost Volume"], (1, 1))

    def test_dry_run_uses_temporary_home_profile_and_never_writes_mixer(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / ".config/alsa-mic/profile.conf"
            profile.parent.mkdir(parents=True)
            profile.write_text("capture=53\nboost=2\n", encoding="utf-8")
            mixer = {
                ("MIXER", "Capture Volume", 0): "63,63",
                ("MIXER", "Front Mic Boost Volume", 0): "3,3",
            }
            output = io.StringIO()
            with (
                patch.object(restore, "PROFILE_FILE", profile),
                patch.object(restore, "card_number", return_value="1"),
                patch.object(restore, "mixer_snapshot", return_value=mixer),
                patch.object(restore, "cset") as cset,
                patch.object(sys, "argv", ["restore-alsa-mic-controls", "--now", "--dry-run"]),
                contextlib.redirect_stdout(output),
            ):
                restore.main()
            cset.assert_not_called()
            self.assertIn(f"target values from {profile}", output.getvalue())
            self.assertIn("Capture Volume: current=63,63 target=53,53", output.getvalue())
            self.assertIn("Front Mic Boost Volume: current=3,3 target=2,2", output.getvalue())
            self.assertIn("Dry run: no mixer controls changed.", output.getvalue())

    def test_save_profile_uses_sget_prompts_and_writes_valid_values(self):
        capture = (
            "Simple mixer control 'Capture',0\n"
            "  Front Left: Capture 53 [84%] [22.50dB] [on]\n"
            "  Front Right: Capture 53 [84%] [22.50dB] [on]\n"
        )
        boost = (
            "Simple mixer control 'Front Mic Boost',0\n"
            "  Front Left: 2 [67%] [20.00dB]\n"
            "  Front Right: 2 [67%] [20.00dB]\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / ".config/alsa-mic/profile.conf"
            commands = []

            def fake_run(args):
                commands.append(args)
                return capture if args[-1] == "Capture" else boost

            with (
                patch.object(restore, "PROFILE_FILE", profile),
                patch.object(restore, "card_number", return_value="1"),
                patch.object(restore, "run", side_effect=fake_run),
                patch("builtins.input", return_value="y") as prompt,
            ):
                restore.save_profile()
            self.assertTrue(all(command[-2] == "sget" for command in commands))
            self.assertEqual(profile.read_text(encoding="utf-8"), "capture=53\nboost=2\n")
            prompt.assert_called_once()

    def test_save_profile_rejects_out_of_range_values_before_confirmation(self):
        capture = (
            "  Front Left: Capture 64 [100%] [24.00dB] [on]\n"
            "  Front Right: Capture 64 [100%] [24.00dB] [on]\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / ".config/alsa-mic/profile.conf"
            with (
                patch.object(restore, "PROFILE_FILE", profile),
                patch.object(restore, "card_number", return_value="1"),
                patch.object(restore, "run", return_value=capture),
                patch("builtins.input") as prompt,
                self.assertRaisesRegex(RuntimeError, "capture must be between 0 and 63"),
            ):
                restore.save_profile()
            prompt.assert_not_called()
            self.assertFalse(profile.exists())


if __name__ == "__main__":
    unittest.main()
