"""Собирает все переводимые тексты программы: python tools/strings.py печатает их в JSON."""
import ast
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import rules  # noqa: E402


def collect():
    found = []
    for name in ("app.pyw", "core.py", "relocate.py", "remove.py", "update.py"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("tr", "mark") \
                    and isinstance(n.args[0], ast.Constant):
                found.append(n.args[0].value)
    return list(dict.fromkeys(t for t in found + list(rules.texts()) if t))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(collect(), ensure_ascii=False, indent=1))
