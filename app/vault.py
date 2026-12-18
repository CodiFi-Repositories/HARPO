"""
HARPO vault core: encryption, storage, data model, merging, backups.

File format (*.klv) - unchanged since HARPO 2, so every version can read it:
    MAGIC (8) | scrypt logN (1) | r (1) | p (1) | salt (16) | nonce (12) | AES-256-GCM ciphertext
The encrypted JSON inside carries a "version" number for the data model.

* The master password is never stored; a 256-bit key is derived from it with scrypt.
* All data is encrypted with AES-256-GCM, which also detects a wrong password or tampering.
* Nothing in this application opens a network connection.

Upgrade rules (so an update never loses data):
* A new HARPO always reads every older vault and upgrades it in memory (_migrate).
* Before the first save that upgrades an older vault, the original file is kept as
  servers.klv.before-v<N>.
* One encrypted backup per day is kept in the "backups" folder next to the vault (newest 5).
* A vault written by a NEWER HARPO is refused with a clear message instead of being
  rewritten in the old format.
"""
import glob
import hmac
import json
import os
import re
import secrets
import shutil
import string
import time
import uuid

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"KLVAULT1"   # fixed file format id (from the KeyLocker days); never change
HEADER_LEN = 8 + 3 + 16 + 12
DEFAULT_LOGN, DEFAULT_R, DEFAULT_P = 17, 8, 1
PASSWORD_HISTORY_KEEP = 5
DATA_VERSION = 3           # bump only when the data model changes; add a step to _migrate
DAILY_BACKUPS_KEEP = 5
LOG_KEEP = 300

ENVIRONMENTS = ["Live", "UAT"]
APP_TYPES = ["Keycloak", "ArgoCD", "Redis", "ClickHouse", "PostgreSQL", "MySQL", "MongoDB", "Other"]
APP_TYPE_INFO = {   # type: (default port, label)
    "Keycloak": ("8080", "Identity / SSO"),
    "ArgoCD": ("443", "Deployments"),
    "Redis": ("6379", "Cache"),
    "ClickHouse": ("8123", "Database"),
    "PostgreSQL": ("5432", "Database"),
    "MySQL": ("3306", "Database"),
    "MongoDB": ("27017", "Database"),
    "Other": ("", "App"),
}

COMMON_FIELDS = {"kind": "server", "project": "Default", "env": "Live", "name": "",
                 "username": "", "password": "", "notes": []}
SERVER_FIELDS = {"private_ip": "", "public_ip": "", "ssh_port": "22", "modules": []}
APP_FIELDS = {"app_type": "Other", "host": "", "port": "", "database": "", "server_id": "",
              "ssh_enabled": False, "ssh_host": "", "ssh_port": "22", "ssh_username": "",
              "ssh_password": "", "ssh_key_path": ""}
LIST_FIELDS = ("notes", "modules")


class VaultError(Exception):
    pass


def _derive_key(password, salt, logn, r, p):
    return Scrypt(salt=salt, length=32, n=2 ** logn, r=r, p=p).derive(password.encode("utf-8"))


def today():
    return time.strftime("%Y-%m-%d")


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def generate_password(length=20):
    symbols = "!@#$%^&*()-_=+[]{}:,.?"
    alphabet = string.ascii_letters + string.digits + symbols
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd) and any(c in symbols for c in pwd)):
            return pwd


def split_lines(value):
    """Turns text or a list into a clean list (one item per line; commas also split modules)."""
    if isinstance(value, list):
        items = value
    else:
        items = str(value or "").splitlines()
    return [s.strip(" \t•-*").strip() for s in items if str(s).strip(" \t•-*").strip()]


def split_modules(value):
    if isinstance(value, list):
        return split_lines(value)
    return [m.strip() for m in re.split(r"[\n,;]+", str(value or "")) if m.strip()]


