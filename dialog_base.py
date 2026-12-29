# -*- coding: UTF-8 -*-
from PyQt5.QtCore import QRect, Qt, QTimer, QPropertyAnimation, QEasingCurve
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
    QGraphicsOpacityEffect,
)

from widgets import get_sprite

# Единая палитра диалоговых окон
DIALOG_BG = "#0e2a2c"
PANEL_BG = "#13383b"
PANEL_BG_DARK = "#0b2224"
GOLD_BORDER = "#d49b3b"
TEXT_PRIMARY = "#ffffff"
TEXT_SECONDARY = "#d7e0df"
PARCHMENT_BG = "#f5ebd6"
PARCHMENT_ALT = "#e4d5b7"
WOOD_DARK = "#3d220a"
INK_DARK = "#140c05"

ACTION_BTN_QSS = """
    QPushButton {{
        background-color: {panel_bg};
        color: {text_color};
        font: bold 15px Arial;
        border: 2px solid {gold_border};
        border-radius: 8px;
        padding: 0 18px;
    }}
    QPushButton:hover {{
        background-color: #1b4d52;
    }}
    QPushButton:pressed {{
        background-color: {panel_bg_dark};
    }}
"""


def make_action_button(
    text: str,
    width: int = 150,
    height: int = 42,
    text_color: str = TEXT_PRIMARY,
    on_click=None,
) -> QPushButton:
    """Создаёт стандартную кнопку действия в едином стиле."""
    btn = QPushButton(text)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setAutoDefault(False)
    btn.setDefault(False)
    if width:
        btn.setFixedWidth(width)
    if height:
        btn.setFixedHeight(height)
    btn.setStyleSheet(
        ACTION_BTN_QSS.format(
            panel_bg=PANEL_BG,
            panel_bg_dark=PANEL_BG_DARK,
            gold_border=GOLD_BORDER,
            text_color=text_color,
        )
    )
    if on_click:
        btn.clicked.connect(on_click)
    return btn


def make_styled_scroll_area(
    content_margins: tuple[int, int, int, int] = (0, 0, 4, 0),
    spacing: int = 8,
) -> tuple[QScrollArea, QVBoxLayout]:
    """Создаёт QScrollArea со стилизованным скроллбаром и внутренним QVBoxLayout."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setStyleSheet(f"""
        QScrollArea {{
            background: transparent;
            border: none;
        }}
        QScrollBar:vertical {{
            background: {PANEL_BG_DARK};
            width: 10px;
            border-radius: 5px;
        }}
        QScrollBar::handle:vertical {{
            background: {GOLD_BORDER};
            border-radius: 5px;
            min-height: 24px;
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0px;
        }}
    """)

    container = QWidget()
    container.setStyleSheet("background: transparent;")
    layout = QVBoxLayout(container)
    layout.setContentsMargins(*content_margins)
    layout.setSpacing(spacing)
    scroll.setWidget(container)
    return scroll, layout


def render_wood_tile_pixmap(
    letter: str,
    size: int = 50,
    points: int | None = None,
    available: bool = True,
    hover: bool = False,
    badge_count: int | None = None,
) -> QPixmap:
    """Отрисовывает костяшку в стиле игры (для выбора буквы или просмотра мешка)."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)

    rect = QRect(0, 0, size, size)
    sprite = get_sprite("tile_wood" if available else "tile_locked")
    if sprite:
        p.drawPixmap(rect, sprite)
    else:
        p.fillRect(rect, QColor("#d49552" if available else "#6e5a44"))

    if hover:
        p.fillRect(rect, QColor(255, 255, 255, 45))

    border_color = "#ffd54f" if hover else WOOD_DARK
    p.setPen(QPen(QColor(border_color), 2.0 if hover else 1.5))
    p.drawRoundedRect(0, 0, size - 1, size - 1, 3, 3)

    has_points = points is not None and points > 0
    if letter == "*":
        font = QFont("Arial", 24, QFont.Bold)
        txt_rect = QRect(4, 2, size - 6, size - 8) if has_points else QRect(0, 0, size, size - 2)
    else:
        font = QFont("Arial", 20 if has_points else 22, QFont.Bold)
        txt_rect = QRect(6, 0, size - 8, size - 10) if has_points else QRect(0, 0, size, size - 2)
    p.setFont(font)

    if available:
        p.setPen(QColor(255, 245, 225, 190))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            p.drawText(txt_rect.adjusted(dx, dy, dx, dy), Qt.AlignCenter, letter)
        p.setPen(QColor(INK_DARK))
    else:
        p.setPen(QColor(20, 12, 5, 120))
    p.drawText(txt_rect, Qt.AlignCenter, letter)

    if has_points:
        p.setFont(QFont("Arial", 9, QFont.Bold))
        p.setPen(QColor(INK_DARK) if available else QColor(20, 12, 5, 120))
        p.drawText(
            QRect(0, 0, size - 5, size - 3),
            Qt.AlignRight | Qt.AlignBottom,
            str(points),
        )

    if not available:
        p.fillRect(rect, QColor(14, 42, 44, 125))

    if badge_count is not None:
        badge_sz = 18
        badge_rect = QRect(2, size - badge_sz - 2, badge_sz, badge_sz)
        p.setBrush(QColor("#2c251d" if available else "#1d2828"))
        p.setPen(QPen(QColor("#6d5840" if available else "#3e4d4d"), 1))
        p.drawRoundedRect(badge_rect, 3, 3)

        p.setFont(QFont("Arial", 10, QFont.Bold))
        p.setPen(QColor(TEXT_PRIMARY if available else "#7d8c8c"))
        p.drawText(badge_rect, Qt.AlignCenter, str(badge_count))

    p.end()
    return pix


