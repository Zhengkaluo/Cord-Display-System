from __future__ import annotations

import math
import re
import struct
from pathlib import Path
from typing import BinaryIO, Any
from urllib.parse import unquote, urlparse
import xml.etree.ElementTree as ET


def _mp4_dimensions(source: BinaryIO, start: int, end: int, depth: int = 0) -> tuple[int, int] | None:
    if depth > 6:
        return None
    offset = start
    while offset + 8 <= end:
        source.seek(offset)
        header = source.read(8)
        if len(header) != 8:
            break
        size, kind = struct.unpack(">I4s", header)
        head_size = 8
        if size == 1:
            extended = source.read(8)
            if len(extended) != 8:
                break
            size = struct.unpack(">Q", extended)[0]
            head_size = 16
        elif size == 0:
            size = end - offset
        if size < head_size or offset + size > end:
            break
        if kind in {b"moov", b"trak"}:
            dimensions = _mp4_dimensions(source, offset + head_size, offset + size, depth + 1)
            if dimensions:
                return dimensions
        if kind == b"tkhd":
            source.seek(offset + head_size)
            payload = source.read(min(size - head_size, 104))
            expected = 96 if payload[:1] == b"\x01" else 84
            if len(payload) >= expected:
                width, height = struct.unpack(">II", payload[expected - 8:expected])
                width, height = round(width / 65536), round(height / 65536)
                matrix_start = expected - 44
                a, b, _, c, d = struct.unpack(">iiiii", payload[matrix_start:matrix_start + 20])
                if a == d == 0 and b != 0 and c != 0:
                    width, height = height, width
                if width > 0 and height > 0:
                    return width, height
        offset += size
    return None


def _ebml_number(data: bytes, position: int, keep_marker: bool = False) -> tuple[int, int]:
    first = data[position]
    mask, size = 128, 1
    while size <= 8 and not first & mask:
        mask >>= 1
        size += 1
    if size > 8 or position + size > len(data):
        raise ValueError("invalid EBML integer")
    value = first if keep_marker else first & (mask - 1)
    for byte in data[position + 1:position + size]:
        value = (value << 8) | byte
    return value, size


def _webm_dimensions(data: bytes, start: int = 0, end: int | None = None, depth: int = 0) -> tuple[int, int] | None:
    if depth > 8:
        return None
    end = len(data) if end is None else end
    position = start
    width = height = 0
    while position < end:
        kind, kind_size = _ebml_number(data, position, True)
        size, size_size = _ebml_number(data, position + kind_size)
        payload = position + kind_size + size_size
        limit = min(end, payload + size)
        if kind in {0x18538067, 0x1654AE6B, 0xAE, 0xE0}:
            result = _webm_dimensions(data, payload, limit, depth + 1)
            if result:
                return result
        elif kind in {0xB0, 0xBA} and 0 < size <= 8 and payload + size <= end:
            value = int.from_bytes(data[payload:payload + size], "big")
            if kind == 0xB0:
                width = value
            else:
                height = value
        if width > 0 and height > 0:
            return width, height
        position = payload + size
    return None


def read_dimensions(path: Path) -> tuple[int, int] | None:
    """Read headers only; never decode full media or invoke external executables."""
    try:
        with path.open("rb") as source:
            data = source.read(64)
            if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
                return struct.unpack(">II", data[16:24])
            if data[:6] in {b"GIF87a", b"GIF89a"} and len(data) >= 10:
                return struct.unpack("<HH", data[6:10])
            if data.startswith(b"\xff\xd8"):
                source.seek(2)
                for _ in range(4096):
                    marker = source.read(1)
                    if marker != b"\xff":
                        break
                    while marker == b"\xff":
                        marker = source.read(1)
                    if not marker or marker in {b"\xd9", b"\xda"}:
                        break
                    if marker == b"\x01" or 0xD0 <= marker[0] <= 0xD7:
                        continue
                    length_bytes = source.read(2)
                    if len(length_bytes) != 2:
                        break
                    length = int.from_bytes(length_bytes, "big")
                    if length < 2:
                        break
                    if marker[0] in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
                        header = source.read(5)
                        height, width = struct.unpack(">HH", header[1:5])
                        return width, height
                    source.seek(length - 2, 1)
            if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                if data[12:16] == b"VP8X":
                    return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
                if data[12:16] == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
                    width, height = struct.unpack("<HH", data[26:30])
                    return width & 0x3FFF, height & 0x3FFF
                if data[12:16] == b"VP8L" and data[20:21] == b"\x2f":
                    bits = int.from_bytes(data[21:25], "little")
                    return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if path.suffix.lower() == ".svg":
                source.seek(0)
                text = source.read(1024 * 1024)
                if b"<!DOCTYPE" in text.upper() or b"<!ENTITY" in text.upper():
                    return None
                root = ET.fromstring(text)
                viewbox = re.split(r"[\s,]+", root.get("viewBox", "").strip())
                if len(viewbox) == 4:
                    return round(float(viewbox[2])), round(float(viewbox[3]))
                width = re.fullmatch(r"([\d.]+)(?:px)?", root.get("width", ""))
                height = re.fullmatch(r"([\d.]+)(?:px)?", root.get("height", ""))
                if width and height:
                    return round(float(width[1])), round(float(height[1]))
            if path.suffix.lower() in {".mp4", ".mov", ".m4v"}:
                return _mp4_dimensions(source, 0, path.stat().st_size)
            if data.startswith(b"\x1a\x45\xdf\xa3"):
                source.seek(0)
                return _webm_dimensions(source.read(2 * 1024 * 1024))
    except (OSError, ValueError, IndexError, struct.error, ET.ParseError, OverflowError):
        return None
    return None


def local_media_path(url: str, media_root: Path | None) -> Path | None:
    path = urlparse(url).path
    if media_root is None or not path.startswith("/media/"):
        return None
    root = media_root.resolve()
    candidate = (root / unquote(path[len("/media/"):])).resolve()
    return candidate if root in candidate.parents else None


def media_aspect(item: dict[str, Any]) -> float | None:
    try:
        width, height = float(item.get("media_width") or 0), float(item.get("media_height") or 0)
        if math.isfinite(width) and math.isfinite(height) and width > 0 and height > 0:
            return width / height
    except (TypeError, ValueError):
        pass
    return None


VISUAL_SIZES = {"mini", "tiny", "small", "medium", "large", "fill"}


def midinsert_eligible(item: dict[str, Any]) -> bool:
    aspect = media_aspect(item)
    return (
        item.get("insert_placement") != "fullscreen"
        and bool(item.get("media_url"))
        and aspect is not None
        and abs(aspect - 16 / 9) / (16 / 9) > 0.03
    )
