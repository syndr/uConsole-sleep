"""Suspend-to-RAM detection and entry.

Raspberry Pi's preview suspend for BCM2712 (Pi 5, CM5) shows up as "mem" in
/sys/power/state and "deep" in /sys/power/mem_sleep. Kernels built without
CONFIG_SUSPEND (Rex's 7.3.1 kernel8.img, for one) have neither. Everything
in uConsole-sleep that would suspend checks suspend_available() first and
otherwise keeps the screen-off behaviour.

CLI:  suspend_support.py   prints "suspend available: yes|no" and the files
"""

import os
import subprocess
import sys
import time


def _read(path):
    try:
        with open(path, "r") as f:
            return f.read()
    except OSError:
        return ""


def suspend_available(root="/"):
    """True when the kernel offers deep suspend-to-RAM."""
    state = _read(os.path.join(root, "sys/power/state")).split()
    mem_sleep = [m.strip("[]") for m in _read(os.path.join(root, "sys/power/mem_sleep")).split()]
    return "mem" in state and "deep" in mem_sleep


def suspend():
    """Ask systemd to suspend. Returns True if the request was accepted."""
    try:
        r = subprocess.run(["systemctl", "suspend"], capture_output=True, text=True, timeout=30)
    except Exception as e:
        print(f"suspend: systemctl suspend failed: {e}")
        return False
    if r.returncode != 0:
        print(f"suspend: systemctl suspend rc={r.returncode}: {(r.stderr or r.stdout).strip()}")
        return False
    print("suspend: requested")
    return True


def sleep_offset():
    """Seconds spent suspended since boot (BOOTTIME keeps counting, MONOTONIC does not)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


class ResumeDetector:
    """Notices that the system has been suspended since the last check."""

    def __init__(self, offset_fn=sleep_offset, threshold=1.0):
        self.offset_fn = offset_fn
        self.threshold = threshold
        self.last = offset_fn()

    def resumed(self):
        now = self.offset_fn()
        jumped = now - self.last >= self.threshold
        self.last = now
        return jumped


class SuspendTimer:
    """Suspend after the screen has been off for a while on battery.

    Pure state machine: the caller passes the monotonic time, and decides what
    "suspend" means via the callback, so it can be tested without hardware.
    """

    def __init__(self, after_sec, suspend_fn, available_fn=suspend_available):
        self.after_sec = after_sec
        self.suspend_fn = suspend_fn
        self.available_fn = available_fn
        self.due = None

    @property
    def enabled(self):
        return self.after_sec > 0

    def screen_off(self, now, on_ac):
        if not self.enabled or on_ac or not self.available_fn():
            self.due = None
            return
        if self.due is None:
            self.due = now + self.after_sec
            print(f"suspend timer: armed, suspending in {self.after_sec:.0f}s on battery")

    def screen_on(self):
        self.cancel("screen on")

    def ac_changed(self, now, on_ac):
        if on_ac:
            self.cancel("ac plugged")
        else:
            self.screen_off(now, on_ac)

    def cancel(self, why):
        if self.due is not None:
            print(f"suspend timer: cancelled ({why})")
        self.due = None

    def poll(self, now):
        """Fire if due. Returns True when a suspend was requested."""
        if self.due is None or now < self.due:
            return False
        self.due = None
        print("suspend timer: screen off long enough, suspending")
        return bool(self.suspend_fn())


if __name__ == "__main__":
    ok = suspend_available()
    print(f"suspend available: {'yes' if ok else 'no'}")
    for p in ("/sys/power/state", "/sys/power/mem_sleep"):
        print(f"  {p}: {_read(p).strip() or '(missing or empty)'}")
    sys.exit(0 if ok else 1)
