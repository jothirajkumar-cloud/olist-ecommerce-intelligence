"""First-run setup is local to the owner's terminal. There is no web registration."""

import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path

USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")


def owner_path() -> Path:
    home = os.getenv("LOCALAPPDATA")
    base = Path(home) if home else Path.home() / ".local" / "share"
    return base / "ECommerceAtlas" / "owner-v1.json"


def derive(password: str, salt: bytes) -> bytes:
    # OWASP scrypt profile using 32 MiB. Do not store the password itself.
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=32768, r=8,
                          p=3, maxmem=64 * 1024 * 1024, dklen=32)


@dataclass(frozen=True, repr=False)
class Owner:
    name: str
    salt: bytes
    digest: bytes

    def matches(self, name: str, password: str) -> bool:
        valid = hmac.compare_digest(self.digest, derive(password, self.salt))
        return valid and self.name == name

    @classmethod
    def create(cls, path: Path, name: str, password: str) -> "Owner":
        if not USERNAME.fullmatch(name) or not 15 <= len(password) <= 256 or not password.strip():
            raise ValueError("Choose a username and a passphrase of 15 to 256 characters.")
        salt = secrets.token_bytes(16)
        digest = derive(password, salt)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        # Exclusive creation prevents replacement of an existing owner.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf8") as stream:
            json.dump({"name": name, "salt": salt.hex(), "digest": digest.hex()}, stream)
        return cls(name, salt, digest)

    @classmethod
    def load(cls, path: Path) -> "Owner":
        try:
            info = json.loads(path.read_text(encoding="utf8"))
            obj = cls(info["name"], bytes.fromhex(info["salt"]), bytes.fromhex(info["digest"]))
            if not USERNAME.fullmatch(obj.name) or len(obj.salt) != 16 or len(obj.digest) != 32:
                raise ValueError
            return obj
        except (ValueError, KeyError, TypeError) as exc:
            raise SystemExit("The local account file is invalid. Restore your trusted backup.") from exc


def local_owner() -> Owner:
    path = owner_path()
    if path.exists():
        return Owner.load(path)
    if not sys.stdin.isatty():
        raise SystemExit("First start requires a local terminal for private password entry.")
    print("First start. Choose the one account for this Windows profile.")
    print("Use a new passphrase of 15 to 256 characters. Typing stays hidden.")
    while True:
        name = input("Username (letters, numbers, dot, dash or underscore) > ").strip()
        if USERNAME.fullmatch(name):
            break
        print("Use 1 to 40 characters and start with a letter or number.")
    while True:
        password = getpass.getpass("New passphrase > ")
        if not 15 <= len(password) <= 256 or not password.strip():
            print("Use 15 to 256 characters.")
            continue
        if password == getpass.getpass("Repeat passphrase > "):
            return Owner.create(path, name, password)
        print("Those passphrases did not match. Try again.")
