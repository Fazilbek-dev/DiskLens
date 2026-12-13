"""Значок и вторая копия. Настоящая область уведомлений не трогается: Shell_NotifyIcon подменён."""
import ctypes
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

import tray

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASS, MUTEX = f"DiskLensTest{os.getpid()}", f"DiskLensTestMutex{os.getpid()}"
MENU = [("open", "Open"), None, ("exit", "Exit")]


class Base(unittest.TestCase):
    def setUp(self):
        self.sent, self.events, self.leave, self.works = [], [], False, True

        def notify(action, data):
            d = data._obj
            self.sent.append((action, d.flags, d.tip, d.info_title, d.info))
            return self.works
        patch = mock.patch.object(tray, "NotifyIcon", notify)
        patch.start()
        self.addCleanup(patch.stop)

    def make(self):
        t = tray.Tray("Test", os.path.join(ROOT, "app.ico"), lambda: MENU, self.events.append,
                      lambda elevated: self.leave and elevated, window=CLASS)
        self.addCleanup(t.stop)
        return t

    def post(self, t, event):
        answer = ctypes.c_size_t()
        tray.SendMessageTimeout(t.hwnd, tray.ICON_EVENT, 0, event, 2, 2000, ctypes.byref(answer))


class TrayTests(Base):
    def test_icon_appears_and_goes_away(self):
        t = self.make()
        self.assertTrue(t.visible and t.small and t.big)
        self.assertEqual([x[0] for x in self.sent], [tray.NIM_ADD, tray.NIM_SETVERSION])
        t.stop()
        self.assertEqual(self.sent[-1][0], tray.NIM_DELETE)
        self.assertFalse(t.visible or t.thread.is_alive() or tray.FindWindow(CLASS, None))

    def test_without_tray_icon_is_not_visible(self):
        self.works = False
        t = self.make()
        self.assertFalse(t.visible)
        t.message("a", "b")
        self.assertEqual(len(self.sent), 1)

    def test_click_key_and_balloon_open(self):
        t = self.make()
        for event in (tray.CLICK, tray.KEY, tray.BALLOON_CLICK, 0x200, 0x402):
            self.post(t, event)
        self.assertEqual(self.events, ["open"] * 3)

    def test_icon_returns_after_explorer_restart(self):
        t = self.make()
        t.set_tip("Test\nC: 1 GB")
        tray.SendMessageTimeout(t.hwnd, t.restarted, 0, 0, 2, 2000, ctypes.byref(ctypes.c_size_t()))
        added = [x for x in self.sent if x[0] == tray.NIM_ADD]
        self.assertEqual([x[2] for x in added], ["Test", "Test\nC: 1 GB"])

    def test_long_texts_are_cut(self):
        t = self.make()
        t.set_tip("x" * 500)
        t.message("y" * 500, "z" * 500)
        self.assertEqual(tuple(map(len, self.sent[-1][2:])), (127, 63, 255))


class SecondCopyTests(Base):
    """Первая копия - в этом процессе: мьютекс и окно видны всем одинаково."""

    def hold(self):
        handle = tray.CreateMutex(None, False, MUTEX)
        closed = []
        self.addCleanup(lambda: closed or tray.CloseHandle(handle))
        return lambda: closed.append(tray.CloseHandle(handle))

    def claim(self, **kw):
        result = tray.claim(mutex=MUTEX, window=CLASS, **kw)
        if result:
            tray.CloseHandle(tray.claim.handle)
        return result

    def test_first_copy_starts_at_once(self):
        start = time.monotonic()
        self.assertTrue(self.claim())
        self.assertLess(time.monotonic() - start, 0.5)

    def test_second_copy_shows_first(self):
        self.hold()
        self.make()
        self.assertFalse(self.claim())

    def test_waits_until_first_creates_its_window(self):
        self.hold()
        threading.Timer(0.5, self.make).start()
        self.assertFalse(self.claim())

    def test_admin_copy_replaces_ordinary_one(self):
        release, self.leave = self.hold(), True
        self.make()
        self.assertFalse(self.claim(elevated=False))
        threading.Timer(0.4, release).start()
        self.assertTrue(self.claim(elevated=True))

    def test_silent_first_copy_does_not_block_start(self):
        self.hold()
        self.assertTrue(self.claim(wait=0.3))

    def test_other_process_sees_the_window(self):
        self.hold()
        self.make()
        code = f"import sys, tray; sys.exit(3 if not tray.claim(mutex={MUTEX!r}, window={CLASS!r}) else 4)"
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode, 3)


if __name__ == "__main__":
    unittest.main()
