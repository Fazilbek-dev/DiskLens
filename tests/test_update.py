"""Тесты обновления. В сеть не ходят: вместо GitHub словарь адресов."""
import ast
import hashlib
import json
import os
import tempfile
import unittest

import ed25519
import update

SEED = b"s" * 32
PUBLIC = ed25519.public_key(SEED)
SETUP = b"installer" * 20000


class FakeHttp:
    def __init__(self, files):
        self.files, self.asked = files, []

    def read(self, url, limit):
        update.check_url(url)
        self.asked.append(url.rsplit("/", 1)[-1])
        data = self.files[url] if url in self.files else None
        if data is None:
            raise FileNotFoundError(url)
        if isinstance(data, Exception):
            raise data
        if len(data) > limit:
            raise update.IntegrityError("large")
        for i in range(0, len(data), 1000):
            yield data[i:i + 1000]


def release(version="0.3.0", seed=SEED, setup=SETUP, **changes):
    fields = {"version": version, "file": f"DiskLens-Setup-{version}.exe", "size": len(SETUP),
              "sha256": hashlib.sha256(SETUP).hexdigest(), **changes}
    data = json.dumps(fields).encode()
    base = f"{update.RELEASES}/download/v{version}/"
    return {update.RELEASES + "/latest/download/update.json": data, base + "update.json.sig": ed25519.sign(seed, data),
            base + f"DiskLens-Setup-{version}.exe": setup, base + "release-notes.en.md": b"new",
            base + "release-notes.de.md": "für dich".encode()}


def check(files, current="0.2.0", language="de"):
    return update.check(current, language, FakeHttp(files), PUBLIC)


class CheckTests(unittest.TestCase):
    def test_new_version_found_with_notes_in_language(self):
        u = check(release())
        self.assertEqual((u.version, u.notes), ("0.3.0", "für dich"))
        self.assertEqual(check(release(), language="ja").notes, "new")

    def test_nothing_newer(self):
        for version in ("0.2.0", "0.1.9", "0.2"):
            self.assertIsNone(check(release(version)))
        self.assertIsNone(check({}))
        self.assertIsNotNone(check(release("0.10.0")))

    def test_foreign_signature_rejected(self):
        with self.assertRaises(update.IntegrityError):
            check(release(seed=b"x" * 32))

    def test_changed_manifest_rejected(self):
        files = release()
        url = update.RELEASES + "/latest/download/update.json"
        files[url] = files[url].replace(b'"size": ', b'"size":  ')
        with self.assertRaises(update.IntegrityError):
            check(files)

    def test_missing_signature_rejected(self):
        files = {k: v for k, v in release().items() if not k.endswith(".sig")}
        with self.assertRaises(update.IntegrityError):
            check(files)

    def test_signed_but_strange_fields_rejected(self):
        for bad in ({"file": "..\\evil.exe"}, {"file": "DiskLens-Setup-9.9.exe"}, {"size": 0}, {"size": True},
                    {"size": 10 ** 10}, {"sha256": "zz"}, {"extra": 1}, {"version": "1.0/../x"}):
            with self.subTest(bad), self.assertRaises(update.IntegrityError):
                check(release(**({"version": "0.3.0"} | bad)))

    def test_notes_failure_is_not_fatal(self):
        files = {k: (update.NetworkError("x") if "notes" in k else v) for k, v in release().items()}
        self.assertEqual(check(files).notes, "")


class ScheduleTests(unittest.TestCase):
    def test_once_a_day_and_only_if_enabled(self):
        now = 1_700_000_000
        self.assertTrue(update.due(True, None, now))
        self.assertTrue(update.due(True, now - update.DAY, now))
        self.assertFalse(update.due(True, now - update.DAY + 60, now))
        self.assertTrue(update.due(True, now + 5000, now), "часы перевели назад")
        for off in (False, None, "yes", 1):
            self.assertFalse(update.due(off, 0, now))
        self.assertTrue(update.due(True, "испорчено", now))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = os.path.join(t.name, "update")

    def get(self, files, **kw):
        return update.download(check(files), self.folder, http_=FakeHttp(files), **kw)

    def test_good_file(self):
        seen = []
        path = self.get(release(), progress=lambda *a: seen.append(a))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), SETUP)
        self.assertEqual(seen[-1], (len(SETUP), len(SETUP)))

    def test_wrong_or_short_file_is_removed(self):
        for setup in (SETUP[:-1] + b"!", SETUP[:-500]):
            with self.assertRaises(update.IntegrityError):
                self.get(release(setup=setup))
            self.assertEqual(os.listdir(self.folder), [])

    def test_cancel(self):
        with self.assertRaises(update.Cancelled):
            self.get(release(), cancelled=lambda: True)
        self.assertEqual(os.listdir(self.folder), [])


class NetworkTests(unittest.TestCase):
    def test_only_github(self):
        for url in ("https://github.com/x", "https://release-assets.githubusercontent.com/x"):
            update.check_url(url)
        for url in ("http://github.com/x", "https://github.com.evil.com/x", "https://evilgithubusercontent.com/x",
                    "https://github.com@evil.com/x", "https://github.com:8443/x", "file:///c:/x", "https://api.github.com/"):
            with self.subTest(url), self.assertRaises(update.NetworkError):
                update.check_url(url)

    def test_no_other_module_uses_network(self):
        root = os.path.dirname(os.path.abspath(update.__file__))
        for name in os.listdir(root):
            if name.endswith((".py", ".pyw")) and name != "update.py":
                with open(os.path.join(root, name), encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                used = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
                used |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
                self.assertFalse(used & {"socket", "urllib", "http", "ssl", "requests", "ftplib"}, name)


if __name__ == "__main__":
    unittest.main()
