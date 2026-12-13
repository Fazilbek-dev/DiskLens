"""DiskLens - окно приложения. Запуск: двойной щелчок."""
import ctypes
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core  # noqa: E402
import relocate  # noqa: E402
import i18n  # noqa: E402
import remove  # noqa: E402
import tray  # noqa: E402
import update  # noqa: E402
import rules  # noqa: E402
from core import fmt  # noqa: E402
from i18n import mark, tr  # noqa: E402
from rules import VERDICTS  # noqa: E402
from version import VERSION  # noqa: E402

NAME = "DiskLens"
ICON = os.path.join(HERE, "app.ico")
# В профиле, а не рядом с программой: данные переживут перенос и обновление программы
DATA = os.path.join(os.path.expanduser("~"), ".disklens")
SNAPSHOTS = os.path.join(DATA, "snapshots")
MOVED = os.path.join(DATA, "moved.json")
SETTINGS = os.path.join(DATA, "settings.json")
UPDATES = os.path.join(DATA, "update")
INSTALLED = getattr(sys, "frozen", False)
FIRST_CHECK, NEXT_CHECK = 60_000, 3_600_000      # мс: через минуту после запуска, потом спрашиваем раз в час, пора ли
TIP_EVERY = 60_000          # мс: как часто обновлять подсказку значка возле часов

BG, PANEL, LINE = "#16181d", "#1f2229", "#333844"
TEXT, MUTED, ACCENT = "#e8eaf0", "#9aa1b1", "#6ea8fe"
COLORS = {"safe": "#7fd99a", "careful": "#f2c76b", "yours": TEXT, "system": "#e58f8f", "unknown": "#b9bfcc"}
BAR_CELLS = 8

PROCESS_HINTS = {
    "opera.exe": mark("Браузер Opera. Каждая вкладка и расширение занимают память: закройте лишние вкладки."),
    "chrome.exe": mark("Браузер Chrome. Закройте лишние вкладки и расширения."),
    "msedge.exe": mark("Браузер Edge. Закройте лишние вкладки."),
    "browser.exe": mark("Яндекс Браузер. Закройте лишние вкладки."),
    "firefox.exe": mark("Браузер Firefox. Закройте лишние вкладки."),
    "claude.exe": mark("Приложение Claude и его сессии."),
    "node.exe": mark("Программы на Node.js: серверы разработки, плагины редакторов и ИИ-инструментов."),
    "python.exe": mark("Скрипты и программы на Python."),
    "pythonw.exe": mark("Программы на Python с окном, в том числе это приложение."),
    "wallpaper64.exe": mark("Wallpaper Engine, живые обои. В настройках можно включить паузу, когда открыты игры."),
    "wallpaper32.exe": mark("Wallpaper Engine, живые обои."),
    "dwm.exe": mark("Рисует окна Windows. Часть системы."),
    "explorer.exe": mark("Рабочий стол, панель задач и Проводник. Часть системы."),
    "svchost.exe": mark("Службы Windows. Часть системы."),
    "msmpeng.exe": mark("Защитник Windows. Часть системы."),
    "vmmemwsl.exe": mark("Linux внутри Windows (WSL). Освободить память: команда «wsl --shutdown»."),
    "vmmem.exe": mark("Виртуальная машина или WSL."),
    "telegram.exe": "Telegram.",
    "discord.exe": "Discord.",
    "steamwebhelper.exe": mark("Встроенный браузер Steam."),
    "unity.exe": mark("Редактор Unity."),
}


def stamp(ts, clock=True):
    return time.strftime(i18n.date_format() + (" %H:%M" if clock else ""), time.localtime(ts))


def read_settings():
    """language, close_to_tray, auto_update, last_check (время), skipped (версия, от которой отказались)."""
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(**changes):
    try:
        with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
            json.dump(read_settings() | changes, f)
        os.replace(SETTINGS + ".tmp", SETTINGS)
    except OSError:
        pass                        # настройка подействует, просто не запомнится


def read_language():
    code = read_settings().get("language")
    return code if isinstance(code, str) and code in i18n.LANGUAGES else i18n.system_language()


