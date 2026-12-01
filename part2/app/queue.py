"""Queue stored as one name per line.

The HTTP server must call these functions. Tests call them directly,
with a temporary directory, and do not start Docker.
"""

from __future__ import annotations

from pathlib import Path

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
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{name}\n" for name in names)


def join(path: str | Path, name: str) -> int:
    """Append one person and return the ticket number.

    The ticket number is how many names are in the file after this join.
    Strip spaces around the name before storing it.
    Raise ValueError, and do not create or change the file, when the
    stripped name is empty, longer than 40 characters, or the original
    name contains a newline.
    """
    cleaned = _validated(name)
    names = _names(path)
    names.append(cleaned)
    _store(path, names)
    return len(names)


def take(path: str | Path) -> str:
    """Remove and return the first name.

    Raise LookupError when the file is missing or has no names.
    """
    names = _names(path)
    if not names:
        raise LookupError("queue is empty")
    _store(path, names[1:])
    return names[0]
