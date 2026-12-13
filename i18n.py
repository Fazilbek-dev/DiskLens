"""Языки. Исходные тексты в коде русские, переводы лежат в lang/<код>.json: {русский: перевод}."""
import ctypes
import json
import locale
import os

LANGUAGES = {
    "en": "English", "ru": "Русский", "es": "Español", "pt": "Português", "fr": "Français", "de": "Deutsch",
    "tr": "Türkçe", "uk": "Українська", "uz": "O‘zbekcha", "zh": "简体中文", "ja": "日本語",
}
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lang")
DATES = {"en": "%Y-%m-%d", "zh": "%Y-%m-%d", "ja": "%Y/%m/%d", "es": "%d/%m/%Y", "pt": "%d/%m/%Y", "fr": "%d/%m/%Y"}

current = "ru"
_table = {}


def system_language():
    """Язык Windows, а если такого перевода нет, английский."""
    name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "en")
    code = name.split("_")[0]
    return code if code in LANGUAGES else "en"


def load(code):
    if code == "ru":
        return {}
    with open(os.path.join(FOLDER, code + ".json"), encoding="utf-8") as f:
        return json.load(f)


def use(code):
    global current, _table
    _table, current = load(code), code


def tr(text, /, **values):
    """Перевод. Подстановка через replace: в именах файлов бывают свои фигурные скобки."""
    out = _table.get(text, text)
    for key, value in values.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def mark(text):
    """Помечает текст, который переведут позже, при показе."""
    return text


def decimal(text):
    return text if current in ("en", "zh", "ja") else text.replace(".", ",")


def date_format():
    return DATES.get(current, "%d.%m.%Y")
