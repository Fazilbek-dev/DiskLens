"""Тесты логики: python -m unittest -v"""
import os
import subprocess
import tempfile
import time
import unittest

import core

MB = 1024 * 1024


def make(path, size, age_days=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"x" * size)
    if age_days:
        t = time.time() - age_days * 86400
        os.utime(path, (t, t))


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def p(self, *parts):
        return os.path.join(self.root, *parts)

    def test_sizes_add_up_the_tree(self):
        make(self.p("a", "b", "one.bin"), 2 * MB)
        make(self.p("a", "two.bin"), 1 * MB)
        res = core.Scanner(self.root).run()
        a = res.find(self.p("a"))
        self.assertEqual(a.size, 3 * MB)
        self.assertEqual(a.files, 2)
        self.assertEqual(res.root.size, 3 * MB)

    def test_junction_is_not_followed(self):
        make(self.p("real", "one.bin"), 2 * MB)
        subprocess.run(["cmd", "/c", "mklink", "/J", self.p("link"), self.p("real")],
                       check=True, capture_output=True)
        res = core.Scanner(self.root).run()
        self.assertEqual(res.root.size, 2 * MB)

    def test_hardlink_counted_once(self):
        make(self.p("x", "one.bin"), 2 * MB)
        os.makedirs(self.p("y"))
        os.link(self.p("x", "one.bin"), self.p("y", "two.bin"))
        res = core.Scanner(self.root).run()
        self.assertEqual(res.root.size, 2 * MB)
        self.assertEqual(res.find(self.p("x")).size, 2 * MB)

    def test_sparse_file_counts_allocated_bytes(self):
        path = self.p("s.bin")
        make(path, 1)
        subprocess.run(["fsutil", "sparse", "setflag", path], check=True, capture_output=True)
        with open(path, "r+b") as f:
            f.truncate(200 * MB)
        res = core.Scanner(self.root).run()
        self.assertLess(res.root.size, 2 * MB)

    def test_cancel_returns_none(self):
        make(self.p("a", "one.bin"), 10)
        s = core.Scanner(self.root)
        s.cancel()
        self.assertIsNone(s.run())

    def test_snapshot_shows_what_grew(self):
        make(self.p("cache", "one.bin"), 20 * MB)
        make(self.p("stable", "s.bin"), 20 * MB)
        first = core.Scanner(self.root).run()
        snaps = self.p("snaps")
        path = core.save_snapshot(first, snaps)
        old = core.load_snapshot(path)
        make(self.p("cache", "two.bin"), 60 * MB)
        second = core.Scanner(self.root).run()
        items = core.growth_since(second, old, min_item=15 * MB)
        self.assertEqual([i.node.name for i in items], ["cache"])
        self.assertEqual(items[0].size, 60 * MB)

    def test_growth_visible_when_parent_shrank(self):
        make(self.p("p", "old", "o.bin"), 80 * MB)
        make(self.p("p", "new", "n.bin"), 12 * MB)
        old = core.load_snapshot(core.save_snapshot(core.Scanner(self.root).run(), self.p("snaps")))
        os.remove(self.p("p", "old", "o.bin"))
        make(self.p("p", "new", "n2.bin"), 40 * MB)
        items = core.growth_since(core.Scanner(self.root).run(), old, min_item=15 * MB)
        self.assertEqual([(i.node.name, i.size) for i in items], [("new", 40 * MB)])


def tree(spec, parent=None, name="C:\\"):
    """spec: dict -> папка, int -> файл."""
    res = core.Result(name)
    def build(node, sub):
        for k, v in sub.items():
            if isinstance(v, dict):
                build(res.add(node, k), v)
            else:
                node.add_file(k, v, 0, 0, 0)
    build(res.root, spec)
    res.finalize()
    return res


