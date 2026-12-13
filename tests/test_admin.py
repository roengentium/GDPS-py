import json
import tempfile
import unittest
import urllib.error
import urllib.request

from gdps import logic
from gdps.admin import Admin
from gdps.config import Config
from gdps.db import connect
from gdps.server import GDServer


class AdminTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cfg = Config(cls.tmp.name)
        cfg.update({"port": 0, "admin_port": 0})
        cls.cfg = cfg
        cls.game = GDServer(cfg)
        cls.admin = Admin(cfg, cls.game)
        cls.port = cls.admin.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.game.stop()
        cls.admin.stop()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, token=None, headers=None, raw=None):
        h = {"X-Admin-Token": self.admin.token if token is None else token, **(headers or {})}
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(f"{self.base}/api/{path}", data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def j(self, *a, **k):
        code, body, _ = self.call(*a, **k)
        return code, json.loads(body)

    def test_security(self):
        self.assertEqual(self.j("GET", "state", token="wrong")[0], 403)
        req = urllib.request.Request(f"{self.base}/", headers={"Host": "evil.example.com"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 403)
        page = urllib.request.urlopen(f"{self.base}/").read().decode()
        self.assertIn(self.admin.token, page)
        self.assertNotIn("__TOKEN__", page)

    def test_manage(self):
        self.assertFalse(self.j("GET", "state")[1]["running"])
        code, st = self.j("POST", "server", {"action": "start"})
        self.assertTrue(st["running"])
        self.assertTrue(self.j("GET", "logs?since=0")[1])
        self.assertEqual(self.j("POST", "accounts", {"username": "ab", "password": "x"})[0], 400)
        code, r = self.j("POST", "accounts", {"username": "Admin1", "password": "secret12"})
        self.assertEqual(code, 200)
        aid = r["id"]
        self.assertEqual(self.j("POST", f"accounts/{aid}", {"is_mod": 2})[0], 200)
        accs = self.j("GET", "accounts?q=Admin")[1]
        self.assertEqual(accs[0]["is_mod"], 2)

        db = connect(self.cfg.db_path)
        uid = db.execute("SELECT id FROM users WHERE account_id=?", (aid,)).fetchone()[0]
        db.execute("INSERT INTO levels(user_id,name,level_string,upload_date,update_date) VALUES(?,?,?,?,?)",
                   (uid, "Lvl", "abc", 1, 1))
        lid = db.execute("SELECT MAX(id) FROM levels").fetchone()[0]
        self.assertEqual(self.j("POST", f"levels/{lid}/rate", {"stars": 8, "featured": True})[0], 200)
        row = self.j("GET", "levels?q=Lvl")[1][0]
        self.assertEqual((row["stars"], row["featured"]), (8, 1))
        self.assertEqual(self.j("POST", "daily", {"level_id": lid, "type": 0})[0], 200)
        self.assertEqual(self.j("POST", "daily", {"level_id": 99999, "type": 0})[0], 404)

        code, r = self.j("POST", "songs", {"name": "S", "url": "http://x/y.mp3"})
        self.assertEqual(code, 200)
        self.assertEqual(len(self.j("GET", "songs")[1]), 1)
        self.assertEqual(self.j("POST", "songs", {"name": "S"})[0], 400)
        self.assertEqual(self.j("POST", f"levels/{lid}/delete", {})[0], 200)
        self.assertEqual(self.j("POST", "server", {"action": "stop"})[1]["running"], False)
        self.assertEqual(self.j("POST", "config", {"server_name": "Zed", "port": "9000"})[1]["config"]["port"], 9000)
        self.cfg.update({"port": 0})
        db.close()

    def test_patch_endpoints(self):
        import base64, os
        orig = "http://www.boomlings.com/database"
        data = os.urandom(50) + base64.b64encode(orig.encode()) + os.urandom(10)
        code, body, hdr = self.call("POST", "patch/upload?name=GeometryDash.exe&url=http%3A%2F%2F127.0.0.1%3A8080",
                                    raw=data, headers={"Content-Type": "application/octet-stream"})
        self.assertEqual(code, 200)
        self.assertEqual(len(body), len(data))
        self.assertIn("GeometryDash.gdps.exe", hdr["Content-Disposition"])
        code, body, _ = self.call("POST", "patch/upload?name=a.exe&url=http%3A%2F%2F127.0.0.1", raw=b"nothing here")
        self.assertEqual(code, 400)
        code, r = self.j("POST", "patch", {"path": "/nonexistent.exe", "url": "http://127.0.0.1:8080"})
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
