from __future__ import annotations

import hashlib
import mimetypes
import re
from pathlib import Path
from typing import Iterable


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def safe_extension(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix or ""):
        return suffix
    return ""


def detect_mime_type(filename: str) -> str:
    mime_type, _ = mimetypes.guess_type(filename)
    return mime_type or "application/octet-stream"


def normalize_tags(tags: str | Iterable[str]) -> list[str]:
    if isinstance(tags, str):
        raw = tags.replace(";", ",").split(",")
    else:
        raw = list(tags)

    normalized: list[str] = []
    seen: set[str] = set()
    for tag in raw:
        clean = " ".join(str(tag).strip().lower().split())
        if clean and clean not in seen:
            normalized.append(clean)
            seen.add(clean)
    return normalized


def human_size(size_bytes: int) -> str:
    size = float(max(size_bytes, 0))
    units = ["Б", "КБ", "МБ", "ГБ", "ТБ"]
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}" if unit != "Б" else f"{int(size)} {unit}"
        size /= 1024
    return f"{size_bytes} Б"
