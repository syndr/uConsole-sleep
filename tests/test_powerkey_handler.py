import unittest

from tests import _path  # noqa: F401
from powerkey_handler import (
    KEY_MACRO1, KEY_MACRO2, KEY_POWER, LONG_ACTIONS, SHORT_ACTIONS,
    PowerKeyHandler, parse_action,
)


class FakeTimer:
    def __init__(self, delay, fn):
        self.delay, self.fn = delay, fn
        self.started = self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.fn()


class HandlerTest(unittest.TestCase):
    def make(self, short="display", long="menu", available=False):
        self.calls = []
        self.timers = []
        self.available = available

        def timer(delay, fn):
            t = FakeTimer(delay, fn)
            self.timers.append(t)
            return t

        actions = {
            "display": lambda: self.calls.append("display"),
            "suspend": lambda: self.calls.append("suspend"),
            "menu": lambda: self.calls.append("menu"),
            "wake": lambda: self.calls.append("wake"),
            "suspend_available": lambda: self.available,
        }
        return PowerKeyHandler(actions, short, long, hold_sec=0.7, timer_factory=timer)

    def test_key_power_short(self):
        h = self.make()
        h.feed(KEY_POWER, 1, 10.0)
        h.feed(KEY_POWER, 0, 10.2)
        self.assertEqual(self.calls, ["display"])
        self.assertTrue(self.timers[0].cancelled)

    def test_key_power_long(self):
        h = self.make()
        h.feed(KEY_POWER, 1, 10.0)
        self.timers[0].fire()
        h.feed(KEY_POWER, 0, 11.0)
        self.assertEqual(self.calls, ["menu"])

    def test_autorepeat_ignored(self):
        h = self.make()
        h.feed(KEY_POWER, 1, 10.0)
        h.feed(KEY_POWER, 2, 10.1)
        h.feed(KEY_POWER, 0, 10.2)
        self.assertEqual(len(self.timers), 1)
        self.assertEqual(self.calls, ["display"])

    def test_macro1_short_on_down_only(self):
        h = self.make()
        h.feed(KEY_MACRO1, 1, 10.0)
        h.feed(KEY_MACRO1, 0, 10.0)
        self.assertEqual(self.calls, ["display"])
        self.assertEqual(self.timers, [])

    def test_macro2_long(self):
        h = self.make()
        h.feed(KEY_MACRO2, 1, 10.0)
        h.feed(KEY_MACRO2, 0, 10.0)
        self.assertEqual(self.calls, ["menu"])

    def test_other_keys_ignored(self):
        h = self.make()
        h.feed(30, 1, 10.0)
        self.assertEqual(self.calls, [])

    def test_suspend_when_available(self):
        h = self.make(short="suspend", available=True)
        h.feed(KEY_MACRO1, 1, 10.0)
        self.assertEqual(self.calls, ["suspend"])

    def test_suspend_falls_back_to_display(self):
        h = self.make(short="suspend", long="suspend", available=False)
        h.feed(KEY_MACRO1, 1, 10.0)
        h.feed(KEY_MACRO2, 1, 20.0)
        self.assertEqual(self.calls, ["display", "display"])

    def test_none(self):
        h = self.make(short="none", long="none")
        h.feed(KEY_MACRO1, 1, 10.0)
        h.feed(KEY_MACRO2, 1, 20.0)
        self.assertEqual(self.calls, [])

    def test_resume_guard(self):
        h = self.make(short="suspend", available=True)
        h.resumed(100.0)
        self.assertEqual(self.calls, ["wake"])
        h.feed(KEY_MACRO1, 1, 101.0)  # the press that woke us
        self.assertEqual(self.calls, ["wake"])
        h.feed(KEY_MACRO1, 1, 102.5)
        self.assertEqual(self.calls, ["wake", "suspend"])

    def test_resume_cancels_pending_hold(self):
        h = self.make()
        h.feed(KEY_POWER, 1, 10.0)
        h.resumed(10.1)
        self.timers[0].fire()
        h.feed(KEY_POWER, 0, 10.3)
        self.assertEqual(self.calls, ["wake"])


class ParseActionTest(unittest.TestCase):
    def test_default_and_case(self):
        self.assertEqual(parse_action("", SHORT_ACTIONS, "display"), "display")
        self.assertEqual(parse_action(" Suspend ", SHORT_ACTIONS, "display"), "suspend")

    def test_unknown(self):
        self.assertEqual(parse_action("menu", SHORT_ACTIONS, "display"), "display")
        self.assertEqual(parse_action("reboot", LONG_ACTIONS, "menu"), "menu")


if __name__ == "__main__":
    unittest.main()
