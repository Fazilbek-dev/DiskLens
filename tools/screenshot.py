"""Снимки окна для README на выдуманных данных: python tools/screenshot.py код файл.png [вкладка] (нужен Pillow).

Настоящие диски и папки сюда не попадают.
"""
import ctypes
import os
import sys
import tempfile
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import core  # noqa: E402
import i18n  # noqa: E402

GB, MB = core.GB, core.MB
DEMO = {
    "hiberfil.sys": 12.7 * GB, "pagefile.sys": 15.5 * GB,
    "Windows": {"System32": {"files.dll": 14.2 * GB}, "WinSxS": {"a": 5.1 * GB}, "Installer": {"a.msi": 2.4 * GB}},
    "Program Files": {"Blender": {"blender.exe": 1.3 * GB}, "Office": {"office.exe": 3.2 * GB}},
    "Games": {"Space Trader": {"game.exe": 80 * MB, "data": {"world.pak": 38.4 * GB}}},
    "Users": {"alex": {
        "Downloads": {"setup.exe": 2.1 * GB, "archive.zip": 4.6 * GB}, "Videos": {"capture.mp4": 9.8 * GB},
        "Documents": {"notes.docx": 1.1 * GB}, ".ollama": {"models": 7.9 * GB},
        "code": {"shop": {"package.json": 1, ".git": {"pack": 900 * MB}, "node_modules": {"lib": 1.7 * GB}},
                 "Robot Game": {"Assets": {"a": 3.4 * GB}, "ProjectSettings": {"s": 1}, "Library": {"b": 11.2 * GB}}},
        "AppData": {"Local": {"Temp": {"tmp": 6.3 * GB}, "NVIDIA": {"DXCache": {"c": 8.8 * GB}},
                              "pip": {"cache": {"w": 3.7 * GB}}, "npm-cache": {"w": 2.2 * GB},
                              "Docker": {"disk.vhdx": 18.6 * GB}},
                    "Roaming": {"Telegram Desktop": {"tdata": {"user_data": {"media_cache": {"m": 2.9 * GB}}}}}},
    }},
}


def demo_result():
    res = core.Result("C:\\")
    now = time.time()

    def fill(node, spec):
        for name, v in spec.items():
            if isinstance(v, dict):
                fill(res.add(node, name), v)
            else:
                node.add_file(name, int(v), now - 5 * core.DAY, now - 7 * core.DAY, now - 30 * core.DAY)
    fill(res.root, DEMO)
    res.finalize()
    res.used, res.total = res.root.size + 300 * MB, 238 * GB
    res.free = res.total - res.used
    return res


def open_demo(code):
    loader = SourceFileLoader("app", os.path.join(ROOT, "app.pyw"))
    app = module_from_spec(spec_from_loader("app", loader))
    loader.exec_module(app)
    app.DATA = tempfile.mkdtemp()
    app.SNAPSHOTS, app.MOVED, app.SETTINGS = (os.path.join(app.DATA, n) for n in ("snapshots", "moved.json", "s.json"))
    res = demo_result()
    core.drives = lambda: [("C:\\", res.total, res.free), ("D:\\", 932 * GB, 410 * GB)]
    core.move_targets = lambda path: [("D:\\", 410 * GB)]
    app.shutil.disk_usage = lambda path: type("U", (), {"total": res.total, "used": res.used, "free": res.free})
    sys.frozen = True               # как в установленной программе
    i18n.use(code)
    root = app.tk.Tk()
    window = app.App(root, autoscan=False)
    window.place = "C:\\"
    window.results["C:\\"], window.old_snaps["C:\\"] = res, []
    window._draw_cards()
    window._show_result()
    return app, root, window


def shoot(root, path, title=False):
    from PIL import ImageGrab
    for _ in range(30):
        root.update()
        time.sleep(0.02)
    ImageGrab.grab(window=ctypes.windll.user32.GetAncestor(root.winfo_id(), 2)).save(path)


if __name__ == "__main__":
    code, path = sys.argv[1:3]
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    app, root, window = open_demo(code)
    tab = sys.argv[3] if len(sys.argv) > 3 else "main"
    window.tabs.select(getattr(window, "t_" + tab))
    if tab == "main":
        window.v_main.selection_set(window.v_main.get_children()[5])
    shoot(root, path)
