"""
Quick unlock with fingerprint / face: Windows Hello on Windows, Touch ID on Mac.

The option is offered only when the computer really has a fingerprint reader or a
face-recognition camera (Windows) or Touch ID with a registered finger (Mac).

How the vault key is protected
* Windows Hello: Windows keeps a private key in the laptop's security chip (TPM). It
  signs a fixed message only after a successful fingerprint / face / PIN check; the
  signature is turned into the key that unlocks the stored vault key. (Same method as
  the KeePass "WinHello" plugin.)
* Touch ID (free version): a random key is stored in the Mac login keychain; HARPO
  reads it only after a successful Touch ID check. Weaker than the paid version: someone
  who knows the Mac login password could read the keychain item.

Rules
* The master password is needed again only every 14 days (counted from the last time it was typed).
* Changing the master password switches quick unlock off (turn it on again).
* Mac: adding or removing a fingerprint switches quick unlock off.
Everything runs locally; nothing is sent anywhere.
"""
import base64
import ctypes
import hashlib
import os
import secrets
import subprocess
import sys
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAX_DAYS_WITHOUT_PASSWORD = 14
# The "KeyLocker ..." strings below are fixed protocol labels from before the rename to HARPO.
# They must never change: existing fingerprint / face setups depend on them.
CHALLENGE = hashlib.sha256(b"KeyLocker quick unlock v1").digest()


class BiometricError(Exception):
    pass


class Cancelled(BiometricError):
    pass


# ---------------------------------------------------------------- helpers
def boot_time():
    """When the computer was last started (seconds since 1970), or None."""
    try:
        if sys.platform == "win32":
            f = ctypes.windll.kernel32.GetTickCount64
            f.restype = ctypes.c_ulonglong
            return time.time() - f() / 1000.0
        if sys.platform == "darwin":
            out = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], capture_output=True,
                                 text=True, timeout=5).stdout
            return float(out.split("sec =")[1].split(",")[0])
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("btime"):
                    return float(line.split()[1])
    except Exception:
        pass
    return None


def run_in_thread(fn, *args):
    """Runs fn in a background thread and returns a waiter: waiter() -> (done, result, error)."""
    box = {}

    def work():
        try:
            box["result"] = fn(*args)
        except BaseException as ex:          # noqa: BLE001 - handed back to the caller
            box["error"] = ex

    t = threading.Thread(target=work, daemon=True)
    t.start()
    return lambda: (not t.is_alive(), box.get("result"), box.get("error"))


# ---------------------------------------------------------------- Windows Hello
class WindowsHello:
    name = "Windows Hello"
    action = "Unlock with fingerprint / face"
    CRED_NAME = "KeyLocker Quick Unlock"
    WINBIO_TYPE_FACIAL_FEATURES = 0x02
    WINBIO_TYPE_FINGERPRINT = 0x08

    @classmethod
    def _sensor_count(cls, factor):
        try:
            winbio = ctypes.WinDLL("winbio.dll")
            schemas = ctypes.c_void_p()
            count = ctypes.c_size_t(0)
            hr = winbio.WinBioEnumBiometricUnits(ctypes.c_ulong(factor), ctypes.byref(schemas), ctypes.byref(count))
            if schemas:
                winbio.WinBioFree(schemas)
            return count.value if hr == 0 else 0
        except Exception:
            return 0

    @classmethod
    def has_sensor(cls):
        return (cls._sensor_count(cls.WINBIO_TYPE_FINGERPRINT) > 0
                or cls._sensor_count(cls.WINBIO_TYPE_FACIAL_FEATURES) > 0)

    @staticmethod
    def _api():
        from winrt.windows.security.credentials import (KeyCredentialManager, KeyCredentialCreationOption,
                                                        KeyCredentialStatus)
        return KeyCredentialManager, KeyCredentialCreationOption, KeyCredentialStatus

    @staticmethod
    def _apartment():
        try:
            from winrt.runtime import init_apartment, ApartmentType
            init_apartment(ApartmentType.MULTI_THREADED)
        except Exception:
            pass                                   # already initialised in this thread

    def available(self):
        """Called from a background thread (it talks to Windows)."""
        if not self.has_sensor():
            return False
        try:
            self._apartment()
            manager, _, _ = self._api()
            return bool(manager.is_supported_async().get())
        except Exception:
            return False

    @staticmethod
    def _bring_prompt_to_front():
        """The Windows Hello window sometimes opens behind other windows; pull it forward."""
        def pull():
            try:
                user32 = ctypes.windll.user32
                for _ in range(40):
                    hwnd = user32.FindWindowW("Credential Dialog Xaml Host", None)
                    if hwnd:
                        user32.SetForegroundWindow(hwnd)
                        return
                    time.sleep(0.1)
            except Exception:
                pass
        threading.Thread(target=pull, daemon=True).start()

    def _sign(self, credential, status_enum):
        self._bring_prompt_to_front()
        op = credential.request_sign_async(CHALLENGE).get()
        if op.status == status_enum.USER_CANCELED:
            raise Cancelled("Cancelled.")
        if op.status != status_enum.SUCCESS:
            raise BiometricError(f"Windows Hello did not confirm (status {int(op.status)}).")
        return hashlib.sha256(bytes(memoryview(op.result))).digest()

    def enroll(self):
        self._apartment()
        manager, option, status = self._api()
        self._bring_prompt_to_front()
        res = manager.request_create_async(self.CRED_NAME, option.REPLACE_EXISTING).get()
        if res.status == status.USER_CANCELED:
            raise Cancelled("Cancelled.")
        if res.status != status.SUCCESS:
            raise BiometricError(f"Windows Hello could not be set up (status {int(res.status)}).")
        return self._sign(res.credential, status), None

    def unlock(self, record):
        self._apartment()
        manager, _, status = self._api()
        res = manager.open_async(self.CRED_NAME).get()
        if res.status != status.SUCCESS:
            raise BiometricError("The Windows Hello key for HARPO was not found. Turn quick unlock on again.")
        return self._sign(res.credential, status)

    def remove(self, record):
        try:
            self._apartment()
            manager, _, _ = self._api()
            manager.delete_async(self.CRED_NAME).get()
        except Exception:
            pass


