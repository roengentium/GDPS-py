import base64
import io
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

from gdps import patcher as P

HTTP = "http://www.boomlings.com/database"
HTTPS = "https://www.boomlings.com/database"


def fake_binary():
    b64 = base64.b64encode(HTTP.encode())
    return (b"\x7fELF" + os.urandom(64) + b"\x00" + b64 + b"\x00" + os.urandom(32) + HTTP.encode() + b"\x00"
            + base64.b64encode(HTTPS.encode()) + b"\x00tail")


def fake_macho():
    """Minimal 64-bit Mach-O magic + the server strings."""
    magic = b"\xcf\xfa\xed\xfe"  # MH_MAGIC_64
    return magic + os.urandom(32) + HTTP.encode() + b"\x00" + base64.b64encode(HTTP.encode()) + b"\x00"


class PatcherTest(unittest.TestCase):
    def test_bytes_roundtrip_and_length(self):
        data = fake_binary()
        rep = P.Report()
        out = P.patch_bytes(data, "http://192.168.1.50:8080", "bin", rep)
        self.assertEqual(len(out), len(data))
        self.assertGreaterEqual(rep.total, 3)
        self.assertNotIn(b"boomlings", out)
        # the base64 string decodes to the padded URL, and the server collapses the slashes
        want = P.pad_url("http://192.168.1.50:8080", len(HTTP))
        self.assertEqual(len(want), len(HTTP))
        self.assertIn(base64.b64encode(want.encode()), out)
        self.assertTrue(want.startswith("http://192.168.1.50:8080/"))

    def test_too_long_rejected(self):
        with self.assertRaises(P.PatchError) as cm:
            P.patch_bytes(fake_binary(), "http://my-very-long-gdps-hostname.example.com/gd")
        self.assertIn("shorter host", str(cm.exception))
        with self.assertRaises(P.PatchError):
            P.pad_url("ftp://nope", 34)

    def test_file_never_overwrites_original_and_errors_when_nothing_found(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "GeometryDash.exe")
            src.write_bytes(fake_binary())
            dst, rep = P.patch_file(src, "http://127.0.0.1:8080")
            self.assertEqual(dst.name, "GeometryDash.gdps.exe")
            self.assertIn(b"boomlings", src.read_bytes())          # original untouched
            self.assertNotIn(b"boomlings", dst.read_bytes())
            with self.assertRaises(P.PatchError):
                P.patch_file(dst, "http://127.0.0.1:8080", Path(d, "again.exe"))   # already patched
            with self.assertRaises(P.PatchError):
                P.patch_file(src, "http://127.0.0.1:8080", src)

    def test_apk_patch_and_package_rename(self):
        manifest = (struct.pack("<H", 24) + "com.robtopx.geometryjump".encode("utf-16le") + b"\x00\x00"
                    + struct.pack("<H", 37) + "com.robtopx.geometryjump.GeometryJump".encode("utf-16le") + b"\x00\x00")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("AndroidManifest.xml", manifest)
            z.writestr("lib/armeabi-v7a/libcocos2dcpp.so", fake_binary(), compress_type=zipfile.ZIP_DEFLATED)
            z.writestr("META-INF/CERT.RSA", b"sig")
            z.writestr("resources.arsc", b"keep", compress_type=zipfile.ZIP_STORED)
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "gd.apk")
            src.write_bytes(buf.getvalue())
            dst, rep = P.patch_file(src, "http://10.0.0.5:8080", package="com.robtopx.geometryjumq")
            with zipfile.ZipFile(dst) as z:
                self.assertNotIn("META-INF/CERT.RSA", z.namelist())
                so = z.read("lib/armeabi-v7a/libcocos2dcpp.so")
                self.assertNotIn(b"boomlings", so)
                self.assertEqual(z.getinfo("resources.arsc").compress_type, zipfile.ZIP_STORED)
                m = z.read("AndroidManifest.xml")
                self.assertIn("com.robtopx.geometryjumq".encode("utf-16le"), m)
                # only the exact package entry changed, the class-name entry is untouched
                self.assertIn("com.robtopx.geometryjump.GeometryJump".encode("utf-16le"), m)
            self.assertTrue(any("package" in w for _, w, _ in rep.entries))
            with self.assertRaises(P.PatchError):
                P.patch_file(src, "http://10.0.0.5:8080", Path(d, "x.apk"), package="short.name")

    def test_ipa_main_binary_patched(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Payload/GeometryJump.app/GeometryJump", fake_macho())
            z.writestr("Payload/GeometryJump.app/Info.plist",
                       b'<?xml version="1.0"?><plist><dict>'
                       b'<key>CFBundleIdentifier</key><string>com.robtop.geometryjump</string>'
                       b'</dict></plist>')
            z.writestr("Payload/GeometryJump.app/_CodeSignature/CodeResources", b"x")
            z.writestr("Payload/GeometryJump.app/Frameworks/SomeLib.framework/SomeLib", fake_macho())
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "gd.ipa")
            src.write_bytes(buf.getvalue())
            # also test bundle-id rename
            # same length as com.robtop.geometryjump (23 chars)
            new_bid = "com.example.gdpsxxxxxxx"
            self.assertEqual(len(new_bid), 23)
            dst, rep = P.patch_file(src, "http://gd.example.io", package=new_bid)
            with zipfile.ZipFile(dst) as z:
                self.assertNotIn(b"boomlings", z.read("Payload/GeometryJump.app/GeometryJump"))
                self.assertNotIn(b"boomlings", z.read("Payload/GeometryJump.app/Frameworks/SomeLib.framework/SomeLib"))
                self.assertNotIn("Payload/GeometryJump.app/_CodeSignature/CodeResources", z.namelist())
                plist = z.read("Payload/GeometryJump.app/Info.plist")
                self.assertIn(new_bid.encode(), plist)
                self.assertNotIn(b"com.robtop.geometryjump", plist)
            self.assertTrue(any("bundle-id" in w for _, w, _ in rep.entries))

    def test_ipa_macho_magic_fallback(self):
        """Binary that doesn't match the path heuristics but has Mach-O magic still gets patched."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("Payload/Weird.app/bin/hidden", fake_macho())
        with tempfile.TemporaryDirectory() as d:
            src = Path(d, "weird.ipa")
            src.write_bytes(buf.getvalue())
            dst, rep = P.patch_file(src, "http://10.0.0.1:8080")
            with zipfile.ZipFile(dst) as z:
                self.assertNotIn(b"boomlings", z.read("Payload/Weird.app/bin/hidden"))
            self.assertTrue(any("Mach-O" in n for n in rep.notes))


if __name__ == "__main__":
    unittest.main()