class RulesTests(unittest.TestCase):
    def test_known_folders(self):
        res = tree({"Users": {"me": {"AppData": {"Local": {"Temp": {"a": 1}}},
                                     "proj": {"package.json": 1, "node_modules": {"b": 1}}}}})
        self.assertEqual(res.find("C:\\Users\\me\\AppData\\Local\\Temp").rule.verdict, "safe")
        self.assertIsNotNone(res.find("C:\\Users\\me\\proj\\node_modules").rule)
        self.assertIsNone(res.find("C:\\Users\\me\\proj").rule)

    def test_node_modules_of_installed_programs_is_not_safe(self):
        app = {"package.json": 1, "node_modules": {"b": 1}}
        res = tree({"Program Files": {"App": {"resources": {"app": app}}},
                    "NodeJS": {"node.exe": 1, "node_modules": {"npm": {"b": 1}}},
                    "Tool": {"tool.exe": 1, "resources": {"app": app}},
                    "Users": {"me": {"AppData": {"Local": {"X": {"app": app}}}, ".ext": app}}})
        for p in ("Program Files\\App\\resources\\app", "NodeJS", "Tool\\resources\\app",
                  "Users\\me\\AppData\\Local\\X\\app", "Users\\me\\.ext"):
            self.assertIsNone(res.find("C:\\" + p + "\\node_modules").rule, p)

    def test_only_cache_subfolder_is_safe(self):
        res = tree({"Users": {"me": {"AppData": {"Local": {"Unity": {"cache": {"a": 1}, "licenses": {"a": 1}}}}}}})
        self.assertEqual(res.find("C:\\Users\\me\\AppData\\Local\\Unity\\cache").rule.verdict, "safe")
        self.assertNotEqual(res.find("C:\\Users\\me\\AppData\\Local\\Unity").rule.verdict, "safe")

    def test_anchored_rule_does_not_match_elsewhere(self):
        res = tree({"backup": {"Windows": {"a": 1}}})
        self.assertIsNone(res.find("C:\\backup\\Windows").rule)

    def test_windows_is_never_marked_safe(self):
        res = tree({"Windows": {"WinSxS": {"a": 1}, "System32": {"a": 1}, "Installer": {"a": 1}}})
        for p in ("C:\\Windows", "C:\\Windows\\WinSxS", "C:\\Windows\\Installer"):
            self.assertEqual(res.find(p).rule.verdict, "system")


class BreakdownTests(unittest.TestCase):
    def test_unity_project_with_library_cache(self):
        res = tree({"Git": {"Game": {".git": {"p": 400 * MB}, "Assets": {"a": 300 * MB}, "ProjectSettings": {"s": 1},
                                     "Library": {"Bee": {"x": 900 * MB}}}}})
        items = {i.path: i for i in core.breakdown(res, min_item=100 * MB, split_over=200 * MB)}
        self.assertEqual(items["C:\\Git\\Game\\Library"].size, 900 * MB)
        self.assertEqual(items["C:\\Git\\Game\\Library"].info[1], "safe")
        self.assertNotEqual(items["C:\\Git\\Game\\.git"].info[1], "safe")
        self.assertEqual(items["C:\\Git\\Game"].size, 300 * MB + 1)
        self.assertIn("Проект", items["C:\\Git\\Game"].info[0])

    def test_braces_in_folder_name(self):
        res = tree({"ProgramData": {"{GUID-1}": {"a": 500 * MB}}})
        self.assertIn("{GUID-1}", core.breakdown(res, min_item=MB)[0].info[0])

    def test_home_dot_folder_is_one_item(self):
        res = tree({"Users": {"me": {".tool": {"a": {"f": 6000 * MB}, "b": {"f": 6000 * MB}}}}})
        items = core.breakdown(res, min_item=100 * MB, split_over=2000 * MB)
        self.assertEqual([i.path for i in items], ["C:\\Users\\me\\.tool"])

    def test_items_do_not_overlap_and_sum_to_total(self):
        res = tree({
            "hiberfil.sys": 900 * MB,
            "Windows": {"System32": {"a": 800 * MB}, "WinSxS": {"b": 700 * MB}},
            "Games": {"Foo": {"foo.exe": 1, "data": {"d": 5000 * MB}}},
            "Users": {"me": {"code": {"package.json": 1, "node_modules": {"m": 600 * MB}, "src": {"s": 500 * MB}}}},
        })
        items = core.breakdown(res, min_item=100 * MB, split_over=2000 * MB)
        by = {i.path: i.size for i in items}
        self.assertEqual(by["C:\\hiberfil.sys"], 900 * MB)
        self.assertEqual(by["C:\\Windows\\WinSxS"], 700 * MB)
        self.assertEqual(by["C:\\Windows"], 800 * MB)
        self.assertEqual(by["C:\\Games\\Foo"], 5000 * MB + 1)
        self.assertEqual(by["C:\\Users\\me\\code\\node_modules"], 600 * MB)
        self.assertEqual(by["C:\\Users\\me\\code"], 500 * MB + 1)
        self.assertEqual(sum(by.values()), res.root.size)
        self.assertEqual(items, sorted(items, key=lambda i: -i.size))


