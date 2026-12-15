"""Short-lived, non-activating notifications using the shared rounded surface."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QSizePolicy

from desktop.focus_tip import RoundedTip
from desktop.task_tip import preview_text
from desktop.theme import compass_icon


class NotificationCard(RoundedTip):
    """One replaceable card, never a permanent topmost application window."""
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                            Qt.WindowType.NoDropShadowWindowHint |
                            Qt.WindowType.WindowStaysOnTopHint |
                            Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setObjectName('notificationCard')
        self.setWindowTitle('学习罗盘 · 提醒')
        self.setAccessibleName('学习罗盘提醒卡片')
        self.callback = None
        self.timeout_ms = 8000
        self._title = self._message = self._caption = ''
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(12)
        header = QHBoxLayout()
        header.setSpacing(9)
        self.icon = QLabel()
        self.icon.setPixmap(compass_icon().pixmap(28, 28))
        self.icon.setFixedSize(28, 28)
        header.addWidget(self.icon)
        self.caption = QLabel('学习罗盘')
        self.caption.setObjectName('muted')
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        header.addWidget(self.caption, 1)
        self.close_button = QPushButton('关闭')
        self.close_button.setObjectName('notificationClose')
        self.close_button.setAccessibleName('关闭这条提醒，不修改任务')
        self.close_button.clicked.connect(self.close)
        header.addWidget(self.close_button)
        box.addLayout(header)
        self.title = QLabel()
        self.title.setObjectName('notificationTitle')
        self.message = QLabel()
        self.message.setObjectName('muted')
        for label in (self.caption, self.title, self.message):
            label.setTextFormat(Qt.TextFormat.PlainText)
        for label in (self.title, self.message):
            label.setWordWrap(True)
            box.addWidget(label)
        footer = QHBoxLayout()
        footer.addStretch()
        self.open_button = QPushButton('查看任务')
        self.open_button.setObjectName('primary')
        self.open_button.setProperty('notificationAction', True)
        self.open_button.clicked.connect(self.open_target)
        footer.addWidget(self.open_button)
        box.addLayout(footer)
        # Notifications must not redirect typing from the foreground application.
        for button in (self.close_button, self.open_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        QApplication.instance().aboutToQuit.connect(self.close)

    def present(self, title, message, *, action_text, callback, screen=None, timeout=8000):
        self.callback = callback
        self.timeout_ms = timeout
        self._caption = '学习罗盘 · ' + title
        self._title, self._message = title, message
        self.open_button.setText(action_text)
        self.open_button.setAccessibleName(action_text)
        self.setAccessibleDescription(f'{title}。{message}')
        screen = screen or QApplication.primaryScreen()
        bounds = screen.availableGeometry().adjusted(12, 12, -12, -12)
        self.setFixedWidth(min(420, bounds.width()))
        self.ensurePolished()
        caption_width = self.width()-40-28-18-self.close_button.sizeHint().width()
        self.caption.setText(preview_text(self._caption, self.caption.font(), caption_width, 1))
        # The task itself is the focal point, not a second oversized information icon.
        heading = message if title == '学习提醒' else title
        detail = '打开后查看具体安排，不会自动开始计时。' if title == '学习提醒' else message
        self.title.setText(preview_text(heading, self.title.font(), self.width()-40, 2))
        self.message.setText(preview_text(detail, self.message.font(), self.width()-40, 2))
        self.message.setVisible(bool(detail))
        self.layout().activate()
        self.adjustSize()
        self.move(bounds.right()-self.width()+1, bounds.bottom()-self.height()+1)
        self.show()
        self.expiry.start(timeout)
        if self.underMouse():
            self.expiry.stop()

    def open_target(self):
        callback = self.callback
        self.close()
        if callback is not None:
            callback()

    def enterEvent(self, event):
        self.expiry.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isVisible():
            self.expiry.start(self.timeout_ms)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.expiry.stop()
        self.callback = None
        super().hideEvent(event)

    def closeEvent(self, event):
        self.expiry.stop()
        self.callback = None
        super().closeEvent(event)