class StyledDialog(QDialog):
    """Базовое модальное окно с единой тёмно-изумрудной палитрой и золотой рамкой."""

    def __init__(
        self,
        window_title: str,
        header_title: str = "",
        fixed_size: tuple[int, int] | None = None,
        min_size: tuple[int, int] | None = None,
        margins: tuple[int, int, int, int] = (20, 18, 20, 18),
        spacing: int = 12,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setModal(True)

        if fixed_size:
            self.setFixedSize(*fixed_size)
        if min_size:
            self.setMinimumSize(*min_size)

        self.setStyleSheet(f"""
            QDialog {{
                background-color: {DIALOG_BG};
                border: 2px solid {GOLD_BORDER};
                border-radius: 12px;
            }}
            QLabel {{
                background: transparent;
                color: {TEXT_SECONDARY};
                font: 14px Arial;
            }}
            QToolTip {{
                background-color: {PARCHMENT_BG};
                color: {INK_DARK};
                font: bold 13px Arial;
                border: 1.5px solid {WOOD_DARK};
                border-radius: 4px;
                padding: 4px 8px;
            }}
        """)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(*margins)
        self.main_layout.setSpacing(spacing)

        if header_title:
            self.title_label = QLabel(header_title)
            self.title_label.setAlignment(Qt.AlignCenter)
            self.title_label.setStyleSheet(
                f"color: {TEXT_PRIMARY}; font: bold 18px Arial; letter-spacing: 1px;"
            )
            self.main_layout.addWidget(self.title_label)

    def add_close_footer(self, label: str = "ЗАКРЫТЬ", width: int = 150, height: int = 42, slot=None):
        """Добавляет центрированную кнопку закрытия в низ окна."""
        btn = make_action_button(
            label,
            width=width,
            height=height,
            on_click=slot or self.accept,
        )
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn)
        btn_row.addStretch()
        self.main_layout.addLayout(btn_row)
        return btn


class BlankLetterDialog(StyledDialog):
    """Окно выбора буквы для пустышки (*) в стиле игровых костяшек."""

    TILE_ROWS = [
        ["А", "Б", "В", "Г", "Д", "Е", "Ж", "З"],
        ["И", "Й", "К", "Л", "М", "Н", "О", "П"],
        ["Р", "С", "Т", "У", "Ф", "Х", "Ц", "Ч"],
        ["Ш", "Щ", "Ъ", "Ы", "Ь", "Э", "Ю", "Я"],
    ]

    def __init__(self, parent=None):
        super().__init__(
            window_title="Выберите букву",
            header_title="ВЫБЕРИТЕ БУКВУ ДЛЯ ЗВЕЗДЫ (*)",
            fixed_size=(560, 410),
            margins=(24, 18, 24, 18),
            spacing=12,
            parent=parent,
        )
        self.selected_letter = None
        self.main_layout.addSpacing(4)

        tiles_box = QVBoxLayout()
        tiles_box.setSpacing(10)
        for row_chars in self.TILE_ROWS:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(10)
            row_layout.addStretch()
            for ch in row_chars:
                row_layout.addWidget(self._make_letter_button(ch))
            row_layout.addStretch()
            tiles_box.addLayout(row_layout)

        self.main_layout.addLayout(tiles_box)
        self.main_layout.addStretch()
        self.add_close_footer("ОТМЕНА", slot=self.reject)

    def _make_letter_button(self, letter: str) -> QPushButton:
        btn = QPushButton()
        btn.setFixedSize(50, 50)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(f"Выбрать букву «{letter}»")
        btn.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0px; }")

        normal_icon = QIcon(render_wood_tile_pixmap(letter, size=50, hover=False))
        hover_icon = QIcon(render_wood_tile_pixmap(letter, size=50, hover=True))
        btn.setIcon(normal_icon)
        btn.setIconSize(btn.size())

        btn.enterEvent = lambda e, b=btn, ic=hover_icon: b.setIcon(ic)
        btn.leaveEvent = lambda e, b=btn, ic=normal_icon: b.setIcon(ic)
        btn.clicked.connect(lambda _, c=letter: self._pick(c))
        return btn

    def keyPressEvent(self, event):
        ch = event.text().upper().replace("Ё", "Е")
        if len(ch) == 1 and "А" <= ch <= "Я":
            self._pick(ch)
            return
        super().keyPressEvent(event)

    def _pick(self, ch: str):
        self.selected_letter = ch
        self.accept()


