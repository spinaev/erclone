# -*- coding: UTF-8 -*-
import html
import re
from collections import Counter

from PyQt5.QtCore import QEvent, QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
    QLineEdit,
    QListWidget,
    QRadioButton,
    QButtonGroup,
    QCheckBox,
    QSizePolicy,
)

import config
from engine import RUSSIAN_BAG
from stats import ALPHABET_ORDER, VOWELS, GameStats
from widgets import get_sprite

# Единая палитра диалоговых окон (в стиле BagContentsDialog и BlankLetterDialog)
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


class BagContentsDialog(StyledDialog):
    """Окно просмотра оставшихся (невышедших) фишек в стиле игровых костяшек."""

    TILE_ROWS = [
        ["*", "А", "Б", "В", "Г", "Д", "Е", "Ж", "З"],
        ["И", "Й", "К", "Л", "М", "Н", "О", "П", "Р"],
        ["С", "Т", "У", "Ф", "Х", "Ц", "Ч", "Ш", "Щ"],
        ["Ъ", "Ы", "Ь", "Э", "Ю", "Я"],
    ]

    def __init__(self, unseen_tiles: list[tuple[str, int]], parent=None):
        super().__init__(
            window_title="Осталось в мешке",
            header_title="ОСТАЛОСЬ В МЕШКЕ",
            fixed_size=(620, 440),
            margins=(24, 18, 24, 18),
            spacing=12,
            parent=parent,
        )

        counts = Counter(ch for ch, _ in unseen_tiles)
        self.main_layout.addSpacing(4)

        tiles_box = QVBoxLayout()
        tiles_box.setSpacing(10)
        for row_chars in self.TILE_ROWS:
            row_layout = QHBoxLayout()
            row_layout.setSpacing(10)
            row_layout.addStretch()
            for ch in row_chars:
                rem_cnt = counts.get(ch, 0)
                _, pts = RUSSIAN_BAG.get(ch, (0, 0))
                row_layout.addWidget(self._make_tile_widget(ch, pts, rem_cnt))
            row_layout.addStretch()
            tiles_box.addLayout(row_layout)

        self.main_layout.addLayout(tiles_box)
        self.main_layout.addSpacing(6)

        note = QLabel(
            "Остаток считается как начальный мешок минус фишки на "
            "поле минус фишки у вас на руках."
        )
        note.setWordWrap(True)
        note.setAlignment(Qt.AlignCenter)
        note.setStyleSheet(f"color: {TEXT_SECONDARY}; font: 14px Arial;")
        self.main_layout.addWidget(note)

        self.main_layout.addStretch()
        self.add_close_footer("ЗАКРЫТЬ")

    @staticmethod
    def _make_tile_widget(letter: str, points: int, remaining: int) -> QLabel:
        size = 50
        lbl = QLabel()
        lbl.setFixedSize(size, size)
        suffix = f" ({points} очк.)" if points > 0 else " (джокер, 0 очк.)"
        lbl.setToolTip(f"«{letter}» — осталось: {remaining} шт.{suffix}")
        lbl.setPixmap(
            render_wood_tile_pixmap(
                letter=letter,
                size=size,
                points=points,
                available=remaining > 0,
                badge_count=remaining,
            )
        )
        return lbl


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