def bar(part, scale=None):
    """Процент и полоска. scale - доля, которой соответствует полная полоска."""
    full = max(0.0, min(1.0, part / (scale or 1)))
    eighths = max(1, round(full * BAR_CELLS * 8)) if part > 0 else 0
    cells = "█" * (eighths // 8) + " ▏▎▍▌▋▊▉"[eighths % 8].strip()
    percent = f"{part:.0%}" if part >= .01 else "<1%"
    return f"{percent.rjust(4, chr(0x2007))}  {cells}"


class App:
    def __init__(self, root, autoscan=True):
        self.root = root
        root.title(NAME)
        if os.path.exists(ICON):
            root.iconbitmap(ICON)
        self.s = root.winfo_fpixels("1i") / 96
        w, h = int(1180 * self.s), int(780 * self.s)
        w, h = min(w, root.winfo_screenwidth() - 40), min(h, root.winfo_screenheight() - 90)
        root.geometry(f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+20")
        root.minsize(int(1000 * self.s), int(620 * self.s))
        root.configure(bg=BG)
        self.results, self.old_snaps = {}, {}
        self.scanner = None
        self.events = queue.Queue()
        self.place = os.environ.get("SystemDrive", "C:") + "\\"
        self.folder = None       # последняя выбранная папка
        self.checking = False    # идёт проверка обновлений
        self.tray = None         # значок возле часов
        self.shape = "normal"    # каким было окно до того, как его спрятали
        self.pending = None      # обновление, найденное, пока окно было спрятано
        self.moving = False
        self.picked, self.steps = set(), {}     # отмеченные строки плана и сам план
        self.doomed = {}         # (таблица, строка) -> ([(путь, размер)], вердикт): что можно предложить удалить
        self.filter = None
        self.targets = {}        # (таблица, строка) -> (путь, узел, заголовок, вердикт, пояснение)
        self.selected = None
        self._style()
        self._build()
        self._draw_cards()
        self._poll()
        self._tick_memory()
        root.protocol("WM_DELETE_WINDOW", self.cross)
        self.root.after(100, self._recover)
        self.root.after(FIRST_CHECK, self._auto_tick)
        if autoscan:
            root.after(200, self.scan)

    # ---------- внешний вид ----------

    def _style(self):
        st = ttk.Style()
        st.theme_use("clam")
        f = ("Segoe UI", 10)
        st.configure(".", background=BG, foreground=TEXT, font=f, bordercolor=LINE, lightcolor=BG,
                     darkcolor=BG, troughcolor=PANEL, focuscolor=BG)
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                     rowheight=int(27 * self.s), borderwidth=0)
        st.map("Treeview", background=[("selected", "#34405a")], foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=BG, foreground=MUTED, relief="flat", padding=(6, 5))
        st.map("Treeview.Heading", background=[("active", BG)])
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=0)
        st.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(11, 8), borderwidth=0, bordercolor=BG,
                     font=("Segoe UI Semibold", 10))
        st.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", TEXT)],
               padding=[("selected", (11, 8))], expand=[("selected", (0, 0, 0, 0))],
               lightcolor=[("selected", PANEL), ("!selected", BG)], bordercolor=[("selected", LINE)])
        st.configure("TButton", background="#2b303b", foreground=TEXT, padding=(12, 6), borderwidth=0)
        st.map("TButton", background=[("disabled", PANEL), ("active", "#394050")],
               foreground=[("disabled", "#666d7c")])
        st.configure("Main.TButton", background=ACCENT, foreground="#0d1117", font=("Segoe UI Semibold", 10))
        st.map("Main.TButton", background=[("active", "#8fbcff")])
        st.configure("Danger.TButton", background="#5a2f33", foreground="#ffd9d9")
        st.map("Danger.TButton", background=[("disabled", PANEL), ("active", "#7a3c41")],
               foreground=[("disabled", "#666d7c")])
        st.configure("TCheckbutton", background=BG, foreground=MUTED, indicatorbackground=PANEL)
        st.map("TCheckbutton", background=[("active", BG)], foreground=[("active", TEXT)],
               indicatorbackground=[("selected", ACCENT)])
        st.configure("TRadiobutton", background=BG, foreground=TEXT, indicatorbackground=PANEL)
        st.map("TRadiobutton", background=[("active", BG)], foreground=[("disabled", "#666d7c")], indicatorbackground=[("selected", ACCENT)])
        st.configure("TProgressbar", background=ACCENT, troughcolor=PANEL, borderwidth=0)
        st.configure("Vertical.TScrollbar", background="#3a4050", arrowcolor=MUTED, borderwidth=0)
        st.map("Vertical.TScrollbar", background=[("disabled", PANEL), ("active", "#4b5366")])
        st.configure("TCombobox", fieldbackground=PANEL, background="#2b303b", arrowcolor=TEXT, padding=5)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)],
               selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
        for k, v in (("background", PANEL), ("foreground", TEXT), ("selectBackground", "#34405a")):
            self.root.option_add("*TCombobox*Listbox." + k, v)

    def _label(self, parent, text="", fg=TEXT, size=10, bold=False, bg=BG, **kw):
        return tk.Label(parent, text=text, fg=fg, bg=bg, anchor="w", justify="left",
                        font=("Segoe UI Semibold" if bold else "Segoe UI", size), **kw)

    def _build(self):
        pad = int(14 * self.s)
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=pad, pady=(pad, 4))
        self.cards = tk.Frame(top, bg=BG)
        self.cards.pack(side="left")
        about = tk.Frame(top, bg=BG)
        about.pack(side="right", anchor="n")
        line = tk.Frame(about, bg=BG)
        line.pack(anchor="e")
        self._label(line, f"{NAME} {VERSION}", MUTED).pack(side="left", padx=(0, 10))
        self.b_update = ttk.Button(line, command=self.check_update)
        self.b_update.pack(side="left")
        self._update_button()
        self.auto = tk.BooleanVar(about, read_settings().get("auto_update") is True)
        ttk.Checkbutton(about, text=tr("Проверять обновления автоматически"), variable=self.auto,
                        command=self._auto_toggled).pack(anchor="e", pady=(6, 0))
        self.to_tray = tk.BooleanVar(about, read_settings().get("close_to_tray") is not False)
        ttk.Checkbutton(about, text=tr("Крестик сворачивает в трей"), variable=self.to_tray,
                        command=lambda: save_settings(close_to_tray=self.to_tray.get())).pack(anchor="e")
        row = tk.Frame(self.root, bg=BG)
        row.pack(fill="x", padx=pad, pady=(6, 8))
        self.btn = ttk.Button(row, text=tr("Сканировать"), style="Main.TButton", command=self.scan)
        self.btn.pack(side="right")
        ttk.Button(row, text=tr("Выбрать папку…"), command=self.choose_folder).pack(side="right", padx=8)
        if not INSTALLED:       # установленной программе ярлык создаёт установщик
            ttk.Button(row, text=tr("Ярлык на рабочий стол"), command=self.make_shortcut).pack(side="right")
        self.lang = ttk.Combobox(row, state="readonly", width=11, values=list(i18n.LANGUAGES.values()))
        self.lang.current(list(i18n.LANGUAGES).index(i18n.current))
        self.lang.pack(side="right", padx=(0, 8))
        self.lang.bind("<<ComboboxSelected>>", lambda e: self.set_language(list(i18n.LANGUAGES)[self.lang.current()]))
        self.status = self._label(row, tr("Выберите диск или папку."), MUTED)
        self.status.pack(side="left", fill="x", expand=True)

        # Нижняя панель пакуется раньше вкладок, чтобы в маленьком окне её не вытеснило
        low = tk.Frame(self.root, bg=PANEL)
        low.pack(side="bottom", fill="x", padx=pad, pady=(8, pad))
        btns = tk.Frame(low, bg=PANEL)
        btns.pack(side="right", padx=12, pady=12, anchor="n")
        self.b_open = ttk.Button(btns, text=tr("Открыть в проводнике"), command=self.open_explorer)
        self.b_tree = ttk.Button(btns, text=tr("Показать, что внутри"), command=self.show_in_tree)
        self.b_move = ttk.Button(btns, text=tr("Перенести на другой диск"), command=self.move_folder)
        self.b_copy = ttk.Button(btns, text=tr("Копировать путь"), command=self.copy_path)
        self.b_del = ttk.Button(btns, text=tr("Удалить…"), style="Danger.TButton", command=self.delete_selected)
        for b in (self.b_open, self.b_tree, self.b_move, self.b_copy, self.b_del):
            b.pack(fill="x", pady=2)
        info = tk.Frame(low, bg=PANEL)
        info.pack(side="left", fill="both", expand=True, padx=14, pady=12)
        self.d_title = self._label(info, bold=True, size=12, bg=PANEL)
        self.d_verdict = self._label(info, bg=PANEL, bold=True)
        self.d_text = self._label(info, bg=PANEL, height=3)
        self.d_path = self._label(info, fg=MUTED, bg=PANEL, size=9)
        for l in (self.d_title, self.d_verdict, self.d_text, self.d_path):
            l.pack(fill="x")
        info.bind("<Configure>", lambda e: self.d_text.configure(wraplength=max(200, e.width - 8)))

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=pad)
        self.t_main = self._tab(tr("Что занимает место"))
        self.chips = tk.Frame(self.t_main, bg=PANEL)
        self.chips.pack(fill="x", padx=8, pady=8)
        self.v_main = self._table(self.t_main, [("size", tr("Размер"), 90, "e"), ("bar", tr("Доля занятого"), 170, "w"),
                                                ("what", tr("Что это"), 400, "w"), ("verdict", tr("Что делать"), 185, "w"),
                                                ("path", tr("Где"), 420, "w")], many=True)
        self.t_plan = self._tab(tr("Как освободить"))
        row = tk.Frame(self.t_plan, bg=PANEL)
        row.pack(fill="x", padx=12, pady=8)
        self.b_all = ttk.Button(row, text=tr("Отметить всё безопасное"), command=self._plan_all)
        self.b_all.pack(side="right")
        self.plan_sum = self._label(row, "", TEXT, size=11, bg=PANEL)
        self.plan_sum.pack(side="left", fill="x", expand=True)
        self.v_plan = self._table(self.t_plan, [("on", "", 40, "center"), ("size", tr("Освободится"), 110, "e"),
                                                ("what", tr("Что сделать"), 430, "w"), ("verdict", tr("Риск"), 150, "w"),
                                                ("path", tr("Где"), 440, "w")])
        self.v_plan.bind("<Button-1>", self._plan_click)
        self.v_plan.bind("<space>", lambda e: self._plan_toggle(self.v_plan.focus()))
        self.t_move = self._tab(tr("Перенос"))
        self.move_sum = self._label(self.t_move, "", MUTED, bg=PANEL)
        self.move_sum.pack(fill="x", padx=12, pady=10)
        self.v_move = self._table(self.t_move, [("size", tr("Размер"), 90, "e"), ("what", tr("Что это"), 360, "w"),
                                                ("state", tr("Где лежит"), 200, "w"), ("path", tr("Папка"), 520, "w")])
        self.t_new = self._tab(tr("Что прибавилось"))
        row = tk.Frame(self.t_new, bg=PANEL)
        row.pack(fill="x", padx=8, pady=8)
        self._label(row, tr("Показать:"), MUTED, bg=PANEL).pack(side="left", padx=(4, 8))
        self.period = ttk.Combobox(row, state="readonly", width=44)
        self.period.pack(side="left")
        self.period.bind("<<ComboboxSelected>>", lambda e: self._fill_new())
        self.new_sum = self._label(row, "", MUTED, bg=PANEL)
        self.new_sum.pack(side="left", padx=14)
        self.v_new = self._table(self.t_new, [("size", tr("Прибавилось"), 110, "e"), ("what", tr("Что это"), 400, "w"),
                                              ("verdict", tr("Что делать"), 185, "w"), ("path", tr("Где"), 560, "w")])
        self.t_hist = self._tab(tr("История"))
        self.hist_sum = self._label(self.t_hist, "", MUTED, bg=PANEL)
        self.hist_sum.pack(fill="x", padx=12, pady=10)
        self.v_hist = self._table(self.t_hist, [("date", tr("Когда сканировали"), 190, "w"), ("used", tr("Занято"), 110, "e"),
                                                ("free", tr("Свободно"), 110, "e"),
                                                ("size", tr("Изменение"), 130, "e"), ("what", "", 400, "w")])
        self.v_hist.bind("<Double-1>", self._hist_open)
        self.t_tree = self._tab(tr("Папки"))
        self.v_tree = self._table(self.t_tree, [("size", tr("Размер"), 90, "e"), ("bar", tr("Доля папки"), 170, "w"),
                                                ("files", tr("Файлов"), 90, "e"),
                                                ("new", tr("Новое за 30 дней"), 130, "e")],
                                  tree=tr("Папка"), many=True)
        self.v_tree.bind("<<TreeviewOpen>>", lambda e: self._expand(self.v_tree.focus()))
        self.t_files = self._tab(tr("Крупные файлы"))
        self.v_files = self._table(self.t_files, [("size", tr("Размер"), 90, "e"), ("name", tr("Файл"), 340, "w"),
                                                  ("date", tr("Изменён"), 100, "w"), ("path", tr("Где"), 560, "w")],
                                   many=True)
        self.t_mem = self._tab(tr("Оперативная память"))
        self.mem_sum = self._label(self.t_mem, "", TEXT, bg=PANEL)
        self.mem_sum.pack(fill="x", padx=12, pady=10)
        self.v_mem = self._table(self.t_mem, [("size", tr("Занимает"), 100, "e"), ("bar", tr("Доля всей ОЗУ"), 170, "w"),
                                              ("name", tr("Программа"), 280, "w"), ("count", tr("Процессов"), 90, "e"),
                                              ("hint", tr("Что это"), 540, "w")])
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._show_details(None)

    def _tab(self, title):
        f = tk.Frame(self.tabs, bg=PANEL)
        self.tabs.add(f, text=title)
        return f

    def _table(self, parent, cols, tree=None, many=False):
        box = tk.Frame(parent, bg=PANEL)
        box.pack(fill="both", expand=True)
        v = ttk.Treeview(box, columns=[c[0] for c in cols], show="tree headings" if tree else "headings",
                         selectmode="extended" if many else "browse")
        if tree:
            v.heading("#0", text=tree, anchor="w")
            v.column("#0", width=int(520 * self.s), stretch=True)
        for key, title, width, anchor in cols:
            v.heading(key, text=title, anchor=anchor)
            v.column(key, width=int(width * self.s), minwidth=int(60 * self.s), anchor=anchor,
                     stretch=key in ("path", "what", "hint"))
        for k, color in COLORS.items():
            v.tag_configure(k, foreground=color)
        sb = ttk.Scrollbar(box, command=v.yview)
        v.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        v.pack(side="left", fill="both", expand=True)
        v.bind("<<TreeviewSelect>>", lambda e: self._on_select(v))
        if not tree:
            v.bind("<Double-1>", lambda e: v.identify_row(e.y) and self.show_in_tree())
        return v

    def _draw_cards(self):
        for c in self.cards.winfo_children():
            c.destroy()
        places = [(root, tr("Диск {drive}", drive=root[:2]), total, free) for root, total, free in core.drives()]
        if self.folder:
            places.append((self.folder, os.path.basename(self.folder) or self.folder, 0, 0))
        s, w = self.s, int(205 * self.s)
        for place, title, total, free in places:
            c = tk.Canvas(self.cards, width=w, height=int(68 * s), bg=PANEL, cursor="hand2", highlightthickness=2,
                          highlightbackground=ACCENT if place == self.place else LINE)
            c.pack(side="left", padx=(0, 8))
            c.bind("<Button-1>", lambda e, p=place: self.pick(p))
            title = title if len(title) < 20 else title[:18] + "…"
            c.create_text(12 * s, 17 * s, text=title, fill=TEXT, anchor="w", font=("Segoe UI Semibold", 11))
            if not total:
                res = self.results.get(place)
                c.create_text(12 * s, 45 * s, text=fmt(res.root.size) if res else tr("папка"), fill=MUTED, anchor="w",
                              font=("Segoe UI", 10))
                continue
            part = 1 - free / total
            color = "#e5716f" if part > .9 else "#f2c76b" if part > .8 else "#7fd99a"
            c.create_text(w - 10 * s, 17 * s, text=f"{part:.0%}", fill=color, anchor="e", font=("Segoe UI", 10))
            c.create_rectangle(12 * s, 32 * s, w - 10 * s, 39 * s, fill="#343a47", width=0)
            c.create_rectangle(12 * s, 32 * s, 12 * s + (w - 22 * s) * part, 39 * s, fill=color, width=0)
            c.create_text(12 * s, 54 * s, text=tr("свободно {free} из {total}", free=fmt(free), total=fmt(total)), fill=MUTED,
                          anchor="w", font=("Segoe UI", 9))

    # ---------- сканирование ----------

    def set_language(self, code):
        if code == i18n.current:
            return
        if self.scanner or self.moving:
            self.lang.current(list(i18n.LANGUAGES).index(i18n.current))
            return
        i18n.use(code)
        save_settings(language=code)
        for w in self.root.winfo_children():
            w.destroy()
        self.targets, self.doomed, self.picked, self.steps = {}, {}, set(), {}
        self._build()
        self._draw_cards()
        if self.place in self.results:
            self._show_result()
            self.btn.configure(text=tr("Сканировать заново"))

    def pick(self, place):
        if self.scanner:
            return
        self.place = place
        self._draw_cards()
        if place in self.results:
            self._show_result()
        else:
            self.scan()

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.root, title=tr("Какую папку разобрать?"), mustexist=True)
        if path and not self.scanner:
            path = os.path.abspath(path)
            if len(path) > 3:
                self.folder = path
            self.pick(path)

    def scan(self):
        if self.scanner:
            self.scanner.cancel()
            self.btn.configure(text=tr("Останавливаю…"), state="disabled")
            return
        drive = self.place
        scanner = self.scanner = core.Scanner(drive)
        self.btn.configure(text=tr("Остановить"))
        self.started = time.time()

        def work():
            try:
                res = scanner.run()
                old, warn = [], ""
                if res:
                    old = core.history(drive, SNAPSHOTS)
                    try:
                        core.save_snapshot(res, SNAPSHOTS, keep=60)
                    except OSError as e:
                        warn = " " + tr("Снимок для сравнения не сохранён: {error}.", error=e.strerror)
                self.events.put(("done", drive, res, old, warn))
            except Exception as e:
                self.events.put(("error", drive, e, None, ""))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                if event[0] == "update":
                    self._update_checked(*event[1:])
                    continue
                if event[0] == "tray":      # не отсюда: программа может закрыться посреди _poll
                    self.root.after(1, {"open": self.show, "scan": self._tray_scan, "exit": self._tray_exit}[event[1]])
                    continue
                kind, drive, res, old, warn = event
                self.scanner = None
                self.btn.configure(text=tr("Сканировать заново"), state="normal")
                if kind == "error":
                    self.status.configure(text=tr("Сканирование не удалось."))
                    messagebox.showerror(tr("Ошибка"), tr("Не удалось просканировать {path}\n\n{error}", path=drive, error=res))
                elif res is None:
                    self.status.configure(text=tr("Сканирование остановлено."))
                else:
                    self.results[drive], self.old_snaps[drive] = res, old
                    self._draw_cards()
                    self._show_result(warn)
        except queue.Empty:
            pass
        sc = self.scanner
        if sc and not sc.stop:
            where = sc.current if len(sc.current) < 60 else "…" + sc.current[-58:]
            files = f"{sc.files:,}".replace(",", " ")
            self.status.configure(text=tr("Сканирую: {bytes}, файлов: {files}   {where}", bytes=fmt(sc.bytes), files=files, where=where))
        self.root.after(120, self._poll)

    # ---------- заполнение вкладок ----------

    def _put(self, view, iid, path, node, info):
        self.targets[(str(view), iid)] = (path, node, *info)

    def _clear(self, view):
        view.delete(*view.get_children())
        self.targets = {k: v for k, v in self.targets.items() if k[0] != str(view)}
        self.doomed = {k: v for k, v in self.doomed.items() if k[0] != str(view)}

    def _show_result(self, warn=""):
        res = self.results[self.place]
        files = f"{res.root.files:,}".replace(",", " ")
        at = dict(place=self.place, time=time.strftime("%H:%M", time.localtime(res.time)), files=files,
                  size=fmt(res.root.size), used=fmt(res.used))
        text = tr("{place} в {time}: файлов {files}, найдено {size} из {used} занятых.", **at) if res.used else \
            tr("{place} в {time}: файлов {files}, найдено {size}.", **at)
        if res.denied:
            text += " " + tr("Недоступных папок: {count}.", count=len(res.denied))
            if not core.is_admin():
                text += " " + tr("Чтобы увидеть и их, запустите программу от имени администратора.")
        self.status.configure(text=text + warn)
        self.items = core.breakdown(res)
        self.filter = None
        self._fill_main()
        self._fill_plan()
        self._fill_history()
        self._fill_move()
        self._fill_tree()
        self._fill_files()
        options = [tr("Новые и изменённые файлы за 7 дней"), tr("Новые и изменённые файлы за 30 дней")]
        for scan in self.old_snaps[self.place]:
            options.append(tr("Рост со скана {date}", date=stamp(scan.time)))
        self.period.configure(values=options)
        self.period.current(0)
        self._fill_new()
        self._show_details(None)

    def _fill_chips(self):
        for w in self.chips.winfo_children():
            w.destroy()
        sums = {}
        for i in self.items:
            v = i.info[1]
            sums[v] = sums.get(v, 0) + i.size
        for key in (None, "safe", "careful", "yours", "system", "unknown"):
            if key and key not in sums:
                continue
            total = sum(sums.values()) if key is None else sums[key]
            on = key == self.filter
            chip = tk.Label(self.chips, text=f"{tr(VERDICTS[key]) if key else tr('Всё')}  {fmt(total)}",
                            bg="#34405a" if on else "#2b303b", fg=COLORS.get(key, TEXT), padx=12, pady=5,
                            cursor="hand2", font=("Segoe UI Semibold", 10))
            chip.pack(side="left", padx=(0, 6))
            chip.bind("<Button-1>", lambda e, k=key: self._set_filter(k))

    def _set_filter(self, key):
        self.filter = key
        self._fill_main()

    def _fill_main(self):
        self._fill_chips()
        v, res = self.v_main, self.results[self.place]
        self._clear(v)
        used = res.used or res.root.size or 1
        top = max((i.size for i in self.items), default=used) / used
        for i in self.items:
            info = i.info
            if self.filter and info[1] != self.filter:
                continue
            iid = v.insert("", "end", tags=(info[1],), values=(
                fmt(i.size), bar(i.size / used, top), info[0], tr(VERDICTS[info[1]]), i.path))
            self._put(v, iid, i.path, i.node, info)
            if not i.rest:
                self.doomed[(str(v), iid)] = ([(i.path, i.size)], info[1])
        if not self.filter:
            for size, title, text in (
                (res.root.size - sum(i.size for i in self.items), tr("Всё остальное: мелкие папки и файлы"),
                 tr("Каждая из них мала. Посмотреть их можно на вкладке «Папки».")),
                (res.unseen, tr("Служебные данные диска и недоступные папки"),
                 tr("Таблицы файловой системы, теневые копии и папки, которые Windows не дала прочитать.")),
            ):
                if size > core.MB:
                    iid = v.insert("", "end", tags=("unknown",), values=(
                        fmt(size), bar(size / used, top), title, "", ""))
                    self._put(v, iid, None, None, (title, None, text))

    def _fill_plan(self):
        v = self.v_plan
        self._clear(v)
        self.picked, self.steps = set(), {}
        for step in core.cleanup_plan(self.results[self.place], can_move=bool(core.move_targets(self.place))):
            where = step.paths[0] + ("  " + tr("и ещё мест: {count}", count=len(step.paths) - 1) if len(step.paths) > 1 else "")
            iid = v.insert("", "end", tags=(step.verdict,), values=(
                "☐", fmt(step.gain), step.title, tr(VERDICTS[step.verdict]), where))
            self.steps[iid] = step
            self._put(v, iid, step.paths[0], step.node, (step.title, step.verdict, step.how))
            if step.verdict == "safe":
                self.doomed[(str(v), iid)] = (list(zip(step.paths, step.sizes)), step.verdict)
        self._plan_total()

    def _plan_all(self):
        safe = {i for i, step in self.steps.items() if step.verdict == "safe"}
        self.picked = set() if self.picked >= safe else self.picked | safe
        for iid in self.steps:
            self.v_plan.set(iid, "on", "☑" if iid in self.picked else "☐")
        self._plan_total()
        self._on_select(self.v_plan)

    def _plan_total(self):
        safe = {i for i, step in self.steps.items() if step.verdict == "safe"}
        self.b_all.configure(text=tr("Снять отметки") if safe and self.picked >= safe else tr("Отметить всё безопасное"))
        free = shutil.disk_usage(self.place).free
        if self.picked:
            gain = sum(self.steps[i].gain for i in self.picked)
            text = tr("Отмечено: до {gain}. Свободно станет {free} вместо {now}.", gain=fmt(gain),
                      free=fmt(free + gain), now=fmt(free))
        else:
            safe = sum(step.gain for step in self.steps.values() if step.verdict == "safe")
            text = tr("Безопасно можно освободить до {safe}. Отметьте, что хотите убрать.", safe=fmt(safe))
        self.plan_sum.configure(text=text)

    def _plan_toggle(self, iid):
        if iid in self.steps:
            self.picked ^= {iid}
            self.v_plan.set(iid, "on", "☑" if iid in self.picked else "☐")
            self._plan_total()
            self._on_select(self.v_plan)

    def _plan_click(self, e):
        if self.v_plan.identify_region(e.x, e.y) == "cell" and self.v_plan.identify_column(e.x) == "#1":
            self._plan_toggle(self.v_plan.identify_row(e.y))

    def _fill_move(self):
        v = self.v_move
        self._clear(v)
        moved = relocate.records(MOVED)
        for rec in moved:
            title = os.path.basename(rec["src"])
            rule = rules.match(tuple(x for x in os.path.splitdrive(rec["src"])[1].lower().split("\\") if x))
            title = tr(rule.title).replace("{name}", title) if rule else tr("Папка «{name}»", name=title)
            iid = v.insert("", "end", tags=("safe",), values=(
                fmt(rec["size"]), title, tr("перенесено на {drive}", drive=rec["dst"][:2]), rec["src"]))
            self._put(v, iid, rec["src"], None, (
                title, None, tr("Лежит здесь: {path}. На старом месте ссылка, программы работают как раньше. Папку на новом диске не удаляйте: это и есть ваши данные.", path=rec["dst"])))
        res = self.results.get(self.place)
        for n in sorted((n for n in res.nodes if n.rule and n.rule.pattern in rules.MOVES) if res else (),
                        key=lambda n: -n.size):
            iid = v.insert("", "end", tags=("careful",), values=(
                fmt(n.size), core.describe(n)[0], tr("на диске {drive}, можно перенести", drive=n.path[:2]), n.path))
            self._put(v, iid, n.path, n, (core.describe(n)[0], None, tr(rules.MOVE_HOW)))
        self.move_sum.configure(text=tr("Перенос освобождает место без удаления. Здесь папки, которые переносить безопаснее "
                                     "всего. Любую другую выберите на вкладке «Папки»."))

    def _fill_history(self):
        v, res, old = self.v_hist, self.results[self.place], self.old_snaps[self.place]
        self._clear(v)
        used = res.used or res.root.size
        change = used - old[0].used if old else 0
        scans = [core.Scan(None, res.time, used, change)] + old
        for n, x in enumerate(scans):
            sign = "+" if x.change > 0 else ""
            date = stamp(x.time)
            iid = v.insert("", "end", iid=str(n), values=(
                date, fmt(x.used), fmt(res.total - x.used) if res.total else "", sign + fmt(x.change) if n < len(scans) - 1 else "",
                tr("последний скан") if n == 0 else tr("двойной щелчок: что выросло с этого дня")))
            self._put(v, iid, None, None, (tr("Скан {date}", date=date), None, tr("Было занято {used}.", used=fmt(x.used))))
        if old:
            first, diff = old[-1], used - old[-1].used
            day = stamp(first.time, clock=False)
            text = (tr("С {day} занято стало на {size} больше.", day=day, size=fmt(diff)) if diff >= 0 else
                    tr("С {day} занято стало на {size} меньше.", day=day, size=fmt(-diff)))
        else:
            text = tr("Это первый скан. Открывайте программу раз в неделю, и здесь будет видно, что и когда выросло.")
        self.hist_sum.configure(text=text)

    def _hist_open(self, e):
        iid = self.v_hist.identify_row(e.y)
        if iid and iid != "0":
            self.period.current(int(iid) + 1)
            self._fill_new()
            self.tabs.select(self.t_new)

    def _fill_tree(self):
        self._clear(self.v_tree)
        root = self.results[self.place].root
        iid = self._add_folder("", root, root.size)
        self.v_tree.item(iid, open=True)
        self._expand(iid)

    def _add_folder(self, parent, node, whole):
        v, part = self.v_tree, node.size / whole if whole else 0
        info = core.describe(node)
        iid = v.insert(parent, "end", text=" " + node.name, tags=(info[1],), values=(
            fmt(node.size), bar(part), f"{node.files:,}".replace(",", " "),
            fmt(node.r30) if node.r30 else ""))
        if node.children or node.big:
            v.insert(iid, "end", iid=iid + "?", text="…")
        self._put(v, iid, node.path, node, info)
        self.doomed[(str(v), iid)] = ([(node.path, node.size)], info[1])
        return iid

    def _expand(self, iid):
        v = self.v_tree
        if not v.exists(iid + "?"):
            return
        v.delete(iid + "?")
        node = self.targets[(str(v), iid)][1]
        rows = sorted([(c.size, c, None) for c in node.children] + [(f.size, node, f) for f in node.big],
                      key=lambda r: -r[0])
        shown = rows[:200]
        for size, n, f in shown:
            if f is None:
                self._add_folder(iid, n, node.size)
                continue
            part = size / node.size if node.size else 0
            info = core.describe(n, f)
            fid = v.insert(iid, "end", text=" " + f.name, tags=(info[1],),
                           values=(fmt(size), bar(part), tr("файл"), ""))
            self._put(v, fid, os.path.join(n.path, f.name), None, info)
            self.doomed[(str(v), fid)] = ([(os.path.join(n.path, f.name), size)], info[1])
        left = node.size - sum(r[0] for r in shown)
        if left >= core.KB:
            part = left / node.size
            rest = v.insert(iid, "end", text=" " + tr("Мелкие файлы"), tags=("unknown",),
                            values=(fmt(left), bar(part), "", ""))
            self._put(v, rest, node.path, None, (tr("Мелкие файлы в этой папке"), None, tr("Файлы меньше 10 МБ.")))

    def _fill_files(self):
        v = self.v_files
        self._clear(v)
        for f, node in self.results[self.place].big_files():
            info, path = core.describe(node, f), node.path
            date = stamp(f.ts, clock=False) if f.ts > 0 else ""
            iid = v.insert("", "end", tags=(info[1],), values=(fmt(f.size), f.name, date, path))
            self._put(v, iid, os.path.join(path, f.name), node, info)
            self.doomed[(str(v), iid)] = ([(os.path.join(path, f.name), f.size)], info[1])

    def _fill_new(self):
        res, v, k = self.results.get(self.place), self.v_new, self.period.current()
        if not res or k < 0:
            return
        self._clear(v)
        v.heading("size", text=tr("Новое") if k < 2 else tr("Выросло"))
        if k < 2:
            items = core.growth_recent(res, 7 if k == 0 else 30)
            total = res.root.r7 if k == 0 else res.root.r30
            self.new_sum.configure(text=tr("Всего: {total}. Показаны места от 50 МБ.", total=fmt(total)))
        else:
            try:
                old = core.load_snapshot(self.old_snaps[self.place][k - 2].path)
            except (OSError, ValueError, EOFError):
                self.new_sum.configure(text=tr("Этот снимок не читается, выберите другой."))
                return
            items = core.growth_since(res, old)
            diff = (res.used or res.root.size) - old["used"]
            text = (tr("Занято на {size} больше, чем тогда.", size=fmt(diff)) if diff >= 0 else
                    tr("Занято на {size} меньше, чем тогда.", size=fmt(-diff)))
            if not items:
                text += " " + tr("Ничего не выросло больше чем на 50 МБ.")
            self.new_sum.configure(text=text)
        for i in items:
            info = i.info
            iid = v.insert("", "end", tags=(info[1],),
                           values=(("+" if k >= 2 else "") + fmt(i.size), info[0], tr(VERDICTS[info[1]]), i.path))
            self._put(v, iid, i.path, i.node, info)

    def _tick_memory(self):
        try:
            if not self.hidden() and self.tabs.select() == str(self.t_mem):
                self._fill_memory()
        finally:
            self.root.after(3000, self._tick_memory)

    def _fill_memory(self):
        m, v = core.memory_status(), self.v_mem
        self.mem_sum.configure(
            text=tr("Занято {used} из {total} ({percent}). Вместе с файлом подкачки программы запросили {commit_used} из {commit_total}. Обновляется каждые 3 секунды.", used=fmt(m.used), total=fmt(m.total), percent=f"{m.used / m.total:.0%}", commit_used=fmt(m.commit_used), commit_total=fmt(m.commit_total)))
        procs = [p for p in core.processes() if p.private >= 10 * core.MB]
        alive = {p.name.lower() for p in procs}
        for iid in v.get_children():
            if iid not in alive:
                v.delete(iid)
        top = procs[0].private / m.total if procs else 1
        for n, p in enumerate(procs):
            iid, hint = p.name.lower(), tr(PROCESS_HINTS.get(p.name.lower(), ""))
            part = p.private / m.total
            vals = (fmt(p.private), bar(part, top), p.name, p.count, hint)
            if v.exists(iid):
                v.item(iid, values=vals)
                v.move(iid, "", n)
            else:
                v.insert("", n, iid=iid, values=vals)
            self._put(v, iid, None, None,
                      (p.name, None, hint or tr("Программа вам незнакома? Найдите её имя в интернете, прежде чем закрывать.")))

    # ---------- нижняя панель ----------

    def _view(self):
        """Таблица на открытой вкладке."""
        return {str(self.t_main): self.v_main, str(self.t_plan): self.v_plan, str(self.t_move): self.v_move,
                str(self.t_new): self.v_new, str(self.t_hist): self.v_hist, str(self.t_tree): self.v_tree,
                str(self.t_files): self.v_files, str(self.t_mem): self.v_mem}[self.tabs.select()]

    def _tab_changed(self, _=None):
        if self.tabs.select() == str(self.t_mem):
            self._fill_memory()
        self._on_select(self._view())

    def _chosen(self, view):
        """Что удалять: отмеченное в плане, в остальных таблицах выделенное. [([(путь, размер)], вердикт)]"""
        rows = self.picked if view is self.v_plan else view.selection()
        return [self.doomed[(str(view), i)] for i in rows if (str(view), i) in self.doomed]

    def _on_select(self, view):
        sel = view.selection()
        if view is not self._view():
            return
        self._show_details(self.targets.get((str(view), view.focus() if view.focus() in sel else sel[0]))
                           if sel else None)
        chosen = self._chosen(view)
        self.b_del.configure(state="normal" if chosen else "disabled",
                             text=tr("Удалить отмеченное…") if view is self.v_plan else tr("Удалить…"))
        if len(sel) > 1:
            self.d_title.configure(text=tr("Выбрано строк: {count}, {size}", count=len(sel), size=fmt(sum(size for rows, _ in chosen for _, size in rows))))
            self.d_verdict.configure(text="")
            self.d_text.configure(text=tr("Кнопка «Удалить…» покажет полный список перед удалением."))
            self.d_path.configure(text="")

    def _show_details(self, target):
        self.selected = target
        self.b_del.configure(state="disabled")
        path, node, title, verdict, text = target or (
            None, None, tr("Выберите строку"), None,
            tr("Здесь появится, что это такое и можно ли это удалять. "
            "Несколько строк выбираются с Ctrl или Shift."))
        self.d_title.configure(text=title)
        self.d_verdict.configure(text=tr(VERDICTS[verdict]) if verdict else "", fg=COLORS.get(verdict, MUTED))
        self.d_text.configure(text=text)
        self.d_path.configure(text=path or "")
        for b, on in ((self.b_open, path), (self.b_copy, path), (self.b_tree, node),
                      (self.b_move, path and os.path.isdir(path))):
            b.configure(state="normal" if on else "disabled")
        back = bool(path) and os.path.isjunction(path)
        self.b_move.configure(text=tr("Вернуть на место") if back else tr("Перенести на другой диск"))

    def open_explorer(self):
        path = self.selected and self.selected[0]
        if not path:
            return
        if not os.path.lexists(path):
            messagebox.showinfo(tr("Уже нет"), tr("Этого файла или папки больше нет. Просканируйте диск заново."))
        elif len(path) <= 3:
            os.startfile(path)
        else:
            subprocess.Popen(f'explorer /select,"{path}"')

    # ---------- значок возле часов ----------

    def start_tray(self):
        self.tray = tray.Tray(NAME, ICON, self._tray_menu, lambda name: self.events.put(("tray", name)), self._knock)
        self._tick_tip()

    def _tray_menu(self):
        """Вызывается из потока значка: только читаем."""
        return [("open", tr("Открыть")), ("scan", tr("Сканировать")), None, ("exit", tr("Выход"))]

    def _knock(self, elevated):
        """Запустили вторую копию (поток значка). Копии с правами администратора уступаем место."""
        leave = elevated and not core.is_admin() and not self.moving
        self.events.put(("tray", "exit" if leave else "open"))
        return leave

    def _tick_tip(self):
        lines = [NAME] + [root[:2] + " " + tr("свободно {free} из {total}", free=fmt(free), total=fmt(total))
                          for root, total, free in core.drives()]
        while len("\n".join(lines)) > 127:          # больше в подсказку не помещается
            lines.pop()
        self.tray.set_tip("\n".join(lines))
        self.root.after(TIP_EVERY, self._tick_tip)

    def hidden(self):
        return self.root.state() == "withdrawn"

    def show(self):
        if self.hidden():
            self._draw_cards()                      # пока окна не было видно, место могло измениться
            self.root.state(self.shape)
        elif self.root.state() == "iconic":         # deiconify забыл бы, что окно было развёрнутым
            ctypes.windll.user32.ShowWindow(ctypes.windll.user32.GetAncestor(self.root.winfo_id(), 2), 9)
        self.root.lift()
        self.root.focus_force()
        if self.pending and not self.moving:
            found, self.pending = self.pending, None
            UpdateWindow(self, found)

    def _tray_scan(self):
        self.show()
        if not self.scanner and not self.moving:
            self.scan()

    def _tray_exit(self):
        if self.moving:
            self.show()                             # объяснение, почему закрыться нельзя, покажет close
        self.close()

    def cross(self):
        """Крестик окна."""
        if not self.moving and self.tray and self.tray.visible and self.to_tray.get():
            self.shape = "zoomed" if self.root.state() == "zoomed" else "normal"
            self.root.withdraw()
        else:
            self.close()

    def close(self):
        if self.moving:
            messagebox.showinfo(tr("Подождите"), tr("Сначала дождитесь конца переноса или удаления или отмените его."))
            return
        if self.scanner:
            self.scanner.cancel()
        if self.tray:
            self.tray.stop()
        self.root.destroy()

    def _recover(self):
        try:
            for note in relocate.recover(MOVED):
                messagebox.showwarning(tr("Прерванный перенос"), note)
        except (OSError, ValueError) as e:
            messagebox.showerror(tr("Журнал переносов"), tr("Не удалось проверить прошлые переносы:\n{error}", error=e))

    def delete_selected(self):
        chosen = self._chosen(self._view())
        if chosen and not self.moving and not self.scanner:
            DeleteWindow(self, chosen)

    def move_folder(self):
        path = self.selected and self.selected[0]
        if not path or self.moving or self.scanner:
            return
        if os.path.isjunction(path):
            return MoveWindow(self, path, back=True)
        reason = relocate.why_not(path)
        if not reason and not core.move_targets(path):
            reason = tr("Нужен ещё один постоянный диск с файловой системой NTFS.")
        if reason:
            messagebox.showinfo(tr("Эту папку не переношу"), reason)
        else:
            return MoveWindow(self, path, back=False)

    # ---------- обновление ----------

    def _update_button(self):
        self.b_update.configure(text=tr("Проверяю…") if self.checking else tr("Проверить обновления"),
                                state="disabled" if self.checking else "normal")

    def _auto_toggled(self):
        save_settings(auto_update=self.auto.get())
        self._auto_check()

    def _auto_tick(self):
        self._auto_check()
        self.root.after(NEXT_CHECK, self._auto_tick)

    def _auto_check(self):
        s = read_settings()
        if update.due(s.get("auto_update"), s.get("last_check"), time.time()):
            self.check_update(auto=True)

    def check_update(self, auto=False):
        if self.checking:
            return
        self.checking = True
        self._update_button()
        language = i18n.current

        def work():
            try:
                found = update.check(VERSION, language)
            except Exception as e:
                found = e
            self.events.put(("update", found, auto))
        threading.Thread(target=work, daemon=True).start()

    def _update_checked(self, found, auto):
        if self.moving:                         # идёт перенос или удаление: подождём
            self.root.after(1000, lambda: self._update_checked(found, auto))
            return
        self.checking = False
        self._update_button()
        title = tr("Проверить обновления")
        if auto:
            # Сама проверка не отвлекает: ни ошибок, ни «у вас последняя версия», ни того, от чего уже отказались
            save_settings(last_check=int(time.time()))
            if isinstance(found, update.Update) and found.version != read_settings().get("skipped"):
                self._offer(found)
        elif found is None:
            messagebox.showinfo(title, tr("У вас последняя версия: {version}.", version=VERSION))
        elif isinstance(found, update.IntegrityError):
            messagebox.showerror(title, tr("Обновление не прошло проверку подлинности и не будет установлено."))
        elif isinstance(found, Exception):
            messagebox.showerror(title, tr("Не удалось проверить обновления: нет связи с GitHub. Попробуйте позже."))
        else:
            self._offer(found)

    def _offer(self, found):
        if not self.hidden():
            UpdateWindow(self, found)
            return
        self.pending = found                    # окно спрятано: уведомление, а предложим, когда его откроют
        self.tray.message(tr("Есть обновление"), tr("{name} {version}. Нажмите, чтобы обновить.", name=NAME, version=found.version))

    def make_shortcut(self):
        try:
            core.create_shortcut(os.path.abspath(__file__), NAME, icon=ICON if os.path.exists(ICON) else None)
        except (OSError, subprocess.SubprocessError) as e:
            messagebox.showerror(tr("Ярлык не создан"), str(e))
            return
        messagebox.showinfo(tr("Готово"), tr("На рабочем столе появился ярлык «{name}».\n\nЕсли перенесёте папку программы, создайте ярлык заново.", name=NAME))

    def copy_path(self):
        if self.selected and self.selected[0]:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.selected[0])

    def show_in_tree(self):
        node = self.selected and self.selected[1]
        if not node:
            return
        chain = []
        while node:
            chain.append(node)
            node = node.parent
        v = self.v_tree
        iid = v.get_children()[0]
        for n in reversed(chain[:-1]):
            self._expand(iid)
            v.item(iid, open=True)
            nxt = next((c for c in v.get_children(iid)
                        if self.targets.get((str(v), c), (0, None))[1] is n), None)
            if nxt is None:         # папка мельче 200 самых крупных соседей
                break
            iid = nxt
        self._expand(iid)
        v.item(iid, open=True)
        self.tabs.select(self.t_tree)
        v.selection_set(iid)
        v.focus(iid)
        v.see(iid)


