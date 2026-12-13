"""Инструмент владельца: ключ выпусков и файлы, по которым программа находит обновление.

python tools/release.py keygen                  создать ключ (один раз), открытая часть пишется в update_key.py
python tools/release.py prepare установщик.exe  update.json, его подпись и описания изменений рядом с установщиком
"""
import hashlib
import json
import os
import sys

from strings import ROOT

import ed25519
import update
import update_key
from i18n import LANGUAGES
from version import VERSION

KEY = os.path.join(os.path.expanduser("~"), ".disklens-release", "release.key")


def notes(version=VERSION):
    """docs/notes/<версия>.json: {код языка: что нового}. Нужны все языки."""
    with open(os.path.join(ROOT, "docs", "notes", version + ".json"), encoding="utf-8") as f:
        texts = json.load(f)
    missing = [code for code in LANGUAGES if not texts.get(code, "").strip()]
    if missing:
        sys.exit(f"Нет описания изменений {version} на языках: {', '.join(missing)}")
    return texts


def keygen():
    os.makedirs(os.path.dirname(KEY), exist_ok=True)
    seed = os.urandom(32)
    with open(KEY, "x", encoding="ascii") as f:     # существующий ключ не перезаписываем
        f.write(seed.hex())
    with open(os.path.join(ROOT, "update_key.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write('"""Открытый ключ выпусков. Закрытый хранится у владельца, см. tools/release.py."""\n\n'
                f'PUBLIC_KEY = bytes.fromhex("{ed25519.public_key(seed).hex()}")\n')
    print(f"Ключ создан: {KEY}\nСделайте его копию: без него нельзя выпустить обновление.")


def prepare(setup):
    with open(setup, "rb") as f:
        data = f.read()
    manifest = json.dumps({"version": VERSION, "file": os.path.basename(setup), "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()}, sort_keys=True).encode()
    with open(KEY, encoding="ascii") as f:
        signature = ed25519.sign(bytes.fromhex(f.read().strip()), manifest)
    update.verify_manifest(manifest, signature, update_key.PUBLIC_KEY)      # та же проверка, что в программе
    out = os.path.dirname(os.path.abspath(setup))
    files = {"update.json": manifest, "update.json.sig": signature}
    files |= {f"release-notes.{code}.md": text.encode("utf-8") for code, text in notes().items()}
    for name, content in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(content)
    print("Готово:", ", ".join(files))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["keygen"]:
        keygen()
    elif len(sys.argv) == 3 and sys.argv[1] == "prepare":
        prepare(sys.argv[2])
    else:
        sys.exit(__doc__)
