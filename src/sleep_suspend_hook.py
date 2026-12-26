"""systemd-sleep hook: tell the keyboard about a real system suspend.

Installed via /usr/lib/systemd/system-sleep/uconsole-sleep-hook, so systemd
runs it around every suspend no matter who asked for it (our power key, the
timed suspend, logind, hypridle, another power-button script).

  pre:  set the KB_SLEEP_LED bit (default Kana) so firmware that understands
        it (zmk-uc9900 on the bb9900) darkens its lights and parks itself.
  post: wait for the keyboard's hidraw node, clear the bit, and log if the
        keyboard did not come back configured.

There is deliberately no automatic USB/DWC2 re-probe on failure: on the
uConsole's internal hub that wedges the full-speed ports (error -71).

If sleep-power-control already detached the keyboard (screen off), the
keyboard's driver is unbound, its LED is already set, and this hook leaves
it alone; sleep-power-control re-attaches it when the screen comes back.

Usage: sleep_suspend_hook.py pre|post [suspend|hibernate|...]
"""

import os
import sys

import kb_hid_led
import kb_state

CONFIG_PATH = "/etc/uconsole-sleep/config"
RUN_DIR = "/run/uconsole-sleep"
MARKER = "suspend-led"


def load_config(path=CONFIG_PATH, environ=os.environ):
    """Read KEY=value lines like systemd's EnvironmentFile (no shell quoting).
    Existing environment variables win."""
    try:
        with open(path, "r") as f:
            lines = f.readlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        environ.setdefault(key, value)


def pre(kb_path, usage, led=kb_hid_led, run_dir=RUN_DIR):
    if usage is None:
        print("suspend hook: keyboard sleep led disabled")
        return
    if not kb_path:
        print("suspend hook: no internal keyboard found")
        return
    if not kb_state.is_bound(kb_path):
        print("suspend hook: keyboard already detached by screen-off sleep, leaving it alone")
        return
    try:
        dev = led.set_led(kb_path, usage, True)
    except OSError as e:
        print(f"suspend hook: failed to set sleep led: {e}")
        return
    if dev is None:
        print("suspend hook: keyboard has no sleep led or no hidraw node")
        return
    os.makedirs(run_dir, exist_ok=True)
    with open(os.path.join(run_dir, MARKER), "w") as f:
        f.write(kb_path + "\n")
    print(f"suspend hook: sleep led set ({os.path.basename(dev)})")


def post(kb_path, usage, wait_sec, led=kb_hid_led, run_dir=RUN_DIR):
    marker = os.path.join(run_dir, MARKER)
    had_marker = os.path.exists(marker)
    if had_marker:
        os.unlink(marker)
    if not kb_path:
        print("suspend hook: no internal keyboard found after resume")
        return
    if not kb_state.is_bound(kb_path):
        # Detached by sleep-power-control before the suspend; it re-attaches.
        return
    if not kb_state.is_configured(kb_path):
        print(kb_state.UNCONFIGURED_MSG)
        return
    if not had_marker or usage is None:
        return
    try:
        found = led.wait_for_hid(kb_path, wait_sec)
        dev = led.set_led(kb_path, usage, False) if found else None
    except OSError as e:
        print(f"suspend hook: failed to clear sleep led: {e}")
        return
    if dev is None:
        print("suspend hook: keyboard hidraw node did not come back; sleep led not cleared")
        return
    print(f"suspend hook: sleep led cleared ({os.path.basename(dev)})")


def main(argv):
    if len(argv) < 2 or argv[1] not in ("pre", "post"):
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    load_config()
    from find_internal_kb import find_internal_kb

    usage = kb_hid_led.led_usage(os.environ.get("KB_SLEEP_LED", "kana"))
    wait_sec = float(os.environ.get("KB_SLEEP_LED_WAIT_SEC") or 2)
    kb_path = find_internal_kb()
    if argv[1] == "pre":
        pre(kb_path, usage)
    else:
        post(kb_path, usage, wait_sec)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
