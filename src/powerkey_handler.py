"""Power-key event logic, kept free of I/O so it can be unit-tested.

Two kernels, two event styles:
  - Rex's kernel (and stock axp20x-pek): KEY_POWER (116) press/release. We
    time the hold ourselves: release before HOLD_TRIGGER_SEC is a short press,
    holding past it is a long press.
  - uConsole suspend kernels (AleReb/noktoborus axp20x-pek patch): the PMIC
    driver does the timing and sends KEY_MACRO1 (656) for a short press and
    KEY_MACRO2 (657) for a long one. We act on key-down only.

Actions: "display" (toggle the screen), "suspend" (suspend-to-RAM, falls back
to "display" when the kernel can't), "menu" (emit KEY_POWER for the desktop's
power menu), "none".
"""

import threading

KEY_POWER = 116
KEY_MACRO1 = 656
KEY_MACRO2 = 657

SHORT_ACTIONS = ("display", "suspend", "none")
LONG_ACTIONS = ("menu", "suspend", "display", "none")


def parse_action(value, allowed, default):
    v = (value or "").strip().lower()
    if not v:
        return default
    if v not in allowed:
        print(f"SRP: ignoring unknown action {value!r} (one of {', '.join(allowed)}), using {default}")
        return default
    return v


class PowerKeyHandler:
    def __init__(self, actions, short_action="display", long_action="menu",
                 hold_sec=0.7, resume_guard_sec=2.0, timer_factory=threading.Timer):
        """actions: dict name -> callable for "display", "suspend", "menu".
        actions["suspend_available"] is a callable returning bool."""
        self.actions = actions
        self.short_action = short_action
        self.long_action = long_action
        self.hold_sec = hold_sec
        self.resume_guard_sec = resume_guard_sec
        self.timer_factory = timer_factory
        self.down_at = None
        self.timer = None
        self.guard_until = 0.0
        self.fallback_logged = False

    # -- resume guard --------------------------------------------------------

    def resumed(self, now):
        """Call when a resume is noticed: the press that woke the device may
        arrive afterwards and must not toggle the screen or suspend again."""
        self.guard_until = now + self.resume_guard_sec
        self._cancel_timer()
        self.down_at = None
        print("SRP: resume detected, ignoring the power key for "
              f"{self.resume_guard_sec:.1f}s")
        # Whatever woke us, the user expects a lit screen (a timed suspend
        # starts from screen-off).
        wake = self.actions.get("wake")
        if wake:
            wake()

    def guarded(self, now):
        return now < self.guard_until

    # -- events --------------------------------------------------------------

    def feed(self, code, value, now):
        """Handle one EV_KEY event. value: 1 down, 0 up, 2 autorepeat."""
        if value == 2:
            return
        if code == KEY_POWER:
            self._key_power(value, now)
        elif code == KEY_MACRO1 and value == 1:
            print("SRP: short press (kernel-timed)")
            self._run(self.short_action, now)
        elif code == KEY_MACRO2 and value == 1:
            print("SRP: long press (kernel-timed)")
            self._run(self.long_action, now)

    def _key_power(self, value, now):
        if value == 1:
            print("SRP: power key down input detected.")
            self.down_at = now
            self._cancel_timer()
            self.timer = self.timer_factory(self.hold_sec, self._long_fired)
            self.timer.start()
        else:
            print("SRP: power key up input detected.")
            if self.down_at is not None and self.timer is not None and now - self.down_at < self.hold_sec:
                self._cancel_timer()
                self._run(self.short_action, now)
            self.down_at = None

    def _long_fired(self):
        self.timer = None
        self._run(self.long_action, None)

    def _cancel_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None

    # -- actions -------------------------------------------------------------

    def resolve(self, action):
        if action == "suspend" and not self.actions["suspend_available"]():
            if not self.fallback_logged:
                print("SRP: suspend requested but the kernel has no deep suspend; toggling the display instead")
                self.fallback_logged = True
            return "display"
        return action

    def _run(self, action, now):
        if now is not None and self.guarded(now):
            print(f"SRP: {action} ignored (just resumed)")
            return
        action = self.resolve(action)
        if action == "none":
            return
        self.actions[action]()
