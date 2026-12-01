"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

import os
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

try:
    import fcntl
except ImportError:
    fcntl = None
    import msvcrt

MAX_NAME_LENGTH = 40


def _validated(name: str) -> str:
    cleaned = name.strip()
    if "\n" in name:
        raise ValueError("name contains a newline")
    if not cleaned:
        raise ValueError("name is empty")
    if len(cleaned) > MAX_NAME_LENGTH:
        raise ValueError("name is too long")
    return cleaned


def _names(path: str | Path) -> list[str]:
    try:
        with open(path, encoding="utf-8", newline="\n") as file:
            content = file.read()
    except FileNotFoundError:
        return []
    return [line for line in content.split("\n") if line]


def _store(path: str | Path, names: list[str]) -> None:
    target = Path(path)
    handle, temporary = tempfile.mkstemp(
        dir=target.parent, prefix=f"{target.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            file.writelines(f"{name}\n" for name in names)
        os.replace(temporary, target)
    except (OSError, ValueError):
        Path(temporary).unlink(missing_ok=True)
        raise


def _acquire(lock: TextIO) -> None:
    if fcntl is not None:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        return
    lock.seek(0)
    while True:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError:
            time.sleep(0.01)


def _release(lock: TextIO) -> None:
    if fcntl is not None:
        fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        return
    lock.seek(0)
    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


@contextmanager
def _locked(path: str | Path) -> Iterator[None]:
    with open(Path(path).with_suffix(".lock"), "a+") as lock:
        _acquire(lock)
        try:
            yield
        finally:
            _release(lock)


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number.

    The ticket number is how many names are in the file after this join.
    Strip spaces around the name before storing it.
    Raise ValueError, and do not create or change the file, when the
    stripped name is empty, longer than 40 characters, or the original
    name contains a newline.
    """
    cleaned = _validated(name)
    with _locked(path):
        names = _names(path)
        names.append(cleaned)
        _store(path, names)
        return len(names)


def take(path: str | Path) -> str:
    """Remove and return the first name.

    Raise LookupError when the file is missing or has no names.
    """
    with _locked(path):
        names = _names(path)
        if not names:
            raise LookupError("queue is empty")
        _store(path, names[1:])
        return names[0]
