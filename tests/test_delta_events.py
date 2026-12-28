import unittest
from brefin.delta import StateDeltaTracker

class DeltaTests(unittest.TestCase):
    def test_delta_wakes_only_on_change(self):
        tr = StateDeltaTracker()
        self.assertTrue(tr.observe("pkg-1", {"status": "shipped"})["wakeWorker"])
        self.assertFalse(tr.observe("pkg-1", {"status": "shipped"})["wakeWorker"])
        self.assertTrue(tr.observe("pkg-1", {"status": "delivered"})["wakeWorker"])
