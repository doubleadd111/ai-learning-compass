"""Isolated notification presentation: no system toast, activation or task writes."""
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from desktop import backup_manager
from desktop.notifications import NotificationCard
from desktop.theme import apply_theme
from tests.test_desktop_workspace_ui import workspace
from tests.test_desktop_workflow import task


class Screen:
    def __init__(self, rect):
        self.rect = rect

    def availableGeometry(self):
        return self.rect


@pytest.fixture
def card(qtbot, qapp):
    apply_theme(qapp, 'light')
    value = NotificationCard()
    qtbot.addWidget(value)
    yield value
    value.close()


def present(card, **kwargs):
    card.present('学习提醒', '编写第一个周视图测试', action_text='查看任务',
                 callback=kwargs.pop('callback', lambda: None), **kwargs)
    QApplication.processEvents()


@pytest.mark.parametrize('theme', ['light', 'dark'])
@pytest.mark.parametrize('rect', [QRect(0, 0, 1280, 800), QRect(-1920, -80, 1920, 1040), QRect(0, 0, 320, 240)])
def test_card_theme_plain_text_and_available_screen(card, qapp, theme, rect):
    apply_theme(qapp, theme)
    before = QApplication.focusWidget()
    present(card, screen=Screen(rect))
    assert card.parentWidget() is None and not card.isModal()
    assert card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert card.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert card.windowType() == Qt.WindowType.Tool
    assert not card.windowFlags() & Qt.WindowType.WindowTransparentForInput
    assert QApplication.focusWidget() is before
    assert rect.contains(card.geometry())
    assert card.title.text() == '编写第一个周视图测试'
    assert '学习罗盘' in card.caption.text() and '学习提醒' in card.caption.text()
    assert card.title.textFormat() == Qt.TextFormat.PlainText
    for button in (card.close_button, card.open_button):
        assert card.rect().contains(QRect(button.mapTo(card, button.rect().topLeft()), button.size()))


def test_replacement_uses_only_latest_callback_and_close_is_readonly(card):
    first, second = Mock(), Mock()
    present(card, callback=first)
    present(card, callback=second)
    QTest.mouseClick(card.open_button, Qt.MouseButton.LeftButton)
    second.assert_called_once_with()
    first.assert_not_called()
    assert not card.isVisible() and card.callback is None and not card.expiry.isActive()
    present(card, callback=first)
    QTest.mouseClick(card.close_button, Qt.MouseButton.LeftButton)
    first.assert_not_called()
    assert not card.isVisible() and not card.expiry.isActive()


def test_auto_hide_hover_resume_and_reopen(card):
    present(card, timeout=30)
    assert card.expiry.interval() == 30
    card.expiry.timeout.emit()
    assert not card.isVisible()
    assert card.callback is None
    present(card, timeout=30)
    QApplication.sendEvent(card, QEvent(QEvent.Type.Enter))
    assert card.isVisible() and not card.expiry.isActive()
    QApplication.sendEvent(card, QEvent(QEvent.Type.Leave))
    assert card.expiry.isActive()
    card.expiry.timeout.emit()
    assert not card.isVisible()
    present(card)
    assert card.isVisible() and card.expiry.interval() == 8000


def test_long_literal_text_bounded_and_no_native_english_header(card):
    text = '<b>任务不是HTML</b> ' + '很长的任务安排说明' * 100
    card.present('学习提醒', text, action_text='查看任务', callback=lambda: None,
                 screen=Screen(QRect(0, 0, 380, 300)))
    QApplication.processEvents()
    assert card.title.text().startswith('<b>') and card.title.text().endswith('…')
    assert len(card.title.text()) < len(text)
    assert card.height() < 276 and card.accessibleDescription().endswith(text)
    assert 'LearningCompass.Desktop' not in card.caption.text()


