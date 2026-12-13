"""Тесты удаления. Настоящие файлы удаляются только во временной папке."""
import os
import tempfile
import time
import unittest
from unittest import mock

import relocate
import remove

ME = "C:\\Users\\me\\"


def write(path, size=10, age_days=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    if age_days:
        t = time.time() - age_days * 86400
        os.utime(path, (t, t))


class RefuseTests(unittest.TestCase):
    def test_forbidden(self):
        for p in ("C:\\", "D:\\", "C:\\Windows", "C:\\Windows\\System32\\x.dll", "C:\\Windows\\WinSxS\\a",
                  "C:\\Windows\\Installer\\a.msi", "C:\\Program Files\\App", "C:\\Program Files (x86)\\App\\a.exe",
                  "C:\\ProgramData\\App", "C:\\ProgramData\\Package Cache\\x", "C:\\pagefile.sys", "C:\\hiberfil.sys",
                  "C:\\Windows.old", "C:\\System Volume Information\\x", "C:\\Users", "C:\\Users\\me",
                  ME + "AppData", ME + "AppData\\Local", ME + "AppData\\Roaming", ME + "AppData\\LocalLow",
                  ME + "Desktop", ME + "Documents", ME + "Downloads", ME + ".codex", ME + ".claude",
                  ME + "AppData\\Local\\Packages\\App", ME + "AppData\\Local\\Microsoft\\Windows",
                  ME + "AppData\\Local\\Programs", ME + "AppData\\Local\\Programs\\App", ME + "NTUSER.DAT", "\\\\server\\share\\x"):
            self.assertTrue(remove.why_not(p), p)

    def test_allowed(self):
        for p in ("D:\\Games\\X", "D:\\Games\\X\\big.pak", "C:\\Windows\\Temp", "C:\\Windows\\MEMORY.DMP",
                  ME + "Downloads\\setup.exe", ME + "Desktop\\old", ME + "AppData\\Local\\Temp",
                  ME + "AppData\\Local\\NVIDIA\\DXCache", ME + "AppData\\Local\\pip\\cache",
                  ME + ".codex\\sessions\\2026\\09", ME + "AppData\\Local\\SomeGame",
                  "C:\\ProgramData\\NVIDIA Corporation\\NVIDIA app\\UpdateFramework\\ota-artifacts", "C:\\$Recycle.Bin"):
            self.assertEqual(remove.why_not(p), "", p)

    def test_program_itself_and_its_data(self):
        here = os.path.dirname(os.path.abspath(remove.__file__))
        for p in (here, os.path.dirname(here), os.path.join(here, "core.py")):
            self.assertTrue(remove.why_not(p), p)
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(remove.why_not(d, protected=[os.path.join(d, "a", "b")]))
            self.assertTrue(remove.why_not(os.path.join(d, "a", "b", "c"), protected=[os.path.join(d, "a", "b")]))
            self.assertEqual(remove.why_not(os.path.join(d, "a", "bb"), protected=[os.path.join(d, "a", "b")]), "")

    def test_dots_do_not_bypass(self):
        self.assertTrue(remove.why_not("D:\\Games\\..\\..\\Windows\\System32"))
        self.assertTrue(remove.why_not("C:/Windows/System32"))
        self.assertTrue(remove.why_not("C:\\Windows\\Temp\\..\\System32"))

    def test_link_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            write(os.path.join(d, "real", "a"))
            relocate.make_link(os.path.join(d, "real"), os.path.join(d, "link"))
            self.assertTrue(remove.why_not(os.path.join(d, "link")))
            self.assertTrue(remove.why_not(os.path.join(d, "link", "a")))


class DeleteTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name

    def p(self, *parts):
        return os.path.join(self.d, *parts)

    def test_folder_with_readonly_file(self):
        write(self.p("x", "deep", "a"), 1000)
        write(self.p("x", "b"), 500)
        write(self.p("keep"), 5)
        os.chmod(self.p("x", "b"), 0o444)
        r = remove.delete([self.p("x")])
        self.assertEqual((r.freed, r.failed), (1500, []))
        self.assertEqual(os.listdir(self.d), ["keep"])

    def test_busy_file_skipped_rest_deleted(self):
        write(self.p("x", "busy"), 10)
        write(self.p("x", "free"), 100)
        with open(self.p("x", "busy"), "rb"):
            r = remove.delete([self.p("x")])
        self.assertEqual(r.freed, 100)
        self.assertEqual(r.failed, [self.p("x", "busy")])
        self.assertEqual(os.listdir(self.p("x")), ["busy"])

    def test_link_inside_removed_but_target_kept(self):
        write(self.p("precious", "a"), 10)
        write(self.p("x", "b"), 10)
        relocate.make_link(self.p("precious"), self.p("x", "link"))
        remove.delete([self.p("x")])
        self.assertTrue(os.path.exists(self.p("precious", "a")))
        self.assertFalse(os.path.exists(self.p("x")))

    def test_cache_folder_itself_stays(self):
        write(self.p("cache", "a", "b"), 10)
        with mock.patch.object(remove, "contents_only", return_value=True):
            remove.delete([self.p("cache")])
        self.assertEqual(os.listdir(self.p("cache")), [])

    def test_fresh_temp_files_stay(self):
        write(self.p("t", "old", "a"), 10, age_days=5)
        write(self.p("t", "new", "b"), 10)
        with mock.patch.object(remove, "contents_only", return_value=True), \
                mock.patch.object(remove, "keep_fresh", return_value=True), \
                mock.patch.object(remove, "_born", lambda st: st.st_mtime):
            r = remove.delete([self.p("t")])
        self.assertEqual(os.listdir(self.p("t")), ["new"])
        self.assertEqual((r.freed, r.fresh), (10, 1))

    def test_forbidden_path_stops_everything_before_start(self):
        write(self.p("x", "a"))
        with self.assertRaises(remove.Refused):
            remove.delete([self.p("x"), "C:\\Windows\\System32"])
        self.assertTrue(os.path.exists(self.p("x", "a")))

    def test_cancel(self):
        write(self.p("x", "a"))
        r = remove.delete([self.p("x")], cancelled=lambda: True)
        self.assertTrue(r.cancelled)
        self.assertTrue(os.path.exists(self.p("x", "a")))

    def test_recycle(self):
        write(self.p("диск и папка", "a"), 10)
        with mock.patch.object(remove, "_shell_delete", return_value=0) as shell, \
                mock.patch.object(remove, "_bin_settings", return_value=(False, None)):
            remove.recycle([self.p("диск и папка")])
        self.assertEqual(shell.call_args[0][0], [self.p("диск и папка")])
        with mock.patch.object(remove, "_shell_delete") as shell, self.assertRaises(remove.Refused):
            remove.recycle(["C:\\Windows"])
        shell.assert_not_called()


    def test_disabled_bin_never_deletes(self):
        write(self.p("x", "a"))
        with mock.patch.object(remove, "_bin_settings", return_value=(True, None)), \
                mock.patch.object(remove, "_shell_delete") as shell, self.assertRaises(remove.Refused):
            remove.recycle([self.p("x")])
        shell.assert_not_called()

    def test_volume_id_format(self):
        self.assertRegex(remove._volume_id("C:\\"), r"^\{[0-9a-f-]{36}\}$")

    def test_bin_settings_read_from_registry(self):
        asked = []

        def fake(hive, key):
            asked.append(key)
            raise OSError
        with mock.patch.object(remove.winreg, "OpenKey", fake):
            self.assertEqual(remove._bin_settings("C:\\"), (False, None))
        self.assertTrue(any(k.endswith("BitBucket\\Volume\\" + remove._volume_id("C:\\")) for k in asked))

    def test_bin_too_small(self):
        with mock.patch.object(remove, "_bin_settings", return_value=(False, 100)):
            self.assertEqual(remove.bin_problem("C:\\x", 50 * 1024 * 1024), "")
            self.assertTrue(remove.bin_problem("C:\\x", 200 * 1024 * 1024))


class RuleTests(unittest.TestCase):
    def test_contents_only(self):
        self.assertTrue(remove.contents_only(ME + "AppData\\Local\\Temp"))
        self.assertTrue(remove.contents_only(ME + "AppData\\Local\\NVIDIA\\DXCache"))
        self.assertFalse(remove.contents_only("D:\\Games\\X"))
        self.assertFalse(remove.contents_only(ME + "AppData\\Local\\Temp\\abc"))
        self.assertTrue(remove.keep_fresh(ME + "AppData\\Local\\Temp"))
        self.assertFalse(remove.keep_fresh(ME + "AppData\\Local\\Temp\\abc"))
        self.assertFalse(remove.keep_fresh(ME + "AppData\\Local\\pip\\cache"))

    def test_nested_selection_collapses(self):
        self.assertEqual(remove.top_level(["D:\\a\\b", "D:\\a", "D:\\ab", "D:\\A\\c"]), ["D:\\a", "D:\\ab"])


if __name__ == "__main__":
    unittest.main()
