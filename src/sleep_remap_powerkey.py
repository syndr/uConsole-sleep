import struct
import os
import fcntl
import select
import uinput
from time import monotonic

from find_power_key import find_power_key
from sleep_display_control import toggle_display, status_path
import suspend_support
from powerkey_handler import (
    PowerKeyHandler, parse_action, SHORT_ACTIONS, LONG_ACTIONS,
)


EVENT_DEVICE = find_power_key()
HOLD_TRIGGER_SEC = float(os.environ.get("HOLD_TRIGGER_SEC") or 0.7)
POWERKEY_SHORT_ACTION = parse_action(os.environ.get("POWERKEY_SHORT_ACTION"), SHORT_ACTIONS, "display")
POWERKEY_LONG_ACTION = parse_action(os.environ.get("POWERKEY_LONG_ACTION"), LONG_ACTIONS, "menu")

if not EVENT_DEVICE:
    raise Exception("there's no matched power key input device")

uinput_device = uinput.Device([uinput.KEY_POWER])


def emit_power_menu():
    uinput_device.emit(uinput.KEY_POWER, 1)
    uinput_device.emit(uinput.KEY_POWER, 0)


def display_on():
    """Light the screen after a resume if it was left dark."""
    try:
        with open(status_path, "r") as bl:
            dark = bl.read().strip() == "4"
    except OSError:
        return
    if dark:
        toggle_display()


handler = PowerKeyHandler(
    {
        "display": toggle_display,
        "suspend": suspend_support.suspend,
        "menu": emit_power_menu,
        "wake": display_on,
        "suspend_available": suspend_support.suspend_available,
    },
    short_action=POWERKEY_SHORT_ACTION,
    long_action=POWERKEY_LONG_ACTION,
    hold_sec=HOLD_TRIGGER_SEC,
)
resume = suspend_support.ResumeDetector()

print(f"SRP: {EVENT_DEVICE}, short={POWERKEY_SHORT_ACTION}, long={POWERKEY_LONG_ACTION}, "
      f"hold={HOLD_TRIGGER_SEC}s, suspend available: "
      f"{'yes' if suspend_support.suspend_available() else 'no'}")

with open(EVENT_DEVICE, "rb") as f:
    fcntl.ioctl(f, 0x40044590, 1)  # EVIOCGRAB

    epoll = select.epoll()
    epoll.register(f.fileno(), select.EPOLLIN)

    try:
        while True:
            # Wake once a second even without events so a resume is noticed
            # before the press that caused it is read.
            events = epoll.poll(1.0)
            if resume.resumed():
                handler.resumed(monotonic())
            for fileno, event in events:
                if fileno != f.fileno():
                    continue
                event_data = f.read(24)
                if not event_data:
                    break
                sec, usec, event_type, code, value = struct.unpack("qqHHi", event_data)
                if event_type == 1:
                    handler.feed(code, value, monotonic())
    finally:
        epoll.unregister(f.fileno())
        epoll.close()