def test_notify_click_view_no_focus_timer_or_record_writes(workspace, monkeypatch):
    w = workspace
    tid = task(w.store, '提醒目标', day=date.today().isoformat())
    before = backup_manager.live_hash(w.store)
    opened = []
    monkeypatch.setattr(w, 'open_task_detail', opened.append)
    w.notify('学习提醒', '提醒目标', task_id=tid, task_count=1)
    popup = w.notification_card
    assert popup.isVisible() and popup.open_button.text() == '查看任务'
    QTest.mouseClick(popup.open_button, Qt.MouseButton.LeftButton)
    assert opened == [tid] and not w.focus.running
    assert backup_manager.live_hash(w.store) == before
    w.notify('专注完成', '本轮专注时间已记录。')
    assert w.notification_card is popup and popup.open_button.text() == '查看专注'
    QTest.mouseClick(popup.open_button, Qt.MouseButton.LeftButton)
    assert w.stack.currentIndex() == 3
    assert backup_manager.live_hash(w.store) == before


def test_due_reminder_deduplication_and_single_target(workspace, monkeypatch):
    w = workspace
    tid = task(w.store, '到时间的任务', day=date.today().isoformat())
    w.store.set_setting('reminders_paused', False)
    with w.store.write(check_budget=False) as c:
        c.execute("UPDATE tasks SET remind_at='00:00'")
        c.execute("UPDATE tasks SET remind_at=NULL WHERE id<>?", (tid,))
    calls = []
    monkeypatch.setattr(w, 'notify', lambda *args, **kwargs: calls.append((args, kwargs)))
    w.check_reminders()
    assert len(calls) == 1 and calls[0][1] == dict(task_id=tid, task_count=1)
    w.check_reminders()
    assert len(calls) == 1


def test_multiple_reminders_route_to_center_and_pause_stays_silent(workspace, monkeypatch):
    w = workspace
    a, b = [task(w.store, x, day=date.today().isoformat()) for x in ('任务甲', '任务乙')]
    with w.store.write(check_budget=False) as c:
        c.execute("UPDATE tasks SET remind_at=NULL")
        c.execute("UPDATE tasks SET remind_at='00:00' WHERE id IN (?,?)", (a,b))
    w.check_reminders()
    assert w.notification_card is None
    w.store.set_setting('reminders_paused', False)
    w.check_reminders()
    popup = w.notification_card
    assert popup.open_button.text() == '查看提醒'
    opened = Mock()
    monkeypatch.setattr(w, 'open_reminders', opened)
    QTest.mouseClick(popup.open_button, Qt.MouseButton.LeftButton)
    opened.assert_called_once_with()


def test_main_window_exit_dismisses_notification(workspace):
    w = workspace
    w.notify('专注已暂停', '未将休眠计入学习。')
    popup = w.notification_card
    w.exiting = True
    w.close()
    assert w.notification_card is None
    assert not popup.isVisible() and not popup.expiry.isActive()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_hidden_main_window_stays_hidden_until_explicit_view(workspace, monkeypatch):
    w = workspace
    tid = task(w.store, '托盘中的任务', day=date.today().isoformat())
    w.hide()
    QApplication.processEvents()
    before = backup_manager.live_hash(w.store)
    opened = []
    monkeypatch.setattr(w, 'open_task_detail', opened.append)
    w.notify('学习提醒', '托盘中的任务', task_id=tid)
    QApplication.processEvents()
    assert not w.isVisible() and w.notification_card.isVisible()
    QTest.mouseClick(w.notification_card.open_button, Qt.MouseButton.LeftButton)
    assert w.isVisible() and opened == [tid]
    assert backup_manager.live_hash(w.store) == before


def test_no_system_message_path_remains():
    source = (Path(__file__).resolve().parents[1] / 'desktop/window.py').read_text(encoding='utf-8')
    assert '.showMessage(' not in source


def test_frozen_smoke_notification_check(workspace):
    from desktop.notification_check import check_notifications
    assert check_notifications(workspace)['success']
