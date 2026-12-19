import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
import queue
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


if __name__ == "__main__":
    unittest.main()
