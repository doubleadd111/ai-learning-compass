"""Synthetic in-process checks also executed inside frozen smoke builds."""
import ctypes
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from desktop.backup_manager import live_hash


def check_notifications(window):
    app = QApplication.instance()
    # Finish the caller's pending show/focus events before recording a baseline.
    app.processEvents()
    before = live_hash(window.store)
    focused = app.focusWidget()
    native = app.platformName() == 'windows'
    foreground = None
    if native:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        foreground = user32.GetForegroundWindow()
    window.notify('学习提醒', '虚构任务：整理本周练习并准备下一步')
    popup = window.notification_card
    app.processEvents()
    assert popup.isVisible() and popup.parentWidget() is None
    assert popup.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert not popup.windowFlags() & Qt.WindowType.WindowTransparentForInput
    current = app.focusWidget()
    assert current is None or (current is not popup and not popup.isAncestorOf(current))
    if native:
        assert current is focused
        extended = user32.GetWindowLongW(int(popup.winId()), -20)
        assert extended & 0x08000000  # WS_EX_NOACTIVATE
        assert not extended & 0x20  # Not WS_EX_TRANSPARENT.
        assert user32.GetForegroundWindow() == foreground
    calls = []
    popup.callback = lambda: calls.append('view')
    popup.open_button.click()
    assert calls == ['view'] and not popup.isVisible() and popup.callback is None
    window.notify('专注完成', '虚构提示，仅检查样式与关闭。')
    assert window.notification_card is popup and popup.open_button.text() == '查看专注'
    popup.close_button.click()
    assert not popup.isVisible() and not popup.expiry.isActive()
    assert live_hash(window.store) == before
    return dict(success=True, themed_card=True, no_focus_requested=True,
                native_non_activating=native, view_and_close=True, reused=True,
                records_unchanged=True, native_system_toast=False)