class MoveWindow:
    """Окно переноса: куда, что закрыть, ход работы."""

    def __init__(self, app, path, back):
        self.app, self.path, self.back = app, path, back
        self.events, self.stop, self.busy = queue.Queue(), False, False
        self.owners, self.waiting, self.quiet = relocate.programs_for(path), False, 0
        app.moving = True
        w = self.win = tk.Toplevel(app.root, bg=BG)
        w.title(tr("Вернуть на место") if back else tr("Перенести на другой диск"))
        w.transient(app.root)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        box = tk.Frame(w, bg=BG)
        box.pack(padx=22, pady=18)
        wrap = int(560 * app.s)

        def text(value, **kw):
            label = app._label(box, value, wraplength=wrap, **kw)
            label.pack(fill="x", pady=(0, 8))
            return label
        text(path, bold=True)
        if back:
            text(tr("Папка вернётся на старое место, ссылка исчезнет, копия на другом диске будет удалена."))
        else:
            self.targets = core.move_targets(path)
            row = tk.Frame(box, bg=BG)
            row.pack(fill="x", pady=(0, 8))
            app._label(row, tr("Куда:"), MUTED).pack(side="left", padx=(0, 8))
            self.choice = ttk.Combobox(row, state="readonly", width=34,
                                       values=[tr("Диск {drive}, свободно {free}", drive=d[:2], free=fmt(f)) for d, f in self.targets])
            self.choice.current(0)
            self.choice.pack(side="left")
            text(tr("Файлы скопируются и сверятся с оригиналом. Потом оригинал удалится, а на его месте останется "
                 "ссылка: программы будут работать как раньше. Если что-то пойдёт не так, всё останется на месте. "
                 "Вернуть папку можно на вкладке «Перенос»."))
        if relocate.programs_for(path):
            text(tr("Программу, которой принадлежит папка, надо закрыть полностью: и в трее, и в терминалах. "
                 "Можно нажать кнопку сейчас: перенос начнётся сам, как только она закроется."),
                 fg=COLORS["careful"])
        self.bar = ttk.Progressbar(box, length=wrap, maximum=1000)
        self.bar.pack(fill="x", pady=(4, 6))
        self.info = text("", fg=MUTED)
        btns = tk.Frame(box, bg=BG)
        btns.pack(fill="x")
        self.go = ttk.Button(btns, text=tr("Вернуть") if back else tr("Перенести"), style="Main.TButton", command=self.start)
        self.go.pack(side="right")
        self.cancel = ttk.Button(btns, text=tr("Отмена"), command=self.close)
        self.cancel.pack(side="right", padx=8)
        w.grab_set()
        self._poll()

    def start(self):
        self.go.configure(state="disabled")
        self.waiting, self.quiet = True, 0
        self._wait()

    def _wait(self):
        """Ждёт, пока программа закроется, и тогда начинает."""
        if not self.waiting or not self.win.winfo_exists():
            return
        open_now = core.running(self.owners)
        self.quiet = 0 if open_now else self.quiet + 1
        if not self.owners or self.quiet >= 3:      # три секунды подряд никого: закрылась, а не перезапускается
            self.waiting = False
            self._begin()
            return
        if open_now:
            self.info.configure(fg=COLORS["careful"], text=tr(
                "Жду, пока закроется: {names}. Перенос начнётся сам, это окно не закрывайте.", names=", ".join(open_now)))
        self.win.after(1000, self._wait)

    def _begin(self):
        self.busy, self.stop = True, False

        def progress(*a):
            if a[0] == "swap" and core.running(self.owners):
                raise relocate.MoveError(tr("Программа снова запустилась, поэтому перенос отменён. Папка на месте."))
            self.events.put(a)
        args = dict(progress=progress, cancelled=lambda: self.stop)
        if not self.back:
            dst = relocate.destination(self.path, self.targets[self.choice.current()][0])

        def work():
            try:
                note = relocate.move_back(self.path, MOVED, **args) if self.back else \
                    relocate.move(self.path, dst, MOVED, **args)
                self.events.put(("done", note))
            except relocate.Cancelled:
                self.events.put(("fail", tr("Отменено, папка осталась на месте.")))
            except Exception as e:
                self.events.put(("fail", str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        last = None
        while not self.events.empty():
            last = self.events.get()
            if last[0] in ("done", "fail"):
                break
        if last and last[0] == "done":
            self.busy = False
            self.close()
            messagebox.showinfo(tr("Готово"), last[1] or (tr("Папка вернулась на место.") if self.back else
                                                      tr("Папка перенесена, место освободилось.")))
            self.app.results = {k: v for k, v in self.app.results.items() if k == self.app.place}
            self.app.scan()
            return
        if last and last[0] == "fail":
            self.busy = False
            self.go.configure(state="normal")
            self.cancel.configure(state="normal")
            self.bar.configure(value=0)
            self.info.configure(text=last[1], fg=COLORS["system"])
        elif last:
            stage, done, total, name = last
            self.bar.configure(value=1000 * done / total if total else 1000)
            self.info.configure(fg=MUTED, text=tr("{done} из {total}", done=fmt(done), total=fmt(total)) if stage == "copy"
                                else tr("Подменяю папку…") if stage == "swap" else tr("Удаляю старую копию…"))
            if stage != "copy":
                self.cancel.configure(state="disabled")
        self.win.after(100, self._poll)

    def close(self):
        if self.busy:               # ждём, пока поток аккуратно остановится
            self.stop = True
            return
        self.waiting = False
        self.app.moving = False
        self.win.destroy()


class DeleteWindow:
    """Показывает полный список, спрашивает «в корзину или насовсем» и удаляет."""

    def __init__(self, app, chosen):
        self.app, self.stop, self.busy, self.result = app, False, False, None
        self.progress = (0, "")
        self.protected = [DATA] + [rec["dst"] for rec in relocate.records(MOVED)]
        sizes, verdicts = {}, {}
        for rows, verdict in chosen:
            for p, size in rows:
                sizes[p] = size
                verdicts[p] = verdict
        tops = remove.top_level(sizes)
        reasons = {p: remove.why_not(p, self.protected) for p in tops}
        self.paths = [p for p in tops if not reasons[p]]
        refused = [p for p in tops if reasons[p]]
        self.total = sum(sizes[p] for p in self.paths)
        self.risky = [p for p in self.paths if verdicts[p] != "safe"]
        if not self.paths:
            messagebox.showinfo(tr("Это удалить нельзя"), "\n\n".join(f"{p}\n{reasons[p]}" for p in refused[:5]))
            return
        app.moving = True
        w = self.win = tk.Toplevel(app.root, bg=BG)
        w.title(tr("Удаление"))
        w.transient(app.root)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        box = tk.Frame(w, bg=BG)
        box.pack(padx=22, pady=18)
        wrap = int(640 * app.s)

        def text(value, **kw):
            label = app._label(box, value, wraplength=wrap, **kw)
            label.pack(fill="x", pady=(0, 8))
            return label
        text(tr("Удалить {total}?", total=fmt(self.total)), bold=True, size=13)
        lines = [f"{fmt(sizes[p]).rjust(9)}   {p}" for p in sorted(self.paths, key=lambda p: -sizes[p])] + [f"{tr('не удалю')}   {p}\n            {reasons[p]}" for p in refused]
        frame = tk.Frame(box, bg=PANEL)
        frame.pack(fill="x", pady=(0, 10))
        area = tk.Text(frame, height=min(10, len(lines) + len(refused) + 1), width=88, bg=PANEL, fg=TEXT, bd=0, padx=10,
                       pady=8, font=("Consolas", 9), wrap="char", highlightthickness=0)
        area.insert("1.0", "\n".join(lines))
        area.tag_add("row", "1.0", "end")
        area.tag_configure("row", lmargin2=int(95 * app.s))      # перенос длинного пути с отступом
        area.configure(state="disabled")
        sb = ttk.Scrollbar(frame, command=area.yview)
        area.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        area.pack(side="left", fill="both", expand=True)
        only_bin = all(p.lower().endswith("\\$recycle.bin") for p in self.paths)
        per_drive = {}
        for p in self.paths:
            per_drive[p[:2].upper()] = per_drive.get(p[:2].upper(), 0) + sizes[p]
        problem = "" if only_bin else next(
            filter(None, (remove.bin_problem(d + "\\", size) for d, size in per_drive.items())), "")
        # Кэши в корзине бессмысленны: место не освободится. Всё остальное по умолчанию можно вернуть.
        self.mode = tk.StringVar(w, "bin" if self.risky and not problem else "gone")
        ttk.Radiobutton(box, text=tr("В корзину: можно вернуть, но место освободится только после её очистки"),
                        variable=self.mode, value="bin", command=self._mode,
                        state="disabled" if only_bin or problem else "normal").pack(anchor="w")
        ttk.Radiobutton(box, text=tr("Насовсем: место освободится сразу, вернуть будет нельзя"),
                        variable=self.mode, value="gone", command=self._mode).pack(anchor="w", pady=(2, 10))
        if problem and self.risky:
            text(problem + " " + tr("Поэтому удалить можно только насовсем."), fg=COLORS["careful"])
        if any(v in ("careful", "unknown") for v in (verdicts[p] for p in self.paths)):
            text(tr("В списке есть то, о чём программа предупреждает: «Осторожно» или «Неизвестно». "
                 "Проверьте, что это вам точно не нужно."), fg=COLORS["careful"])
        if any("\\onedrive" in p.lower() for p in self.paths):
            text(tr("Файлы из OneDrive удалятся и в облаке."), fg=COLORS["careful"])
        if not self.risky:
            text(tr("У кэшей удалится только содержимое, сами папки останутся. Закройте программы, чей кэш чистите: "
                 "занятые файлы просто останутся на месте."), fg=MUTED)
        self.bar = ttk.Progressbar(box, length=wrap, maximum=1000)
        self.bar.pack(fill="x", pady=(4, 6))
        self.info = text("", fg=MUTED)
        btns = tk.Frame(box, bg=BG)
        btns.pack(fill="x")
        self.go = ttk.Button(btns, style="Danger.TButton", command=self.start)
        self.go.pack(side="right")
        self.cancel = ttk.Button(btns, text=tr("Отмена"), command=self.close)
        self.cancel.pack(side="right", padx=8)
        self._mode()
        w.grab_set()
        self.cancel.focus_set()
        self._poll()

    def _mode(self):
        self.go.configure(text=tr("В корзину") if self.mode.get() == "bin" else tr("Удалить насовсем"))

    def start(self):
        names = {n for p in self.paths for n in relocate.programs_for(p)}
        open_now = core.running(names)
        if open_now:
            self.info.configure(text=tr("Ещё работает: {names}. Закройте и нажмите снова.", names=", ".join(open_now)),
                                fg=COLORS["system"])
            return
        forever = self.mode.get() == "gone"
        if forever and self.risky and not messagebox.askyesno(
                tr("Удалить насовсем?"), tr("{total} будет удалено мимо корзины. Вернуть не получится.", total=fmt(self.total)),
                icon="warning", default="no", parent=self.win):
            return
        self.busy = True
        self.go.configure(state="disabled")
        hwnd = ctypes.windll.user32.GetAncestor(self.win.winfo_id(), 2)

        def work():
            try:
                if forever:
                    self.result = remove.delete(self.paths, self.protected, cancelled=lambda: self.stop,
                                                progress=lambda *a: setattr(self, "progress", a))
                else:
                    ctypes.windll.ole32.CoInitializeEx(None, 2)
                    self.result = remove.recycle(self.paths, self.protected, hwnd)
            except Exception as e:
                self.result = e
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        if self.result is None:
            if self.busy:
                done, name = self.progress
                self.bar.configure(value=1000 * min(1, done / self.total) if self.total else 0)
                self.info.configure(fg=MUTED, text=tr("Удалено {done}   …{name}", done=fmt(done), name=name[-70:]) if name else tr("Удаляю…"))
            self.win.after(100, self._poll)
            return
        self.busy = False
        self.close()
        res = self.result
        if isinstance(res, Exception):
            messagebox.showerror(tr("Не получилось"), str(res))
        elif isinstance(res, list):
            if res:
                messagebox.showwarning(tr("Удалено не всё"), tr("Осталось на месте:") + "\n" + "\n".join(res[:8]))
            else:
                messagebox.showinfo(tr("Готово"), tr("Всё в корзине. Место освободится, когда вы её очистите: "
                                              "правый клик по корзине или строка «Корзина» на вкладке «Как освободить»."))
        else:
            text = (tr("Остановлено.") + " " if res.cancelled else "") + tr("Освобождено {freed}.", freed=fmt(res.freed))
            if res.failed:
                text += "\n\n" + tr("Не удалось удалить: {count}. Эти файлы заняты программами или нужны права администратора. Например:",
                                    count=len(res.failed)) + "\n" + "\n".join(res.failed[:4])
            if res.fresh:
                text += "\n\n" + tr("Оставлены временные файлы моложе суток: {count}. Они могут быть ещё нужны.", count=res.fresh)
            messagebox.showinfo(tr("Готово"), text)
        self.app.results = {k: v for k, v in self.app.results.items() if k == self.app.place}
        self.app.scan()

    def close(self):
        if self.busy:
            self.stop = True
            return
        self.app.moving = False
        self.win.destroy()
        self.mode = None            # переменные Tk должны исчезать в главном потоке


class UpdateWindow:
    """Что нового, «Обновить сейчас» и загрузка."""

    def __init__(self, app, found):
        self.app, self.found, self.stop, self.busy, self.result = app, found, False, False, None
        self.accepted = False
        self.progress = (0, found.manifest.size)
        app.moving = True               # на время окна другие действия закрыты
        w = self.win = tk.Toplevel(app.root, bg=BG)
        w.title(tr("Есть обновление"))
        w.transient(app.root)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.close)
        box = tk.Frame(w, bg=BG)
        box.pack(padx=22, pady=18)
        wrap = int(560 * app.s)
        app._label(box, tr("Вышла версия {version}, у вас {current}.", version=found.version, current=VERSION),
                   bold=True, size=13, wraplength=wrap).pack(fill="x", pady=(0, 8))
        if found.notes.strip():         # текст пришёл из сети: показываем как есть, без ссылок и разметки
            notes = tk.Text(box, height=9, width=68, bg=PANEL, fg=TEXT, bd=0, padx=12, pady=10, wrap="word",
                            font=("Segoe UI", 10), highlightthickness=0)
            notes.insert("1.0", found.notes.strip())
            notes.configure(state="disabled")
            notes.pack(fill="x", pady=(0, 10))
        hint = tr("Программа закроется, установит обновление и откроется снова. Настройки и история сохранятся.") \
            if INSTALLED else tr("Вы запускаете программу из исходников, поэтому обновите их сами.")
        self.info = app._label(box, hint, MUTED, wraplength=wrap)
        self.info.pack(fill="x", pady=(0, 6))
        self.bar = ttk.Progressbar(box, length=wrap, maximum=1000)
        btns = tk.Frame(box, bg=BG)
        btns.pack(side="bottom", fill="x", pady=(6, 0))
        self.go = ttk.Button(btns, style="Main.TButton", command=self.start,
                             text=tr("Обновить сейчас") if INSTALLED else tr("Открыть страницу загрузки"))
        self.go.pack(side="right")
        self.later = ttk.Button(btns, text=tr("Позже"), command=self.close)
        self.later.pack(side="right", padx=8)
        w.grab_set()
        self._poll()

    def start(self):
        self.accepted = True
        if not INSTALLED:
            webbrowser.open(update.RELEASES + "/latest")
            self.close()
            return
        self.busy, self.stop, self.result = True, False, None
        self.go.configure(state="disabled")
        self.later.configure(text=tr("Отмена"))
        self.bar.pack(fill="x", pady=(0, 6))

        def work():
            try:
                self.result = update.download(self.found, UPDATES, cancelled=lambda: self.stop,
                                              progress=lambda *a: setattr(self, "progress", a))
            except Exception as e:
                self.result = e
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        if not self.win.winfo_exists():
            return
        if self.busy:
            done, total = self.progress
            self.bar.configure(value=1000 * done / total)
            self.info.configure(fg=MUTED, text=tr("Скачиваю обновление: {done} из {total}", done=fmt(done), total=fmt(total)))
        if self.busy and self.result is not None:
            self.busy = False
            if isinstance(self.result, update.Cancelled):
                self.close()
                return
            if not isinstance(self.result, Exception):
                try:
                    update.launch(self.result)
                except OSError:
                    self._fail(tr("Не удалось запустить установщик обновления."))
                else:
                    self.close()
                    self.app.close()    # установщик ждёт, пока программа закроется
                    return
            elif isinstance(self.result, update.IntegrityError):
                self._fail(tr("Обновление не прошло проверку подлинности и не будет установлено."))
            else:
                self._fail(tr("Не удалось скачать обновление. Попробуйте позже."))
        self.win.after(100, self._poll)

    def _fail(self, text):
        self.info.configure(text=text, fg=COLORS["system"])
        self.bar.pack_forget()
        self.go.configure(state="normal")
        self.later.configure(text=tr("Позже"))

    def close(self):
        if self.busy:
            self.stop = True
            return
        if not self.accepted:           # «Позже»: сама программа эту версию больше не предложит, кнопка - да
            save_settings(skipped=self.found.version)
        self.app.moving = False
        self.win.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DiskLens")
    except (AttributeError, OSError):
        pass
    # app.pyw --move ПАПКА: сразу открыть перенос и ждать, пока программа закроется
    path = sys.argv[2] if len(sys.argv) == 3 and sys.argv[1] == "--move" else None
    if not tray.claim(core.is_admin(), wait=0 if path else 5):
        return                      # программа уже открыта, её окно показано
    os.makedirs(DATA, exist_ok=True)
    i18n.use(read_language())
    shutil.rmtree(UPDATES, ignore_errors=True)      # установщик прошлого обновления больше не нужен
    root = tk.Tk()
    app = App(root, autoscan=not path)
    app.start_tray()
    if path:
        def open_move():
            app.selected = (os.path.abspath(path), None, "", None, "")
            window = app.move_folder() if not os.path.isjunction(path) else None
            if window:
                window.start()
        root.after(400, open_move)
    root.mainloop()


if __name__ == "__main__":
    main()
