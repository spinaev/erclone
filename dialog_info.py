# -*- coding: UTF-8 -*-
from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout

from dialog_base import (
    GOLD_BORDER,
    INK_DARK,
    PANEL_BG,
    PARCHMENT_BG,
    StyledDialog,
    TEXT_PRIMARY,
    WOOD_DARK,
    make_action_button,
    make_styled_scroll_area,
)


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

        p.setBrush(QColor(PANEL_BG if self.isChecked() else "#ffffff"))
        border_col = GOLD_BORDER if self.underMouse() else WOOD_DARK
        p.setPen(QPen(QColor(border_col), 2.0))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 4, 4)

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
