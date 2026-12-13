"""Значок возле часов и защита от второй копии программы. Чистый Windows API, без сторонних библиотек.

Значок живёт в своём потоке со своим невидимым окном. Tk из чужого потока трогать нельзя, поэтому
функции event и knock должны лишь положить событие в очередь.
"""
import ctypes
import threading
import time
from ctypes import wintypes

WINDOW = "DiskLensTray"         # по этому имени вторая копия находит первую
MUTEX = "DiskLensRunning"       # это же имя ждёт установщик (AppMutex)

WM_CLOSE, WM_DESTROY, WM_NULL, WM_CONTEXTMENU, WM_APP = 0x10, 0x02, 0x00, 0x7B, 0x8000
ICON_EVENT, KNOCK = WM_APP + 1, WM_APP + 2
CLICK, KEY, BALLOON_CLICK = 0x400, 0x401, 0x405
NIM_ADD, NIM_MODIFY, NIM_DELETE, NIM_SETVERSION = 0, 1, 2, 4
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO, NIF_SHOWTIP = 0x01, 0x02, 0x04, 0x10, 0x80
NIIF_USER, NIIF_LARGE_ICON, NIIF_RESPECT_QUIET_TIME = 0x04, 0x20, 0x80
SHOWN, LEAVING = 1, 2           # ответ первой копии: показала своё окно или закрывается
ERROR_ALREADY_EXISTS = 183

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("proc", WNDPROC), ("extra", ctypes.c_int), ("wextra", ctypes.c_int),
                ("instance", wintypes.HANDLE), ("icon", wintypes.HANDLE), ("cursor", wintypes.HANDLE),
                ("brush", wintypes.HANDLE), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]


class NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("hwnd", wintypes.HWND), ("id", wintypes.UINT), ("flags", wintypes.UINT),
                ("message", wintypes.UINT), ("icon", wintypes.HANDLE), ("tip", wintypes.WCHAR * 128),
                ("state", wintypes.DWORD), ("state_mask", wintypes.DWORD), ("info", wintypes.WCHAR * 256),
                ("version", wintypes.UINT), ("info_title", wintypes.WCHAR * 64), ("info_flags", wintypes.DWORD),
                ("guid", wintypes.DWORD * 4), ("balloon_icon", wintypes.HANDLE)]


def _api(dll, name, result, *args):
    f = getattr(dll, name)
    f.restype, f.argtypes = result, args
    return f


_user, _kernel, _shell = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "shell32"))
_H, _U, _W, _L, _B, _S = (wintypes.HANDLE, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.BOOL,
                          wintypes.LPCWSTR)
_P, _I = ctypes.c_void_p, ctypes.c_int
CreateMutex = _api(_kernel, "CreateMutexW", _H, _P, _B, _S)
CloseHandle = _api(_kernel, "CloseHandle", _B, _H)
GetModuleHandle = _api(_kernel, "GetModuleHandleW", _H, _S)
RegisterClass = _api(_user, "RegisterClassW", wintypes.ATOM, ctypes.POINTER(WNDCLASS))
UnregisterClass = _api(_user, "UnregisterClassW", _B, _S, _H)
CreateWindow = _api(_user, "CreateWindowExW", _H, _U, _S, _S, _U, _I, _I, _I, _I, _H, _H, _H, _P)
DestroyWindow = _api(_user, "DestroyWindow", _B, _H)
DefWindowProc = _api(_user, "DefWindowProcW", LRESULT, _H, _U, _W, _L)
FindWindow = _api(_user, "FindWindowW", _H, _S, _S)
GetMessage = _api(_user, "GetMessageW", _I, ctypes.POINTER(wintypes.MSG), _H, _U, _U)
DispatchMessage = _api(_user, "DispatchMessageW", LRESULT, ctypes.POINTER(wintypes.MSG))
PostMessage = _api(_user, "PostMessageW", _B, _H, _U, _W, _L)
SendMessageTimeout = _api(_user, "SendMessageTimeoutW", LRESULT, _H, _U, _W, _L, _U, _U, ctypes.POINTER(ctypes.c_size_t))
PostQuitMessage = _api(_user, "PostQuitMessage", None, _I)
RegisterWindowMessage = _api(_user, "RegisterWindowMessageW", _U, _S)
AllowMessage = _api(_user, "ChangeWindowMessageFilterEx", _B, _H, _U, wintypes.DWORD, _P)
AllowSetForegroundWindow = _api(_user, "AllowSetForegroundWindow", _B, wintypes.DWORD)
SetForegroundWindow = _api(_user, "SetForegroundWindow", _B, _H)
GetSystemMetrics = _api(_user, "GetSystemMetrics", _I, _I)
LoadImage = _api(_user, "LoadImageW", _H, _H, _S, _U, _I, _I, _U)
DestroyIcon = _api(_user, "DestroyIcon", _B, _H)
CreatePopupMenu = _api(_user, "CreatePopupMenu", _H)
AppendMenu = _api(_user, "AppendMenuW", _B, _H, _U, _W, _S)
SetMenuDefaultItem = _api(_user, "SetMenuDefaultItem", _B, _H, _U, _U)
TrackPopupMenu = _api(_user, "TrackPopupMenu", _I, _H, _U, _I, _I, _I, _H, _P)
DestroyMenu = _api(_user, "DestroyMenu", _B, _H)
NotifyIcon = _api(_shell, "Shell_NotifyIconW", _B, wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATA))


def _signed(n):
    return ctypes.c_short(n & 0xFFFF).value


