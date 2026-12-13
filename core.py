"""Сканирование диска, разбор по категориям, снимки и оперативная память. Только чтение."""
import ctypes
import gzip
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections import namedtuple
from ctypes import wintypes

import rules
from i18n import decimal, tr

KB, MB, GB = 1024, 1024 ** 2, 1024 ** 3
BIG_FILE = 10 * MB          # такие файлы помним поимённо
SNAP_MIN = 10 * MB          # такие папки попадают в снимок
DAY = 86400

ATTR_DIR, ATTR_REPARSE = 0x10, 0x400
ATTR_SPECIAL = 0x200 | 0x800 | 0x1000 | 0x40000 | 0x400000  # sparse, сжатые, облачные
LINK_TAGS = (0xA000000C, 0xA0000003)                        # symlink, junction

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
k32.GetCompressedFileSizeW.restype = wintypes.DWORD

File = namedtuple("File", "name size ts")


def fmt(n):
    sign, n = ("-" if n < 0 else ""), abs(n)
    if n < KB:
        return f"{sign}{int(n)} " + tr("Б")
    if n < MB:
        return f"{sign}{n / KB:.0f} " + tr("КБ")
    if n < GB:
        return f"{sign}{n / MB:.0f} " + tr("МБ")
    return decimal(f"{sign}{n / GB:.1f} ") + tr("ГБ")


class Node:
    __slots__ = ("name", "parent", "children", "big", "size", "files", "r7", "r30",
                 "has_exe", "has_pkg", "rule", "container", "known_below", "val",
                 "project", "unit", "program")

    def __init__(self, name, parent):
        self.name, self.parent = name, parent
        self.children, self.big = [], []
        self.size = self.files = self.r7 = self.r30 = self.val = 0
        self.has_exe = self.has_pkg = self.container = self.known_below = False
        self.project = self.unit = self.program = False
        self.rule = None

    def add_file(self, name, size, ts, cut7, cut30):
        self.size += size
        self.files += 1
        if ts >= cut30 > 0:
            self.r30 += size
            if ts >= cut7:
                self.r7 += size
        if size >= BIG_FILE:
            self.big.append(File(name, size, ts))
        if name[-4:].lower() == ".exe":
            self.has_exe = True
        elif name == "package.json":
            self.has_pkg = True

    @property
    def path(self):
        parts, n = [], self
        while n:
            parts.append(n.name)
            n = n.parent
        return os.path.join(*reversed(parts))


class Result:
    def __init__(self, root_path):
        self.root_path = root_path
        self.root = Node(root_path, None)
        self.nodes = [self.root]     # родитель всегда раньше детей
        self.denied = []
        self.time = time.time()
        self.total = self.used = self.free = 0

    def add(self, parent, name):
        node = Node(name, parent)
        parent.children.append(node)
        self.nodes.append(node)
        return node

    def finalize(self):
        drive, tail = os.path.splitdrive(self.root_path)
        base = tuple(s for s in tail.lower().split("\\") if s)
        segs = {id(self.root): base}
        self.root.container = not base
        for n in self.nodes[1:]:
            s = segs[id(n)] = segs[id(n.parent)] + (n.name.lower(),)
            n.container = rules.is_container(s)
            home_dot = len(s) == 3 and s[0] == "users" and s[2].startswith(".")
            names = {c.name.lower() for c in n.children}
            unity = "assets" in names and "projectsettings" in names
            n.project = unity or ".git" in names
            n.unit = n.project or home_dot or n.has_exe     # показывать одной строкой, не дробить
            # Внутри установленных программ node_modules и подобное - часть программы
            p = n.parent
            n.program = p.program or home_dot or (p.has_exe and not p.container) or rules.is_program_area(s)
            if s[-1] == "node_modules":
                n.rule = rules.NODE_MODULES if p.has_pkg and not n.program else None
            elif s[-1] == "library" and p.project and not n.program and \
                    {"assets", "projectsettings"} <= {c.name.lower() for c in p.children}:
                n.rule = rules.UNITY_LIBRARY
            else:
                n.rule = rules.match(s)
        for n in reversed(self.nodes):
            p = n.parent
            if p:
                p.size += n.size
                p.files += n.files
                p.r7 += n.r7
                p.r30 += n.r30
                p.known_below = p.known_below or n.known_below or n.rule is not None
            n.big.sort(key=lambda f: -f.size)
            n.children.sort(key=lambda c: -c.size)

    @property
    def unseen(self):
        """Занято на диске, но сканер этого не увидел."""
        return self.used - self.root.size if self.used else 0

    def find(self, path):
        rel = os.path.relpath(path, self.root_path)
        node = self.root
        for part in ([] if rel == "." else rel.split("\\")):
            node = next((c for c in node.children if c.name.lower() == part.lower()), None)
            if node is None:
                return None
        return node

    def big_files(self, limit=300):
        found = [(f, n) for n in self.nodes for f in n.big]
        found.sort(key=lambda x: -x[0].size)
        return found[:limit]


