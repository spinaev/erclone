import re
from PyQt5.QtCore import QRect, Qt, QEvent, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QIcon
from PyQt5.QtWidgets import (
    QDialog, QGridLayout, QPushButton, QMessageBox,
    QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QWidget, QFrame,
    QApplication, QToolTip, QTabWidget
)
from collections import Counter
from engine import RUSSIAN_BAG
from stats import ALPHABET_ORDER, GameStats, VOWELS
from widgets import get_sprite

class BagContentsDialog(QDialog):
    """Окно просмотра оставшихся (невышедших) фишек в стиле игровых костяшек."""

    TILE_ROWS = [
        ["*", "А", "Б", "В", "Г", "Д", "Е", "Ж", "З"],
        ["И", "Й", "К", "Л", "М", "Н", "О", "П", "Р"],
        ["С", "Т", "У", "Ф", "Х", "Ц", "Ч", "Ш", "Щ"],
        ["Ъ", "Ы", "Ь", "Э", "Ю", "Я"],
    ]

    def __init__(self, unseen_tiles: list[tuple[str, int]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Осталось в мешке")
        self.setModal(True)
        self.setFixedSize(620, 440)
        self.setStyleSheet("""
            QDialog {
                background-color: #0e2a2c;
                border: 2px solid #d49b3b;
                border-radius: 12px;
            }
            QLabel {
                background: transparent;
                color: #e8e0d0;
                font: 14px Arial;
            }
        """)

        counts = Counter(ch for ch, _ in unseen_tiles)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(12)

        title = QLabel("ОСТАЛОСЬ В МЕШКЕ")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #ffffff; font: bold 18px Arial; letter-spacing: 1px;")
        layout.addWidget(title)

        layout.addSpacing(4)

        # 4 ряда деревянных фишек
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

        layout.addLayout(tiles_box)
        layout.addSpacing(6)

        note = QLabel(
            "Остаток считается как начальный мешок минус фишки на "
            "поле минус фишки у вас на руках."
        )
        note.setWordWrap(True)
        note.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        note.setStyleSheet("color: #d7e0df; font: 14px Arial;")
        layout.addWidget(note)

        layout.addStretch()

        btn_close = QPushButton("ЗАКРЫТЬ")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setFixedSize(150, 42)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #13383b;
                color: #ffffff;
                font: bold 15px Arial;
                border: 2px solid #d49b3b;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #1b4d52;
            }
            QPushButton:pressed {
                background-color: #0b2224;
            }
        """)
        btn_close.clicked.connect(self.accept)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _make_tile_widget(self, letter: str, points: int, remaining: int) -> QLabel:
        size = 50
        lbl = QLabel()
        lbl.setFixedSize(size, size)
        lbl.setToolTip(
            f"«{letter}» — осталось: {remaining} шт."
            + (f" ({points} очк.)" if points > 0 else " (джокер, 0 очк.)")
        )

        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRect(0, 0, size, size)
        sprite = get_sprite("tile_wood" if remaining > 0 else "tile_locked")
        if sprite:
            p.drawPixmap(rect, sprite)
        else:
            p.fillRect(rect, QColor("#d49552" if remaining > 0 else "#6e5a44"))

        # Тёмная рамка фишки
        p.setPen(QPen(QColor("#3d220a"), 1.5))
        p.drawRoundedRect(0, 0, size - 1, size - 1, 3, 3)

        # Буква или '*'
        if letter == "*":
            font = QFont("Arial", 24, QFont.Bold)
            txt_rect = QRect(4, 2, size - 6, size - 8)
        else:
            font = QFont("Arial", 20, QFont.Bold)
            txt_rect = QRect(6, 0, size - 8, size - 10)
        p.setFont(font)

        if remaining > 0:
            p.setPen(QColor(255, 245, 225, 190))
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                p.drawText(txt_rect.adjusted(dx, dy, dx, dy), Qt.AlignCenter, letter)
            p.setPen(QColor("#140c05"))
        else:
            p.setPen(QColor(20, 12, 5, 120))
        p.drawText(txt_rect, Qt.AlignCenter, letter)

        # Номинал очков в правом нижнем углу
        if points > 0:
            p.setFont(QFont("Arial", 9, QFont.Bold))
            p.setPen(QColor("#140c05") if remaining > 0 else QColor(20, 12, 5, 120))
            p.drawText(
                QRect(0, 0, size - 5, size - 3),
                Qt.AlignRight | Qt.AlignBottom,
                str(points),
            )

        # Затемнение всей фишки, если остаток 0
        if remaining == 0:
            p.fillRect(rect, QColor(14, 42, 44, 125))

        # Тёмный квадратный бейдж остатка в левом нижнем углу
        badge_sz = 18
        badge_rect = QRect(2, size - badge_sz - 2, badge_sz, badge_sz)
        p.setBrush(QColor("#2c251d" if remaining > 0 else "#1d2828"))
        p.setPen(QPen(QColor("#6d5840" if remaining > 0 else "#3e4d4d"), 1))
        p.drawRoundedRect(badge_rect, 3, 3)

        p.setFont(QFont("Arial", 10, QFont.Bold))
        p.setPen(QColor("#ffffff" if remaining > 0 else "#7d8c8c"))
        p.drawText(badge_rect, Qt.AlignCenter, str(remaining))

        p.end()
        lbl.setPixmap(pix)
        return lbl

class GameStatsDialog(QDialog):
    """Окно статистики текущей партии и за всё время."""

    def __init__(self, stats: GameStats, parent=None):
        super().__init__(parent)
        self.stats = stats
        self.setWindowTitle("Статистика партии и общая сводка")
        self.setMinimumSize(640, 560)
        self.setStyleSheet("""
            QDialog {
                background-color: #143638;
            }
            QLabel {
                color: #f5ebd6;
                font: 14px Arial;
                background: transparent;
            }
            QTabWidget::pane {
                border: 2px solid #3d220a;
                border-radius: 6px;
                background-color: #1b4548;
                padding: 8px;
            }
            QTabBar::tab {
                background-color: #e0d0b0;
                color: #3d220a;
                font: bold 14px Arial;
                border: 2px solid #3d220a;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 8px 20px;
                min-width: 155px;
                margin-right: 4px;
            }
            QTabBar::tab:selected {
                background-color: #f5ebd6;
                color: #140c05;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        tabs = QTabWidget()
        tabs.setElideMode(Qt.ElideNone)
        tabs.tabBar().setExpanding(False)
        tabs.addTab(self._build_tab(is_all_time=False), "Текущая партия")
        tabs.addTab(self._build_tab(is_all_time=True), "За всё время")
        layout.addWidget(tabs)

        btn_close = QPushButton("Закрыть")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #f5ebd6; color: #3d220a; font: bold 14px Arial;
                border: 2px solid #3d220a; border-radius: 5px;
                padding: 7px 24px;
            }
            QPushButton:hover { background-color: #ffffff; }
            QPushButton:pressed { background-color: #e0d0b0; }
        """)
        btn_close.clicked.connect(self.accept)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        layout.addLayout(btn_row)

    def _build_tab(self, is_all_time: bool) -> QWidget:
        container = QWidget()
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
                "background-color: #143638; border: 1px solid #3d220a; "
                "border-radius: 5px; padding: 7px; font-size: 14px; color: #ffffff;"
            )
            outer.addWidget(summary_lbl)
        else:
            p_data = self.stats.current_game["player"]
            b_data = self.stats.current_game["bot"]

        # Сводная таблица событий
        metrics_frame = QFrame()
        metrics_frame.setStyleSheet(
            "QFrame { background-color: #143638; border: 1px solid #3d220a; border-radius: 6px; }"
        )
        grid = QGridLayout(metrics_frame)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)

        headers = ["Показатель", "Игрок", "Бот"]
        for col, text in enumerate(headers):
            lbl = QLabel(text)
            lbl.setStyleSheet("font: bold 14px Arial; color: #ffd54f; border: none;")
            if col > 0:
                lbl.setAlignment(Qt.AlignCenter)
            grid.addWidget(lbl, 0, col)

        p_total_drawn = sum(p_data["drawn_tiles"].values())
        b_total_drawn = sum(b_data["drawn_tiles"].values())

        rows = [
            ("Всего вытянуто фишек из мешка", p_total_drawn, b_total_drawn),
            ("Выставлено звёздочек на поле", p_data["stars_placed"], b_data["stars_placed"]),
            ("В начале хода только гласные", p_data["all_vowels_hands"], b_data["all_vowels_hands"]),
            ("В начале хода только согласные", p_data["all_consonants_hands"], b_data["all_consonants_hands"]),
            ("Обменов фишек через мешок", p_data["swaps_count"], b_data["swaps_count"]),
        ]

        for r_idx, (title, p_val, b_val) in enumerate(rows, start=1):
            lbl_name = QLabel(title)
            lbl_name.setStyleSheet("border: none; color: #f5ebd6;")
            lbl_p = QLabel(str(p_val))
            lbl_p.setAlignment(Qt.AlignCenter)
            lbl_p.setStyleSheet("font: bold 14px Arial; border: none; color: #ffffff;")
            lbl_b = QLabel(str(b_val))
            lbl_b.setAlignment(Qt.AlignCenter)
            lbl_b.setStyleSheet("font: bold 14px Arial; border: none; color: #ffffff;")
            grid.addWidget(lbl_name, r_idx, 0)
            grid.addWidget(lbl_p, r_idx, 1)
            grid.addWidget(lbl_b, r_idx, 2)

        outer.addWidget(metrics_frame)

        # Заголовок таблицы выпавших букв
        lbl_letters = QLabel("Выпавшие фишки по буквам:")
        lbl_letters.setStyleSheet("font: bold 14px Arial; color: #ffd54f;")
        outer.addWidget(lbl_letters)

        # Прокручиваемая таблица букв
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea { border: 1px solid #3d220a; border-radius: 6px; background-color: #143638; }
            QScrollArea > QWidget > QWidget { background-color: #143638; }
        """)

        letters_widget = QWidget()
        l_grid = QGridLayout(letters_widget)
        l_grid.setContentsMargins(10, 8, 10, 8)
        l_grid.setHorizontalSpacing(10)
        l_grid.setVerticalSpacing(4)

        p_tiles = p_data["drawn_tiles"]
        b_tiles = b_data["drawn_tiles"]
        extra_chars = sorted((set(p_tiles.keys()) | set(b_tiles.keys())) - set(ALPHABET_ORDER))
        ordered_chars = [ch for ch in ALPHABET_ORDER if ch not in extra_chars] + extra_chars

        # Разбиваем алфавит на 3 колонки блоков ("Буква | Игрок | Бот") для компактности
        cols_per_row = 3
        per_col = (len(ordered_chars) + cols_per_row - 1) // cols_per_row

        for block in range(cols_per_row):
            base_c = block * 4
            for offset, h_text in enumerate(("Буква", "Игрок", "Бот")):
                h_lbl = QLabel(h_text)
                h_lbl.setAlignment(Qt.AlignCenter)
                h_lbl.setStyleSheet("font: bold 12px Arial; color: #ffd54f;")
                l_grid.addWidget(h_lbl, 0, base_c + offset)

        for idx, ch in enumerate(ordered_chars):
            block = idx // per_col
            row = (idx % per_col) + 1
            base_c = block * 4

            p_cnt = p_tiles.get(ch, 0)
            b_cnt = b_tiles.get(ch, 0)

            lbl_ch = QLabel(ch)
            lbl_ch.setAlignment(Qt.AlignCenter)
            lbl_ch.setStyleSheet(
                "background-color: #f5ebd6; color: #140c05; font: bold 13px Arial; "
                "border: 1px solid #3d220a; border-radius: 3px; min-width: 24px; padding: 1px 4px;"
            )
            lbl_pc = QLabel(str(p_cnt))
            lbl_pc.setAlignment(Qt.AlignCenter)
            lbl_pc.setStyleSheet(f"color: {'#ffffff' if p_cnt else '#8fa8a9'}; font: bold 13px Arial;")

            lbl_bc = QLabel(str(b_cnt))
            lbl_bc.setAlignment(Qt.AlignCenter)
            lbl_bc.setStyleSheet(f"color: {'#ffffff' if b_cnt else '#8fa8a9'}; font: bold 13px Arial;")

            l_grid.addWidget(lbl_ch, row, base_c)
            l_grid.addWidget(lbl_pc, row, base_c + 1)
            l_grid.addWidget(lbl_bc, row, base_c + 2)

            if block < cols_per_row - 1:
                sep = QFrame()
                sep.setFrameShape(QFrame.VLine)
                sep.setStyleSheet("color: #2c5e61;")
                l_grid.addWidget(sep, row, base_c + 3)

        scroll.setWidget(letters_widget)
        outer.addWidget(scroll, 1)
        return container

def ask_game_over(parent, title: str, text: str, stats: GameStats) -> bool:
    """Диалог окончания партии с кнопками 'Да', 'Нет' и 'Детали'."""
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(QMessageBox.Question)

    btn_yes = msg.addButton("Да", QMessageBox.YesRole)
    btn_no = msg.addButton("Нет", QMessageBox.NoRole)
    btn_details = msg.addButton("Детали", QMessageBox.ActionRole)
    msg.setDefaultButton(btn_no)

    msg.setStyleSheet("""
        QMessageBox { background-color: #143638; }
        QLabel { color: #ffffff; font: bold 18px Arial; background: transparent; }
    """)
    btn_tpl = """
        QPushButton {{
            background-color: #f5ebd6; color: {c}; font: bold 14px Arial;
            border: 2px solid #3d220a; border-radius: 5px;
            padding: 6px 18px; min-width: 72px;
        }}
        QPushButton:hover {{ background-color: #ffffff; }}
        QPushButton:pressed {{ background-color: #e0d0b0; }}
    """
    btn_yes.setStyleSheet(btn_tpl.format(c="#c62828"))
    btn_no.setStyleSheet(btn_tpl.format(c="#2e7d32"))
    btn_details.setStyleSheet(btn_tpl.format(c="#1565c0"))

    while True:
        msg.exec_()
        clicked = msg.clickedButton()
        if clicked == btn_details:
            dlg = GameStatsDialog(stats, parent)
            dlg.exec_()
            continue
        return clicked == btn_yes

class BlankLetterDialog(QDialog):
    """Окно выбора буквы для пустышки (*) в стиле игровых костяшек."""

    TILE_ROWS = [
        ["А", "Б", "В", "Г", "Д", "Е", "Ж", "З"],
        ["И", "Й", "К", "Л", "М", "Н", "О", "П"],
        ["Р", "С", "Т", "У", "Ф", "Х", "Ц", "Ч"],
        ["Ш", "Щ", "Ъ", "Ы", "Ь", "Э", "Ю", "Я"],
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выберите букву")
        self.setModal(True)
        self.selected_letter = None
        self.setFixedSize(560, 410)
        self.setStyleSheet("""
            QDialog {
                background-color: #0e2a2c;
                border: 2px solid #d49b3b;
                border-radius: 12px;
            }
            QLabel {
                background: transparent;
                color: #e8e0d0;
                font: 14px Arial;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        layout.setSpacing(12)

        title = QLabel("ВЫБЕРИТЕ БУКВУ ДЛЯ ЗВЕЗДЫ (*)")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #ffffff; font: bold 18px Arial; letter-spacing: 1px;")
        layout.addWidget(title)

        layout.addSpacing(4)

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

        layout.addLayout(tiles_box)
        layout.addStretch()

        btn_cancel = QPushButton("ОТМЕНА")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.setFixedSize(150, 42)
        btn_cancel.setStyleSheet("""
            QPushButton {
                background-color: #13383b;
                color: #ffffff;
                font: bold 15px Arial;
                border: 2px solid #d49b3b;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #1b4d52;
            }
            QPushButton:pressed {
                background-color: #0b2224;
            }
        """)
        btn_cancel.clicked.connect(self.reject)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _render_tile_icon(self, letter: str, hover: bool = False) -> QPixmap:
        size = 50
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRect(0, 0, size, size)
        sprite = get_sprite("tile_wood")
        if sprite:
            p.drawPixmap(rect, sprite)
        else:
            p.fillRect(rect, QColor("#d49552"))

        if hover:
            p.fillRect(rect, QColor(255, 255, 255, 45))

        p.setPen(QPen(QColor("#ffd54f" if hover else "#3d220a"), 2.0 if hover else 1.5))
        p.drawRoundedRect(0, 0, size - 1, size - 1, 3, 3)

        # Буква по центру
        font = QFont("Arial", 22, QFont.Bold)
        txt_rect = QRect(0, 0, size, size - 2)
        p.setFont(font)

        p.setPen(QColor(255, 245, 225, 190))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            p.drawText(txt_rect.adjusted(dx, dy, dx, dy), Qt.AlignCenter, letter)

        p.setPen(QColor("#140c05"))
        p.drawText(txt_rect, Qt.AlignCenter, letter)

        p.end()
        return pix

    def _make_letter_button(self, letter: str) -> QPushButton:
        btn = QPushButton()
        btn.setFixedSize(50, 50)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(f"Выбрать букву «{letter}»")
        btn.setStyleSheet("QPushButton { border: none; background: transparent; padding: 0px; }")

        normal_pix = self._render_tile_icon(letter, hover=False)
        hover_pix = self._render_tile_icon(letter, hover=True)
        btn.setIcon(QIcon(normal_pix))
        btn.setIconSize(btn.size())

        def on_enter(e, b=btn, px=hover_pix):
            b.setIcon(QIcon(px))

        def on_leave(e, b=btn, px=normal_pix):
            b.setIcon(QIcon(px))

        btn.enterEvent = on_enter
        btn.leaveEvent = on_leave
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

class MoveHistoryDialog(QDialog):
    """Окно истории ходов текущей партии в стиле мессенджера с просмотром толкований."""
    def __init__(
        self,
        history: list[dict],
        player_score: int = 0,
        bot_score: int = 0,
        desc_loader=None,
        parent=None,
    ):
        super().__init__(parent)
        self.desc_loader = desc_loader
        self.setWindowTitle("История ходов")
        self.setModal(True)
        self.setMinimumSize(460, 500)
        self.setStyleSheet("""
            MoveHistoryDialog { background-color: #143638; }
            QToolTip {
                background-color: #f5ebd6;
                color: #140c05;
                font: bold 13px Arial;
                border: 1.5px solid #3d220a;
                border-radius: 4px;
                padding: 4px 8px;
            }
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        header = QLabel(f"Бот: {bot_score}   |   Игрок: {player_score}")
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("""
            color: #f5ebd6;
            font: bold 16px Arial;
            background-color: #0e2628;
            border: 1.5px solid #2a5c5f;
            border-radius: 6px;
            padding: 8px;
        """)
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; }
            QScrollBar:vertical {
                background: #0e2628; width: 10px; border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: #d49552; border-radius: 5px; min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(4, 4, 6, 4)
        list_layout.setSpacing(8)

        if not history:
            empty_lbl = QLabel("Ходов пока не было")
            empty_lbl.setAlignment(Qt.AlignCenter)
            empty_lbl.setStyleSheet("color: #a8c7c9; font: 14px Arial; padding: 20px;")
            list_layout.addWidget(empty_lbl)
        else:
            for item in history:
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
                    bubble.setStyleSheet("QFrame { background-color: #0e2628; border: 1px solid #2a5c5f; border-radius: 10px; }")
                    lbl = QLabel(self._make_clickable_html(text, words, "#81c784"))
                    lbl.setTextFormat(Qt.RichText)
                    lbl.setAlignment(Qt.AlignCenter)
                    lbl.setStyleSheet("color: #c8e6c9; font: bold 13px Arial; border: none; background: transparent;")
                    if words and self.desc_loader:
                        lbl.setCursor(Qt.PointingHandCursor)
                        self._bind_tooltip(lbl, "Нажмите на слово для просмотра толкования")
                        lbl.linkActivated.connect(self._on_word_clicked)
                    bubble_layout.addWidget(lbl)
                    row_wrap.addStretch(1)
                    row_wrap.addWidget(bubble)
                    row_wrap.addStretch(1)
                else:
                    is_player = (actor == "Игрок")
                    bg_color = "#f5ebd6" if is_player else "#dfcbb0"
                    header_color = "#2e7d32" if is_player else "#b71c1c"
                    bubble.setMaximumWidth(330)
                    bubble.setStyleSheet(f"QFrame {{ background-color: {bg_color}; border: 1.5px solid #3d220a; border-radius: 10px; }}")

                    top_row = QHBoxLayout()
                    top_row.setContentsMargins(0, 0, 0, 0)
                    top_row.setSpacing(8)
                    title_txt = f"#{turn_num} {actor}" if turn_num != "" else actor
                    who_lbl = QLabel(title_txt)
                    who_lbl.setStyleSheet(f"color: {header_color}; font: bold 12px Arial; border: none; background: transparent;")
                    top_row.addWidget(who_lbl)
                    top_row.addStretch(1)

                    if isinstance(score_val, int) and score_val > 0:
                        score_lbl = QLabel()
                        score_lbl.setTextFormat(Qt.RichText)
                        score_lbl.setStyleSheet("color: #140c05; font: bold 16px Arial; border: none; background: transparent;")
                        if words and self.desc_loader:
                            score_lbl.setText(f'<a href="ALL" style="color: #140c05; text-decoration: underline;">+{score_val}</a>')
                            score_lbl.setCursor(Qt.PointingHandCursor)
                            self._bind_tooltip(score_lbl, "Показать толкования всех слов за ход")
                            score_lbl.linkActivated.connect(lambda _, w_list=words: self._show_words(w_list))
                        else:
                            score_lbl.setText(f"+{score_val}")
                        top_row.addWidget(score_lbl)

                    bubble_layout.addLayout(top_row)

                    desc_lbl = QLabel(self._make_clickable_html(text, words, "#140c05"))
                    desc_lbl.setTextFormat(Qt.RichText)
                    desc_lbl.setWordWrap(True)
                    desc_lbl.setStyleSheet("color: #140c05; font: bold 13px Arial; border: none; background: transparent;")
                    if words and self.desc_loader:
                        desc_lbl.setCursor(Qt.PointingHandCursor)
                        self._bind_tooltip(desc_lbl, "Нажмите на слово для просмотра толкования")
                        desc_lbl.linkActivated.connect(self._on_word_clicked)
                    bubble_layout.addWidget(desc_lbl)

                    if is_player:
                        row_wrap.addStretch(1)
                        row_wrap.addWidget(bubble)
                    else:
                        row_wrap.addWidget(bubble)
                        row_wrap.addStretch(1)

                list_layout.addLayout(row_wrap)

        list_layout.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)
        QTimer.singleShot(0, lambda: scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum()))

        btn_close = QPushButton("Закрыть")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(
            "QPushButton { background-color: #f5ebd6; color: #140c05; font: bold 14px Arial; "
            "border: 2px solid #3d220a; border-radius: 5px; padding: 7px 24px; }"
            "QPushButton:hover { background-color: #ffffff; }"
        )
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, alignment=Qt.AlignCenter)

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
        is_in_dict_fn = getattr(main_win.engine, "is_valid_word", None) if hasattr(main_win, "engine") else None
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)

        WordDescriptionsDialog(
            items,
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            parent=self,
        ).exec_()

def show_message(parent, title: str, text: str, icon=QMessageBox.Warning):
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(icon)
    msg.addButton("ОК", QMessageBox.AcceptRole)
    msg.setStyleSheet("""
        QMessageBox { background-color: #143638; }
        QLabel { color: #ffffff; font: bold 14px Arial; background: transparent; }
        QPushButton {
            background-color: #f5ebd6; color: #140c05; font: bold 14px Arial;
            border: 2px solid #3d220a; border-radius: 5px;
            padding: 6px 24px; min-width: 70px;
        }
        QPushButton:hover { background-color: #ffffff; }
    """)
    msg.exec_()


def ask_confirm(parent, title: str, text: str) -> bool:
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setText(text)
    msg.setIcon(QMessageBox.Question)
    btn_yes = msg.addButton("Да", QMessageBox.YesRole)
    btn_no = msg.addButton("Нет", QMessageBox.NoRole)
    msg.setDefaultButton(btn_no)

    msg.setStyleSheet("""
        QMessageBox { background-color: #143638; }
        QLabel { color: #ffffff; font: bold 18px Arial; background: transparent; }
    """)
    btn_tpl = """
        QPushButton {{
            background-color: #f5ebd6; color: {c}; font: bold 14px Arial;
            border: 2px solid #3d220a; border-radius: 5px;
            padding: 6px 20px; min-width: 65px;
        }}
        QPushButton:hover {{ background-color: #ffffff; }}
        QPushButton:pressed {{ background-color: #e0d0b0; }}
    """
    btn_yes.setStyleSheet(btn_tpl.format(c="#c62828"))
    btn_no.setStyleSheet(btn_tpl.format(c="#2e7d32"))

    msg.exec_()
    return msg.clickedButton() == btn_yes

class WordDescriptionsDialog(QDialog):
    """Окно с толкованиями слов с возможностью удалить слово из личного словаря."""
    def __init__(
        self,
        items: list[tuple[str, str, bool]],
        is_user_word_fn=None,
        on_remove_word_fn=None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Толкование слов")
        self.setModal(True)
        self.setMinimumSize(440, 380)
        self.setStyleSheet("WordDescriptionsDialog { background-color: #143638; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; }
            QScrollBar:vertical {
                background: #0e2628; width: 10px; border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: #d49552; border-radius: 5px; min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 0, 4, 0)
        list_layout.setSpacing(8)

        for word, desc, is_error in items:
            card = QFrame()
            card.setStyleSheet("""
                QFrame {
                    background-color: #f5ebd6;
                    border: 1.5px solid #3d220a;
                    border-radius: 6px;
                }
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 8, 12, 8)
            card_layout.setSpacing(4)

            top_bar = QHBoxLayout()
            top_bar.setContentsMargins(0, 0, 0, 0)
            title_lbl = QLabel(word.upper())
            title_lbl.setStyleSheet("color: #2e7d32; font: bold 15px Arial; border: none; background: transparent;")
            top_bar.addWidget(title_lbl)
            top_bar.addStretch(1)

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
                top_bar.addWidget(btn_del)

            card_layout.addLayout(top_bar)

            text_color = "#b71c1c" if is_error else "#140c05"
            body_lbl = QLabel(desc)
            body_lbl.setWordWrap(True)
            body_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            body_lbl.setStyleSheet(f"color: {text_color}; font: 13px Arial; border: none; background: transparent;")
            card_layout.addWidget(body_lbl)

            list_layout.addWidget(card)

        list_layout.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        btn_close = QPushButton("Закрыть")
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #f5ebd6; color: #140c05; font: bold 14px Arial;
                border: 2px solid #3d220a; border-radius: 5px;
                padding: 7px 24px;
            }
            QPushButton:hover { background-color: #ffffff; }
            QPushButton:pressed { background-color: #e0d0b0; }
        """)
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, alignment=Qt.AlignCenter)