class GameStatsDialog(StyledDialog):
    """Окно статистики текущей партии и за всё время."""

    def __init__(self, stats: GameStats, parent=None):
        super().__init__(
            window_title="Статистика партии и общая сводка",
            header_title="СТАТИСТИКА ПАРТИИ",
            min_size=(640, 580),
            margins=(20, 18, 20, 18),
            spacing=12,
            parent=parent,
        )
        self.stats = stats

        tabs = QTabWidget()
        tabs.setElideMode(Qt.ElideNone)
        tabs.tabBar().setExpanding(False)
        tabs.setStyleSheet(f"""
            QTabWidget::pane {{
                border: 1.5px solid {GOLD_BORDER};
                border-radius: 8px;
                background-color: {PANEL_BG};
                padding: 8px;
            }}
            QTabBar::tab {{
                background-color: {PANEL_BG_DARK};
                color: {TEXT_SECONDARY};
                font: bold 14px Arial;
                border: 1.5px solid #2a5c5f;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 8px 20px;
                min-width: 155px;
                margin-right: 4px;
            }}
            QTabBar::tab:selected {{
                background-color: {PANEL_BG};
                color: {GOLD_BORDER};
                border-color: {GOLD_BORDER};
            }}
        """)
        tabs.addTab(self._build_tab(is_all_time=False), "Текущая партия")
        tabs.addTab(self._build_tab(is_all_time=True), "За всё время")
        self.main_layout.addWidget(tabs, 1)

        self.add_close_footer("ЗАКРЫТЬ")

    def _build_tab(self, is_all_time: bool) -> QWidget:
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        outer = QVBoxLayout(container)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(10)

        if is_all_time:
            all_t = self.stats.all_time
            p_data = all_t["player"]
            b_data = all_t["bot"]
            summary_lbl = QLabel(
                f"Всего партий: <b>{all_t['games_played']}</b> &nbsp;|&nbsp; "
                f"Побед игрока: <b>{all_t['player_wins']}</b> &nbsp;|&nbsp; "
                f"Побед бота: <b>{all_t['bot_wins']}</b> &nbsp;|&nbsp; "
                f"Ничьих: <b>{all_t['draws']}</b>"
            )
            summary_lbl.setAlignment(Qt.AlignCenter)
            summary_lbl.setStyleSheet(
                f"background-color: {DIALOG_BG}; border: 1px solid #2a5c5f; "
                f"border-radius: 6px; padding: 7px; font-size: 14px; color: {TEXT_PRIMARY};"
            )
            outer.addWidget(summary_lbl)
        else:
            p_data = self.stats.current_game["player"]
            b_data = self.stats.current_game["bot"]

        outer.addWidget(self._build_metrics_frame(p_data, b_data))
        outer.addWidget(self._build_letters_scroll(p_data["drawn_tiles"], b_data["drawn_tiles"]), 1)
        return container

    def _build_metrics_frame(self, p_data: dict, b_data: dict) -> QFrame:
        metrics_frame = QFrame()
        metrics_frame.setStyleSheet(
            f"QFrame {{ background-color: {DIALOG_BG}; border: 1px solid #2a5c5f; border-radius: 6px; }}"
        )
        grid = QGridLayout(metrics_frame)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)

        for col, text in enumerate(["Показатель", "Игрок", "Бот"]):
            lbl = QLabel(text)
            lbl.setStyleSheet(f"font: bold 14px Arial; color: {GOLD_BORDER}; border: none;")
            if col > 0:
                lbl.setAlignment(Qt.AlignCenter)
            grid.addWidget(lbl, 0, col)

        def _tile_breakdown(drawn: dict) -> tuple[int, int, int, str]:
            total = sum(drawn.values())
            vowels = sum(cnt for ch, cnt in drawn.items() if ch in VOWELS)
            consonants = sum(cnt for ch, cnt in drawn.items() if ch != "*" and ch not in VOWELS)
            if total > 0:
                total_pts = sum(cnt * RUSSIAN_BAG.get(ch, (0, 0))[1] for ch, cnt in drawn.items())
                avg_pts = f"{total_pts / total:.2f}"
            else:
                avg_pts = "0.00"
            return total, vowels, consonants, avg_pts

        p_total, p_vowels, p_cons, p_avg = _tile_breakdown(p_data["drawn_tiles"])
        b_total, b_vowels, b_cons, b_avg = _tile_breakdown(b_data["drawn_tiles"])

        rows = [
            ("Всего вытянуто фишек из мешка", p_total, b_total),
            ("Гласные", p_vowels, b_vowels),
            ("Согласные", p_cons, b_cons),
            ("Средняя стоимость фишки", p_avg, b_avg),
            ("Выставлено звёздочек на поле", p_data["stars_placed"], b_data["stars_placed"]),
            ("В начале хода только гласные", p_data["all_vowels_hands"], b_data["all_vowels_hands"]),
            ("В начале хода только согласные", p_data["all_consonants_hands"], b_data["all_consonants_hands"]),
            ("Обменов фишек через мешок", p_data["swaps_count"], b_data["swaps_count"]),
        ]

        for r_idx, (title, p_val, b_val) in enumerate(rows, start=1):
            lbl_name = QLabel(title)
            lbl_name.setStyleSheet(f"border: none; color: {TEXT_SECONDARY};")
            lbl_p = QLabel(str(p_val))
            lbl_p.setAlignment(Qt.AlignCenter)
            lbl_p.setStyleSheet(f"font: bold 14px Arial; border: none; color: {TEXT_PRIMARY};")
            lbl_b = QLabel(str(b_val))
            lbl_b.setAlignment(Qt.AlignCenter)
            lbl_b.setStyleSheet(f"font: bold 14px Arial; border: none; color: {TEXT_PRIMARY};")
            grid.addWidget(lbl_name, r_idx, 0)
            grid.addWidget(lbl_p, r_idx, 1)
            grid.addWidget(lbl_b, r_idx, 2)

        return metrics_frame

    def _build_letters_scroll(self, p_tiles: dict, b_tiles: dict) -> QWidget:
        wrapper = QWidget()
        wrapper.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(wrapper)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(6)

        lbl_letters = QLabel("Выпавшие фишки по буквам:")
        lbl_letters.setStyleSheet(f"font: bold 14px Arial; color: {GOLD_BORDER};")
        vbox.addWidget(lbl_letters)

        scroll, _ = make_styled_scroll_area()
        scroll.setStyleSheet(
            scroll.styleSheet()
            + f"QScrollArea {{ border: 1px solid #2a5c5f; border-radius: 6px; background-color: {DIALOG_BG}; }}"
        )

        letters_widget = QWidget()
        letters_widget.setStyleSheet(f"background-color: {DIALOG_BG};")
        l_grid = QGridLayout(letters_widget)
        l_grid.setContentsMargins(10, 8, 10, 8)
        l_grid.setHorizontalSpacing(10)
        l_grid.setVerticalSpacing(4)

        extra_chars = sorted((set(p_tiles.keys()) | set(b_tiles.keys())) - set(ALPHABET_ORDER))
        ordered_chars = [ch for ch in ALPHABET_ORDER if ch not in extra_chars] + extra_chars

        cols_per_row = 3
        per_col = (len(ordered_chars) + cols_per_row - 1) // cols_per_row

        for block in range(cols_per_row):
            base_c = block * 4
            for offset, h_text in enumerate(("Буква", "Игрок", "Бот")):
                h_lbl = QLabel(h_text)
                h_lbl.setAlignment(Qt.AlignCenter)
                h_lbl.setStyleSheet(f"font: bold 12px Arial; color: {GOLD_BORDER};")
                l_grid.addWidget(h_lbl, 0, base_c + offset)

        for idx, ch in enumerate(ordered_chars):
            block = idx // per_col
            row = (idx % per_col) + 1
            base_c = block * 4
            p_cnt, b_cnt = p_tiles.get(ch, 0), b_tiles.get(ch, 0)

            lbl_ch = QLabel(ch)
            lbl_ch.setAlignment(Qt.AlignCenter)
            lbl_ch.setStyleSheet(
                f"background-color: {PARCHMENT_BG}; color: {INK_DARK}; font: bold 13px Arial; "
                f"border: 1px solid {WOOD_DARK}; border-radius: 3px; min-width: 24px; padding: 1px 4px;"
            )
            lbl_pc = QLabel(str(p_cnt))
            lbl_pc.setAlignment(Qt.AlignCenter)
            lbl_pc.setStyleSheet(f"color: {TEXT_PRIMARY if p_cnt else '#6f8e90'}; font: bold 13px Arial;")

            lbl_bc = QLabel(str(b_cnt))
            lbl_bc.setAlignment(Qt.AlignCenter)
            lbl_bc.setStyleSheet(f"color: {TEXT_PRIMARY if b_cnt else '#6f8e90'}; font: bold 13px Arial;")

            l_grid.addWidget(lbl_ch, row, base_c)
            l_grid.addWidget(lbl_pc, row, base_c + 1)
            l_grid.addWidget(lbl_bc, row, base_c + 2)

            if block < cols_per_row - 1:
                sep = QFrame()
                sep.setFrameShape(QFrame.VLine)
                sep.setStyleSheet("color: #2a5c5f;")
                l_grid.addWidget(sep, row, base_c + 3)

        scroll.setWidget(letters_widget)
        vbox.addWidget(scroll, 1)
        return wrapper

