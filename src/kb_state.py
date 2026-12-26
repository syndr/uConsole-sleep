"""Small sysfs helpers for the internal USB keyboard, shared by services."""

import os

UNCONFIGURED_MSG = (
    "kb: bound but unconfigured; the keyboard is not answering USB "
    "requests (its controller is likely hung). Reboot, or power the "
    "uConsole off and on; see README 'Keyboard sleep signal'."
)


def is_bound(kb_device_path):
    return os.path.islink(os.path.join(kb_device_path, "driver"))


def is_configured(kb_device_path):
    try:
        with open(os.path.join(kb_device_path, "bConfigurationValue"), "r") as f:
            return f.read().strip() != ""
    except OSError:
        return False
