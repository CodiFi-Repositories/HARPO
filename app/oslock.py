"""
Locks HARPO when the computer is locked (Win+L / Ctrl+Cmd+Q), and after sleep.

* Windows: the window registers for session notifications (WTSRegisterSessionNotification)
  and receives WM_WTSSESSION_CHANGE with WTS_SESSION_LOCK / WTS_SESSION_UNLOCK.
* Mac: listens to the system notifications "com.apple.screenIsLocked" / "...Unlocked".
* Everywhere: if the 1-second timer sees a gap of more than 30 seconds, the computer was
  asleep (lid closed), so HARPO locks too.
Everything is local; these are notifications from the operating system itself.
"""
import ctypes
import sys

from transfer import _counting_clock      # keeps counting while the computer sleeps

WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 0x7
WTS_SESSION_UNLOCK = 0x8
NOTIFY_FOR_THIS_SESSION = 0
SLEEP_GAP_SECONDS = 30


class _MSG(ctypes.Structure):
    """Windows MSG structure (only the first fields are needed)."""
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t)]


class SystemLockWatcher:
    """Sets .locked_event / .unlocked_event when the computer is locked / unlocked.
    The main window checks these flags every second, so no OS thread ever touches the UI."""

    def __init__(self):
        self.locked_event = False
        self.unlocked_event = False
        self._last_tick = _counting_clock()
        self._hwnd = None
        self._mac_observer = None

    # ---- Windows
    def register_window(self, hwnd):
        if sys.platform != "win32" or not hwnd or self._hwnd == hwnd:
            return
        try:
            ctypes.windll.wtsapi32.WTSRegisterSessionNotification(ctypes.c_void_p(hwnd), NOTIFY_FOR_THIS_SESSION)
            self._hwnd = hwnd
        except Exception:
            pass

    def unregister_window(self):
        if sys.platform == "win32" and self._hwnd:
            try:
                ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(ctypes.c_void_p(self._hwnd))
            except Exception:
                pass
            self._hwnd = None

    def handle_native(self, event_type, message):
        """Called from QWidget.nativeEvent. Returns nothing; only sets flags."""
        try:
            if bytes(event_type) != b"windows_generic_MSG":
                return
            msg = _MSG.from_address(int(message))
            if msg.message == WM_WTSSESSION_CHANGE:
                if msg.wParam == WTS_SESSION_LOCK:
                    self.locked_event = True
                elif msg.wParam == WTS_SESSION_UNLOCK:
                    self.unlocked_event = True
        except Exception:
            pass

    # ---- Mac
    def start_mac(self):
        if sys.platform != "darwin" or self._mac_observer is not None:
            return
        try:
            from Foundation import NSDistributedNotificationCenter
            obs = _mac_observer_class().alloc().init()
            obs.watcher = self
            center = NSDistributedNotificationCenter.defaultCenter()
            center.addObserver_selector_name_object_(obs, b"screenLocked:", "com.apple.screenIsLocked", None)
            center.addObserver_selector_name_object_(obs, b"screenUnlocked:", "com.apple.screenIsUnlocked", None)
            self._mac_observer = obs
        except Exception:
            self._mac_observer = None

    # ---- everywhere: sleep detection
    def slept(self):
        """True if more than SLEEP_GAP_SECONDS passed since the last call (computer was asleep)."""
        now = _counting_clock()
        gap = now - self._last_tick
        self._last_tick = now
        return gap > SLEEP_GAP_SECONDS


_MAC_CLASS = None


def _mac_observer_class():
    """Objective-C class that receives the Mac screen lock notifications (created once)."""
    global _MAC_CLASS
    if _MAC_CLASS is None:
        from Foundation import NSObject

        class HARPOScreenLockObserver(NSObject):
            watcher = None

            def screenLocked_(self, note):
                if self.watcher is not None:
                    self.watcher.locked_event = True

            def screenUnlocked_(self, note):
                if self.watcher is not None:
                    self.watcher.unlocked_event = True

        _MAC_CLASS = HARPOScreenLockObserver
    return _MAC_CLASS