class MoveHistoryDialog(StyledDialog):
    """Окно истории ходов текущей партии в стиле мессенджера с просмотром толкований."""

    def __init__(
        self,
        history: list[dict],
        player_score: int = 0,
        bot_score: int = 0,
        desc_loader=None,
        parent=None,
    ):
        super().__init__(
            window_title="История ходов",
            header_title="ИСТОРИЯ ХОДОВ",
            min_size=(470, 520),
            margins=(20, 18, 20, 18),
            spacing=12,
            parent=parent,
        )
        self.desc_loader = desc_loader

        score_bar = QLabel(f"Бот: <b>{bot_score}</b>   |   Игрок: <b>{player_score}</b>")
        score_bar.setAlignment(Qt.AlignCenter)
        score_bar.setStyleSheet(f"""
            color: {TEXT_PRIMARY};
            font: 15px Arial;
            background-color: {PANEL_BG};
            border: 1.5px solid #2a5c5f;
            border-radius: 8px;
            padding: 8px;
        """)
        self.main_layout.addWidget(score_bar)

        self._scroll_area, list_layout = make_styled_scroll_area(
            content_margins=(4, 4, 6, 4), spacing=8
        )

        if not history:
            empty_lbl = QLabel("Ходов пока не было")
            empty_lbl.setAlignment(Qt.AlignCenter)
            empty_lbl.setStyleSheet("color: #8fa8a9; font: 14px Arial; padding: 20px;")
            list_layout.addWidget(empty_lbl)
        else:
            for item in history:
                list_layout.addLayout(self._build_history_row(item))

        list_layout.addStretch(1)
        self.main_layout.addWidget(self._scroll_area, 1)
        QTimer.singleShot(
            0, lambda: self._scroll_area.verticalScrollBar().setValue(self._scroll_area.verticalScrollBar().maximum())
        )

        self.add_close_footer("ЗАКРЫТЬ")

    def _build_history_row(self, item: dict) -> QHBoxLayout:
        actor = item.get("actor", "")
        turn_num = item.get("turn", "")
        text = item.get("text", "")
        score_val = item.get("score")
        words = item.get("words") or []

        row_wrap = QHBoxLayout()
        row_wrap.setContentsMargins(0, 0, 0, 0)
        bubble = QFrame()
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(12, 8, 12, 8)
        bubble_layout.setSpacing(4)

        if actor == "Старт":
            bubble.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            bubble.setStyleSheet(
                f"QFrame {{ background-color: {PANEL_BG}; border: 1px solid #2a5c5f; border-radius: 10px; }}"
            )
            lbl = QLabel(self._make_clickable_html(text, words, GOLD_BORDER))
            lbl.setTextFormat(Qt.RichText)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setWordWrap(True)
            lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            lbl.setStyleSheet(
                f"color: {TEXT_SECONDARY}; font: bold 13px Arial; border: none; background: transparent;"
            )
            if words and self.desc_loader:
                lbl.setCursor(Qt.PointingHandCursor)
                self._bind_tooltip(lbl, "Нажмите на слово для просмотра толкования")
                lbl.linkActivated.connect(self._on_word_clicked)
            bubble_layout.addWidget(lbl)
            row_wrap.addStretch(1)
            row_wrap.addWidget(bubble, 8)
            row_wrap.addStretch(1)
            return row_wrap

        is_player = actor == "Игрок"
        bg_color = PARCHMENT_BG if is_player else PARCHMENT_ALT
        header_color = "#2e7d32" if is_player else "#b71c1c"
        bubble.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bubble.setStyleSheet(
            f"QFrame {{ background-color: {bg_color}; border: 1.5px solid {WOOD_DARK}; border-radius: 10px; }}"
        )

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(8)
        title_txt = f"#{turn_num} {actor}" if turn_num != "" else actor
        who_lbl = QLabel(title_txt)
        who_lbl.setStyleSheet(
            f"color: {header_color}; font: bold 12px Arial; border: none; background: transparent;"
        )
        top_row.addWidget(who_lbl)
        top_row.addStretch(1)

        if isinstance(score_val, int) and score_val > 0:
            score_lbl = QLabel()
            score_lbl.setTextFormat(Qt.RichText)
            score_lbl.setStyleSheet(
                f"color: {INK_DARK}; font: bold 16px Arial; border: none; background: transparent;"
            )
            if words and self.desc_loader:
                score_lbl.setText(
                    f'<a href="ALL" style="color: {INK_DARK}; text-decoration: underline;">+{score_val}</a>'
                )
                score_lbl.setCursor(Qt.PointingHandCursor)
                self._bind_tooltip(score_lbl, "Показать толкования всех слов за ход")
                score_lbl.linkActivated.connect(lambda _, w_list=words: self._show_words(w_list))
            else:
                score_lbl.setText(f"+{score_val}")
            top_row.addWidget(score_lbl)

        bubble_layout.addLayout(top_row)

        desc_lbl = QLabel(self._make_clickable_html(text, words, INK_DARK))
        desc_lbl.setTextFormat(Qt.RichText)
        desc_lbl.setWordWrap(True)
        desc_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        desc_lbl.setStyleSheet(
            f"color: {INK_DARK}; font: bold 13px Arial; border: none; background: transparent;"
        )
        if words and self.desc_loader:
            desc_lbl.setCursor(Qt.PointingHandCursor)
            self._bind_tooltip(desc_lbl, "Нажмите на слово для просмотра толкования")
            desc_lbl.linkActivated.connect(self._on_word_clicked)
        bubble_layout.addWidget(desc_lbl)

        if is_player:
            row_wrap.addStretch(1)
            row_wrap.addWidget(bubble, 4)
        else:
            row_wrap.addWidget(bubble, 4)
            row_wrap.addStretch(1)

        return row_wrap

    def _bind_tooltip(self, widget, tip_text: str):
        widget.setProperty("_custom_tip", tip_text)
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.ToolTip:
            tip = obj.property("_custom_tip")
            if tip:
                QToolTip.showText(event.globalPos(), tip, self)
                return True
        return super().eventFilter(obj, event)

    def _make_clickable_html(self, text: str, words: list[str], link_color: str) -> str:
        if not words or not self.desc_loader:
            return text
        unique_words = sorted({w.upper() for w in words if w}, key=len, reverse=True)
        if not unique_words:
            return text
        pattern = re.compile(r"\b(" + "|".join(re.escape(w) for w in unique_words) + r")\b")
        return pattern.sub(
            lambda m: (
                f'<a href="{m.group(1)}" style="color: {link_color}; '
                f'text-decoration: underline;">{m.group(1)}</a>'
            ),
            text,
        )

    def _on_word_clicked(self, word: str):
        self._show_words([word])

    def _show_words(self, words: list[str]):
        if not self.desc_loader or not words:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            items = [(w, *self.desc_loader(w)) for w in words]
        finally:
            QApplication.restoreOverrideCursor()

        main_win = self.parent()
        is_in_dict_fn = (
            getattr(main_win.engine, "is_valid_word", None) if hasattr(main_win, "engine") else None
        )
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)

        WordDescriptionsDialog(
            items,
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            is_base_word_fn=parent.engine.is_in_base_dict,
            parent=self,
        ).exec_()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(
            0,
            lambda: self._scroll_area.verticalScrollBar().setValue(
                self._scroll_area.verticalScrollBar().maximum()
            ),
        )

