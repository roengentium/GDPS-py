"""Tests for GMD / GMD2 parsing and level import."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
import zipfile

from gdps import gmd, logic
from gdps.db import connect, init_db


CLASSIC_GMD = b"""<?xml version="1.0"?>
<plist><dict>
<k>k2</k><s>Stereo Madness Remix</s>
<k>k3</k><s>QSByZW1peA==</s>
<k>k4</k><s>H4sIAAAAAAAAA0u0M8coNjI0sDQ0AACs2QYqCwAAAA==</s>
<k>k5</k><s>CoolCreator</s>
<k>k8</k><i>1</i>
<k>k45</k><i>550001</i>
<k>k46</k><i>1337</i>
<k>k37</k><i>3</i>
</dict></plist>"""

STD_GMD = b"""<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
  <key>k2</key><string>Standard Plist Level</string>
  <key>k4</key><string>H4sIAAAAAAAAA0u0M8coNjI0sDQ0AACs2QYqCwAAAA==</string>
  <key>k45</key><integer>42</integer>
  <key>k46</key><integer>10</integer>
</dict></plist>"""


class TestGmdParse(unittest.TestCase):
    def test_classic(self):
        r = gmd.parse_gmd_bytes(CLASSIC_GMD)
        self.assertEqual(r["name"], "Stereo Madness Remix")
        self.assertEqual(r["description"], "A remix")
        self.assertEqual(r["song_id"], 550001)
        self.assertEqual(r["audio_track"], 1)
        self.assertEqual(r["objects"], 1337)
        self.assertEqual(r["coins"], 3)
        self.assertTrue(len(r["level_string"]) > 10)

    def test_standard_plist(self):
        r = gmd.parse_gmd_bytes(STD_GMD)
        self.assertEqual(r["name"], "Standard Plist Level")
        self.assertEqual(r["song_id"], 42)

    def test_gmd2(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("level.data", CLASSIC_GMD)
        r = gmd.parse_gmd2_bytes(buf.getvalue())
        self.assertEqual(r["name"], "Stereo Madness Remix")
        self.assertEqual(r["objects"], 1337)

    def test_auto_detect(self):
        r = gmd.parse_level_file(CLASSIC_GMD, "x.gmd")
        self.assertEqual(r["name"], "Stereo Madness Remix")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("level.data", CLASSIC_GMD)
        r2 = gmd.parse_level_file(buf.getvalue(), "x.gmd2")
        self.assertEqual(r2["name"], "Stereo Madness Remix")

    def test_missing_k4(self):
        with self.assertRaises(ValueError):
            gmd.parse_gmd_bytes(b"<plist><dict><k>k2</k><s>NoData</s></dict></plist>")


class TestGmdImport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp, "t.db")
        init_db(self.db_path)
        self.db = connect(self.db_path)

    def tearDown(self):
        self.db.close()

    def test_import_guest(self):
        parsed = gmd.parse_gmd_bytes(CLASSIC_GMD)
        lid = logic.import_level_from_gmd(self.db, parsed, account_id=0, username="GMDBot")
        row = self.db.execute("SELECT * FROM levels WHERE id=?", (lid,)).fetchone()
        self.assertEqual(row["name"], "Stereo Madness Remix")
        self.assertEqual(row["song_id"], 550001)
        self.assertEqual(row["objects"], 1337)
        user = self.db.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
        self.assertEqual(user["username"], "GMDBot")
        self.assertEqual(user["account_id"], 0)

    def test_import_under_account(self):
        aid = logic.create_account(self.db, "owner", "password1", "", "test")
        self.assertGreater(aid, 0)
        parsed = gmd.parse_gmd_bytes(STD_GMD)
        lid = logic.import_level_from_gmd(self.db, parsed, account_id=aid)
        row = self.db.execute("SELECT * FROM levels WHERE id=?", (lid,)).fetchone()
        user = self.db.execute("SELECT * FROM users WHERE id=?", (row["user_id"],)).fetchone()
        self.assertEqual(user["account_id"], aid)
        self.assertEqual(row["name"], "Standard Plist Level")


if __name__ == "__main__":
    unittest.main()
