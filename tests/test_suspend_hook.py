import os
import tempfile
import unittest

from tests import _path  # noqa: F401
import sleep_suspend_hook as hook


class FakeLed:
    def __init__(self, dev="/dev/hidraw0", hid=True):
        self.dev, self.hid = dev, hid
        self.writes = []

    def set_led(self, kb, usage, on):
        self.writes.append(on)
        return self.dev

    def wait_for_hid(self, kb, timeout):
        return ("hid", self.dev) if self.hid else None


def fake_kb(bound=True, configured=True):
    kb = tempfile.mkdtemp()
    if bound:
        os.symlink("/nonexistent/usb", os.path.join(kb, "driver"))
    with open(os.path.join(kb, "bConfigurationValue"), "w") as f:
        f.write("1\n" if configured else "\n")
    return kb


class HookTest(unittest.TestCase):
    def setUp(self):
        self.run = tempfile.mkdtemp()
        self.marker = os.path.join(self.run, hook.MARKER)

    def test_cycle(self):
        kb, led = fake_kb(), FakeLed()
        hook.pre(kb, 5, led=led, run_dir=self.run)
        self.assertTrue(os.path.exists(self.marker))
        hook.post(kb, 5, 0, led=led, run_dir=self.run)
        self.assertFalse(os.path.exists(self.marker))
        self.assertEqual(led.writes, [True, False])

    def test_unbound_left_alone(self):
        kb, led = fake_kb(bound=False), FakeLed()
        hook.pre(kb, 5, led=led, run_dir=self.run)
        hook.post(kb, 5, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [])
        self.assertFalse(os.path.exists(self.marker))

    def test_led_disabled(self):
        kb, led = fake_kb(), FakeLed()
        hook.pre(kb, None, led=led, run_dir=self.run)
        hook.post(kb, None, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [])

    def test_no_led_no_marker(self):
        kb, led = fake_kb(), FakeLed(dev=None)
        hook.pre(kb, 5, led=led, run_dir=self.run)
        self.assertFalse(os.path.exists(self.marker))
        hook.post(kb, 5, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [True])

    def test_unconfigured_after_resume(self):
        kb, led = fake_kb(), FakeLed()
        hook.pre(kb, 5, led=led, run_dir=self.run)
        with open(os.path.join(kb, "bConfigurationValue"), "w") as f:
            f.write("\n")
        hook.post(kb, 5, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [True])
        self.assertFalse(os.path.exists(self.marker))

    def test_hidraw_missing_after_resume(self):
        kb = fake_kb()
        hook.pre(kb, 5, led=FakeLed(), run_dir=self.run)
        led = FakeLed(hid=False)
        hook.post(kb, 5, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [])

    def test_no_keyboard(self):
        led = FakeLed()
        hook.pre("", 5, led=led, run_dir=self.run)
        hook.post("", 5, 0, led=led, run_dir=self.run)
        self.assertEqual(led.writes, [])


class LoadConfigTest(unittest.TestCase):
    def test_parse(self):
        fd, path = tempfile.mkstemp()
        with os.fdopen(fd, "w") as f:
            f.write("# comment\n#KB_SLEEP_LED=none\nKB_SLEEP_LED=capslock\n"
                    "POWERKEY_DPMS_OFF_CMD=hyprctl dispatch dpms off\n"
                    "QUOTED=\"a b\"\nKEEP=file\n\njunk line\n")
        env = {"KEEP": "env"}
        hook.load_config(path, env)
        self.assertEqual(env, {
            "KB_SLEEP_LED": "capslock",
            "POWERKEY_DPMS_OFF_CMD": "hyprctl dispatch dpms off",
            "QUOTED": "a b",
            "KEEP": "env",
        })

    def test_missing(self):
        env = {}
        hook.load_config("/nonexistent/config", env)
        self.assertEqual(env, {})


if __name__ == "__main__":
    unittest.main()
