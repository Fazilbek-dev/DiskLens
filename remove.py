"""Удаление выбранного: в корзину или насовсем. Системное, чужое и перенесённое удалить не даёт."""
import ctypes
import os
import stat
import sys
import time
import winreg
from collections import namedtuple
from ctypes import wintypes

import relocate
import rules
from i18n import tr

DAY = 86400
HERE = os.path.dirname(os.path.abspath(__file__))
KNOWN = ("desktop", "documents", "downloads", "pictures", "videos", "music", "onedrive")

Outcome = namedtuple("Outcome", "freed failed fresh cancelled")


class Refused(Exception):
    pass


# ---------- что можно удалять ----------

def _segs(path):
    return tuple(s for s in os.path.splitdrive(path)[1].lower().split("\\") if s)


def _rule_above(segs):
    """Ближайшее правило справочника для самого пути или папки над ним."""
    for n in range(len(segs), 0, -1):
        rule = rules.match(segs[:n])
        if rule:
            return rule
    return None


def _inside(path, folder):
    path, folder = os.path.normcase(path), os.path.normcase(folder).rstrip("\\")
    return path == folder or path.startswith(folder + "\\")


def why_not(path, protected=()):
    """Пустая строка, если удалять можно, иначе причина. protected: пути, которые нельзя задеть."""
    path = os.path.abspath(path)
    drive, s = os.path.splitdrive(path)[0], _segs(path)
    if len(drive) != 2 or not s:
        return tr("Целый диск или сетевую папку здесь удалить нельзя.")
    n = path
    while len(n) > 3:
        if os.path.isjunction(n) or os.path.islink(n):
            return tr("Это ссылка на папку в другом месте. Если вы её переносили, сначала верните на место.")
        n = os.path.dirname(n)
    for keep in (HERE, sys.prefix, sys.base_prefix):
        if _inside(keep, path) or _inside(path, keep):
            return tr("Здесь лежит сама эта программа или Python, на котором она работает.")
    for keep in protected:
        if _inside(keep, path) or _inside(path, keep):
            return tr("Здесь данные, которыми пользуется DiskLens: его история или перенесённые папки.")
    if s == ("$recycle.bin",):
        return ""
    rule = _rule_above(s)
    if rule and rule.verdict == "safe":
        return ""
    if s[0] in ("program files", "program files (x86)"):
        return tr("Программы удаляйте через Параметры → Приложения, иначе останутся хвосты.")
    if s[0].startswith("$") or s[0] in ("windows", "windows.old", "programdata", "recovery", "boot", "efi",
                                        "system volume information") or (len(s) == 1 and s[0].endswith(".sys")) \
            or (rule and rule.verdict == "system"):
        return tr("Это часть Windows или установленных программ. Вручную удалять нельзя, смотрите подсказку к строке.")
    if s[0] == "users":
        if len(s) <= 2 or (len(s) == 3 and (s[2] in KNOWN or s[2].startswith("ntuser"))):
            return tr("Эту папку целиком удалять нельзя. Откройте её и выберите лишнее внутри.")
        if len(s) == 3 and s[2] in relocate.PROGRAMS:
            return tr("Здесь ключи входа и настройки. Выберите историю или картинки внутри.")
        if s[2] == "appdata" and (len(s) <= 4 or s[4] in ("packages", "microsoft", "programs")):
            return tr("Здесь данные Windows и многих программ сразу. Выберите конкретную папку внутри или удалите " \
                   "программу через Параметры → Приложения.")
    return ""


def contents_only(path):
    """Сами папки кэшей программы ждут на месте, поэтому чистим только содержимое."""
    rule = rules.match(_segs(os.path.abspath(path)))
    return bool(rule and rule.verdict == "safe")


def keep_fresh(path):
    """При чистке всей папки Temp файлы моложе суток оставляем: они могут быть нужны работающим программам."""
    s = _segs(os.path.abspath(path))
    return s == ("windows", "temp") or (s[:1] == ("users",) and s[2:] == ("appdata", "local", "temp"))


def top_level(paths):
    """Убирает то, что и так лежит внутри другой выбранной папки."""
    out = []
    for p in sorted({os.path.abspath(p) for p in paths}, key=len):
        if not any(_inside(p, o) for o in out):
            out.append(p)
    return sorted(out, key=str.lower)


def _check(paths, protected):
    paths = top_level(paths)
    for p in paths:
        reason = why_not(p, protected)
        if reason:
            raise Refused(f"{p}\n{reason}")
    return paths


# ---------- насовсем ----------

def _born(st):
    return max(st.st_mtime, getattr(st, "st_birthtime", 0))