# ---------------------------------------------------------------- Touch ID (Mac, free version)
class TouchId:
    name = "Touch ID"
    action = "Unlock with Touch ID"
    SERVICE = "KeyLocker Quick Unlock"
    POLICY_BIOMETRICS = 1                 # LAPolicyDeviceOwnerAuthenticationWithBiometrics

    @staticmethod
    def _context():
        from LocalAuthentication import LAContext
        return LAContext.alloc().init()

    def _domain_state(self, ctx):
        try:
            data = ctx.evaluatedPolicyDomainState()
            return hashlib.sha256(bytes(data)).hexdigest() if data is not None else None
        except Exception:
            return None

    def available(self):
        try:
            ok, _err = self._context().canEvaluatePolicy_error_(self.POLICY_BIOMETRICS, None)
            return bool(ok)
        except Exception:
            return False

    def _prompt(self, reason):
        ctx = self._context()
        ok, _err = ctx.canEvaluatePolicy_error_(self.POLICY_BIOMETRICS, None)
        if not ok:
            raise BiometricError("Touch ID is not available right now.")
        done, box = threading.Event(), {}

        def reply(success, error):
            box["ok"] = bool(success)
            box["code"] = int(error.code()) if error is not None else 0
            done.set()

        ctx.evaluatePolicy_localizedReason_reply_(self.POLICY_BIOMETRICS, reason, reply)
        if not done.wait(120):
            raise BiometricError("Touch ID did not answer.")
        if not box.get("ok"):
            if box.get("code") in (-2, -4, -9):    # user / system / app cancelled
                raise Cancelled("Cancelled.")
            raise BiometricError("Touch ID did not recognise the fingerprint.")
        return self._domain_state(ctx)

    @staticmethod
    def _query(account, extra=None):
        import Security
        q = {Security.kSecClass: Security.kSecClassGenericPassword,
             Security.kSecAttrService: TouchId.SERVICE,
             Security.kSecAttrAccount: account}
        q.update(extra or {})
        return q

    def _store(self, account, secret):
        import Security
        from Foundation import NSData
        Security.SecItemDelete(self._query(account))
        status, _ = Security.SecItemAdd(
            self._query(account, {Security.kSecValueData: NSData.dataWithBytes_length_(secret, len(secret))}), None)
        if status != 0:
            raise BiometricError(f"Could not save the key in the keychain (error {status}).")

    def _read(self, account):
        import Security
        status, data = Security.SecItemCopyMatching(
            self._query(account, {Security.kSecReturnData: True,
                                  Security.kSecMatchLimit: Security.kSecMatchLimitOne}), None)
        if status != 0 or data is None:
            raise BiometricError("HARPO's keychain item is missing or access was refused. "
                                 "Turn quick unlock on again.")
        return bytes(data)

    def enroll(self):
        state = self._prompt("turn on Touch ID for HARPO")
        secret = secrets.token_bytes(32)
        account = secrets.token_hex(8)
        self._store(account, secret)
        return secret, {"account": account, "state": state}

    def unlock(self, record):
        extra = record.get("extra") or {}
        state = self._prompt("unlock HARPO")
        if extra.get("state") and state and state != extra["state"]:
            raise BiometricError("The fingerprints on this Mac have changed, so Touch ID was switched off "
                                 "for HARPO. Unlock with the master password and turn it on again.")
        return self._read(extra.get("account", ""))

    def remove(self, record):
        try:
            import Security
            Security.SecItemDelete(self._query((record.get("extra") or {}).get("account", "")))
        except Exception:
            pass


