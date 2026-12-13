"""Тесты переноса папок. Работают только во временной папке."""
import os
import tempfile
import unittest
from unittest import mock

import relocate


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def snapshot(root):
    out = {}
    for base, _, files in os.walk(root):
        for f in files:
            p = os.path.join(base, f)
            out[os.path.relpath(p, root)] = read(p)
    return out


class MoveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.src = os.path.join(t, "home", "sessions")
        self.dst = os.path.join(t, "other", "Moved", "sessions")
        self.db = os.path.join(t, "moved.json")
        write(os.path.join(self.src, "2026", "12", "диалог.jsonl"), b"a" * 3_000_000)
        write(os.path.join(self.src, "index.json"), b"{}")
        os.makedirs(os.path.join(self.src, "empty"))
        self.before = snapshot(self.src)

    def names(self):
        """Всё, что лежит рядом с папками: временных хвостов остаться не должно."""
        return os.listdir(os.path.dirname(self.src)), os.listdir(os.path.dirname(self.dst))

    def move(self, **kw):
        return relocate.move(self.src, self.dst, self.db, **kw)

    def test_move_leaves_working_link(self):
        self.assertEqual(self.move(), "")
        self.assertTrue(os.path.isjunction(self.src))
        self.assertEqual(snapshot(self.dst), self.before)
        self.assertEqual(snapshot(self.src), self.before)
        self.assertTrue(os.path.isdir(os.path.join(self.dst, "empty")))
        write(os.path.join(self.src, "new.txt"), b"1")      # программа пишет по старому пути
        self.assertEqual(read(os.path.join(self.dst, "new.txt")), b"1")
        self.assertEqual(self.names(), (["sessions"], ["sessions"]))
        self.assertEqual([r["src"] for r in relocate.records(self.db)], [self.src])

    def test_modified_time_kept(self):
        f = os.path.join(self.src, "index.json")
        os.utime(f, (1_600_000_000, 1_600_000_000))
        self.move()
        self.assertEqual(os.stat(f).st_mtime, 1_600_000_000)

    def test_move_back(self):
        self.move()
        write(os.path.join(self.src, "new.txt"), b"1")
        self.assertEqual(relocate.move_back(self.src, self.db), "")
        self.assertFalse(os.path.isjunction(self.src))
        self.assertEqual(snapshot(self.src), {**self.before, "new.txt": b"1"})
        self.assertFalse(os.path.exists(self.dst))
        self.assertEqual(relocate.records(self.db), [])
        self.assertEqual(self.names(), (["sessions"], []))

    def test_open_file_stops_move_and_nothing_changes(self):
        with open(os.path.join(self.src, "index.json"), "rb"):
            with self.assertRaises(relocate.MoveError):
                self.move()
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(self.names(), (["sessions"], []))
        self.assertEqual(relocate.records(self.db), [])

    def test_bad_copy_is_detected(self):
        real = relocate.shutil.copy2

        def broken(a, b, **kw):
            real(a, b, **kw)
            if a.endswith("index.json"):
                with open(b, "wb") as f:
                    f.write(b"[]")
        with mock.patch.object(relocate.shutil, "copy2", broken), self.assertRaises(relocate.MoveError):
            self.move()
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(self.names(), (["sessions"], []))

    def test_failed_link_rolls_back(self):
        with mock.patch.object(relocate, "make_link", side_effect=OSError("нет")), \
                self.assertRaises(relocate.MoveError):
            self.move()
        self.assertFalse(os.path.isjunction(self.src))
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(self.names(), (["sessions"], []))
        self.assertEqual(relocate.records(self.db), [])

    def test_failed_return_rolls_back(self):
        self.move()
        real = os.rename

        def broken(a, b):
            if a.endswith(relocate.PARTIAL) and b.endswith("sessions"):
                raise OSError("нет")
            return real(a, b)
        with mock.patch.object(relocate.os, "rename", broken), self.assertRaises(relocate.MoveError):
            relocate.move_back(self.src, self.db)
        self.assertTrue(os.path.isjunction(self.src))
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(len(relocate.records(self.db)), 1)

    def test_file_changed_while_copying_is_not_lost(self):
        f = os.path.join(self.src, "index.json")
        done = []

        def progress(*a):
            if a[0] == "swap" and not done:
                done.append(1)
                write(f, b'{"new": 1}')
                write(os.path.join(self.src, "late.txt"), b"2")
        self.move(progress=progress)
        self.assertEqual(read(os.path.join(self.dst, "index.json")), b'{"new": 1}')
        self.assertEqual(read(os.path.join(self.dst, "late.txt")), b"2")

    def test_cancel(self):
        with self.assertRaises(relocate.Cancelled):
            self.move(cancelled=lambda: True)
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(self.names(), (["sessions"], []))

    def test_links_inside_are_refused(self):
        other = os.path.join(self.tmp.name, "elsewhere")
        write(os.path.join(other, "x"), b"1")
        relocate.make_link(other, os.path.join(self.src, "link"))
        with self.assertRaises(relocate.MoveError):
            self.move()
        self.assertEqual(read(os.path.join(other, "x")), b"1")

    def test_existing_destination_is_refused(self):
        write(os.path.join(self.dst, "mine"), b"1")
        with self.assertRaises(relocate.MoveError):
            self.move()
        self.assertEqual(snapshot(self.dst), {"mine": b"1"})

    def test_no_space(self):
        with mock.patch.object(relocate, "free_space", return_value=1000), self.assertRaises(relocate.MoveError):
            self.move()
        self.assertEqual(snapshot(self.src), self.before)

    def test_interrupted_swap_is_repaired(self):
        relocate._save(self.db, [{"src": self.src, "dst": self.dst, "state": "moving"}])
        os.rename(self.src, self.src + relocate.BACKUP)        # питание пропало в этот момент
        relocate.recover(self.db)
        self.assertEqual(snapshot(self.src), self.before)
        self.assertEqual(relocate.records(self.db), [])