class PersonalRulesTests(unittest.TestCase):
    def test_saves_are_yours_but_game_cache_is_safe(self):
        res = tree({"Users": {"me": {"AppData": {"Local": {"Larian Studios": {"Baldur's Gate 3": {
            "PlayerProfiles": {"a": 1}, "LevelCache": {"b": 1}}}}}}}})
        base = "C:\\Users\\me\\AppData\\Local\\Larian Studios\\Baldur's Gate 3\\"
        self.assertEqual(res.find(base + "PlayerProfiles").rule.verdict, "yours")
        self.assertEqual(res.find(base + "LevelCache").rule.verdict, "safe")

    def test_ai_history_is_never_safe(self):
        res = tree({"Users": {"me": {".codex": {"sessions": {"a": 1}}, ".claude": {"projects": {"a": 1}}}}})
        for p in (".codex\\sessions", ".claude\\projects"):
            self.assertEqual(res.find("C:\\Users\\me\\" + p).rule.verdict, "careful")


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.res = tree({
            "pagefile.sys": 16 * core.GB, "hiberfil.sys": 12 * core.GB,
            "Users": {"me": {
                ".codex": {"sessions": {"old": 3 * core.GB}},
                "Documents": {"mine": 9 * core.GB},
                "AppData": {"Local": {"Temp": {"t": 2 * core.GB},
                                      "A": {"GPUCache": {"x": 300 * MB}}, "B": {"GPUCache": {"x": 200 * MB}}}}}},
        })
        self.res.find("C:\\Users\\me\\.codex\\sessions").r30 = core.GB
        self.plan = core.cleanup_plan(self.res)
        self.by = {s.title: s for s in self.plan}

    def find(self, text):
        return next(s for s in self.plan if text in s.title)

    def test_same_caches_merged(self):
        s = self.find("Кэш графики")
        self.assertEqual((s.gain, len(s.paths)), (500 * MB, 2))
        self.assertEqual(s.sizes, [300 * MB, 200 * MB])

    def test_pagefile_keeps_reserve_and_history_keeps_last_month(self):
        self.assertEqual(self.find("подкачки").gain, 12 * core.GB)
        self.assertEqual(self.find("Codex").gain, 3 * core.GB)
        self.assertIn("перенести", self.find("Codex").title)

    def test_without_second_disk_suggests_old_sessions_only(self):
        step = next(s for s in core.cleanup_plan(self.res, can_move=False) if "Codex" in s.title)
        self.assertEqual(step.gain, 2 * core.GB)

    def test_safe_first_and_own_files_never_listed(self):
        self.assertEqual([s.verdict for s in self.plan], sorted((s.verdict for s in self.plan), reverse=True))
        self.assertFalse([s for s in self.plan if any("Documents" in p for p in s.paths)])


class HistoryTests(unittest.TestCase):
    def test_changes_between_scans_newest_first(self):
        with tempfile.TemporaryDirectory() as d:
            for n, used in enumerate((100, 150, 130)):
                res = tree({"a": MB})
                res.time, res.used = 1_700_000_000 + n * 86400, used * core.GB
                core.save_snapshot(res, d)
            with open(os.path.join(d, "C_20990101-000000.json.gz"), "wb") as f:
                f.write(b"broken")
            h = core.history("C:\\", d)
        self.assertEqual([(x.used // core.GB, x.change // core.GB) for x in h], [(130, -20), (150, 50), (100, 0)])


class FolderTests(unittest.TestCase):
    def test_snapshots_of_different_folders_do_not_mix(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "project-a-long-long-name-1"), os.path.join(d, "project-a-long-long-name-2")
            make(os.path.join(a, "x"), MB)
            make(os.path.join(b, "x"), MB)
            core.save_snapshot(core.Scanner(a).run(), os.path.join(d, "s"))
            self.assertEqual(len(core.history(a, os.path.join(d, "s"))), 1)
            self.assertEqual(core.history(a, os.path.join(d, "s"))[0].used, MB)
            self.assertEqual(core.history(b, os.path.join(d, "s")), [])
            self.assertEqual(core.history("C:\\", os.path.join(d, "s")), [])

    def test_rules_work_inside_chosen_folder(self):
        res = core.Result("C:\\Users\\me\\AppData\\Local")
        res.add(res.root, "Temp").add_file("a", MB, 0, 0, 0)
        res.finalize()
        self.assertEqual(res.root.children[0].rule.verdict, "safe")

    def test_drives(self):
        self.assertIn("C:\\", [d[0] for d in core.drives()])
        self.assertNotIn("C:\\", [d[0] for d in core.move_targets("C:\\x")])
        self.assertEqual(core.running({"нет-такой.exe"}), [])


class ShortcutTests(unittest.TestCase):
    def test_shortcut_points_to_app(self):
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "папка с пробелом", "app.pyw")
            make(target, 1)
            link = core.create_shortcut(target, "DiskLens", folder=d)
            self.assertTrue(os.path.isfile(link))
            with open(link, "rb") as f:
                self.assertIn("app.pyw".encode("utf-16-le"), f.read())


class MemoryTests(unittest.TestCase):
    def test_processes_grouped(self):
        procs = core.processes()
        self.assertTrue(any(p.name.lower().startswith("python") and p.private > MB for p in procs))
        self.assertEqual(len({p.name.lower() for p in procs}), len(procs))
        m = core.memory_status()
        self.assertTrue(0 < m.used < m.total)


class FormatTests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(core.fmt(0), "0 Б")
        self.assertEqual(core.fmt(1536 * MB), "1,5 ГБ")
        self.assertEqual(core.fmt(20 * MB), "20 МБ")


if __name__ == "__main__":
    unittest.main()