class Scanner:
    def __init__(self, root, workers=8):
        self.root = os.path.abspath(root)
        self.workers = workers
        self.stop = False
        self.bytes = self.files = 0
        self.current = ""

    def cancel(self):
        self.stop = True

    def run(self):
        res = self.res = Result(self.root)
        try:
            usage = shutil.disk_usage(self.root)
            if os.path.splitdrive(self.root)[1] in ("\\", ""):
                res.total, res.used, res.free = usage.total, usage.used, usage.free
        except OSError:
            pass
        self.cut7, self.cut30 = res.time - 7 * DAY, res.time - 30 * DAY
        self.cluster = self._cluster()
        self.links = {}
        self.lock = threading.Lock()
        self.q = queue.SimpleQueue()
        self.pending = 1
        prefix = "" if self.root.startswith("\\\\") else "\\\\?\\"
        self.q.put((res.root, prefix + self.root, False))
        threads = [threading.Thread(target=self._work, daemon=True) for _ in range(self.workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if self.stop:
            return None
        # Жёсткие ссылки: один файл под разными именами занимает место один раз.
        # Владелец выбирается одинаково при каждом скане, иначе снимки «плавают».
        for seen in self.links.values():
            path, node, name, size, ts = min(seen, key=lambda x: ("\\winsxs\\" in x[0], x[0]))
            node.add_file(name, size, ts, self.cut7, self.cut30)
        res.finalize()
        return res

    def _cluster(self):
        a, b, c, d = (wintypes.DWORD() for _ in range(4))
        root = os.path.splitdrive(self.root)[0] + "\\"
        ok = k32.GetDiskFreeSpaceW(root, *(ctypes.byref(x) for x in (a, b, c, d)))
        return a.value * b.value if ok else 4096

    def _work(self):
        while True:
            job = self.q.get()
            if job is None:
                return
            subs = []
            if not self.stop:
                try:
                    subs = self._scan_dir(*job)
                except Exception as e:              # одна папка не должна останавливать весь скан
                    self.res.denied.append((job[1], str(e)))
            with self.lock:
                self.pending += len(subs) - 1
                done = self.pending == 0
            for s in subs:
                self.q.put(s)
            if done:
                for _ in range(self.workers):
                    self.q.put(None)

    def _scan_dir(self, node, path, in_windows):
        subs, files, total = [], 0, 0
        base = path if path.endswith("\\") else path + "\\"
        self.current = path[4:] if path.startswith("\\\\?\\") else path
        try:
            entries = os.scandir(path)
        except OSError as e:
            self.res.denied.append((self.current, e.strerror or str(e)))
            return subs
        with entries:
            while True:
                try:
                    e = next(entries)
                    st = e.stat(follow_symlinks=False)
                except StopIteration:
                    break
                except FileNotFoundError:
                    continue
                except OSError as err:
                    self.res.denied.append((self.current, err.strerror or str(err)))
                    break
                attr, name = st.st_file_attributes, e.name
                if attr & ATTR_REPARSE and st.st_reparse_tag in LINK_TAGS:
                    continue
                if attr & ATTR_DIR:
                    child = self.res.add(node, name)
                    win = in_windows or (node.parent is None and name.lower() == "windows")
                    subs.append((child, base + name, win))
                    continue
                size = st.st_size
                ts = max(st.st_mtime, getattr(st, "st_birthtime", 0))
                if node.parent is None and name.lower() in rules.SYSTEM_FILES:
                    ts = 0          # Windows переписывает их постоянно, это не «новое»
                if attr & ATTR_SPECIAL:
                    size = self._allocated(base + name, size)
                else:
                    if size >= MB or in_windows:
                        try:
                            full = os.stat(base + name, follow_symlinks=False)
                        except OSError:
                            full = None
                        if full is not None and full.st_nlink > 1:
                            rec = (self.current.lower() + "\\" + name.lower(), node, name, self._round(size), ts)
                            with self.lock:
                                self.links.setdefault((full.st_dev, full.st_ino), []).append(rec)
                            continue
                    size = self._round(size)
                node.add_file(name, size, ts, self.cut7, self.cut30)
                files += 1
                total += size
        with self.lock:
            self.files += files
            self.bytes += total
        return subs

    def _round(self, size):
        # Совсем мелкие файлы NTFS хранит внутри своей таблицы, кластер они не занимают
        return 0 if size <= 700 else -(-size // self.cluster) * self.cluster

    @staticmethod
    def _allocated(path, size):
        high = wintypes.DWORD()
        ctypes.set_last_error(0)
        low = k32.GetCompressedFileSizeW(path, ctypes.byref(high))
        if low == 0xFFFFFFFF and ctypes.get_last_error():
            return size
        return (high.value << 32) + low


# ---------- Разбор: на что ушло место ----------

class Item:
    __slots__ = ("node", "file", "size", "rest")

    def __init__(self, node, size, file=None, rest=False):
        self.node, self.size, self.file, self.rest = node, size, file, rest

    @property
    def path(self):
        return os.path.join(self.node.path, self.file.name) if self.file else self.node.path

    @property
    def info(self):
        """(заголовок, вердикт, пояснение)"""
        title, verdict, text = describe(self.node, self.file)
        if self.rest and self.node.container:
            title = tr("Мелкие папки в «{name}»", name=self.node.name)
        elif self.rest and not self.node.rule:
            title = tr("{title} (остальное)", title=title)
        return title, verdict, text


def _segments(node, file=None):
    tail = os.path.splitdrive(node.path)[1].lower()
    return tuple(s for s in tail.split("\\") if s) + ((file.name.lower(),) if file else ())


def _title(node):
    project = node.parent.name if node.parent else ""
    return tr(node.rule.title).replace("{name}", node.name).replace("{project}", project)


def describe(node, file=None):
    if file:
        rule = rules.match_file(_segments(node, file))
        if rule:
            return tr(rule.title), rule.verdict, tr(rule.text)
        n = node
        while n and not n.rule:
            n = n.parent
        if n:
            return tr("Файл «{name}»", name=file.name), n.rule.verdict, \
                tr("Относится к: {title}. {text}", title=_title(n), text=tr(n.rule.text))
        return tr("Файл «{name}»", name=file.name), "unknown", tr("Откройте папку и посмотрите, к чему относится файл.")
    if node.rule:
        return _title(node), node.rule.verdict, tr(node.rule.text)
    if node.parent is None:
        return tr("Корень диска"), "unknown", tr("Файлы и мелкие папки прямо в корне диска.")
    n = node.parent
    while n and not n.rule:
        n = n.parent
    if n:
        return tr("Папка «{name}»", name=node.name), n.rule.verdict, \
            tr("Находится внутри: {title}. {text}", title=_title(n), text=tr(n.rule.text))
    if node.project:
        return tr("Проект «{name}»", name=node.name), "yours", tr("Папка проекта: исходники и ресурсы. Убедитесь, что есть копия, прежде чем удалять.")
    if node.has_exe and not node.container:
        return tr("Программа или игра «{name}»", name=node.name), "yours", \
            tr("Внутри есть .exe. Если программа установлена, удаляйте через Параметры → Приложения.")
    return tr("Папка «{name}»", name=node.name), "unknown", tr("Обычная папка, в справочнике её нет. Откройте и посмотрите, что внутри.")


def _partition(root, min_item, split_over, with_files):
    """Делит дерево на непересекающиеся строки по node.val."""
    items = []

    def rest(node, taken):
        left = node.val - taken
        if left >= min_item:
            items.append(Item(node, left, rest=taken > 0))
            return left
        return 0

    def own_files(node, only_known):
        got = 0
        if with_files:
            for f in node.big:
                if f.size < min_item:
                    break
                if not only_known or rules.match(_segments(node, f)):
                    items.append(Item(node, f.size, f))
                    got += f.size
        return got

    def known(node):
        """Только известные папки внутри node."""
        got = own_files(node, True)
        for c in node.children:
            if c.val >= min_item and (c.rule or c.known_below):
                got += walk(c) if c.rule else known(c)
        return got

    def walk(node):
        if node.val < min_item:
            return 0
        if node.rule:
            return_known = known(node) if node.rule.split else 0
            return return_known + rest(node, return_known)
        if not node.container and (node.val < split_over or node.unit):
            got = known(node)
            return got + rest(node, got)
        got = own_files(node, False) + sum(walk(c) for c in node.children)
        return got + rest(node, got)

    walk(root)
    items.sort(key=lambda i: -i.size)
    return items


def breakdown(res, min_item=None, split_over=10 * GB):
    if min_item is None:
        min_item = min(300 * MB, max(100 * MB, res.root.size // 1000))
    for n in res.nodes:
        n.val = n.size
    return _partition(res.root, min_item, split_over, True)


Step = namedtuple("Step", "title gain verdict how paths node sizes")


def cleanup_plan(res, min_gain=100 * MB, can_move=True):
    """Что сделать, чтобы освободить место: сначала безопасное, потом то, о чём надо подумать."""
    groups = {}
    for i in breakdown(res, min_item=50 * MB):
        title, verdict, text = i.info
        if verdict == "safe" and not i.rest:
            groups.setdefault(title, [0, text, []])
            groups[title][0] += i.size
            groups[title][2].append(i)
    steps = [Step(t, gain, "safe", how, [i.path for i in items], items[0].node, [i.size for i in items])
             for t, (gain, how, items) in groups.items()]
    targets = [(n.rule, n.size, n.r30, n.path, n) for n in res.nodes if n.rule]
    targets += [(rules.match_file(_segments(res.root, f)), f.size, 0, os.path.join(res.root_path, f.name), res.root)
                for f in res.root.big]
    for rule, size, recent, path, node in targets:
        if rule and can_move and rule.pattern in rules.MOVES:
            steps.append(Step(tr(rules.MOVES[rule.pattern]), size, "careful", tr(rules.MOVE_HOW), [path], node, [size]))
        elif rule and rule.pattern in rules.ACTIONS:
            keep, title, how = rules.ACTIONS[rule.pattern]
            gain = size if keep == "all" else size - recent if keep == "old" else size - keep * GB
            steps.append(Step(tr(title), gain, "careful", tr(how), [path], node, [size]))
    steps = [s for s in steps if s.gain >= min_gain]
    steps.sort(key=lambda s: (s.verdict != "safe", -s.gain))
    return steps


def growth_recent(res, days, min_item=50 * MB):
    """Новые и изменённые за 7 или 30 дней файлы - работает уже с первого скана."""
    for n in res.nodes:
        n.val = n.r7 if days == 7 else n.r30
    return _partition(res.root, min_item, GB, False)


def growth_since(res, old, min_item=50 * MB):
    """Что выросло по сравнению со снимком."""
    sizes = old["dirs"]
    paths = {id(res.root): res.root_path}
    for n in res.nodes:
        if n.parent:
            paths[id(n)] = os.path.join(paths[id(n.parent)], n.name)
        n.val = max(0, n.size - sizes.get(paths[id(n)].lower(), 0)) if n.size >= SNAP_MIN else 0
    # Родитель мог похудеть в другом месте: рост внутри всё равно должен быть виден
    below = {}
    for n in reversed(res.nodes):
        n.val = max(n.val, below.get(id(n), 0))
        if n.parent:
            below[id(n.parent)] = below.get(id(n.parent), 0) + n.val
    return _partition(res.root, min_item, min_item, False)


# ---------- Снимки ----------

def _tag(root_path):
    """C:\\ -> C, папка -> C-хеш пути, чтобы снимки разных папок не смешивались."""
    letter, tail = root_path[:1].upper(), os.path.splitdrive(root_path)[1].strip("\\")
    return f"{letter}-{hashlib.sha1(root_path.lower().encode()).hexdigest()[:10]}" if tail else letter


def save_snapshot(res, folder, keep=30):
    os.makedirs(folder, exist_ok=True)
    dirs, paths = {}, {id(res.root): res.root_path}
    for n in res.nodes:
        if n.parent:
            paths[id(n)] = os.path.join(paths[id(n.parent)], n.name)
        if n.size >= SNAP_MIN:
            dirs[paths[id(n)].lower()] = n.size
    path = os.path.join(folder, f"{_tag(res.root_path)}_{time.strftime('%Y%m%d-%H%M%S', time.localtime(res.time))}.json.gz")
    with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
        json.dump({"root": res.root_path, "time": res.time, "used": res.used or res.root.size, "dirs": dirs}, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    for old in list_snapshots(res.root_path, folder)[keep:]:
        os.remove(old)
    return path


def list_snapshots(root_path, folder):
    tag = _tag(root_path) + "_"
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder), reverse=True)
            if f.startswith(tag) and f.endswith(".json.gz")]


def load_snapshot(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


Scan = namedtuple("Scan", "path time used change")


def history(root_path, folder):
    """Прошлые сканы от новых к старым и насколько менялось занятое место."""
    scans = []
    for path in list_snapshots(root_path, folder):
        try:
            d = load_snapshot(path)
            scans.append((path, d["time"], d["used"]))
        except (OSError, ValueError, EOFError, KeyError):
            continue            # повреждённый снимок просто пропускаем
    older = [s[2] for s in scans[1:]] + ([scans[-1][2]] if scans else [])
    return [Scan(p, t, u, u - prev) for (p, t, u), prev in zip(scans, older)]


# ---------- Диски ----------

def drives():
    """Подключённые диски, включая флешки: [(корень, всего, свободно)]."""
    mask, found = k32.GetLogicalDrives(), []
    for i in range(26):
        root = f"{chr(65 + i)}:\\"
        if mask >> i & 1 and k32.GetDriveTypeW(root) in (2, 3):
            try:
                u = shutil.disk_usage(root)
            except OSError:             # пустой кардридер
                continue
            found.append((root, u.total, u.free))
    return found


def move_targets(path):
    """Куда можно переносить: постоянные диски NTFS, кроме того, где папка лежит сейчас."""
    here, good = os.path.splitdrive(os.path.abspath(path))[0].upper(), []
    for root, _, free in drives():
        fs = ctypes.create_unicode_buffer(32)
        if root[:2] != here and k32.GetDriveTypeW(root) == 3 and \
                k32.GetVolumeInformationW(root, None, 0, None, None, None, fs, 32) and fs.value == "NTFS":
            good.append((root, free))
    return sorted(good, key=lambda d: -d[1])


# ---------- Оперативная память ----------

class _MemStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)] + \
        [(n, ctypes.c_ulonglong) for n in ("total", "avail", "commit_total", "commit_avail", "v1", "v2", "v3")]


class _ProcEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("ppid", wintypes.DWORD), ("pri", wintypes.LONG), ("flags", wintypes.DWORD),
                ("exe", wintypes.WCHAR * 260)]


class _MemCounters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + \
        [(n, ctypes.c_size_t) for n in ("peak_ws", "ws", "a", "b", "c", "d", "pagefile", "peak_pf", "private")]


k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
k32.OpenProcess.restype = wintypes.HANDLE
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcEntry)]
k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MemCounters), wintypes.DWORD]