def delete(paths, protected=(), progress=lambda freed, name: None, cancelled=lambda: False):
    """Удаляет насовсем. Занятые файлы пропускает. По ссылкам внутрь чужих папок не ходит."""
    paths = _check(paths, protected)            # сначала проверяем всё, потом удаляем
    freed, failed, fresh, stopped = 0, [], 0, False
    now = time.time()

    def unlink(lp):
        try:
            os.unlink(lp)
        except PermissionError:
            os.chmod(lp, stat.S_IWRITE)         # «только чтение»
            os.unlink(lp)

    def file(path, st, young):
        nonlocal freed, fresh
        if young and now - _born(st) < DAY:
            fresh += 1
            return
        try:
            unlink(relocate._lp(path))
            freed += st.st_size
        except FileNotFoundError:
            pass
        except OSError:
            failed.append(path)
        progress(freed, path)

    def folder(path, young, itself):
        nonlocal stopped
        try:
            with os.scandir(relocate._lp(path)) as it:
                entries = list(it)
        except FileNotFoundError:
            return
        except OSError:
            failed.append(path)
            return
        for e in entries:
            if stopped or cancelled():
                stopped = True
                return
            p = os.path.join(path, e.name)
            try:
                st = e.stat(follow_symlinks=False)
                if e.is_junction() or (e.is_symlink() and st.st_file_attributes & stat.FILE_ATTRIBUTE_DIRECTORY):
                    os.rmdir(relocate._lp(p))   # только ссылка, не то, куда она ведёт
                elif e.is_dir(follow_symlinks=False):
                    folder(p, young, True)
                else:
                    file(p, st, young)
            except FileNotFoundError:
                pass
            except OSError:
                failed.append(p)
        if itself:
            try:
                os.rmdir(relocate._lp(path))
            except OSError:
                pass                            # внутри остались занятые или свежие файлы

    for path in paths:
        if stopped or cancelled():
            stopped = True
            break
        if _segs(path) == ("$recycle.bin",):
            freed += empty_bin(os.path.splitdrive(path)[0] + "\\")
        elif os.path.isdir(relocate._lp(path)):
            folder(path, keep_fresh(path), not contents_only(path))
        elif os.path.lexists(relocate._lp(path)):
            file(path, os.lstat(relocate._lp(path)), keep_fresh(path))
    return Outcome(freed, failed, fresh, stopped)


# ---------- корзина ----------

class _FileOp(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("src", ctypes.c_void_p),
                ("dst", ctypes.c_void_p), ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
                ("maps", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


class _BinInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("bytes", ctypes.c_longlong), ("items", ctypes.c_longlong)]


def _shell_delete(paths, hwnd=None):
    # ALLOWUNDO - в корзину, NOCONFIRMATION - уже спросили сами,
    # WANTNUKEWARNING - если в корзину не влезает, Windows предупредит, а не сотрёт молча
    buf = ctypes.create_unicode_buffer("\0".join(paths) + "\0")
    op = _FileOp(hwnd=hwnd, func=3, src=ctypes.cast(buf, ctypes.c_void_p), flags=0x40 | 0x10 | 0x4000)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return code or (1223 if op.aborted else 0)


def _volume_id(root):
    """C:\\ -> {e4754f51-...}: под таким именем Windows хранит настройки корзины диска."""
    name = ctypes.create_unicode_buffer(80)
    ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(root, name, 80)
    return name.value[name.value.find("{"):].rstrip("\\")


def _bin_settings(root):
    """(удалять мимо корзины, размер корзины в МБ или None) для диска из настроек Windows."""
    base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket"

    def value(hive, key, name):
        try:
            with winreg.OpenKey(hive, key) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            return None
    user = winreg.HKEY_CURRENT_USER
    own = base + "\\Volume\\" + _volume_id(root)
    policy = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
    nuke = value(user, own, "NukeOnDelete") or value(user, policy, "NoRecycleFiles") \
        or value(winreg.HKEY_LOCAL_MACHINE, policy, "NoRecycleFiles") \
        or (value(user, base, "UseGlobalSettings") and value(user, base, "NukeOnDelete"))
    return bool(nuke), value(user, own, "MaxCapacity")


def bin_problem(path, size=0):
    """Почему на этом диске корзина не спасёт. Иначе Windows молча сотрёт файлы насовсем."""
    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    if ctypes.windll.kernel32.GetDriveTypeW(root) != 3:
        return tr("На диске {drive} корзины нет: это съёмный диск.", drive=root[:2])
    nuke, limit = _bin_settings(root)
    if nuke:
        return tr("Корзина для диска {drive} отключена в Windows. Включить: правый клик по корзине → Свойства.", drive=root[:2])
    if limit and size > limit * 1024 * 1024:
        return tr("В корзину диска {drive} столько не поместится.", drive=root[:2])
    return ""


def recycle(paths, protected=(), hwnd=None):
    """Отправляет в корзину средствами Windows. Возвращает то, что осталось на месте."""
    paths = _check(paths, protected)
    for p in paths:
        problem = bin_problem(p)
        if problem:
            raise Refused(problem)
    todo = []
    for p in paths:
        if _segs(p) == ("$recycle.bin",):
            raise Refused(tr("Корзину можно только очистить: выберите «Удалить насовсем»."))
        todo += [os.path.join(p, n) for n in os.listdir(p)] if os.path.isdir(p) and contents_only(p) else [p]
    if any(len(p) > 259 for p in todo):
        raise Refused(tr("Слишком длинный путь для корзины. Такое можно удалить только насовсем."))
    if todo:
        _shell_delete(todo, hwnd)
    return [p for p in todo if os.path.lexists(p)]


def bin_size(root=None):
    info = _BinInfo(size=ctypes.sizeof(_BinInfo))
    return info.bytes if ctypes.windll.shell32.SHQueryRecycleBinW(root, ctypes.byref(info)) == 0 else 0


def empty_bin(root=None):
    before = bin_size(root)
    ctypes.windll.shell32.SHEmptyRecycleBinW(None, root, 0x7)
    return max(0, before - bin_size(root))
