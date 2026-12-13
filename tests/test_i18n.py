"""Каждый язык должен знать все тексты программы, с теми же подстановками."""
import os
import re
import sys
import unittest

import core
import i18n

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from strings import collect  # noqa: E402


class CatalogTests(unittest.TestCase):
    def test_every_language_is_complete(self):
        source = set(collect())
        self.assertGreater(len(source), 400)
        for code in i18n.LANGUAGES:
            if code == "ru":
                continue
            with self.subTest(code):
                table = i18n.load(code)
                self.assertEqual(source - set(table), set(), "нет перевода")
                self.assertEqual(set(table) - source, set(), "лишние строки")
                for text, out in table.items():
                    self.assertTrue(out.strip(), text)
                    self.assertEqual(sorted(re.findall(r"\{\w+\}", text)), sorted(re.findall(r"\{\w+\}", out)), text)
                    for command in re.findall(r"powercfg /h \w+|npm \w+|ollama \w+|docker \w+ \w+|cleanupPeriodDays", text):
                        self.assertIn(command, out, text)


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(i18n.use, "ru")

    def test_numbers_follow_language(self):
        i18n.use("en")
        self.assertEqual(core.fmt(1.5 * core.GB), "1.5 GB")
        i18n.use("de")
        self.assertEqual(core.fmt(1.5 * core.GB), "1,5 GB")

    def test_braces_in_file_names_survive(self):
        i18n.use("en")
        self.assertEqual(i18n.tr("Файл «{name}»", name="{size}.txt"), "File “{size}.txt”")

    def test_file_inside_known_folder_is_described(self):
        i18n.use("en")
        res = core.Result("C:\\")
        res.add(res.add(res.root, "Windows"), "Deep").add_file("big.bin", 50 * core.MB, 0, 0, 0)
        res.finalize()
        deep = res.root.children[0].children[0]
        for info in (core.describe(deep, deep.big[0]), core.describe(deep)):
            self.assertEqual(info[1], "system")
            self.assertIn("Windows (other system files)", info[2])

    def test_system_language_is_supported(self):
        self.assertIn(i18n.system_language(), i18n.LANGUAGES)


if __name__ == "__main__":
    unittest.main()
