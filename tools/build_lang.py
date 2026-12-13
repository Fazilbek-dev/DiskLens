"""Собирает lang/<код>.json из построчного перевода: python tools/build_lang.py код файл.txt

Строка файла соответствует строке из tools/strings.py, перенос внутри текста записан как \\n.
"""
import json
import os
import re
import sys

from strings import ROOT, collect


def check(source, text):
    """Подстановки и команды в переводе должны остаться теми же."""
    def fixed(t):
        return sorted(re.findall(r"\{\w+\}", t)), t.count("\n")
    return fixed(source) == fixed(text) and bool(text.strip())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    code, path = sys.argv[1:]
    source = collect()
    with open(path, encoding="utf-8") as f:
        lines = [x.replace("\\n", "\n") for x in f.read().rstrip("\n").split("\n")]
    if len(lines) != len(source):
        sys.exit(f"{code}: строк {len(lines)}, а нужно {len(source)}")
    bad = [(i, s, t) for i, (s, t) in enumerate(zip(source, lines)) if not check(s, t)]
    for i, s, t in bad:
        print(i, repr(s), "->", repr(t))
    if bad:
        sys.exit(f"{code}: ошибок {len(bad)}")
    with open(os.path.join(ROOT, "lang", code + ".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(dict(zip(source, lines)), f, ensure_ascii=False, indent=1)
    print(code, "готово,", len(lines))
