# -*- coding: UTF-8 -*-
import re
from collections import Counter

from PyQt5.QtCore import QEvent, QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QTabWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

import config
from dialog_base import (
    DIALOG_BG,
    GOLD_BORDER,
    INK_DARK,
    PANEL_BG,
    PANEL_BG_DARK,
    PARCHMENT_ALT,
    PARCHMENT_BG,
    StyledDialog,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WOOD_DARK,
    _build_styled_msgbox,
    make_styled_scroll_area,
    render_wood_tile_pixmap,
)
from dialog_dict import WordDescriptionsDialog
from engine import RUSSIAN_BAG
from stats import ALPHABET_ORDER, VOWELS, GameStats
from widgets import get_sprite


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
        is_base_fn = (
            getattr(main_win.engine, "is_in_base_dict", None) if hasattr(main_win, "engine") else None
        )
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)

        WordDescriptionsDialog(
            items,
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            is_base_word_fn=is_base_fn,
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

        for (r, c), (letter, pts, is_blank) in self.existing_tiles.items():
            if (r, c) in self.star_coords:
                continue
            self._draw_mini_tile(p, r, c, cell_sz, letter, pts, is_blank, "locked")

        for (r, c), (letter, pts) in self.hint_map.items():
            if (r, c) not in self.star_coords:
                continue
            self._draw_mini_tile(p, r, c, cell_sz, letter, pts, False, "locked", gold_outline=True)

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
            fixed_size=None,
            margins=(20, 16, 20, 16),
            spacing=10,
            parent=parent,
        )
        self.setFixedWidth(510)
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
        is_base_fn = (
            getattr(main_win.engine, "is_in_base_dict", None) if hasattr(main_win, "engine") else None
        )
        rm_user_fn = getattr(main_win, "_remove_word_from_user_dict", None)

        WordDescriptionsDialog(
            [(word, desc, is_error)],
            is_user_word_fn=is_in_dict_fn,
            on_remove_word_fn=rm_user_fn,
            is_base_word_fn=is_base_fn,
            parent=self,
        ).exec_()
