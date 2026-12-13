"""Перенос папки на другой диск. На старом месте остаётся ссылка (junction), программы её не замечают.

Порядок такой, чтобы оригинал пропадал последним: копия -> сверка содержимого -> ссылка -> удаление оригинала.
При любой ошибке всё возвращается как было.
"""
import _winapi
import csv
import json
import os
import shutil
import stat
import subprocess
import time

from i18n import tr

PARTIAL = ".disklens-partial"        # недоделанная копия, её можно удалять
BACKUP = ".disklens-original"        # оригинал на время подмены
RESERVE = 1024 ** 3                 # столько места оставляем на диске назначения
HERE = os.path.dirname(os.path.abspath(__file__))

PROGRAMS = {".claude": ("claude.exe",), ".codex": ("codex.exe", "chatgpt.exe")}


class MoveError(Exception):
    pass


class Cancelled(Exception):
    pass


# ---------- что можно переносить ----------

def _segs(path):
    return [s for s in os.path.splitdrive(os.path.abspath(path))[1].lower().split("\\") if s]


def why_not(path):
    """Пустая строка, если папку можно переносить, иначе объяснение. Вызывать перед move()."""
    path = os.path.abspath(path)
    s = _segs(path)
    system = tr("Это часть Windows или установленных программ, переносить её нельзя.")
    if len(os.path.splitdrive(path)[0]) != 2 or not s:
        return tr("Целый диск или сетевую папку перенести нельзя.")
    if s[0].startswith("$") or s[0] in ("windows", "windows.old", "program files", "program files (x86)",
                                        "programdata", "recovery", "system volume information"):
        return system
    if s[0] == "users":
        if len(s) <= 2:
            return tr("Это папка пользователя целиком. Выберите что-то внутри неё.")
        if len(s) == 3 and s[2] in ("desktop", "documents", "downloads", "pictures", "videos", "music"):
            return tr("Для этой папки у Windows есть свой способ: правый клик → Свойства → Расположение → Переместить.")
        if s[2].startswith("onedrive"):
            return tr("Этой папкой управляет OneDrive, ссылки он не поддерживает.")
        if len(s) == 3 and s[2] in PROGRAMS:
            return tr("Здесь и ключи входа, и плагины. Переносите только историю внутри этой папки.")
        if s[2] == "appdata" and (len(s) <= 4 or s[4] in ("temp", "packages", "microsoft", "claude", "claude-data")):
            return tr("Windows или сама программа не работает, если эта папка стала ссылкой.")
    here = os.path.normcase(HERE) + "\\"
    if here.startswith(os.path.normcase(path) + "\\"):
        return tr("Внутри лежит сама эта программа.")
    return ""


def programs_for(path):
    """Какие программы надо закрыть перед переносом."""
    return next((PROGRAMS[s] for s in _segs(path) if s in PROGRAMS), ())


def destination(src, drive):
    letter, tail = os.path.splitdrive(os.path.abspath(src))
    return os.path.join(drive, f"Moved from {letter[0].upper()}", tail.lstrip("\\"))


# ---------- файловые операции ----------

def _lp(path):
    """Префикс снимает ограничение в 260 символов."""
    return path if path.startswith("\\\\") else "\\\\?\\" + os.path.abspath(path)


def free_space(path):
    while not os.path.isdir(path):
        path = os.path.dirname(path)
    return shutil.disk_usage(path).free


def make_link(target, link):
    _winapi.CreateJunction(target, link)


def _listing(root):
    """({файл: (размер, время)}, [папки]) относительно root."""
    files, dirs, todo = {}, [], [""]
    while todo:
        rel = todo.pop()
        with os.scandir(_lp(os.path.join(root, rel) if rel else root)) as entries:
            for e in entries:
                name = os.path.join(rel, e.name)
                st = e.stat(follow_symlinks=False)
                if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise MoveError(tr("Внутри есть ссылка или облачный файл, такую папку не переношу:\n{name}", name=name))
                if e.is_dir(follow_symlinks=False):
                    dirs.append(name)
                    todo.append(name)
                else:
                    files[name] = (st.st_size, st.st_mtime_ns)
    return files, dirs


