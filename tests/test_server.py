"""End-to-end protocol tests: a real server on an ephemeral port, driven like a GD client would."""
import base64
import tempfile
import unittest
import urllib.parse
import urllib.request

from gdps import crypto as C
from gdps import logic
from gdps.config import Config
from gdps.db import connect
from gdps.server import GDServer


def post(base, endpoint, **params):
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(urllib.request.Request(f"{base}/{endpoint}", data=data)) as r:
        return r.read().decode()


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cfg = Config(cls.tmp.name)
        cfg.update({"port": 0})
        cls.cfg = cfg
        cls.srv = GDServer(cfg)
        cls.srv.start()
        cls.base = f"http://127.0.0.1:{cls.srv.bound_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()
        cls.tmp.cleanup()

    def auth(self, aid, pw):
        return {"accountID": aid, "gjp2": C.gjp2_of(pw)}

    def test_full_flow(self):
        b = self.base
        # register / login
        self.assertEqual(post(b, "accounts/registerGJAccount.php", userName="Alice", password="hunter22",
                              email="a@example.com"), "1")
        self.assertEqual(post(b, "accounts/registerGJAccount.php", userName="alice", password="hunter22",
                              email="b@example.com"), "-2")
        self.assertEqual(post(b, "accounts/registerGJAccount.php", userName="Bob", password="short", email=""), "-5")
        self.assertEqual(post(b, "accounts/loginGJAccount.php", userName="Alice", password="nope123"), "-1")
        aid, uid = post(b, "accounts/loginGJAccount.php", userName="Alice", password="hunter22").split(",")
        a = self.auth(aid, "hunter22")

        # padded slashes (what the patcher produces) still route
        self.assertEqual(post(b, "//database////accounts///loginGJAccount.php", userName="Alice",
                              password="hunter22"), f"{aid},{uid}")

        # score update + user info
        self.assertEqual(post(b, "updateGJUserScore22.php", userName="Alice", stars=120, demons=3, icon=5,
                              color1=2, color2=4, **a), uid)
        info = post(b, "getGJUserInfo20.php", targetAccountID=aid)
        self.assertIn("1:Alice:2:" + uid, info)
        self.assertIn(":3:120:", info)

        # GJP (2.1 style) auth works too
        gjp = C.b64u_encode(C.xor_cipher("hunter22", "37526"))
        self.assertEqual(post(b, "updateGJUserScore21.php", accountID=aid, gjp=gjp, userName="Alice", stars=130),
                         uid)
        # wrong password is refused
        self.assertEqual(post(b, "updateGJUserScore22.php", accountID=aid, gjp2=C.gjp2_of("bad"), stars=9999), "-1")

        # level upload / download
        lvl = "H4sIAAAAAAAAA" + "A" * 200
        lid = post(b, "uploadGJLevel21.php", levelName="Test:Level|x", levelDesc="aGVsbG8=", levelString=lvl,
                   levelVersion=1, levelLength=2, objects=500, coins=1, songID=0, audioTrack=3, password=1,
                   gameVersion=21, **a)
        self.assertTrue(lid.isdigit(), lid)
        dl = post(b, "downloadGJLevel22.php", levelID=lid, gameVersion=22)
        body, h1, h2 = dl.split("#")
        self.assertIn(f"1:{lid}:2:TestLevelx:3:aGVsbG8=:4:{lvl}:", body)
        self.assertEqual(h1, C.gen_solo(lvl))
        self.assertEqual(len(h2), 40)
        self.assertIn(":27:" + C.level_pass_encode("1"), body)

        # someone else cannot overwrite it
        post(b, "accounts/registerGJAccount.php", userName="Bob", password="password1", email="")
        bid, _ = post(b, "accounts/loginGJAccount.php", userName="Bob", password="password1").split(",")
        self.assertEqual(post(b, "uploadGJLevel21.php", levelID=lid, levelName="hijack", levelString=lvl,
                              **self.auth(bid, "password1")), "-1")

        # browse / search
        lst = post(b, "getGJLevels21.php", type=0, str="Test", page=0, diff="-", len="-")
        entries, creators, songs, pager, h = lst.split("#")
        self.assertIn(f"1:{lid}:2:TestLevelx", entries)
        self.assertIn(f"{uid}:Alice:{aid}", creators)
        self.assertEqual(pager, "1:0:10")
        self.assertEqual(h, C.gen_multi([(int(lid), 0, 0)]))
        self.assertEqual(post(b, "getGJLevels21.php", type=0, str="zzz-nothing"), "-1")
        self.assertIn(f"1:{lid}:", post(b, "getGJLevels21.php", type=0, str=lid))
        self.assertIn(f"1:{lid}:", post(b, "getGJLevels21.php", type=5, str=uid))

        # likes (de-duplicated) + comments
        self.assertEqual(post(b, "likeGJItem211.php", type=1, itemID=lid, like=1, **a), "1")
        self.assertEqual(post(b, "likeGJItem211.php", type=1, itemID=lid, like=1, **a), "-1")
        c64 = base64.urlsafe_b64encode(b"nice level").decode()
        self.assertEqual(post(b, "uploadGJComment21.php", levelID=lid, comment=c64, percent=50, userName="Alice",
                              **a), "1")
        cm = post(b, "getGJComments21.php", levelID=lid, page=0, mode=0)
        self.assertIn(f"2~{c64}~", cm)
        self.assertIn("1~Alice~", cm)
        self.assertTrue(cm.endswith("#1:0:10"))

        # level leaderboard
        sc = post(b, "getGJLevelScores211.php", levelID=lid, percent=77, coins=1, **a)
        self.assertIn(":3:77:6:1:", sc)

        # leaderboards
        top = post(b, "getGJScores20.php", type="top", count=50)
        self.assertTrue(top.startswith("1:Alice:2:" + uid))
        self.assertIn("1:Alice:", post(b, "getGJUsers20.php", str="ali", page=0))

        # moderation: normal accounts cannot rate, mods can
        self.assertEqual(post(b, "rateGJStars211.php", levelID=lid, stars=5, feature=1, **a), "-1")
        db = connect(self.cfg.db_path)
        db.execute("UPDATE accounts SET is_mod=2 WHERE id=?", (aid,))
        self.assertEqual(post(b, "requestUserAccess.php", **a), "2")
        self.assertEqual(post(b, "rateGJStars211.php", levelID=lid, stars=5, feature=1, **a), "1")
        row = db.execute("SELECT * FROM levels WHERE id=?", (lid,)).fetchone()
        self.assertEqual((row["stars"], row["difficulty"], row["featured"]), (5, 30, 1))
        self.assertEqual(db.execute("SELECT creator_points FROM users WHERE id=?", (uid,)).fetchone()[0], 2)
        self.assertIn("1:Alice:2:" + uid, post(b, "getGJScores20.php", type="creators"))
        self.assertIn(f"1:{lid}:", post(b, "getGJLevels21.php", type=6))

        # songs
        sid = logic.add_song(db, "Test Song", "http://example.com/a b.mp3", "Artist", 3.2)
        si = post(b, "getGJSongInfo.php", songID=sid)
        self.assertIn("2~|~Test Song~|~", si)
        self.assertIn("http%3A%2F%2Fexample.com%2Fa%20b.mp3", si)
        self.assertEqual(post(b, "getGJSongInfo.php", songID=9999), "-1")

        # daily
        self.assertEqual(post(b, "getGJDailyLevel.php", type=0), "-1")
        self.assertTrue(logic.queue_daily(db, int(lid), 0))
        d = post(b, "getGJDailyLevel.php", type=0)
        did, left = d.split("|")
        self.assertTrue(0 < int(left) <= 86400)
        dd = post(b, "downloadGJLevel22.php", levelID=-1, gameVersion=22)
        self.assertIn(f"1:{lid}:2:TestLevelx", dd)

        # cloud save
        self.assertEqual(post(b, "accounts/backupGJAccountNew.php", saveData="SAVEDATA", **a), "1")
        self.assertEqual(post(b, "accounts/syncGJAccountNew.php", **a), "SAVEDATA;21;30;a;a")

        # delete level
        self.assertEqual(post(b, "deleteGJLevelUser20.php", levelID=lid, **a), "1")
        self.assertEqual(post(b, "downloadGJLevel22.php", levelID=lid), "-1")
        db.close()

    def test_unknown_endpoint_and_stubs(self):
        with self.assertRaises(urllib.error.HTTPError):
            post(self.base, "doesNotExist.php", a=1)
        self.assertIn(post(self.base, "getGJMessages20.php", accountID=1), ("-1", "-2"))
        self.assertEqual(post(self.base, "getAccountURL.php"), self.cfg.get("public_url"))


class CryptoTest(unittest.TestCase):
    def test_hashes_and_xor(self):
        self.assertEqual(C.xor_cipher(C.xor_cipher("abc", 26364), 26364), b"abc")
        self.assertEqual(C.gjp_decode(C.b64u_encode(C.xor_cipher("pw", "37526"))), "pw")
        short = "x" * 10
        import hashlib
        self.assertEqual(C.gen_solo(short), hashlib.sha1((short + C.SALT).encode()).hexdigest())
        long = "".join(chr(97 + i % 26) for i in range(400))
        sample = "".join(long[i * 10] for i in range(40))
        self.assertEqual(C.gen_solo(long), hashlib.sha1((sample + C.SALT).encode()).hexdigest())
        self.assertTrue(C.check_password("secret", C.hash_password("secret")))
        self.assertFalse(C.check_password("secreT", C.hash_password("secret")))
        self.assertEqual(C.time_ago(0, 3 * 86400 + 5), "3 days")


if __name__ == "__main__":
    unittest.main()