Memory = namedtuple("Memory", "total used commit_total commit_used")
Proc = namedtuple("Proc", "name count private working")


def memory_status():
    m = _MemStatus()
    m.length = ctypes.sizeof(m)
    if not k32.GlobalMemoryStatusEx(ctypes.byref(m)):
        raise ctypes.WinError(ctypes.get_last_error())
    return Memory(m.total, m.total - m.avail, m.commit_total, m.commit_total - m.commit_avail)


def running(names):
    """Какие из программ сейчас запущены."""
    return sorted({exe for exe, _ in _each_process() if exe.lower() in names})


def _each_process():
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    entry = _ProcEntry()
    entry.size = ctypes.sizeof(entry)
    ok = k32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        yield entry.exe, entry.pid
        ok = k32.Process32NextW(snap, ctypes.byref(entry))
    k32.CloseHandle(snap)


def processes():
    """Процессы, сложенные по имени программы."""
    groups = {}
    for exe, pid in _each_process():
        h = k32.OpenProcess(0x1000, False, pid) if pid else None
        if not h:
            continue
        c = _MemCounters()
        c.cb = ctypes.sizeof(c)
        if k32.K32GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
            g = groups.setdefault(exe.lower(), [exe, 0, 0, 0])
            g[1] += 1
            g[2] += c.private
            g[3] += c.ws
        k32.CloseHandle(h)
    return sorted((Proc(*g) for g in groups.values()), key=lambda p: -p.private)


def is_admin():
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def create_shortcut(target, name, folder=None, icon=None):
    """Ярлык на рабочем столе (или в folder). Возвращает путь к нему."""
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    env = dict(os.environ, S_TARGET=exe if os.path.exists(exe) else sys.executable, S_ARGS=f'"{target}"',
               S_DIR=os.path.dirname(target), S_NAME=name, S_FOLDER=folder or "", S_ICON=icon or "")
    script = (
        "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8;"
        "$d=$env:S_FOLDER; if(-not $d){$d=[Environment]::GetFolderPath('Desktop')};"
        "$p=Join-Path $d ($env:S_NAME+'.lnk'); $l=(New-Object -ComObject WScript.Shell).CreateShortcut($p);"
        "$l.TargetPath=$env:S_TARGET; $l.Arguments=$env:S_ARGS; $l.WorkingDirectory=$env:S_DIR;"
        "if($env:S_ICON){$l.IconLocation=$env:S_ICON}; $l.Save(); $p")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    if r.returncode:
        raise OSError(r.stderr.decode("utf-8", "replace").strip() or tr("PowerShell не создал ярлык"))
    return r.stdout.decode("utf-8").strip()
