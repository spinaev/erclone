# -*- coding: UTF-8 -*-
import html
import re
from collections import Counter

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QRadioButton,
)

from dialog_base import (
    GOLD_BORDER,
    INK_DARK,
    PANEL_BG,
    PANEL_BG_DARK,
    PARCHMENT_BG,
    StyledDialog,
    TEXT_PRIMARY,
    WOOD_DARK,
    ask_confirm,
    make_action_button,
    make_styled_scroll_area,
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

        modes_frame = QFrame()
        modes_frame.setStyleSheet(
            f"QFrame {{ background-color: {PANEL_BG_DARK}; border: 1px solid #2a5c5f; border-radius: 8px; }}"
        )
        modes_layout = QHBoxLayout(modes_frame)
        modes_layout.setContentsMargins(4, 4, 4, 4)
        modes_layout.setSpacing(4)

        self.mode_group = QButtonGroup(self)
        tab_qss = f"""
            QPushButton {{
                color: #9ec0c2;
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 7px 10px;
                font: bold 13px Arial;
            }}
            QPushButton:hover {{
                color: {TEXT_PRIMARY};
                background-color: {PANEL_BG};
            }}
            QPushButton:checked {{
                color: {INK_DARK};
                background-color: {GOLD_BORDER};
                border: 1px solid {GOLD_BORDER};
            }}
        """
        for mode_id, label in (
            (self.MODE_MASK, "Маска (* и ?)"),
            (self.MODE_REGEX, "Регулярные выражения"),
            (self.MODE_ANAGRAM, "Из букв (анаграммы)"),
        ):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(tab_qss)
            self.mode_group.addButton(btn, mode_id)
            modes_layout.addWidget(btn, 1)
            if mode_id == self._last_mode:
                btn.setChecked(True)

        self.mode_group.buttonClicked[int].connect(self._on_mode_changed)
        self.main_layout.addWidget(modes_frame)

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

        self.hint_label = QLabel(self.MODE_HINTS.get(self._last_mode, ""))
        self.hint_label.setWordWrap(True)
        self.hint_label.setStyleSheet("color: #9ec0c2; font: 12px Arial;")
        self.main_layout.addWidget(self.hint_label)

        self.status_label = QLabel("Введите шаблон или буквы и нажмите «Найти»")
        self.status_label.setStyleSheet(f"color: {GOLD_BORDER}; font: bold 13px Arial;")
        self.main_layout.addWidget(self.status_label)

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
