"""Patch Geometry Dash binaries (Windows .exe, Android .apk/.so, iOS .ipa/Mach-O) to use a GDPS.

Implements the community-guide method automatically: find the original server URL -- both as
plain text and as base64 (GD 2.1+ stores it base64-encoded) -- and overwrite it with the new URL.

The binary layout cannot change, so every replacement must be EXACTLY as long as the original.
A shorter URL is padded with extra '/' characters (the GDPS-Py server collapses repeated
slashes, so ``http://host:8080////`` works). A longer URL cannot be used; use an IP or a short host.

Android and iOS are handled identically: the app package is a zip, the native binary inside it is
patched the same way. Re-signing afterwards is required (see README).
"""
from __future__ import annotations

import base64
import io
import re
import struct
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

# Original server base URLs found in GD builds (plain and/or base64 encoded).
ORIGINAL_URLS = [
    "http://www.boomlings.com/database",
    "https://www.boomlings.com/database",
]
ANDROID_PACKAGE = "com.robtopx.geometryjump"

# Files inside an APK/IPA/zip that contain the server URL.
_BINARY_NAME = re.compile(r"(\.so|\.exe|\.dll|\.dylib)$", re.I)


class PatchError(Exception):
    pass


@dataclass
class Report:
    entries: list = field(default_factory=list)   # (where, what, count)
    notes: list = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(c for _, _, c in self.entries)

    def add(self, where, what, count):
        if count:
            self.entries.append((where, what, count))

    def text(self) -> str:
        lines = [f"  {c}x {what}  in {where}" for where, what, c in self.entries] or ["  nothing found"]
        return "\n".join(lines + [f"  note: {n}" for n in self.notes])


def pad_url(new_url: str, length: int) -> str:
    """Pad new_url with trailing '/' to exactly `length` characters."""
    new_url = new_url.strip().rstrip("/")
    if not re.match(r"^https?://[^\s/]+(/[^\s]*)?$", new_url):
        raise PatchError(f"not a valid http(s) URL: {new_url!r}")
    if len(new_url) > length:
        raise PatchError(
            f"{new_url!r} is {len(new_url)} chars but the original string is only {length}. "
            f"Use a shorter host (an IP address works), e.g. http://192.168.1.50:8080")
    return new_url + "/" * (length - len(new_url))


def _b64(s: str) -> bytes:
    return base64.b64encode(s.encode())


def patch_bytes(data: bytes, new_url: str, where: str = "<data>", report: Report | None = None,
                originals=ORIGINAL_URLS, extras=()) -> bytes:
    """Replace every plain and base64 occurrence of the original URLs. Length-preserving."""
    report = report if report is not None else Report()
    buf = bytearray(data)
    jobs = []
    for orig in originals:
        padded = pad_url(new_url, len(orig))
        jobs.append((f"plain {orig}", orig.encode(), padded.encode()))
        jobs.append((f"base64 {orig}", _b64(orig), _b64(padded)))
    for old, new in extras:
        if len(old) != len(new):
            raise PatchError(f"extra replacement {old!r}->{new!r} must have equal length")
        jobs.append((f"plain {old}", old.encode(), new.encode()))
        jobs.append((f"base64 {old}", _b64(old), _b64(new)))

    for label, needle, repl in jobs:
        assert len(needle) == len(repl)
        count, i = 0, buf.find(needle)
        while i != -1:
            buf[i:i + len(needle)] = repl
            count += 1
            i = buf.find(needle, i + len(needle))
        report.add(where, label, count)
    return bytes(buf)


# ---- Android package rename (so the patched app installs next to the original) ----

def _rename_axml_string(data: bytes, old: str, new: str) -> tuple[bytes, int]:
    """Rename a whole entry in a compiled AndroidManifest string pool (UTF-16 or UTF-8)."""
    if len(old) != len(new):
        raise PatchError("package names must have the same length "
                         f"({old!r} has {len(old)} chars, {new!r} has {len(new)})")
    buf, count = bytearray(data), 0
    utf16_old = struct.pack("<H", len(old)) + old.encode("utf-16le") + b"\x00\x00"
    utf16_new = struct.pack("<H", len(new)) + new.encode("utf-16le") + b"\x00\x00"
    utf8_old = bytes([len(old), len(old)]) + old.encode() + b"\x00"
    utf8_new = bytes([len(new), len(new)]) + new.encode() + b"\x00"
    for a, b in ((utf16_old, utf16_new), (utf8_old, utf8_new)):
        i = buf.find(a)
        while i != -1:
            buf[i:i + len(a)] = b
            count += 1
            i = buf.find(a, i + len(a))
    return bytes(buf), count


# ---- containers ----------------------------------------------------------------------------

def _is_native_member(name: str) -> bool:
    base = name.rsplit("/", 1)[-1]
    if _BINARY_NAME.search(base):
        return True
    # iOS: Payload/<App>.app/<executable> has no extension
    return bool(re.fullmatch(r"Payload/[^/]+\.app/[^/.]+", name))


def patch_zip(src: bytes, new_url: str, report: Report, package: str | None = None,
              keep_signature: bool = False, extras=()) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src)) as zin, zipfile.ZipFile(out, "w") as zout:
        is_apk = any(i.filename == "AndroidManifest.xml" for i in zin.infolist())
        for info in zin.infolist():
            name = info.filename
            if not keep_signature and (
                    re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC|MF)", name) or "/_CodeSignature/" in name):
                report.notes.append(f"removed old signature file {name}")
                continue
            data = zin.read(name) if not info.is_dir() else b""
            if not info.is_dir():
                if _is_native_member(name):
                    data = patch_bytes(data, new_url, name, report, extras=extras)
                if package and name == "AndroidManifest.xml":
                    data, n = _rename_axml_string(data, ANDROID_PACKAGE, package)
                    report.add(name, f"package {ANDROID_PACKAGE} -> {package}", n)
            zi = zipfile.ZipInfo(name, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
        if is_apk:
            report.notes.append("APK must be zipaligned and re-signed before it will install (see README)")
        else:
            report.notes.append("IPA must be re-signed before it will install (Sideloadly/AltStore also let you change the bundle id)")
    return out.getvalue()


def patch_file(src: str | Path, new_url: str, dst: str | Path | None = None, package: str | None = None,
               keep_signature: bool = False, extras=()) -> tuple[Path, Report]:
    src = Path(src)
    if not src.is_file():
        raise PatchError(f"file not found: {src}")
    dst = Path(dst) if dst else src.with_name(f"{src.stem}.gdps{src.suffix}")
    if dst.resolve() == src.resolve():
        raise PatchError("output must differ from the input (the original is never modified)")
    data = src.read_bytes()
    report = Report()
    if zipfile.is_zipfile(io.BytesIO(data)) and src.suffix.lower() in (".apk", ".ipa", ".zip", ".xapk"):
        out = patch_zip(data, new_url, report, package, keep_signature, extras)
    else:
        out = patch_bytes(data, new_url, src.name, report, extras=extras)
    if report.total == 0:
        raise PatchError("no server URL found in this file. It may be a version that stores the URL "
                         "differently, or it is already patched. Use --extra OLD NEW for custom strings.")
    dst.write_bytes(out)
    return dst, report