def normalise_env(value):
    v = str(value or "").strip()
    low = v.lower()
    if low in ("live", "prod", "production", "prd"):
        return "Live"
    if low in ("uat", "test", "staging", "qa", "stage"):
        return "UAT"
    return v or "Live"


def normalise_app_type(value):
    low = str(value or "").strip().lower()
    for t in APP_TYPES:
        if t.lower() == low:
            return t
    aliases = {"postgres": "PostgreSQL", "pg": "PostgreSQL", "mongo": "MongoDB", "argo": "ArgoCD",
               "argo cd": "ArgoCD", "clickhouse db": "ClickHouse", "keycloak sso": "Keycloak"}
    return aliases.get(low, "Other")


def blank_entry(kind):
    e = json.loads(json.dumps(COMMON_FIELDS))
    e.update(json.loads(json.dumps(SERVER_FIELDS if kind == "server" else APP_FIELDS)))
    e["kind"] = kind
    return e


class Vault:
    def __init__(self, path):
        self.path = path
        self.entries = []
        self._key = None
        self._salt = None
        self._params = (DEFAULT_LOGN, DEFAULT_R, DEFAULT_P)
        self.meta = {}
        self._loaded_version = DATA_VERSION

    def exists(self):
        return os.path.isfile(self.path)

    @property
    def is_unlocked(self):
        return self._key is not None

    # ---------------- open / create ----------------
    def create(self, master_password):
        if len(master_password) < 8:
            raise VaultError("Master password must be at least 8 characters.")
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self._params = (DEFAULT_LOGN, DEFAULT_R, DEFAULT_P)
        self._salt = secrets.token_bytes(16)
        self._key = _derive_key(master_password, self._salt, *self._params)
        self.entries = []
        self.save()

    def _read_file(self):
        try:
            with open(self.path, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            raise VaultError(f"The vault file was not found:\n{self.path}")
        except OSError as ex:
            raise VaultError(f"Cannot open the vault file:\n{ex}")
        if len(data) == 0:
            raise VaultError("The vault file is empty (0 bytes). It was damaged, for example while the disk "
                             "was full.\n\nClick “Use a different vault file…” and open servers.klv.bak, "
                             "or a file from the “backups” folder next to it.")
        if len(data) < HEADER_LEN or not data.startswith(MAGIC):
            raise VaultError("This is not a HARPO vault file, or its beginning is damaged.")
        return data

    def _open_with_key(self, data, key):
        logn, r, p = data[8], data[9], data[10]
        salt, nonce = data[11:27], data[27:39]
        header, ciphertext = data[:HEADER_LEN], data[HEADER_LEN:]
        try:
            plain = AESGCM(key).decrypt(nonce, ciphertext, header)
        except InvalidTag:
            raise VaultError("Wrong master password, or the vault file is damaged.")
        try:
            payload = json.loads(plain.decode("utf-8"))
        except ValueError:
            raise VaultError("The vault opened, but its contents are damaged.")
        version = int(payload.get("version", 1) or 1)
        if version > DATA_VERSION:
            raise VaultError("This vault was saved by a newer HARPO. Please install the latest "
                             "HARPO to open it (nothing was changed).")
        self.entries = [self._migrate(e) for e in payload.get("entries", [])]
        self.meta = payload.get("meta", {}) or {}
        self._loaded_version = version
        self._key, self._salt, self._params = key, salt, (logn, r, p)

    def unlock(self, master_password):
        data = self._read_file()
        logn, r, p = data[8], data[9], data[10]
        key = _derive_key(master_password, data[11:27], logn, r, p)
        self._open_with_key(data, key)

    def unlock_with_key(self, key):
        """Quick unlock (fingerprint / face): the OS hands back the vault key itself."""
        self._open_with_key(self._read_file(), key)

    def key_bytes(self):
        """The vault key, only so quick unlock can protect it with Windows Hello / Touch ID."""
        self._require_unlocked()
        return bytes(self._key)

    def verify_password(self, password):
        """True if 'password' is this vault's master password (used before exports)."""
        self._require_unlocked()
        candidate = _derive_key(password, self._salt, *self._params)
        return hmac.compare_digest(candidate, self._key)

    def log_event(self, action, detail=""):
        """Small history kept inside the encrypted vault (exports, imports, transfers)."""
        log = self.meta.setdefault("log", [])
        user = os.environ.get("USERNAME") or os.environ.get("USER", "")
        log.append({"at": now(), "action": action, "detail": detail, "user": user})
        del log[:-LOG_KEEP]

    @staticmethod
    def _migrate(e):
        """Upgrades entries written by HARPO v1 and v2 to the v3 model."""
        if "kind" not in e:
            # v1 stored the IP as 'host'
            if "host" in e and "private_ip" not in e:
                e["private_ip"] = e.pop("host")
            category = str(e.get("category", "Server")).lower()
            if category.startswith("data"):          # v2 'Database' rows become apps
                app = blank_entry("app")
                app.update({"project": e.get("project") or "Default", "env": e.get("env"),
                            "name": e.get("name", ""), "host": e.get("private_ip", "") or e.get("public_ip", ""),
                            "port": e.get("port", ""), "username": e.get("username", ""),
                            "password": e.get("password", ""), "database": e.get("db_name", ""),
                            "app_type": "Other"})
                for k in ("id", "updated", "password_changed", "history"):
                    if k in e:
                        app[k] = e[k]
                app["notes"] = split_lines(e.get("notes", ""))
                e = app
            else:
                e["kind"] = "server"
                e["ssh_port"] = e.get("port") or "22"
                e["modules"] = split_modules(e.get("modules", ""))
                e["notes"] = split_lines(e.get("notes", ""))
                for old in ("category", "port", "db_name", "host"):
                    e.pop(old, None)
        base = blank_entry(e.get("kind", "server"))
        base.update(e)
        e = base
        e["env"] = normalise_env(e.get("env"))
        e["project"] = (e.get("project") or "Default").strip()
        e["notes"] = split_lines(e.get("notes"))
        if e["kind"] == "server":
            e["modules"] = split_modules(e.get("modules"))
        else:
            e["app_type"] = normalise_app_type(e.get("app_type"))
            e["ssh_enabled"] = bool(e.get("ssh_enabled"))
        e.setdefault("id", uuid.uuid4().hex)
        e.setdefault("updated", now())
        e.setdefault("password_changed", (e.get("updated") or today())[:10])
        e.setdefault("history", [])
        return e

    def lock(self):
        self._key = None
        self._salt = None
        self.entries = []

    def change_master_password(self, new_password):
        self._require_unlocked()
        if len(new_password) < 8:
            raise VaultError("Master password must be at least 8 characters.")
        self._salt = secrets.token_bytes(16)
        self._params = (DEFAULT_LOGN, DEFAULT_R, DEFAULT_P)
        self._key = _derive_key(new_password, self._salt, *self._params)
        self.save()

    def save(self, path=None):
        """Encrypts and writes the vault. With 'path', writes an encrypted copy there instead."""
        self._require_unlocked()
        target = path or self.path
        logn, r, p = self._params
        nonce = secrets.token_bytes(12)
        header = MAGIC + bytes([logn, r, p]) + self._salt + nonce
        payload = json.dumps({"version": DATA_VERSION, "meta": self.meta, "entries": self.entries}).encode("utf-8")
        ciphertext = AESGCM(self._key).encrypt(nonce, payload, header)
        tmp = target + ".tmp"
        try:
            with open(tmp, "wb") as f:          # 1. write the new version next to the old one
                f.write(header + ciphertext)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            try:
                os.remove(tmp)                   # e.g. disk full: the old vault stays untouched
            except OSError:
                pass
            raise
        if path is None and os.path.exists(target):
            self._backup_before_replace(target)  # 2. keep copies of the previous version
        os.replace(tmp, target)                  # 3. swap in one step
        if path is None:
            self._loaded_version = DATA_VERSION

    def _backup_before_replace(self, target):
        try:
            if self._loaded_version < DATA_VERSION:
                keep = f"{target}.before-v{DATA_VERSION}"
                if not os.path.exists(keep):
                    shutil.copy2(target, keep)
            shutil.copy2(target, target + ".bak")
            folder = os.path.join(os.path.dirname(os.path.abspath(target)), "backups")
            os.makedirs(folder, exist_ok=True)
            stem = os.path.splitext(os.path.basename(target))[0]
            daily = os.path.join(folder, f"{stem}-{today()}.klv")
            if not os.path.exists(daily):
                shutil.copy2(target, daily)
            old = sorted(glob.glob(os.path.join(folder, f"{stem}-????-??-??.klv")))
            for f in old[:-DAILY_BACKUPS_KEEP]:
                os.remove(f)
        except OSError:
            pass   # a failed backup copy must never stop the save itself

    # ---------------- entries ----------------
    def add(self, data):
        self._require_unlocked()
        kind = data.get("kind", "server")
        e = blank_entry(kind)
        self._apply(e, data)
        e["id"] = uuid.uuid4().hex
        e["updated"] = now()
        e["password_changed"] = today()
        e["history"] = []
        self.entries.append(e)
        return e

    def update(self, entry_id, data):
        e = self.get(entry_id)
        new_pwd = data.get("password", e["password"])
        if new_pwd != e["password"] and e["password"]:
            e["history"].insert(0, {"password": e["password"], "until": today()})
            del e["history"][PASSWORD_HISTORY_KEEP:]
            e["password_changed"] = today()
        self._apply(e, data)
        e["updated"] = now()

    @staticmethod
    def _apply(e, data):
        for k, v in data.items():
            if k in ("id", "history", "kind"):
                continue
            if k not in e:
                continue
            if k in LIST_FIELDS:
                e[k] = split_modules(v) if k == "modules" else split_lines(v)
            elif k == "ssh_enabled":
                e[k] = bool(v)
            elif k in ("password", "ssh_password"):
                e[k] = "" if v is None else str(v)
            else:
                e[k] = "" if v is None else str(v).strip()
        e["project"] = e["project"] or "Default"
        e["env"] = normalise_env(e["env"])
        if e["kind"] == "app":
            e["app_type"] = normalise_app_type(e["app_type"])

    def delete(self, entry_id):
        self.entries = [e for e in self.entries if e["id"] != entry_id]
        for e in self.entries:          # unlink apps that pointed to a deleted server
            if e.get("server_id") == entry_id:
                e["server_id"] = ""

    def delete_project(self, project):
        """Removes every server and app of one project (Live and UAT). Returns (servers, apps)."""
        self._require_unlocked()
        gone = [e for e in self.entries if e["project"] == project]
        ids = {e["id"] for e in gone}
        self.entries = [e for e in self.entries if e["project"] != project]
        for e in self.entries:              # apps in other projects that pointed to these servers
            if e.get("server_id") in ids:
                e["server_id"] = ""
        return (sum(1 for e in gone if e["kind"] == "server"), sum(1 for e in gone if e["kind"] == "app"))

    def get(self, entry_id):
        for e in self.entries:
            if e["id"] == entry_id:
                return e
        raise VaultError("Entry not found.")

    def find(self, entry_id):
        try:
            return self.get(entry_id)
        except VaultError:
            return None

    def projects(self):
        return sorted({e["project"] for e in self.entries}, key=str.lower)

    def servers(self, project=None, env=None):
        return [e for e in self.entries if e["kind"] == "server"
                and (project is None or e["project"] == project) and (env is None or e["env"] == env)]

    def apps(self, project=None, env=None):
        return [e for e in self.entries if e["kind"] == "app"
                and (project is None or e["project"] == project) and (env is None or e["env"] == env)]

    def apps_on_server(self, server_id):
        return [e for e in self.entries if e["kind"] == "app" and e.get("server_id") == server_id]

    SEARCH_SKIP = {"id", "password", "ssh_password", "history", "updated", "password_changed",
                   "server_id", "ssh_enabled", "kind"}

    def matches(self, e, text):
        text = text.lower().strip()
        if not text:
            return True
        for k, v in e.items():
            if k in self.SEARCH_SKIP:
                continue
            if isinstance(v, list):
                if any(text in str(x).lower() for x in v):
                    return True
            elif text in str(v).lower():
                return True
        if e["kind"] == "app" and e.get("server_id"):
            s = self.find(e["server_id"])
            if s and text in s["name"].lower():
                return True
        return False

    def search(self, text):
        return [e for e in self.entries if self.matches(e, text)]

    def _require_unlocked(self):
        if not self.is_unlocked:
            raise VaultError("Vault is locked.")

    # ---------------- import / export ----------------
    def select(self, projects=None, envs=None):
        """Entries of the chosen projects/environments (None = all)."""
        return [e for e in self.entries
                if (projects is None or e["project"] in projects) and (envs is None or e["env"] in envs)]

    @staticmethod
    def _match_key(e):
        addr = e.get("private_ip") or e.get("public_ip") if e["kind"] == "server" else e.get("host")
        return (e["kind"], e["project"].lower(), e["env"].lower(), (e.get("name") or "").lower(), (addr or "").lower())

    def import_entries(self, incoming, mode="skip"):
        """Merges entries from a transfer file or another vault.
        mode: 'skip' keeps what you have, 'replace' overwrites it with the imported copy,
        'both' keeps both (the imported one is marked '(imported)')."""
        self._require_unlocked()
        by_id = {e["id"]: e for e in self.entries}
        by_key = {self._match_key(e): e for e in self.entries}
        id_map, touched = {}, []
        stats = {"added": 0, "replaced": 0, "skipped": 0}
        incoming = [self._migrate(json.loads(json.dumps(e))) for e in incoming]
        incoming.sort(key=lambda e: 0 if e["kind"] == "server" else 1)     # servers first, so apps can link
        for e in incoming:
            old_id = e.get("id") or uuid.uuid4().hex
            existing = by_id.get(old_id) or by_key.get(self._match_key(e))
            if existing and mode == "skip":
                id_map[old_id] = existing["id"]
                stats["skipped"] += 1
                continue
            if existing and mode == "replace":
                e["id"] = existing["id"]
                idx = self.entries.index(existing)
                self.entries[idx] = e
                by_id[e["id"]] = e
                by_key[self._match_key(e)] = e
                id_map[old_id] = e["id"]
                touched.append(e)
                stats["replaced"] += 1
                continue
            if existing:                                   # keep both
                e["name"] = (e.get("name") or "") + " (imported)"
            if old_id in by_id:
                e["id"] = uuid.uuid4().hex
            id_map[old_id] = e["id"]
            self.entries.append(e)
            by_id[e["id"]] = e
            by_key[self._match_key(e)] = e
            touched.append(e)
            stats["added"] += 1
        # re-link apps to their servers
        for e in touched:
            if e["kind"] != "app":
                continue
            sid = e.get("server_id", "")
            if sid:
                e["server_id"] = id_map.get(sid, sid if sid in by_id else "")
        return stats


def read_vault_file(path, password):
    """Opens another vault (or an old password-protected .klexport) and returns (entries, meta)."""
    v = Vault(path)
    try:
        v.unlock(password)
    except VaultError as ex:
        if "Wrong master password" in str(ex):
            raise VaultError("Wrong password for this file (use that vault's master password).")
        raise
    entries, meta = v.entries, v.meta
    v.lock()
    return entries, meta