def _build_styled_msgbox(
    parent,
    title: str,
    text: str,
    icon: QMessageBox.Icon,
    buttons: list[tuple[str, QMessageBox.ButtonRole, str]],
    default_idx: int | None = None,
    font_size: int = 16,
) -> tuple[QMessageBox, list[QPushButton]]:
    """Единый конструктор стилизованных QMessageBox в палитре проекта."""
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(icon)
    msg.setStyleSheet(f"""
        QMessageBox {{
            background-color: {DIALOG_BG};
            border: 2px solid {GOLD_BORDER};
        }}
        QLabel {{
            color: {TEXT_PRIMARY};
            font: bold {font_size}px Arial;
            background: transparent;
        }}
    """)

    created_buttons: list[QPushButton] = []
    for label, role, color in buttons:
        btn = msg.addButton(label, role)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {PANEL_BG};
                color: {color};
                font: bold 14px Arial;
                border: 2px solid {GOLD_BORDER};
                border-radius: 8px;
                padding: 6px 20px;
                min-width: 82px;
            }}
            QPushButton:hover {{
                background-color: #1b4d52;
            }}
            QPushButton:pressed {{
                background-color: {PANEL_BG_DARK};
            }}
        """)
        created_buttons.append(btn)

    if default_idx is not None and 0 <= default_idx < len(created_buttons):
        msg.setDefaultButton(created_buttons[default_idx])

    return msg, created_buttons


def show_message(parent, title: str, text: str, icon=QMessageBox.Warning):
    msg, _ = _build_styled_msgbox(
        parent=parent,
        title=title,
        text=text,
        icon=icon,
        buttons=[("ОК", QMessageBox.AcceptRole, TEXT_PRIMARY)],
        font_size=14,
    )
    msg.exec_()


def ask_confirm(parent, title: str, text: str) -> bool:
    msg, (btn_yes, _) = _build_styled_msgbox(
        parent=parent,
        title=title,
        text=text,
        icon=QMessageBox.Question,
        buttons=[
            ("Да", QMessageBox.YesRole, "#ff8a80"),
            ("Нет", QMessageBox.NoRole, "#a5d6a7"),
        ],
        default_idx=1,
        font_size=16,
    )
    msg.exec_()
    return msg.clickedButton() == btn_yes


def show_humiliation_dialog(
    parent,
    player_score: int,
    best_score: int,
    show_hint_callback,
) -> None:
    """Диалог 'режима унижения' с возможностью посмотреть упущенный лучший ход."""
    msg, (btn_show, _) = _build_styled_msgbox(
        parent=parent,
        title="Упущенная выгода",
        text=f"Вы набрали {player_score} очков, а могли бы {best_score}!",
        icon=QMessageBox.Information,
        buttons=[
            ("Показать", QMessageBox.ActionRole, GOLD_BORDER),
            ("ОК", QMessageBox.AcceptRole, TEXT_PRIMARY),
        ],
        default_idx=1,
        font_size=16,
    )

    msg.exec_()
    if msg.clickedButton() == btn_show:
        show_hint_callback()

class ToastNotification(QLabel):
    """Неблокирующее всплывающее уведомление, плавно исчезающее по таймеру."""

    def __init__(self, parent, text: str, duration_ms: int = 2600):
        super().__init__(text, parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(
            f"""
            QLabel {{
                background-color: {DIALOG_BG};
                color: {PARCHMENT_BG};
                border: 2px solid {GOLD_BORDER};
                border-radius: 10px;
                padding: 10px 18px;
                font: bold 14px Arial;
            }}
            """
        )

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.95)
        self.setGraphicsEffect(self._effect)

        self.setMaximumWidth(min(440, max(240, parent.width() - 80)))
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()

        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(550)
        self._anim.setStartValue(0.95)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._anim.finished.connect(self.deleteLater)

        QTimer.singleShot(duration_ms, self._start_fade)

    def _reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        #x = (parent.width() - self.width()) // 2
        x = parent.width() - self.width() - 5
        y = 5
        self.move(max(12, x), y)

    def _start_fade(self):
        try:
            self._anim.start()
        except RuntimeError:
            pass


def show_toast(parent, text: str, duration_ms: int = 2600):
    """Показывает плавно исчезающее уведомление поверх окна parent."""
    if parent is None:
        return
    # Удаляем предыдущий активный тост, если они идут подряд
    for old in parent.findChildren(ToastNotification):
        old.deleteLater()
    ToastNotification(parent, text, duration_ms=duration_ms)
