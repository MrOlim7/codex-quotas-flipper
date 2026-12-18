from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from wifi.relay_wifi import Demand, Snapshot, poll


class DemandTests(unittest.TestCase):
    def test_idle_service_never_starts_codex(self):
        demand = Demand()
        source = Mock()
        stop = SimpleNamespace(is_set=Mock(side_effect=[False, True]))
        with patch.object(demand, "wait", return_value=None), patch(
            "wifi.relay_wifi.Codex", source
        ):
            poll(Snapshot(), stop, "codex", False, demand)
        source.assert_not_called()

    def test_multiple_readers_share_one_refresh_and_minimum_interval(self):
        demand = Demand(30)
        for _ in range(10):
            demand.touch(100)
        self.assertTrue(demand.take(100))
        self.assertFalse(demand.take(100))
        demand.touch(105)
        self.assertFalse(demand.take(129))
        self.assertFalse(demand.take(130))  # A departed reader doesn't trigger extra calls.
        demand.touch(130)
        self.assertTrue(demand.take(130))
        self.assertFalse(demand.take(160))
        demand.touch(250)
        self.assertTrue(demand.take(250))

    def test_countdown_keeps_decreasing_between_refreshes(self):
        snapshot = Snapshot()
        snapshot.replace(((27, 8), (64, -1)), 100)
        self.assertEqual(snapshot.frame(105), b"CQ1 R 27 3 64 -1\n")
        self.assertEqual(snapshot.frame(109), b"CQ1 R 27 0 64 -1\n")
