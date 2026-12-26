import os
import tempfile
import unittest

from tests import _path  # noqa: F401
import suspend_support
from suspend_support import ResumeDetector, SuspendTimer, suspend_available


def fake_root(state=None, mem_sleep=None):
    root = tempfile.mkdtemp()
    os.makedirs(os.path.join(root, "sys/power"))
    if state is not None:
        with open(os.path.join(root, "sys/power/state"), "w") as f:
            f.write(state + "\n")
    if mem_sleep is not None:
        with open(os.path.join(root, "sys/power/mem_sleep"), "w") as f:
            f.write(mem_sleep + "\n")
    return root


class SuspendAvailableTest(unittest.TestCase):
    def test_no_files(self):
        self.assertFalse(suspend_available(fake_root()))

    def test_empty_state(self):  # Rex's kernel: CONFIG_SUSPEND off
        self.assertFalse(suspend_available(fake_root(state="")))

    def test_s2idle_only(self):
        self.assertFalse(suspend_available(fake_root("freeze mem", "[s2idle]")))

    def test_deep_only(self):
        self.assertTrue(suspend_available(fake_root("freeze mem", "[deep]")))

    def test_deep_not_selected(self):
        self.assertTrue(suspend_available(fake_root("freeze mem", "[s2idle] deep")))

    def test_deep_without_mem_state(self):
        self.assertFalse(suspend_available(fake_root("freeze", "s2idle [deep]")))


class SuspendTimerTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.available = True
        self.t = SuspendTimer(600, lambda: self.calls.append(1) or True,
                              available_fn=lambda: self.available)

    def test_disabled(self):
        t = SuspendTimer(0, lambda: self.calls.append(1), available_fn=lambda: True)
        t.screen_off(0, False)
        self.assertFalse(t.poll(10_000))
        self.assertEqual(self.calls, [])

    def test_fires_on_battery(self):
        self.t.screen_off(100, False)
        self.assertFalse(self.t.poll(699))
        self.assertTrue(self.t.poll(700))
        self.assertEqual(self.calls, [1])
        self.assertFalse(self.t.poll(2000))  # once per screen-off

    def test_not_on_ac(self):
        self.t.screen_off(100, True)
        self.assertFalse(self.t.poll(10_000))

    def test_not_without_kernel_support(self):
        self.available = False
        self.t.screen_off(100, False)
        self.assertFalse(self.t.poll(10_000))

    def test_screen_on_cancels(self):
        self.t.screen_off(100, False)
        self.t.screen_on()
        self.assertFalse(self.t.poll(10_000))

    def test_ac_plug_cancels_and_unplug_rearms(self):
        self.t.screen_off(100, False)
        self.t.ac_changed(200, True)
        self.assertFalse(self.t.poll(10_000))
        self.t.ac_changed(300, False)
        self.assertFalse(self.t.poll(899))
        self.assertTrue(self.t.poll(900))

    def test_repeat_screen_off_keeps_deadline(self):
        self.t.screen_off(100, False)
        self.t.screen_off(500, False)
        self.assertTrue(self.t.poll(700))


class ResumeDetectorTest(unittest.TestCase):
    def test_jump(self):
        vals = iter([5.0, 5.1, 40.0, 40.0])
        d = ResumeDetector(offset_fn=lambda: next(vals))
        self.assertFalse(d.resumed())
        self.assertTrue(d.resumed())
        self.assertFalse(d.resumed())

    def test_real_clock(self):
        self.assertGreaterEqual(suspend_support.sleep_offset(), -0.01)


if __name__ == "__main__":
    unittest.main()