class WordDescriptionsDialog(StyledDialog):
    """Окно с толкованиями слов с возможностью удалить слово из личного словаря."""

    def __init__(
        self,
        items: list[tuple[str, str, bool]],
        is_user_word_fn=None,
        on_remove_word_fn=None,
        is_base_word_fn=None,
        parent=None,
    ):
        super().__init__(
            window_title="Толкование слов",
            header_title="ТОЛКОВАНИЕ СЛОВ",
            min_size=(450, 400),
            margins=(20, 18, 20, 18),
            spacing=12,
            parent=parent,
        )

        scroll, list_layout = make_styled_scroll_area(content_margins=(0, 0, 4, 0), spacing=8)

        for word, desc, is_error in items:
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {PARCHMENT_BG};
                    border: 1.5px solid {WOOD_DARK};
                    border-radius: 8px;
                }}
            """)
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(12, 8, 12, 8)
            card_layout.setSpacing(8)

            text_color = "#b71c1c" if is_error else INK_DARK
            safe_word = html.escape(word.upper())
            safe_desc = html.escape(desc).replace("\n", "<br>")

            not_in_dict_html = ""
            if is_base_word_fn is not None and not is_base_word_fn(word):
                not_in_dict_html = ' <span style="color: #b71c1c; font-weight: bold;">(нет в словаре Эрудит)</span>'

            content_lbl = QLabel(
                f'<div style="line-height: 125%;">'
                f'<span style="color: #2e7d32; font-weight: bold;">{safe_word}</span>{not_in_dict_html}<br>'
                f'<span style="color: {text_color};">{safe_desc}</span>'
                f'</div>'
            )
            content_lbl.setTextFormat(Qt.RichText)
            content_lbl.setWordWrap(True)
            content_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            content_lbl.setStyleSheet(
                "font: 17px Arial; border: none; background: transparent;"
            )
            card_layout.addWidget(content_lbl, 1)

            if is_user_word_fn and on_remove_word_fn and is_user_word_fn(word):
                btn_del = QPushButton("Удалить из словаря")
                btn_del.setCursor(Qt.PointingHandCursor)
                btn_del.setStyleSheet("""
                    QPushButton {
                        background-color: #ffebee; color: #b71c1c; font: bold 11px Arial;
                        border: 1px solid #b71c1c; border-radius: 4px; padding: 3px 8px;
                    }
                    QPushButton:hover { background-color: #ffcdd2; }
                """)

                def _handle_remove(_, w=word, btn=btn_del):
                    if ask_confirm(self, "Словарь", f"Исключить слово «{w.upper()}» из словаря?"):
                        on_remove_word_fn(w)
                        btn.setText("Удалено из словаря")
                        btn.setEnabled(False)

                btn_del.clicked.connect(_handle_remove)
                card_layout.addWidget(btn_del, 0, Qt.AlignTop)

            list_layout.addWidget(card)

        list_layout.addStretch(1)
        self.main_layout.addWidget(scroll, 1)
        self.add_close_footer("ЗАКРЫТЬ")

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


def ask_game_over(parent, title: str, text: str, stats: GameStats) -> bool:
    """Диалог окончания партии с кнопками 'Да', 'Нет' и 'Детали'."""
    msg, (btn_yes, _, btn_details) = _build_styled_msgbox(
        parent=parent,
        title=title,
        text=text,
        icon=QMessageBox.Question,
        buttons=[
            ("Да", QMessageBox.YesRole, "#ff8a80"),
            ("Нет", QMessageBox.NoRole, "#a5d6a7"),
            ("Детали", QMessageBox.ActionRole, "#81d4fa"),
        ],
        default_idx=1,
        font_size=16,
    )

    while True:
        msg.exec_()
        clicked = msg.clickedButton()
        if clicked == btn_details:
            GameStatsDialog(stats, parent).exec_()
            continue
        return clicked == btn_yes

class DictSearchDialog(StyledDialog):
    """Окно поиска по словарю (маска * / ?, регулярные выражения, анаграммы из букв)."""

    MAX_RESULTS = 300

    MODE_MASK = 0
    MODE_REGEX = 1
    MODE_ANAGRAM = 2

    MODE_HINTS = {
        MODE_MASK: "Буквы, * (сколько угодно любых букв) и ? (одна любая буква). Пример: К*Т?",
        MODE_REGEX: "Синтаксис Python re (регистр не важен). Пример: ^п.{3}а$",
        MODE_ANAGRAM: "Введите набор букв и * (джокер). Пример: АБВГД*",
    }

    _last_query: str = ""
    _last_mode: int = MODE_MASK

    def __init__(
        self,
        words_provider,
        desc_loader=None,
        rack_letters_fn=None,
        parent=None,
    ):
        super().__init__(
            window_title="Поиск по словарю",
            header_title="ПОИСК ПО СЛОВАРЮ",
            min_size=(500, 540),
            margins=(20, 18, 20, 18),
            spacing=10,
            parent=parent,
        )
        self.words_provider = words_provider
        self.desc_loader = desc_loader
        self.rack_letters_fn = rack_letters_fn

        # Переключатель режимов
        modes_frame = QFrame()
        modes_frame.setStyleSheet(
            f"QFrame {{ background-color: {PANEL_BG}; border: 1px solid #2a5c5f; border-radius: 8px; }}"
        )
        modes_layout = QHBoxLayout(modes_frame)
        modes_layout.setContentsMargins(12, 8, 12, 8)
        modes_layout.setSpacing(14)

        self.mode_group = QButtonGroup(self)
        rb_qss = f"""
            QRadioButton {{
                color: {TEXT_PRIMARY};
                font: bold 13px Arial;
                background: transparent;
                spacing: 6px;
            }}
            QRadioButton::indicator {{
                width: 15px;
                height: 15px;
            }}
        """
        for mode_id, label in (
            (self.MODE_MASK, "Маска (* и ?)"),
            (self.MODE_REGEX, "Регулярные выражения"),
            (self.MODE_ANAGRAM, "Из букв (анаграммы)"),
        ):
            rb = QRadioButton(label)
            rb.setCursor(Qt.PointingHandCursor)
            rb.setStyleSheet(rb_qss)
            self.mode_group.addButton(rb, mode_id)
            modes_layout.addWidget(rb)
            if mode_id == self._last_mode:
                rb.setChecked(True)

        self.mode_group.buttonClicked[int].connect(self._on_mode_changed)
        self.main_layout.addWidget(modes_frame)

        # Строка ввода и кнопка поиска
        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self.query_input = QLineEdit()
        self.query_input.setPlaceholderText("Введите запрос...")
        self.query_input.setClearButtonEnabled(True)
        self.query_input.setFixedHeight(38)
        self.query_input.setStyleSheet(f"""
            QLineEdit {{
                background-color: {PARCHMENT_BG};
                color: {INK_DARK};
                font: bold 15px Arial;
                border: 2px solid {GOLD_BORDER};
                border-radius: 8px;
                padding: 0 10px;
            }}
        """)
        self.query_input.returnPressed.connect(self._run_search)
        self.query_input.textEdited.connect(self._on_query_edited)
        input_row.addWidget(self.query_input, 1)

        if self.rack_letters_fn:
            btn_rack = make_action_button(
                "Из лотка",
                width=105,
                height=38,
                on_click=self._fill_from_rack,
            )
            btn_rack.setToolTip("Подставить текущие буквы из вашего лотка (режим «Из букв»)")
            input_row.addWidget(btn_rack)

        btn_find = make_action_button(
            "Найти",
            width=95,
            height=38,
            text_color=GOLD_BORDER,
            on_click=self._run_search,
        )
        input_row.addWidget(btn_find)
        self.main_layout.addLayout(input_row)

        # Подсказка по текущему режиму и счётчик результатов
        self.hint_label = QLabel(self.MODE_HINTS.get(self._last_mode, ""))
        self.hint_label.setWordWrap(True)
        self.hint_label.setStyleSheet("color: #9ec0c2; font: 12px Arial;")
        self.main_layout.addWidget(self.hint_label)

        self.status_label = QLabel("Введите шаблон или буквы и нажмите «Найти»")
        self.status_label.setStyleSheet(f"color: {GOLD_BORDER}; font: bold 13px Arial;")
        self.main_layout.addWidget(self.status_label)

        # Список найденных слов
        self.results_list = QListWidget()
        self.results_list.setStyleSheet(f"""
            QListWidget {{
                background-color: {PANEL_BG_DARK};
                color: {TEXT_PRIMARY};
                font: bold 15px Arial;
                border: 1.5px solid #2a5c5f;
                border-radius: 8px;
                padding: 6px;
                outline: none;
            }}
            QListWidget::item {{
                padding: 6px 10px;
                border-bottom: 1px solid #163b3e;
                border-radius: 4px;
            }}
            QListWidget::item:hover {{
                background-color: {PANEL_BG};
            }}
            QListWidget::item:selected {{
                background-color: #1b4d52;
                color: {GOLD_BORDER};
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
        if self.desc_loader:
            self.results_list.setCursor(Qt.PointingHandCursor)
            self.results_list.setToolTip("Нажмите на слово, чтобы открыть толкование")
            self.results_list.itemClicked.connect(self._on_item_clicked)

        self.main_layout.addWidget(self.results_list, 1)
        self.add_close_footer("ЗАКРЫТЬ")
        if self._last_query:
            self.query_input.setText(self._last_query)
            self.query_input.selectAll()
            self._run_search()
        self.query_input.setFocus()

    def _on_mode_changed(self, mode_id: int):
        self.hint_label.setText(self.MODE_HINTS.get(mode_id, ""))
        self._on_query_edited(self.query_input.text())
        self.query_input.setFocus()
        if self.query_input.text().strip():
            self._run_search()

    def _on_query_edited(self, text: str):
        mode = self.mode_group.checkedId()
        if mode == self.MODE_REGEX:
            return

        allowed_extra = {"*", "?"} if mode == self.MODE_MASK else {"*"}
        filtered_chars = []
        for ch in text.upper():
            if ("А" <= ch <= "Я") or ch == "Ё" or ch in allowed_extra:
                filtered_chars.append(ch)

        cleaned = "".join(filtered_chars)
        if cleaned != text:
            pos = self.query_input.cursorPosition()
            removed_before = len(text[:pos]) - len(
                [
                    c
                    for c in text[:pos].upper()
                    if ("А" <= c <= "Я") or c == "Ё" or c in allowed_extra
                ]
            )
            self.query_input.blockSignals(True)
            self.query_input.setText(cleaned)
            self.query_input.setCursorPosition(max(0, pos - removed_before))
            self.query_input.blockSignals(False)

    def _fill_from_rack(self):
        letters = self.rack_letters_fn() if self.rack_letters_fn else []
        self.mode_group.button(self.MODE_ANAGRAM).setChecked(True)
        self.hint_label.setText(self.MODE_HINTS[self.MODE_ANAGRAM])
        self.query_input.setText("".join(letters))
        self._run_search()

    def _run_search(self):
        raw_query = self.query_input.text().strip()
        self.results_list.clear()

        if not raw_query:
            self.status_label.setStyleSheet(f"color: {GOLD_BORDER}; font: bold 13px Arial;")
            self.status_label.setText("Введите запрос для поиска")
            return

        words = self.words_provider() if callable(self.words_provider) else self.words_provider
        mode = self.mode_group.checkedId()

        try:
            if mode == self.MODE_MASK:
                matched = self._search_mask(words, raw_query)
            elif mode == self.MODE_REGEX:
                matched = self._search_regex(words, raw_query)
            else:
                matched = self._search_anagram(words, raw_query)
        except re.error as err:
            self.status_label.setStyleSheet("color: #ff8a80; font: bold 13px Arial;")
            self.status_label.setText(f"Ошибка в регулярном выражении: {err}")
            return

        total = len(matched)
        self.status_label.setStyleSheet(f"color: {GOLD_BORDER}; font: bold 13px Arial;")
        if total == 0:
            self.status_label.setText("Ничего не найдено")
            return

        shown = matched[: self.MAX_RESULTS]
        if total > self.MAX_RESULTS:
            self.status_label.setText(f"Найдено: {total} (показаны первые {self.MAX_RESULTS})")
        else:
            self.status_label.setText(f"Найдено слов: {total}")

        self.results_list.addItems([w.upper() for w in shown])

    @staticmethod
    def _search_mask(words, query: str) -> list[str]:
        norm = query.lower().replace("ё", "е")
        parts = []
        for ch in norm:
            if ch == "*":
                parts.append(".*")
            elif ch == "?":
                parts.append(".")
            else:
                parts.append(re.escape(ch))
        rx = re.compile("^" + "".join(parts) + "$")
        return sorted((w for w in words if rx.match(w)), key=lambda s: (-len(s), s))

    @staticmethod
    def _search_regex(words, query: str) -> list[str]:
        rx = re.compile(query, re.IGNORECASE)
        return sorted((w for w in words if rx.search(w)), key=lambda s: (-len(s), s))

    @staticmethod
    def _search_anagram(words, query: str) -> list[str]:
        norm = query.lower().replace("ё", "е")
        stars = norm.count("*")
        letters = [ch for ch in norm if ch.isalpha()]
        max_len = len(letters) + stars
        if max_len < 2:
            return []

        pool = Counter(letters)
        matched = []
        for w in words:
            w_len = len(w)
            if w_len < 2 or w_len > max_len:
                continue
            missing = 0
            w_counts = Counter(w)
            for ch, cnt in w_counts.items():
                have = pool.get(ch, 0)
                if cnt > have:
                    missing += cnt - have
                    if missing > stars:
                        break
            if missing <= stars:
                matched.append(w)

        # Сначала самые длинные слова, затем по алфавиту
        return sorted(matched, key=lambda s: (-len(s), s))

    def _on_item_clicked(self, item):
        word = item.text().strip()
        if not word or not self.desc_loader:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            desc, is_error = self.desc_loader(word)
        finally:
            QApplication.restoreOverrideCursor()

        main_win = self.parent()
        is_in_dict_fn = (
            getattr(main_win.engine, "is_valid_word", None) if hasattr(main_win, "engine") else None
        )
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)
        WordDescriptionsDialog(
            [(word, desc, is_error)],
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            is_base_word_fn=parent.engine.is_in_base_dict,
            parent=self,
        ).exec_()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self.query_input.hasFocus():
                self._run_search()
            event.accept()
            return
        super().keyPressEvent(event)

    def _save_state(self):
        DictSearchDialog._last_mode = self.mode_group.checkedId()
        DictSearchDialog._last_query = self.query_input.text()

    def done(self, result: int):
        self._save_state()
        super().done(result)

class _MiniBoardPreview(QWidget):
    """Уменьшенная копия игрового поля 15x15 с существующими и предложенными фишками."""

    BOARD_PX = 450  # 15 * 30 px

    def __init__(
        self,
        existing_tiles: dict[tuple[int, int], tuple[str, int, bool]],
        hint_placed: list[tuple[int, int, str, int]],
        star_coords: list[tuple[int, int]],
        parent=None,
    ):
        super().__init__(parent)
        self.setFixedSize(self.BOARD_PX, self.BOARD_PX)
        self.existing_tiles = existing_tiles
        self.hint_map = {(r, c): (ltr, pts) for r, c, ltr, pts in hint_placed}
        self.star_coords = set(star_coords)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        if config.ATLAS and config.ATLAS.board_full and not config.ATLAS.board_full.isNull():
            p.drawPixmap(self.rect(), config.ATLAS.board_full)
        else:
            p.fillRect(self.rect(), QColor("#2c2c2c"))

        cell_sz = self.BOARD_PX // 15

        # 1. Уже стоящие на поле фишки (кроме подменённых звёзд)
        for (r, c), (letter, pts, is_blank) in self.existing_tiles.items():
            if (r, c) in self.star_coords:
                continue
            self._draw_mini_tile(p, r, c, cell_sz, letter, pts, is_blank, "locked")

        # 2. Подменённые на поле звёзды (*) — рисуем как обычную фишку с золотой рамкой
        for (r, c), (letter, pts) in self.hint_map.items():
            if (r, c) not in self.star_coords:
                continue
            self._draw_mini_tile(p, r, c, cell_sz, letter, pts, False, "locked", gold_outline=True)

        # 3. Действительно новые фишки хода (которых ещё не было на поле)
        for (r, c), (letter, pts) in self.hint_map.items():
            if (r, c) in self.existing_tiles or (r, c) in self.star_coords:
                continue
            is_blank = pts == 0
            self._draw_mini_tile(p, r, c, cell_sz, letter, pts, is_blank, "bot")

        p.end()

    @staticmethod
    def _draw_mini_tile(
        p: QPainter,
        row: int,
        col: int,
        size: int,
        letter: str,
        points: int,
        is_blank: bool,
        style: str,
        gold_outline: bool = False,
    ):
        rect = QRect(col * size, row * size, size, size)
        sprite_name = "tile_bot" if style == "bot" else "tile_locked"

        sprite = get_sprite(sprite_name)
        if sprite:
            p.drawPixmap(rect, sprite)
        else:
            p.fillRect(rect, QColor("#d49552"))

        p.setBrush(Qt.NoBrush)
        if gold_outline:
            p.setPen(QPen(QColor(GOLD_BORDER), 2.0))
        else:
            p.setPen(QPen(QColor("#3d220a"), 1.0))
        p.drawRect(rect.adjusted(0, 0, -1, -1))

        txt_rect = rect.adjusted(2, 0, -3, -5)
        p.setFont(QFont("Arial", int(size * 0.42), QFont.Bold))
        p.setPen(QColor(255, 245, 225, 190))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            p.drawText(txt_rect.adjusted(dx, dy, dx, dy), Qt.AlignCenter, letter)
        p.setPen(QColor(INK_DARK))
        p.drawText(txt_rect, Qt.AlignCenter, letter)

        if is_blank and letter != "*":
            badge_sz = 10
            badge_rect = QRect(rect.x() + 1, rect.y() + 1, badge_sz, badge_sz)
            p.setBrush(QColor("#ff0000"))
            p.setPen(QPen(QColor("#fff6d6"), 1.0))
            p.drawEllipse(badge_rect)
            p.setBrush(Qt.NoBrush)

            p.setFont(QFont("Arial", 8, QFont.Bold))
            p.setPen(QColor(TEXT_PRIMARY))
            p.drawText(badge_rect.adjusted(0, 1, 0, 1), Qt.AlignCenter, "*")

        if points > 0:
            p.setFont(QFont("Arial", 6, QFont.Bold))
            p.setPen(QColor(INK_DARK))
            p.drawText(
                rect.adjusted(0, 0, -3, -1),
                Qt.AlignRight | Qt.AlignBottom,
                str(points),
            )

class HintDialog(StyledDialog):
    """Модальное окно подсказки лучшего хода на уменьшенной копии доски."""

    def __init__(
        self,
        existing_tiles: dict[tuple[int, int], tuple[str, int, bool]],
        hint_placed: list[tuple[int, int, str, int]],
        score: int,
        words: list[str],
        star_coords: list[tuple[int, int]] | None = None,
        desc_loader=None,
        parent=None,
    ):
        super().__init__(
            window_title="Подсказка хода",
            header_title="ПОДСКАЗКА ЛУЧШЕГО ХОДА",
            fixed_size=(510, 625),
            margins=(20, 16, 20, 16),
            spacing=10,
            parent=parent,
        )
        self.desc_loader = desc_loader
        star_coords = star_coords or []

        words_upper = [w.upper() for w in words]
        if desc_loader and words_upper:
            words_html = ", ".join(
                f'<a href="{w}" style="color: {GOLD_BORDER}; text-decoration: underline;">{w}</a>'
                for w in words_upper
            )
        else:
            words_html = f'<span style="color: {GOLD_BORDER};">{", ".join(words_upper)}</span>'

        info_lbl = QLabel(f"Слова: {words_html} &nbsp;|&nbsp; Очки: <b>+{score}</b>")
        info_lbl.setTextFormat(Qt.RichText)
        info_lbl.setAlignment(Qt.AlignCenter)
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet(f"""
            background-color: {PANEL_BG};
            color: {TEXT_PRIMARY};
            font: 15px Arial;
            border: 1.5px solid #2a5c5f;
            border-radius: 8px;
            padding: 8px 10px;
        """)
        if desc_loader and words_upper:
            info_lbl.setCursor(Qt.PointingHandCursor)
            info_lbl.setToolTip("Нажмите на слово, чтобы открыть толкование")
            info_lbl.linkActivated.connect(self._show_word_desc)
        self.main_layout.addWidget(info_lbl)

        board_wrap = QHBoxLayout()
        board_wrap.addStretch()
        board_frame = QFrame()
        board_frame.setStyleSheet(f"QFrame {{ border: 2px solid {GOLD_BORDER}; border-radius: 4px; }}")
        bf_layout = QVBoxLayout(board_frame)
        bf_layout.setContentsMargins(0, 0, 0, 0)
        bf_layout.addWidget(
            _MiniBoardPreview(existing_tiles, hint_placed, star_coords, parent=board_frame)
        )
        board_wrap.addWidget(board_frame)
        board_wrap.addStretch()
        self.main_layout.addLayout(board_wrap)

        if star_coords:
            note_lbl = QLabel("Примечание: в ходе используется забор звезды (*) с поля.")
            note_lbl.setAlignment(Qt.AlignCenter)
            note_lbl.setStyleSheet("color: #9ec0c2; font: 12px Arial;")
            self.main_layout.addWidget(note_lbl)

        self.add_close_footer("ЗАКРЫТЬ")

    def _show_word_desc(self, word: str):
        if not self.desc_loader:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            desc, is_error = self.desc_loader(word)
        finally:
            QApplication.restoreOverrideCursor()

        main_win = self.parent()
        is_in_dict_fn = (
            getattr(main_win.engine, "is_valid_word", None) if hasattr(main_win, "engine") else None
        )
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)

        WordDescriptionsDialog(
            [(word, desc, is_error)],
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            is_base_word_fn=parent.engine.is_in_base_dict,
            parent=self,
        ).exec_()

class HelpDialog(StyledDialog):
    """Окно краткой справки по управлению и элементам интерфейса."""

    SECTIONS = [
        (
            "Игровое поле и фишки",
            [
                "<b>Перетаскивание (ЛКМ):</b> выкладывайте фишки из лотка на поле, переставляйте незафиксированные фишки по полю или меняйте их порядок в лотке.",
                "<b>Правая кнопка мыши (ПКМ):</b> возвращает все незафиксированные фишки с поля обратно в лоток (или отменяет режим обмена).",
                "<b>Клик по фишке на поле:</b> открывает окно с толкованием всех слов, проходящих через эту клетку.",
                "<b>Звёздочка (*):</b> джокер, заменяющий любую букву (0 очков). Выставленную на поле * можно забрать в лоток, подменив её совпадающей буквой с руки.",
            ],
        ),
        (
            "Кнопки и индикаторы",
            [
                "<b>Табло счёта:</b> клик открывает историю ходов партии.",
                "<b>Белый флаг:</b> сдаться и завершить текущую партию (после окончания партии запускает новую игру).",
                "<b>Лампочка:</b> показать подсказку лучшего хода.",
                "<b>Лупа:</b> поиск по словарю.",
                "<b>Гаечный ключ с отвёрткой:</b> открывает настройки игры.",
                "<b>Мешок:</b> ЛКМ — обмен выбранных фишек с пропуском хода; ПКМ — просмотр оставшихся в мешке букв.",
                "<b>Зелёная галочка/Песочные часы:</b> подтвердить ход/пропустить ход.",
            ],
        ),
        (
            "Горячие клавиши и масштаб",
            [
                "<b>F1:</b> открыть эту справку.",
                "<b>Win + F2:</b> открыть статистику текущей партии и общую статистику.",
                "<b>Ctrl + S:</b> сохранить состояние.",
                "<b>Ctrl + L:</b> загрузить состояние.",
                "<b>Ctrl + «+» / Ctrl + «-»:</b> увеличить или уменьшить масштаб окна игры (также можно менять размер окна мышью за края).",
                "<b>Ctrl + 0:</b> вернуть исходный размер окна (100%).",
                "<b>Ctrl + Q:</b> выход из игры.",
            ],
        ),
    ]

    def __init__(self, parent=None):
        super().__init__(
            window_title="Справка по управлению",
            header_title="УПРАВЛЕНИЕ И ИНТЕРФЕЙС",
            min_size=(540, 520),
            margins=(20, 18, 20, 18),
            spacing=12,
            parent=parent,
        )

        scroll, list_layout = make_styled_scroll_area(content_margins=(0, 0, 4, 0), spacing=10)

        for section_title, bullets in self.SECTIONS:
            card = QFrame()
            card.setStyleSheet(f"""
                QFrame {{
                    background-color: {PARCHMENT_BG};
                    border: 1.5px solid {WOOD_DARK};
                    border-radius: 8px;
                }}
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(14, 10, 14, 10)
            card_layout.setSpacing(6)

            hdr = QLabel(section_title)
            hdr.setStyleSheet(
                "color: #2e7d32; font: bold 15px Arial; border: none; background: transparent;"
            )
            card_layout.addWidget(hdr)

            for text in bullets:
                item_lbl = QLabel(f"• {text}")
                item_lbl.setWordWrap(True)
                item_lbl.setTextFormat(Qt.RichText)
                item_lbl.setStyleSheet(
                    f"color: {INK_DARK}; font: 13px Arial; border: none; background: transparent;"
                )
                card_layout.addWidget(item_lbl)

            list_layout.addWidget(card)

        list_layout.addStretch(1)
        self.main_layout.addWidget(scroll, 1)
        self.add_close_footer("ЗАКРЫТЬ")

class _StyledCheckBox(QCheckBox):
    """Чекбокс с гарантированной отрисовкой квадрата и галочки поверх любого стиля Qt."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(f"""
            QCheckBox {{
                color: {INK_DARK};
                font: bold 14px Arial;
                background: transparent;
                spacing: 10px;
                padding: 2px 0;
            }}
            QCheckBox::indicator {{
                width: 18px;
                height: 18px;
                background: transparent;
                border: none;
            }}
        """)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        box_sz = 18
        y = (self.height() - box_sz) // 2
        rect = QRect(0, y, box_sz, box_sz)

        # Фон и рамка квадрата
        p.setBrush(QColor(PANEL_BG if self.isChecked() else "#ffffff"))
        border_col = GOLD_BORDER if self.underMouse() else WOOD_DARK
        p.setPen(QPen(QColor(border_col), 2.0))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 4, 4)

        # Галочка при включённом состоянии
        if self.isChecked():
            pen = QPen(QColor(TEXT_PRIMARY), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(pen)
            p.drawLine(rect.x() + 4, rect.y() + 9, rect.x() + 8, rect.y() + 13)
            p.drawLine(rect.x() + 8, rect.y() + 13, rect.x() + 14, rect.y() + 5)

        p.end()

class SettingsDialog(StyledDialog):
    """Окно настроек игры."""

    def __init__(self, settings: dict, parent=None):
        super().__init__(
            window_title="Настройки",
            header_title="НАСТРОЙКИ",
            fixed_size=(460, 290),
            margins=(24, 18, 24, 18),
            spacing=14,
            parent=parent,
        )
        self.result_settings = dict(settings)

        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: {PARCHMENT_BG};
                border: 1.5px solid {WOOD_DARK};
                border-radius: 8px;
            }}
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(12)

        self.cb_confirm = _StyledCheckBox("Спрашивать подтверждение хода")
        self.cb_confirm.setChecked(bool(settings.get("confirm_move", True)))
        card_layout.addWidget(self.cb_confirm)

        self.cb_humiliation = _StyledCheckBox("Включить режим унижения")
        self.cb_humiliation.setChecked(bool(settings.get("humiliation_mode", False)))
        card_layout.addWidget(self.cb_humiliation)

        self.main_layout.addWidget(card)
        self.main_layout.addStretch()

        btn_save = make_action_button("СОХРАНИТЬ", width=150, height=42, on_click=self._save_and_accept)
        btn_cancel = make_action_button("ОТМЕНА", width=150, height=42, on_click=self.reject)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn_save)
        btn_row.addSpacing(12)
        btn_row.addWidget(btn_cancel)
        btn_row.addStretch()
        self.main_layout.addLayout(btn_row)

    def _save_and_accept(self):
        self.result_settings = {
            "confirm_move": self.cb_confirm.isChecked(),
            "humiliation_mode": self.cb_humiliation.isChecked(),
        }
        self.accept()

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
