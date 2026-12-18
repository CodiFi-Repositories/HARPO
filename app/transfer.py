"""
Secure hand-over of projects between two people, fully offline.

How it works (example: Employee A gives the Aurora project to Employee B)
1. Employee B clicks "Receive". Their HARPO creates a one-time key pair (X25519) in memory
   and shows the public half as a "receive code". The secret half never leaves their app
   and is NEVER written to disk.
2. Employee A pastes that code into "Export". The file is encrypted so that only B's
   secret half can open it (X25519 key agreement + HKDF-SHA256 + AES-256-GCM). A's
   own one-time key is thrown away at once, so even Employee A cannot reopen the file.
3. Employee B imports the file. The secret half is destroyed when ANY of these happens:
     - the import succeeded,
     - 15 minutes have passed,
     - 3 wrong files were tried,
     - the receive window or HARPO was closed, or HARPO locked.
   After that, every copy of the file is permanently unreadable, for everyone.

The 15 minutes are measured with a clock that keeps counting during sleep and that
ignores changes to the Windows / Mac date and time. As a second check the wall clock is
also compared: changing it can only make the code expire sooner, never later.

Transfer file (*.kltransfer):
    MAGIC (8) | format (1) | recipient id (8) | sender public key (32) | nonce (12) | ciphertext
"""
import base64
import ctypes
import hashlib
import json
import os
import secrets
import sys
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# File extension, magic bytes and the b"KeyLocker ..." labels are fixed protocol values from
# before the rename to HARPO. Keep them, so HARPO and KeyLocker 3.5.x can still exchange files.
TRANSFER_EXT = ".kltransfer"
TRANSFER_MAGIC = b"KLXFER01"
TRANSFER_FORMAT = 1
CODE_PREFIX = "KL"
EXPIRY_SECONDS = 15 * 60
MAX_FAILED_ATTEMPTS = 3
HEADER_LEN = 8 + 1 + 8 + 32 + 12

# 256 short, distinct words: 5 of them form the "check words" both people compare.
WORDS = """
acorn actor alarm amber angle apple apron arrow aspen atlas attic autumn bacon badge bagel
baker bamboo banjo barley basil beach beard beetle bench berry bison blade blanket bloom
board bonus boots bottle brain branch bread brick bridge broom brush bubble bucket bugle
butter button cabin cactus camel camera candle canoe canyon carbon carpet carrot castle
cedar chalk cherry chess chimney cider circle clock cloud clover cobra coconut comet copper
coral cotton cousin coyote crane crayon cricket crystal cupcake curtain daisy dancer delta
desert diamond dolphin donkey dragon drum eagle easel echo eclipse elbow ember engine falcon
feather fern fiddle field finch flame flannel flute forest fossil fountain fox galaxy garden
garlic gecko ginger glacier globe goose granite grape gravel guitar hammer harbor harvest
hazel helmet heron hickory honey horizon hornet iceberg igloo island ivory jacket jaguar
jasmine jelly jigsaw jungle kayak kettle kitten koala ladder lagoon lantern laptop lemon
lentil lilac linen lizard lobster locket lotus magnet mango maple marble meadow melon meteor
mirror mitten monkey mosaic muffin nectar needle nickel noodle nutmeg oasis ocean olive onion
orbit orchid otter oyster paddle panda papaya parrot peach peanut pebble pepper piano pickle
pigeon pillow pine planet plum pocket pony poppy potato pumpkin puzzle quartz quill rabbit
radar radish raven ribbon river robin rocket saddle salmon satin scarf shadow shell silver
sketch sparrow spider spruce squash stamp starfish stone summit sunset swan tablet tiger
timber tomato topaz tractor tulip tunnel turtle umbrella valley velvet violin volcano waffle
walnut whale willow window yacht zebra anchor marsh rhino pearl
""".split()
assert len(WORDS) == 256 and len(set(WORDS)) == 256


class TransferError(Exception):
    pass


# ---------------------------------------------------------------- clock
def _counting_clock():
    """Seconds from a clock that keeps running while the laptop sleeps and that the user
    cannot change: Windows GetTickCount64, macOS CLOCK_MONOTONIC, Linux CLOCK_BOOTTIME."""
    try:
        if sys.platform == "win32":
            f = ctypes.windll.kernel32.GetTickCount64
            f.restype = ctypes.c_ulonglong
            return f() / 1000.0
        if sys.platform == "darwin":
            return time.clock_gettime(time.CLOCK_MONOTONIC)
        if hasattr(time, "CLOCK_BOOTTIME"):
            return time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError, ValueError):
        pass
    return time.monotonic()


# ---------------------------------------------------------------- codes
def _b32(data):
    return base64.b32encode(data).decode("ascii").rstrip("=")


def _unb32(text):
    text = text + "=" * (-len(text) % 8)
    return base64.b32decode(text)


def code_from_public_key(pub):
    raw = pub + hashlib.sha256(b"KeyLocker code" + pub).digest()[:2]   # 2-byte typo check
    body = _b32(raw)
    return CODE_PREFIX + "-" + "-".join(body[i:i + 5] for i in range(0, len(body), 5))


def public_key_from_code(code):
    text = "".join(ch for ch in (code or "").upper() if ch.isalnum())
    if text.startswith(CODE_PREFIX):
        text = text[len(CODE_PREFIX):]
    try:
        raw = _unb32(text)
    except (ValueError, base64.binascii.Error):
        raw = b""
    if len(raw) != 34:
        raise TransferError("That receive code is not complete. Ask for it again and paste the whole code.")
    pub, check = raw[:32], raw[32:]
    if hashlib.sha256(b"KeyLocker code" + pub).digest()[:2] != check:
        raise TransferError("That receive code has a typo. Copy and paste it again instead of typing it.")
    return pub