class RefuseTests(unittest.TestCase):
    def test_system_and_profile_folders(self):
        for p in ("C:\\", "C:\\Windows\\Temp", "C:\\Program Files\\X", "C:\\ProgramData\\X", "C:\\Users",
                  "C:\\Users\\me", "C:\\Users\\me\\AppData", "C:\\Users\\me\\AppData\\Local",
                  "C:\\Users\\me\\Desktop", "C:\\Users\\me\\OneDrive\\a", "C:\\$Recycle.Bin\\x",
                  "C:\\Users\\me\\AppData\\Local\\Packages\\App", "C:\\Users\\me\\AppData\\Roaming\\Claude",
                  "C:\\Users\\me\\AppData\\Local\\Temp"):
            self.assertTrue(relocate.why_not(p), p)

    def test_allowed(self):
        for p in ("C:\\Users\\me\\.codex\\sessions", "C:\\Users\\me\\.claude\\projects",
                  "C:\\Users\\me\\.cache\\huggingface", "C:\\Games\\X", "C:\\Users\\me\\Documents\\Big"):
            self.assertEqual(relocate.why_not(p), "", p)

    def test_folder_with_this_program(self):
        self.assertTrue(relocate.why_not(os.path.dirname(os.path.abspath(relocate.__file__))))

    def test_programs_to_close(self):
        self.assertIn("claude.exe", relocate.programs_for("C:\\Users\\me\\.claude\\projects"))
        self.assertIn("codex.exe", relocate.programs_for("C:\\Users\\me\\.codex\\sessions"))
        self.assertEqual(relocate.programs_for("C:\\Games\\X"), ())

    def test_destination_mirrors_source(self):
        self.assertEqual(relocate.destination("C:\\Users\\me\\.codex\\sessions", "D:\\"),
                         "D:\\Moved from C\\Users\\me\\.codex\\sessions")


if __name__ == "__main__":
    unittest.main()
