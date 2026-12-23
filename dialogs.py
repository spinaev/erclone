import re
from PyQt5.QtCore import Qt, QEvent, QTimer
from PyQt5.QtWidgets import (
    QDialog, QGridLayout, QPushButton, QMessageBox,
    QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QWidget, QFrame,
    QApplication, QToolTip
)


class BlankLetterDialog(QDialog):
    """Окно выбора буквы для пустышки (*)."""
    ALPHABET = list("АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выберите букву")
        self.setModal(True)
        self.selected_letter = None
        self.setStyleSheet("background-color: #143638;")

        grid = QGridLayout(self)
        grid.setSpacing(4)
        grid.setContentsMargins(10, 10, 10, 10)

        for idx, ch in enumerate(self.ALPHABET):
            btn = QPushButton(ch)
            btn.setFixedSize(38, 38)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #d49552;
                    color: #140c05;
                    font: bold 16px Arial;
                    border: 1.5px solid #3d220a;
                    border-radius: 4px;
                }
                QPushButton:hover { background-color: #eab06e; }
            """)
            btn.clicked.connect(lambda _, c=ch: self._pick(c))
            grid.addWidget(btn, idx // 8, idx % 8)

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
