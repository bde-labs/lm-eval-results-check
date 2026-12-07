"""Reading files and parsing JSON, fail-closed."""

import json
import os
from typing import Any, List, Tuple


class StopError(Exception):
    """A file that cannot be used at all; str() is the message."""


def _pairs(pairs: List[Tuple[str, Any]]) -> dict:
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise StopError("the JSON repeats a key in an object")
        obj[key] = value
    return obj


def parse(data: bytes) -> Any:
    """Parse JSON bytes. Every JSON number, NaN and Infinity included, becomes a float."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise StopError("the file is not UTF-8 text")
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_int=float)
    except (ValueError, RecursionError):
        raise StopError("the file is not valid JSON")


def _raise(error: OSError) -> None:
    raise error


class DiskFS:
    """The real file system. Tests pass a fake with the same three methods."""

    def is_dir(self, path: str) -> bool:
        return os.path.isdir(path)

    def walk(self, path: str) -> List[str]:
        """Every *.json file under path, sorted; raises OSError on any listing error."""
        found = []
        for root, dirs, files in os.walk(path, onerror=_raise):
            dirs.sort()
            for name in sorted(files):
                if name.endswith(".json"):
                    found.append(os.path.join(root, name))
        return found

    def read(self, path: str) -> bytes:
        """The bytes of a regular file; anything else (a FIFO, a device) raises OSError."""
        if not os.path.isfile(path):
            raise OSError("not a regular file")
        with open(path, "rb") as handle:
            return handle.read()
