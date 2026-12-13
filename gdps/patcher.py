"""Patch Geometry Dash binaries (Windows .exe, Android .apk/.so, iOS .ipa/Mach-O) to use a GDPS.

Implements the community-guide method automatically: find the original server URL -- both as
plain text and as base64 (GD 2.1+ stores it base64-encoded) -- and overwrite it with the new URL.

The binary layout cannot change, so every replacement must be EXACTLY as long as the original.
A shorter URL is padded with extra '/' characters (the GDPS-Py server collapses repeated
slashes, so ``http://host:8080////`` works). A longer URL cannot be used; use an IP or a short host.

Android and iOS are handled identically: the app package is a zip, the native binary inside it is
patched the same way. Re-signing afterwards is required (see README).

iOS notes
---------
* The main executable lives at Payload/<App>.app/<executable> (no extension).
* Frameworks may also contain the string; those are now detected.
* Use --package (same length as the original CFBundleIdentifier) to rename the bundle ID so the
  patched IPA installs alongside the official game. Sideloadly/AltStore can also do this.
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
# Include both http/https and a couple of common variants that appear in older ports.
ORIGINAL_URLS = [
    "http://www.boomlings.com/database",
    "https://www.boomlings.com/database",
    "http://boomlings.com/database",          # rare, no www
    "https://boomlings.com/database",
]

ANDROID_PACKAGE = "com.robtopx.geometryjump"
# Common iOS bundle IDs seen in official and ported IPAs
IOS_BUNDLE_IDS = (
    "com.robtop.geometryjump",
    "com.robtopx.geometryjump",
    "com.robtop.geometrydash",
)

# Files inside an APK/IPA/zip that are likely to contain the server URL.
_BINARY_EXT = re.compile(r"(\.so|\.exe|\.dll|\.dylib|\.framework)$", re.I)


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


# ---- iOS Info.plist (XML or binary) bundle-id rename --------------------------------

def _rename_plist_bundle_id(data: bytes, old: str, new: str) -> tuple[bytes, int]:
    """Replace CFBundleIdentifier value. Works on the common XML Info.plist format.
    Binary plists are left untouched (Sideloadly/AltStore can still change the ID)."""
    if len(old) != len(new):
        raise PatchError(
            f"bundle identifiers must have the same length "
            f"({old!r} has {len(old)} chars, {new!r} has {len(new)})")
    # Fast path: XML plist
    if b"<?xml" in data[:200] or b"<plist" in data[:200]:
        old_b, new_b = old.encode(), new.encode()
        # only replace the value that appears after CFBundleIdentifier
        marker = b"<key>CFBundleIdentifier</key>"
        idx = data.find(marker)
        if idx == -1:
            return data, 0
        # look for the next <string>...</string>
        start = data.find(b"<string>", idx)
        end = data.find(b"</string>", start)
        if start == -1 or end == -1:
            return data, 0
        value = data[start + 8:end]
        if value == old_b:
            return data[:start + 8] + new_b + data[end:], 1
        return data, 0
    # Binary plist – leave alone; tools can rewrite it
    return data, 0


# ---- containers ----------------------------------------------------------------------------

def _is_native_member(name: str) -> bool:
    """Return True if this zip member is likely a native binary that may contain the server URL."""
    base = name.rsplit("/", 1)[-1]
    # Explicit extensions
    if _BINARY_EXT.search(base):
        return True
    # iOS main executable: Payload/<Something>.app/<executable> (no extension, no dots preferred)
    if re.fullmatch(r"Payload/[^/]+\.app/[^/]+", name) and "." not in base:
        return True
    # Framework binary without extension: .../Foo.framework/Foo
    if re.search(r"\.framework/[^/]+$", name) and "." not in base:
        return True
    return False


def _looks_like_macho(data: bytes) -> bool:
    """Cheap magic-byte check for Mach-O (32/64, fat)."""
    if len(data) < 4:
        return False
    magic = data[:4]
    return magic in (
        b"\xfe\xed\xfa\xce",  # MH_MAGIC
        b"\xce\xfa\xed\xfe",  # MH_CIGAM
        b"\xfe\xed\xfa\xcf",  # MH_MAGIC_64
        b"\xcf\xfa\xed\xfe",  # MH_CIGAM_64
        b"\xca\xfe\xba\xbe",  # FAT_MAGIC
        b"\xbe\xba\xfe\xca",  # FAT_CIGAM
        b"\xca\xfe\xba\xbf",  # FAT_MAGIC_64
        b"\xbf\xba\xfe\xca",  # FAT_CIGAM_64
    )


def _inject_omnimenu(zout: zipfile.ZipFile, zin: zipfile.ZipFile, omnimenu_dir: Path,
                     report: Report) -> None:
    """Drop libmenu.so + resources into an APK. Does not touch smali (user must finish that)."""
    omnimenu_dir = Path(omnimenu_dir)
    if not omnimenu_dir.is_dir():
        raise PatchError(f"OmniMenu directory not found: {omnimenu_dir}")

    # Locate the game library folder inside the APK
    lib_candidates = [
        "lib/armeabi-v7a/",
        "lib/armeabi/",
        "lib/arm64-v8a/",
    ]
    lib_prefix = None
    for cand in lib_candidates:
        if any(i.filename.startswith(cand) for i in zin.infolist()):
            lib_prefix = cand
            break
    if not lib_prefix:
        raise PatchError("could not find lib/armeabi* folder inside the APK")

    # 1. Inject libmenu.so
    so_path = omnimenu_dir / "libmenu.so"
    if not so_path.is_file():
        # also accept build/libmenu.so
        so_path = omnimenu_dir / "build" / "libmenu.so"
    if not so_path.is_file():
        raise PatchError(
            f"libmenu.so not found in {omnimenu_dir} (or {omnimenu_dir}/build). "
            "Build OmniMenu first and point --omnimenu at the folder that contains it.")

    target_so = lib_prefix + "libmenu.so"
    zout.writestr(target_so, so_path.read_bytes())
    report.add(target_so, "injected OmniMenu libmenu.so", 1)
    report.notes.append(f"OmniMenu: placed libmenu.so into {lib_prefix}")

    # 2. Inject resources (resources/ and optionally resources-1.0/)
    for res_name in ("resources", "resources-1.0", "resources-np4"):
        res_dir = omnimenu_dir / res_name
        if not res_dir.is_dir():
            continue
        count = 0
        for f in res_dir.rglob("*"):
            if f.is_file():
                rel = f.relative_to(res_dir).as_posix()
                # OmniMenu expects its files under assets/
                arcname = "assets/" + rel
                zout.writestr(arcname, f.read_bytes())
                count += 1
        if count:
            report.add(f"assets/ ({res_name})", f"injected OmniMenu resources", count)
            report.notes.append(f"OmniMenu: copied {count} files from {res_name}/ into assets/")

    # 3. Tell the user what smali work is still required
    report.notes.append(
        "OmniMenu: library + resources injected. You still need to edit smali "
        "(loadLibrary(\"menu\") + store Activity instance). See README or OmniMenu docs.")


def patch_zip(src: bytes, new_url: str, report: Report, package: str | None = None,
              keep_signature: bool = False, extras=(),
              omnimenu_dir: str | Path | None = None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src)) as zin, zipfile.ZipFile(out, "w") as zout:
        is_apk = any(i.filename == "AndroidManifest.xml" for i in zin.infolist())
        is_ipa = any(i.filename.startswith("Payload/") for i in zin.infolist())

        for info in zin.infolist():
            name = info.filename
            if not keep_signature and (
                    re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC|MF)", name)
                    or "/_CodeSignature/" in name
                    or name.endswith(".mobileprovision")):
                report.notes.append(f"removed old signature file {name}")
                continue

            data = zin.read(name) if not info.is_dir() else b""

            if not info.is_dir():
                # Prefer explicit native-member detection; fall back to Mach-O magic for iOS
                should_patch = _is_native_member(name)
                if not should_patch and is_ipa and _looks_like_macho(data):
                    should_patch = True
                    report.notes.append(f"detected Mach-O by magic: {name}")

                if should_patch:
                    data = patch_bytes(data, new_url, name, report, extras=extras)

                if package and name == "AndroidManifest.xml":
                    data, n = _rename_axml_string(data, ANDROID_PACKAGE, package)
                    report.add(name, f"package {ANDROID_PACKAGE} -> {package}", n)

                # iOS: rename CFBundleIdentifier when --package is supplied
                if package and is_ipa and name.endswith("Info.plist"):
                    for old_id in IOS_BUNDLE_IDS:
                        data, n = _rename_plist_bundle_id(data, old_id, package)
                        if n:
                            report.add(name, f"bundle-id {old_id} -> {package}", n)
                            break

            zi = zipfile.ZipInfo(name, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)

        # OmniMenu injection (APK only)
        if omnimenu_dir and is_apk:
            _inject_omnimenu(zout, zin, Path(omnimenu_dir), report)
        elif omnimenu_dir and not is_apk:
            report.notes.append("OmniMenu injection skipped (only supported for Android APKs)")

        if is_apk:
            report.notes.append(
                "APK must be zipaligned and re-signed before it will install (see README)")
        elif is_ipa:
            report.notes.append(
                "IPA must be re-signed before it will install "
                "(Sideloadly / AltStore / SideStore also let you change the bundle id)")
    return out.getvalue()


def patch_file(src: str | Path, new_url: str, dst: str | Path | None = None,
               package: str | None = None, keep_signature: bool = False,
               extras=(), omnimenu_dir: str | Path | None = None) -> tuple[Path, Report]:
    src = Path(src)
    if not src.is_file():
        raise PatchError(f"file not found: {src}")
    dst = Path(dst) if dst else src.with_name(f"{src.stem}.gdps{src.suffix}")
    if dst.resolve() == src.resolve():
        raise PatchError("output must differ from the input (the original is never modified)")
    data = src.read_bytes()
    report = Report()
    if zipfile.is_zipfile(io.BytesIO(data)) and src.suffix.lower() in (".apk", ".ipa", ".zip", ".xapk"):
        out = patch_zip(data, new_url, report, package, keep_signature, extras, omnimenu_dir)
    else:
        out = patch_bytes(data, new_url, src.name, report, extras=extras)
        if omnimenu_dir:
            report.notes.append("OmniMenu injection skipped (only works on APK containers)")
    if report.total == 0 and not (omnimenu_dir and any("OmniMenu" in n for n in report.notes)):
        raise PatchError(
            "no server URL found in this file. It may be a version that stores the URL "
            "differently, or it is already patched. Use --extra OLD NEW for custom strings.")
    dst.write_bytes(out)
    return dst, report
