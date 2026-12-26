import os

# axp221-pek on Rex's kernel; the uConsole suspend kernel's udev rule may
# expose the same PMIC key as axp20x-pek.
NAMES = ("axp221-pek", "axp20x-pek")


def find_power_key():
    override = (os.environ.get("POWERKEY_EVENT_DEVICE") or "").strip()
    if override:
        return override

    EVENT_PATH = "/dev/input/by-path"
    try:
        entries = sorted(os.listdir(EVENT_PATH))
    except OSError:
        return ""

    for name in NAMES:
        for evt in entries:
            if name in evt:
                return os.path.join(EVENT_PATH, evt)

    return ""


if __name__ == "__main__":
    print(find_power_key())