def backend():
    if sys.platform == "win32":
        return WindowsHello()
    if sys.platform == "darwin":
        return TouchId()
    return None


# ---------------------------------------------------------------- quick unlock records
class QuickUnlock:
    """Keeps, per vault, the vault key wrapped by the Windows Hello / Touch ID key.
    'settings' is any object with get(key, default) and set(key, value)."""

    def __init__(self, settings, os_backend=None):
        self.settings = settings
        self.backend = os_backend if os_backend is not None else backend()

    @staticmethod
    def _id(path):
        return hashlib.sha256(os.path.abspath(path).lower().encode("utf-8")).hexdigest()[:16]

    def _records(self):
        return dict(self.settings.get("quick_unlock", {}) or {})

    def _save(self, records):
        self.settings.set("quick_unlock", records)

    def record(self, path):
        return self._records().get(self._id(path))

    def is_enabled(self, path):
        return self.record(path) is not None

    def blocked_reason(self, path):
        """None if quick unlock may be used now, else the reason why the master password is needed."""
        rec = self.record(path)
        if not rec or self.backend is None:
            return "off"
        age = time.time() - float(rec.get("master_at", 0))
        if age < -300 or age > MAX_DAYS_WITHOUT_PASSWORD * 86400:
            return (f"It's been {MAX_DAYS_WITHOUT_PASSWORD} days, so please enter the master password once. "
                    "Fingerprint / face works again right after.")
        return None

    def enable(self, vault):
        """Asks for fingerprint / face (blocking - call from a background thread)."""
        wrap_key, extra = self.backend.enroll()
        nonce = secrets.token_bytes(12)
        aad = self._id(vault.path).encode()
        ct = AESGCM(wrap_key).encrypt(nonce, vault.key_bytes(), aad)
        records = self._records()
        records[self._id(vault.path)] = {"backend": self.backend.name, "nonce": base64.b64encode(nonce).decode(),
                                         "ct": base64.b64encode(ct).decode(), "boot": boot_time(),
                                         "master_at": time.time(), "extra": extra}
        self._save(records)

    def unlock_key(self, path):
        """Asks for fingerprint / face (blocking - call from a background thread); returns the vault key."""
        rec = self.record(path)
        if not rec:
            raise BiometricError("Quick unlock is not turned on for this vault.")
        wrap_key = self.backend.unlock(rec)
        try:
            return AESGCM(wrap_key).decrypt(base64.b64decode(rec["nonce"]), base64.b64decode(rec["ct"]),
                                            self._id(path).encode())
        except (InvalidTag, ValueError, KeyError):
            self.disable(path)
            raise BiometricError("Quick unlock data no longer matches, so it was switched off. "
                                 "Unlock with the master password and turn it on again.")

    def confirm_owner(self, path, vault_key):
        """Fingerprint / face check used to confirm a dangerous action (blocking)."""
        import hmac
        return hmac.compare_digest(self.unlock_key(path), vault_key)

    def master_password_used(self, path):
        """After a successful master-password unlock: the 14 days start again."""
        records = self._records()
        rec = records.get(self._id(path))
        if rec:
            rec["master_at"] = time.time()
            rec["boot"] = boot_time()
            self._save(records)

    def disable(self, path):
        records = self._records()
        rec = records.pop(self._id(path), None)
        self._save(records)
        if rec and self.backend is not None:
            self.backend.remove(rec)