def _same(a, b):
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def _copy(src, dst, names, report):
    for name in names:
        a, b = _lp(os.path.join(src, name)), _lp(os.path.join(dst, name))
        report(name)
        os.makedirs(os.path.dirname(b), exist_ok=True)
        if os.path.lexists(b):
            os.chmod(b, stat.S_IWRITE)
        shutil.copy2(a, b)
        if not _same(a, b):
            raise MoveError(tr("Копия не совпала с оригиналом: {name}", name=name))


def _remove(path):
    """Удаляет только то, что создал или переименовал этот модуль."""
    if not path.endswith((PARTIAL, BACKUP)):
        raise ValueError(path)

    def force(func, p, _):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if os.path.lexists(path):
        shutil.rmtree(_lp(path), onexc=force)


def _private(path):
    """На корне D: папки обычно видны всем пользователям ПК. История диалогов так лежать не должна."""
    out = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True,
                         creationflags=subprocess.CREATE_NO_WINDOW, check=True).stdout
    sid = next(csv.reader([out.strip()]))[-1]
    subprocess.run(["icacls", path, "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F",
                    "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"],
                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, check=True)


# ---------- журнал переносов ----------

def records(db):
    try:
        with open(db, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def _save(db, recs):
    with open(db + ".tmp", "w", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False, indent=1)
    os.replace(db + ".tmp", db)


def _record(db, src, dst=None, state=None, size=0):
    recs = [r for r in records(db) if r["src"] != src]
    if state:
        recs.append({"src": src, "dst": dst, "state": state, "size": size, "time": time.time()})
    _save(db, recs)


# ---------- перенос ----------

def _transfer(src, dst, progress, cancelled, private):
    """Копирует src в dst+PARTIAL и сверяет. src при этом на месте. Возвращает список того, что скопировано."""
    if os.path.lexists(dst) and not os.path.isjunction(dst):
        raise MoveError(tr("На новом месте уже есть такая папка:\n{dst}", dst=dst))
    part = dst + PARTIAL
    _remove(part)
    files, dirs = _listing(src)
    total = sum(s for s, _ in files.values())
    if free_space(os.path.dirname(dst)) < total + RESERVE:
        raise MoveError(tr("На диске назначения не хватает места."))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:                            # открытый файл внутри не даст переименовать папку
        os.rename(src, src + BACKUP)
        os.rename(src + BACKUP, src)
    except OSError:
        raise MoveError(tr("Папка сейчас занята. Закройте программы, которые её используют, и повторите.")) from None
    os.mkdir(part)
    if private:
        _private(part)
    for d in dirs:
        os.makedirs(_lp(os.path.join(part, d)), exist_ok=True)
    done = 0

    def report(name):
        nonlocal done
        if cancelled():
            raise Cancelled()
        progress("copy", done, total, name)
        done += files[name][0]
    _copy(src, part, files, report)
    if cancelled():
        raise Cancelled()
    return files, total


def _catch_up(backup, part, copied):
    """Доносит то, что изменилось, пока шло копирование."""
    files, dirs = _listing(backup)
    for d in dirs:
        os.makedirs(_lp(os.path.join(part, d)), exist_ok=True)
    _copy(backup, part, [n for n, info in files.items() if copied.get(n) != info], lambda name: None)
    for gone in copied.keys() - files.keys():
        os.remove(_lp(os.path.join(part, gone)))
    if set(_listing(part)[0]) != set(files):
        raise MoveError(tr("Копия неполная."))


def _finish(backup):
    """Удаляет оригинал после успешной подмены. Возвращает предупреждение или пустую строку."""
    try:
        _remove(backup)
        return ""
    except OSError:
        return tr("Перенос удался, но старая копия удалилась не полностью. Удалите её вручную:\n{backup}", backup=backup)


def _wrap(e):
    if isinstance(e, (MoveError, Cancelled)):
        return e
    return MoveError(tr("Не получилось: {error}", error=e))


def move(src, dst, db, progress=lambda *a: None, cancelled=lambda: False):
    """Переносит src в dst и оставляет ссылку. Возвращает предупреждение или ''."""
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    part, backup = dst + PARTIAL, src + BACKUP
    if os.path.isjunction(src) or not os.path.isdir(src):
        raise MoveError(tr("Этой папки нет, или она уже перенесена."))
    if os.path.lexists(backup):
        raise MoveError(tr("Остался след прошлого переноса, разберитесь с ним сначала:\n{backup}", backup=backup))
    placed = False
    try:
        copied, total = _transfer(src, dst, progress, cancelled, private="users" in _segs(src)[:1])
        progress("swap", total, total, "")
        _record(db, src, dst, "moving", total)
        os.rename(src, backup)
        _catch_up(backup, part, copied)
        os.rename(part, dst)
        placed = True
        make_link(dst, src)
        if not os.path.samefile(src, dst):
            raise MoveError(tr("Ссылка не заработала."))
    except BaseException as e:
        if os.path.isdir(backup):
            if os.path.isjunction(src):
                os.rmdir(src)                   # снимает только ссылку
            if os.path.lexists(src):
                raise MoveError(tr("Программа создала папку заново во время переноса. Ваши данные целы и лежат здесь:\n{backup}", backup=backup)) from e
            os.rename(backup, src)
        if placed:
            os.rename(dst, part)
        _remove(part)
        if any(r["src"] == src for r in records(db)):
            _record(db, src)
        raise _wrap(e) from e
    _record(db, src, dst, "done", total)
    progress("clean", total, total, "")
    return _finish(backup)


def move_back(src, db, progress=lambda *a: None, cancelled=lambda: False):
    """Возвращает папку на старое место вместо ссылки."""
    src = os.path.abspath(src)
    rec = next((r for r in records(db) if r["src"] == src), None)
    if not rec or not os.path.isjunction(src) or not os.path.samefile(src, rec["dst"]):
        raise MoveError(tr("Ссылка на старом месте изменилась, автоматически вернуть не могу."))
    dst = rec["dst"]
    part, backup = src + PARTIAL, dst + BACKUP
    if os.path.lexists(backup):
        raise MoveError(tr("Остался след прошлого переноса, разберитесь с ним сначала:\n{backup}", backup=backup))
    try:
        copied, total = _transfer(dst, src, progress, cancelled, private=False)
        progress("swap", total, total, "")
        _record(db, src, dst, "returning", total)
        os.rename(dst, backup)
        _catch_up(backup, part, copied)
        os.rmdir(src)
        os.rename(part, src)
    except BaseException as e:
        if os.path.isdir(backup):
            os.rename(backup, dst)
        if not os.path.lexists(src):
            make_link(dst, src)
        _remove(part)
        _record(db, src, dst, "done", rec.get("size", 0))
        raise _wrap(e) from e
    _record(db, src)
    progress("clean", total, total, "")
    return _finish(backup)


def recover(db):
    """Чинит перенос, прерванный выключением ПК. Вызывать при запуске. Возвращает список сообщений."""
    notes = []
    for r in records(db):
        src, dst = r["src"], r["dst"]
        if r["state"] == "moving":
            backup = src + BACKUP
            if os.path.isjunction(src):
                _record(db, src, dst, "done", r.get("size", 0))
                notes.append(_finish(backup))
            elif os.path.isdir(backup) and not os.path.lexists(src):
                os.rename(backup, src)
                _record(db, src)
                notes.append(tr("Перенос был прерван, папка возвращена на место:\n{src}", src=src))
            elif not os.path.isdir(backup):
                _record(db, src)
            else:
                notes.append(tr("Перенос был прерван. Оригинал лежит здесь:\n{backup}", backup=backup))
        elif r["state"] == "returning":
            backup = dst + BACKUP
            if os.path.isdir(src) and not os.path.isjunction(src):
                _record(db, src)
                notes.append(_finish(backup))
            else:
                if os.path.isdir(backup) and not os.path.lexists(dst):
                    os.rename(backup, dst)
                if not os.path.lexists(src):
                    make_link(dst, src)
                _record(db, src, dst, "done", r.get("size", 0))
    return [n for n in notes if n]