def check_words(pub):
    digest = hashlib.sha256(b"KeyLocker check words" + pub).digest()
    return "-".join(WORDS[b] for b in digest[:5])


def _recipient_id(pub):
    return hashlib.sha256(b"KeyLocker recipient" + pub).digest()[:8]


def _derive(shared, receiver_pub, sender_pub):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"KeyLocker transfer v1" + receiver_pub + sender_pub).derive(shared)


# ---------------------------------------------------------------- sender (employee A)
def export_for_code(entries, code, path, meta):
    """Encrypts 'entries' so that only the laptop that showed 'code' can open them."""
    receiver_pub = public_key_from_code(code)
    sender = X25519PrivateKey.generate()
    sender_pub = sender.public_key().public_bytes_raw()
    key = _derive(sender.exchange(X25519PublicKey.from_public_bytes(receiver_pub)), receiver_pub, sender_pub)
    del sender                                   # nobody, not even the sender, can reopen it
    nonce = secrets.token_bytes(12)
    header = TRANSFER_MAGIC + bytes([TRANSFER_FORMAT]) + _recipient_id(receiver_pub) + sender_pub + nonce
    meta = dict(meta, check_words=check_words(receiver_pub))
    payload = json.dumps({"meta": meta, "entries": entries}).encode("utf-8")
    blob = header + AESGCM(key).encrypt(nonce, payload, header)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return meta["check_words"]


# ---------------------------------------------------------------- receiver (employee B)
class ReceiveSession:
    """One-time receive key that lives only in memory."""

    def __init__(self, limit=EXPIRY_SECONDS):
        self._private = X25519PrivateKey.generate()
        self.public_key = self._private.public_key().public_bytes_raw()
        self.code = code_from_public_key(self.public_key)
        self.check_words = check_words(self.public_key)
        self.limit = limit
        self._start_clock = _counting_clock()
        self._start_wall = time.time()
        self.failed_attempts = 0
        self.end_reason = None

    # ---- lifetime
    def elapsed(self):
        by_clock = _counting_clock() - self._start_clock
        by_wall = time.time() - self._start_wall
        if by_wall < -5:                          # date/time was moved backwards
            return float("inf")
        return max(by_clock, by_wall)

    def remaining(self):
        if self._private is None:
            return 0
        left = self.limit - self.elapsed()
        if left <= 0:
            self.destroy("expired")
            return 0
        return left

    @property
    def active(self):
        return self.remaining() > 0

    def destroy(self, reason="closed"):
        if self._private is not None:
            self._private = None
            self.end_reason = reason

    # ---- import
    def open_file(self, path):
        """Returns (entries, meta). Raises TransferError; the key is destroyed on success,
        on expiry and after MAX_FAILED_ATTEMPTS wrong files."""
        if not self.active:
            raise TransferError(self._ended_message())
        try:
            with open(path, "rb") as f:
                blob = f.read()
        except OSError as ex:
            raise TransferError(f"Cannot read the file:\n{ex}")
        try:
            if len(blob) <= HEADER_LEN or not blob.startswith(TRANSFER_MAGIC):
                raise TransferError("This is not a HARPO transfer file.")
            if blob[8] != TRANSFER_FORMAT:
                raise TransferError("This transfer file was made by a newer HARPO. Please update HARPO.")
            header = blob[:HEADER_LEN]
            if blob[9:17] != _recipient_id(self.public_key):
                raise TransferError("This file was made for a different receive code, so it cannot be opened here.")
            sender_pub, nonce = blob[17:49], blob[49:61]
            key = _derive(self._private.exchange(X25519PublicKey.from_public_bytes(sender_pub)),
                          self.public_key, sender_pub)
            try:
                payload = json.loads(AESGCM(key).decrypt(nonce, blob[HEADER_LEN:], header).decode("utf-8"))
            except (InvalidTag, ValueError):
                raise TransferError("The file is damaged or was changed after it was exported.")
        except TransferError as ex:
            self.failed_attempts += 1
            left = MAX_FAILED_ATTEMPTS - self.failed_attempts
            if left <= 0:
                self.destroy("too many failed attempts")
                raise TransferError(f"{ex}\n\nThat was the {MAX_FAILED_ATTEMPTS}rd failed attempt, so this receive "
                                    "code has been destroyed. Start a new receive and ask for a new export.")
            raise TransferError(f"{ex}\n\n{left} attempt{'s' if left != 1 else ''} left before the code is destroyed.")
        self.destroy("imported")
        return payload.get("entries", []), payload.get("meta", {})

    def _ended_message(self):
        reasons = {"expired": "The 15 minutes are over, so this receive code has expired.",
                   "imported": "This receive code was already used.",
                   "too many failed attempts": "This receive code was destroyed after too many failed attempts."}
        return reasons.get(self.end_reason, "This receive code is no longer valid.") + \
            " Start a new receive and ask for a new export; old files can never be opened again."


def shred(path):
    """Overwrites a used transfer file with random bytes, then deletes it."""
    try:
        size = os.path.getsize(path)
        with open(path, "r+b") as f:
            f.write(secrets.token_bytes(size))
            f.flush()
            os.fsync(f.fileno())
        os.remove(path)
        return True
    except OSError:
        return False
