"""Parse GDShare .gmd / .gmd2 level exports (stdlib only).

.gmd  – XML plist (classic <k>/<s>/<i> or standard <key>/<string>)
.gmd2 – ZIP containing level.data (a .gmd) and optional level.meta / song
"""
from __future__ import annotations

import base64
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any


# Map GDShare / save-file keys → our field names
_KEY_MAP = {
    "k2": "name",
    "k3": "description",       # often base64
    "k4": "level_string",
    "k5": "creator",
    "k8": "audio_track",
    "k15": "length",
    "k18": "stars",            # requested in some exports
    "k19": "featured",
    "k27": "password",
    "k36": "extra_string",
    "k37": "coins",
    "k41": "two_player",
    "k45": "song_id",
    "k46": "objects",
    "k48": "requested_stars",
}


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return (el.text or "").strip()


def _parse_plist_dict(root: ET.Element) -> dict[str, Any]:
    """Extract key→value pairs from either classic GD plist or standard Apple plist."""
    out: dict[str, Any] = {}

    # Classic GDShare style: sequential <k>key</k><s|i|r|t|…>value</…>
    children = list(root.iter())
    i = 0
    while i < len(children):
        node = children[i]
        tag = (node.tag or "").split("}")[-1].lower()
        if tag == "k" and i + 1 < len(children):
            key = _text(node)
            val_node = children[i + 1]
            vtag = (val_node.tag or "").split("}")[-1].lower()
            raw = _text(val_node)
            if vtag in ("i", "integer"):
                try:
                    out[key] = int(raw)
                except ValueError:
                    out[key] = raw
            elif vtag in ("r", "real"):
                try:
                    out[key] = float(raw)
                except ValueError:
                    out[key] = raw
            elif vtag in ("t", "true"):
                out[key] = True
            elif vtag in ("f", "false"):
                out[key] = False
            else:  # s, string, data, …
                out[key] = raw
            i += 2
            continue
        i += 1

    # Standard plist: <key>…</key><string|integer|…>
    if not out:
        keys = root.findall(".//key")
        for k_el in keys:
            key = _text(k_el)
            # next sibling that is not another key
            sib = k_el.getnext() if hasattr(k_el, "getnext") else None
            if sib is None:
                # ElementTree has no getnext; walk parent
                parent = None
                for p in root.iter():
                    kids = list(p)
                    if k_el in kids:
                        idx = kids.index(k_el)
                        if idx + 1 < len(kids):
                            sib = kids[idx + 1]
                        break
            if sib is None:
                continue
            vtag = (sib.tag or "").split("}")[-1].lower()
            raw = _text(sib)
            if vtag in ("integer", "i"):
                try:
                    out[key] = int(raw)
                except ValueError:
                    out[key] = raw
            elif vtag in ("real", "r"):
                try:
                    out[key] = float(raw)
                except ValueError:
                    out[key] = raw
            elif vtag == "true":
                out[key] = True
            elif vtag == "false":
                out[key] = False
            else:
                out[key] = raw

    return out


def _decode_desc(s: str) -> str:
    """Description is often URL-safe base64; fall back to raw text."""
    if not s:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_=\-+/]+", s) and len(s) >= 4:
        try:
            pad = "=" * ((4 - len(s) % 4) % 4)
            decoded = base64.urlsafe_b64decode(s + pad).decode("utf-8", "replace")
            if decoded and all(ord(c) >= 9 for c in decoded):
                return decoded
        except Exception:
            pass
    return s


def parse_gmd_bytes(data: bytes) -> dict[str, Any]:
    """Parse a .gmd (XML) payload into a normalised dict of level fields."""
    # strip BOM / trailing NULs that some exporters leave
    text = data.decode("utf-8", "replace").lstrip("\ufeff").rstrip("\x00")
    if not text.strip().startswith("<"):
        raise ValueError("not a GMD XML document")

    # some files wrap the dict in <plist><dict>…; others are bare
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError(f"invalid GMD XML: {e}") from e

    raw = _parse_plist_dict(root)
    if not raw:
        # try the first <dict>
        for d in root.iter():
            if (d.tag or "").split("}")[-1].lower() == "dict":
                raw = _parse_plist_dict(d)
                if raw:
                    break

    if "k4" not in raw and "level_string" not in raw:
        raise ValueError("GMD has no level string (k4)")

    result: dict[str, Any] = {}
    for src, dst in _KEY_MAP.items():
        if src in raw:
            result[dst] = raw[src]
    # also accept already-normalised keys
    for k in ("name", "description", "level_string", "creator", "audio_track",
              "song_id", "objects", "coins", "password", "extra_string",
              "two_player", "length", "requested_stars"):
        if k in raw and k not in result:
            result[k] = raw[k]

    if "description" in result:
        result["description"] = _decode_desc(str(result["description"]))
    if "name" not in result or not result["name"]:
        result["name"] = "Imported"
    result.setdefault("level_string", raw.get("k4", ""))
    result.setdefault("audio_track", 0)
    result.setdefault("song_id", 0)
    result.setdefault("objects", 0)
    result.setdefault("coins", 0)
    result.setdefault("password", "0")
    result.setdefault("extra_string", "0")
    result.setdefault("two_player", 0)
    result.setdefault("length", 0)
    result.setdefault("requested_stars", 0)
    result.setdefault("creator", "")

    # coerce numerics
    for k in ("audio_track", "song_id", "objects", "coins", "two_player",
              "length", "requested_stars"):
        try:
            result[k] = int(float(result[k]))
        except (TypeError, ValueError):
            result[k] = 0

    ls = str(result.get("level_string") or "")
    if len(ls) < 2:
        raise ValueError("empty level string")
    result["level_string"] = ls
    return result


def parse_gmd2_bytes(data: bytes) -> dict[str, Any]:
    """Parse a .gmd2 ZIP.  Returns the same dict as parse_gmd_bytes."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ValueError(f"not a valid gmd2 ZIP: {e}") from e

    # prefer level.data; fall back to any .gmd / .data member
    names = zf.namelist()
    target = None
    for candidate in ("level.data", "level.gmd", "data"):
        if candidate in names:
            target = candidate
            break
    if target is None:
        for n in names:
            if n.lower().endswith((".gmd", ".data")) and not n.endswith("/"):
                target = n
                break
    if target is None:
        raise ValueError("gmd2 archive contains no level.data")

    return parse_gmd_bytes(zf.read(target))


def parse_level_file(data: bytes, filename: str = "") -> dict[str, Any]:
    """Auto-detect .gmd / .gmd2 from name or magic and parse."""
    name = (filename or "").lower()
    if name.endswith(".gmd2") or (len(data) >= 4 and data[:2] == b"PK"):
        try:
            return parse_gmd2_bytes(data)
        except ValueError:
            if name.endswith(".gmd2"):
                raise
            # fall through – maybe a .gmd that happens to start with PK
    return parse_gmd_bytes(data)