def claim(elevated=False, wait=5.0, mutex=MUTEX, window=WINDOW):
    """True - работать должна эта копия. False - программа уже открыта, и её окно показано.

    Если открытая копия без прав администратора, а эта с ними, та закроется и уступит место.
    Не отвечает дольше wait секунд - запускаемся как обычно.
    """
    deadline = time.monotonic() + wait
    while True:
        handle = CreateMutex(None, False, mutex)
        # Без handle: мьютекс держит копия с правами администратора, нам его не открыть
        exists = not handle or ctypes.get_last_error() == ERROR_ALREADY_EXISTS
        if not exists or time.monotonic() >= deadline:
            claim.handle = handle       # живёт до конца программы
            return True
        if handle:
            CloseHandle(handle)
        hwnd, reply = FindWindow(window, None), ctypes.c_size_t()
        if hwnd:
            AllowSetForegroundWindow(0xFFFFFFFF)    # иначе чужое окно лишь мигнёт на панели задач
            if SendMessageTimeout(hwnd, KNOCK, int(elevated), 0, 2, 2000, ctypes.byref(reply)) \
                    and reply.value == SHOWN:
                return False
        time.sleep(0.1)


class Tray:
    """Значок. visible говорит, что он точно на месте: без него прятать окно нельзя, вернуть будет нечем.

    menu() -> [(имя, текст)], None вместо пары - черта; первый пункт выделен жирным.
    event(имя) - выбран пункт меню. Щелчок по значку или по уведомлению - первый пункт.
    knock(elevated) -> bool - запустили вторую копию; True - уступаем ей место.
    """

    def __init__(self, name, icon, menu, event, knock, window=WINDOW):
        self.name, self.icon_path, self.menu, self.event, self.knock = name, icon, menu, event, knock
        self.window, self.hwnd, self.visible, self.tip = window, None, False, name
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(5)

    def set_tip(self, text):
        if text != self.tip:
            self.tip = text
            if self.visible:
                self._notify(NIM_MODIFY, NIF_TIP | NIF_SHOWTIP)

    def message(self, title, text):
        if self.visible:
            self._notify(NIM_MODIFY, NIF_INFO, info=text[:255], info_title=title[:63], balloon_icon=self.big,
                         info_flags=NIIF_USER | NIIF_LARGE_ICON | NIIF_RESPECT_QUIET_TIME)

    def stop(self):
        if self.hwnd:
            PostMessage(self.hwnd, WM_CLOSE, 0, 0)
            self.thread.join(2)

    # ---------- поток значка ----------

    def _run(self, ready):
        instance, path = GetModuleHandle(None), self.icon_path
        self.small, self.big = (LoadImage(None, path, 1, GetSystemMetrics(x), GetSystemMetrics(x + 1), 0x10)
                                for x in (49, 11))      # SM_CXSMICON и SM_CXICON, LR_LOADFROMFILE
        self.restarted = RegisterWindowMessage("TaskbarCreated")
        proc = WNDPROC(self._message)
        RegisterClass(ctypes.byref(WNDCLASS(proc=proc, instance=instance, name=self.window)))
        # Обычное невидимое окно, а не message-only: тем не приходит весть о перезапуске Проводника
        self.hwnd = CreateWindow(0, self.window, self.name, 0, 0, 0, 0, 0, None, None, instance, None)
        if self.hwnd:
            for msg in (self.restarted, ICON_EVENT, KNOCK):     # пускать и к программе с правами администратора
                AllowMessage(self.hwnd, msg, 1, None)
            self._add()
        ready.set()
        msg = wintypes.MSG()
        while self.hwnd and GetMessage(ctypes.byref(msg), None, 0, 0) > 0:
            DispatchMessage(ctypes.byref(msg))
        self.hwnd = None
        UnregisterClass(self.window, instance)
        for icon in (self.small, self.big):
            if icon:
                DestroyIcon(icon)

    def _notify(self, action, flags=0, **fields):
        data = NOTIFYICONDATA(size=ctypes.sizeof(NOTIFYICONDATA), hwnd=self.hwnd, id=1, flags=flags,
                              message=ICON_EVENT, icon=self.small, tip=self.tip[:127], **fields)
        return bool(NotifyIcon(action, ctypes.byref(data)))

    def _add(self):
        self.visible = self._notify(NIM_ADD, NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP)
        if self.visible:
            self._notify(NIM_SETVERSION, version=4)

    def _message(self, hwnd, msg, wparam, lparam):
        if msg == ICON_EVENT:
            kind = lparam & 0xFFFF
            if kind in (CLICK, KEY, BALLOON_CLICK):
                self.event(self.menu()[0][0])
            elif kind == WM_CONTEXTMENU:
                self._popup(_signed(wparam), _signed(wparam >> 16))
            return 0
        if msg == KNOCK:
            return LEAVING if self.knock(bool(wparam)) else SHOWN
        if msg == self.restarted:       # Проводник перезапустился, и все значки пропали
            self._add()
            return 0
        if msg == WM_DESTROY:
            self._notify(NIM_DELETE)
            self.visible = False
            PostQuitMessage(0)
            return 0
        return DefWindowProc(hwnd, msg, wparam, lparam)

    def _popup(self, x, y):
        items, menu = self.menu(), CreatePopupMenu()
        for n, item in enumerate(items, 1):
            AppendMenu(menu, 0 if item else 0x800, n if item else 0, item[1].replace("&", "&&") if item else None)
        SetMenuDefaultItem(menu, 1, 0)
        SetForegroundWindow(self.hwnd)      # иначе меню не закроется щелчком мимо него
        chosen = TrackPopupMenu(menu, 0x100 | 0x80 | 0x02, x, y, 0, self.hwnd, None)    # вернуть номер, не слать WM_COMMAND
        PostMessage(self.hwnd, WM_NULL, 0, 0)
        DestroyMenu(menu)
        if chosen:
            self.event(items[chosen - 1][0])
