# -*- coding: UTF-8 -*-
from PyQt5.QtCore import Qt, QMimeData, QRect, QRectF, pyqtSignal, QTimer
from PyQt5.QtGui import QPixmap, QPainter, QColor, QFont, QDrag, QPen, QPainterPath, QImage
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QFrame, QWidget, QGridLayout, QDialog
import config

def get_sprite(name: str):
    if config.ATLAS and name in config.ATLAS.sprites:
        pix = config.ATLAS.sprites[name]
        if pix and not pix.isNull():
            return pix
    return None

class SidebarFrame(QFrame):
    """Правая деревянная панель со спрайтом из bg.png."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, event):
        p = QPainter(self)
        if config.ATLAS and config.ATLAS.sidebar_bg and not config.ATLAS.sidebar_bg.isNull():
            p.drawPixmap(self.rect(), config.ATLAS.sidebar_bg)
        p.end()

class TileWidget(QLabel):
    """Деревянная фишка с буквой со светлой обводкой и очками."""
    def __init__(self, letter: str, points: int, source_type: str, source_pos, size=42, parent=None):
        super().__init__(parent)
        self.letter = letter
        self.is_blank = (letter == "*")
        self.points = points
        self.source_type = source_type
        self.source_pos = source_pos
        self.last_rack_pos = source_pos if source_type == "rack" else None
        self.locked = False
        self.tile_style = None  # None (по умолчанию), "bot" или "used"
        self._dragging = False
        self.selected_for_swap = False
        self.on_swap_click = None
        self.on_board_click = None
        self.drag_start_pos = None
        self._click_press_pos = None
        self.setFixedSize(size, size)
        self.setCursor(Qt.OpenHandCursor)
        self.render_tile()

    def set_tile_style(self, style: str = None):
        """Меняет подсветку фишки ('bot', 'used' или None для обычной locked/wood)."""
        if self.tile_style != style:
            self.tile_style = style
            self.render_tile()

    def render_tile(self):
        pix = QPixmap(self.size())
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)

        rect = QRect(0, 0, self.width(), self.height())
        if self.selected_for_swap:
            sprite_name = "tile_swap"
        elif self.tile_style == "bot":
            sprite_name = "tile_bot"
        elif self.tile_style == "used":
            sprite_name = "tile_used"
        else:
            sprite_name = "tile_locked" if self.locked else "tile_wood"

        sprite = get_sprite(sprite_name)
        if sprite:
            p.drawPixmap(rect, sprite)
        else:
            p.fillRect(rect, QColor("#d49552"))

        # Тонкая тёмная рамка фишки
        p.setPen(QPen(QColor("#3d220a"), 1.5))
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)

        # Буква (или крупная звёздочка в лотке) с лёгкой светлой обводкой
        if self.letter == "*":
            font = QFont("Arial", int(self.width() * 0.56), QFont.Bold)
            txt_rect = QRect(0, 2, self.width(), self.height())
        else:
            font = QFont("Arial", int(self.width() * 0.40), QFont.Bold)
            txt_rect = QRect(3, 1, self.width() - 5, self.height() - 8)

        p.setFont(font)

        p.setPen(QColor(255, 245, 225, 190))
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            p.drawText(txt_rect.adjusted(dx, dy, dx, dy), Qt.AlignCenter, self.letter)

        p.setPen(QColor("#140c05"))
        p.drawText(txt_rect, Qt.AlignCenter, self.letter)

        # Контрастный угловой бейдж со звёздочкой, если это пустышка с выбранной буквой
        if self.is_blank and self.letter != "*":
            badge_sz = max(13, int(self.width() * 0.34))
            badge_rect = QRect(2, 2, badge_sz, badge_sz)

            p.setBrush(QColor("#ff0000"))
            p.setPen(QPen(QColor("#fff6d6"), 1.5))
            p.drawEllipse(badge_rect)

            star_font = QFont("Arial", max(9, int(badge_sz * 0.85)), QFont.Bold)
            p.setFont(star_font)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge_rect.adjusted(0, 2, 0, 1), Qt.AlignCenter, "*")

        # Очки в правом нижнем углу
        if self.points > 0:
            p.setFont(QFont("Arial", max(6, int(self.width() * 0.17)), QFont.Bold))
            p.setPen(QColor("#140c05"))
            p.drawText(
                QRect(0, 0, self.width() - 6, self.height() - 3),
                Qt.AlignRight | Qt.AlignBottom,
                str(self.points),
            )
        p.end()
        self.setPixmap(pix)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._click_press_pos = event.pos()
            if not self.locked:
                if self.source_type == "rack" and self.on_swap_click and self.on_swap_click(self):
                    return
                self.drag_start_pos = event.pos()

    def mouseReleaseEvent(self, event):
        if (
            event.button() == Qt.LeftButton
            and not self._dragging
            and self._click_press_pos is not None
            and (event.pos() - self._click_press_pos).manhattanLength() < QApplication.startDragDistance()
        ):
            if self.source_type == "board" and self.on_board_click:
                self.on_board_click(self)
        self._click_press_pos = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self.locked or self.drag_start_pos is None or not (event.buttons() & Qt.LeftButton) or self._dragging:
            return
        if (event.pos() - self.drag_start_pos).manhattanLength() < QApplication.startDragDistance():
            return

        self._dragging = True
        drag = QDrag(self)
        mime = QMimeData()
        mime.setText(f"{self.letter}|{self.points}|{self.source_type}|{self.source_pos}")
        drag.setMimeData(mime)

        pix = self.pixmap()
        hot_spot = event.pos()
        win = self.window()
        proxy = win.graphicsProxyWidget() if win else None
        if proxy and proxy.scene() and proxy.scene().views():
            scale = proxy.scene().views()[0].transform().m11()
            if abs(scale - 1.0) > 0.01:
                pix = pix.scaled(
                    round(pix.width() * scale),
                    round(pix.height() * scale),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                hot_spot = event.pos() * scale

        drag.setPixmap(pix)
        drag.setHotSpot(hot_spot)

        self.hide()
        res = drag.exec_(Qt.MoveAction)
        self._dragging = False
        if res == Qt.IgnoreAction:
            self.show()

class BoardCell(QFrame):
    """Прозрачная ячейка поверх нарисованного поля."""
    def __init__(self, row: int, col: int, cell_size: int, on_drop_callback, parent=None):
        super().__init__(parent)
        self.row = row
        self.col = col
        self.on_drop_callback = on_drop_callback
        self.tile = None
        self.locked = False

        self.setAcceptDrops(True)
        self.setFixedSize(cell_size, cell_size)
        self.setStyleSheet("background: transparent; border: none;")

    def dragEnterEvent(self, event):
        can_drop = (self.tile is None) or (not self.locked) or self.tile.is_blank
        if can_drop and event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        can_drop = (self.tile is None) or (not self.locked) or self.tile.is_blank
        if can_drop and event.mimeData().hasText():
            self.on_drop_callback(event.mimeData().text(), ("board", (self.row, self.col)))
            event.acceptProposedAction()

class BoardWidget(QWidget):
    """Игровое поле с оригинальной текстурой из board_sheet.png и точной сеткой 15x15."""
    def __init__(self, on_drop_callback, parent=None):
        super().__init__(parent)
        self.setFixedSize(736, 736)

        grid_left = 0
        grid_top = 0
        grid_w = self.width()
        grid_h = self.height()

        grid_holder = QWidget(self)
        grid_holder.setGeometry(grid_left, grid_top, grid_w, grid_h)
        grid_holder.setStyleSheet("background: transparent;")

        layout = QGridLayout(grid_holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        cell_size = grid_w // 15
        self.cell_size = cell_size
        self.cells = {}
        for r in range(15):
            for c in range(15):
                cell = BoardCell(r, c, cell_size, on_drop_callback)
                layout.addWidget(cell, r, c)
                self.cells[(r, c)] = cell

    def paintEvent(self, event):
        p = QPainter(self)
        if config.ATLAS and config.ATLAS.board_full and not config.ATLAS.board_full.isNull():
            p.drawPixmap(self.rect(), config.ATLAS.board_full)
        else:
            p.fillRect(self.rect(), QColor("#2c2c2c"))
        p.end()


class RackFrame(QFrame):
    """Вертикальная подставка для фишек из board_sheet.png."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(78, 420)

    def paintEvent(self, event):
        p = QPainter(self)
        if config.ATLAS and config.ATLAS.rack_vert and not config.ATLAS.rack_vert.isNull():
            p.drawPixmap(self.rect(), config.ATLAS.rack_vert)
        else:
            p.fillRect(self.rect(), QColor("#6c99a8"))
        p.end()


class RackSlot(QFrame):
    """Слот на вертикальной подставке игрока."""
    def __init__(self, index: int, on_drop_callback, parent=None):
        super().__init__(parent)
        self.index = index
        self.on_drop_callback = on_drop_callback
        self.tile = None
        self.setFixedSize(46, 46)
        self.setAcceptDrops(True)
        self.setStyleSheet("background: transparent; border: none;")

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if event.mimeData().hasText():
            self.on_drop_callback(event.mimeData().text(), ("rack", self.index))
            event.acceptProposedAction()

class SpriteActionButton(QPushButton):
    """Круглая деревянная кнопка с наложенной иконкой из спрайтов."""
    def __init__(self, icon_name: str, fallback_text: str, tooltip: str, offset=(0, 0),
                 has_round_bg=True, icon_size=34,
                 custom_pixmap: QPixmap | None = None, parent=None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.offset = offset
        self.has_round_bg = has_round_bg
        self.icon_size = icon_size
        self.custom_pixmap = custom_pixmap
        self.fallback_text = fallback_text
        self._sync_size()
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)

    @property
    def icon_size(self):
        return self._icon_size

    @icon_size.setter
    def icon_size(self, value: int):
        self._icon_size = value
        self._sync_size()
        self.update()

    def _sync_size(self):
        sz = max(62, self._icon_size + 12)
        self.setFixedSize(sz, sz)

    def set_icon_sprite(self, icon_name: str):
        self.icon_name = icon_name
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.has_round_bg:
            bg = get_sprite("btn_round_pressed" if self.isDown() else "btn_round")
            if bg:
                p.drawPixmap(self.rect(), bg)

        ico = get_sprite(self.icon_name) or self.custom_pixmap
        if ico:
            shift = 2 if self.isDown() else 0
            dx, dy = self.offset
            # Сохраняем пропорции иконки по центру кнопки
            scaled = ico.scaled(self.icon_size, self.icon_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            ix = (self.width() - scaled.width()) // 2 + shift + dx
            iy = (self.height() - scaled.height()) // 2 + shift + dy
            p.drawPixmap(ix, iy, scaled)
        else:
            p.setPen(QColor("#ffd54f"))
            p.setFont(QFont("Arial", 18, QFont.Bold))
            p.drawText(self.rect(), Qt.AlignCenter, self.fallback_text)
        p.end()


class ScoreBoard(QWidget):
    """Единое табло счёта (игрок сверху, бот снизу)."""
    clicked = pyqtSignal()

    def __init__(self, sprite_name: str = "score_vs_bot", parent=None):
        super().__init__(parent)
        self.sprite_name = sprite_name
        self.player_score = 0
        self.bot_score = 0
        self.setFixedSize(92, 86)
        self.setCursor(Qt.PointingHandCursor)

    def set_scores(self, player: int, bot: int):
        self.player_score = player
        self.bot_score = bot
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = get_sprite(self.sprite_name)
        if bg:
            p.drawPixmap(self.rect(), bg)

        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Arial", 24, QFont.Bold))
        # Верхнее окошко (человек) — прижато вправо и по центру высоты
        p.drawText(QRect(32, 1, self.width() - 36, 34), Qt.AlignRight | Qt.AlignVCenter, str(self.player_score))
        # Нижнее окошко (бот) — прижато вправо и по центру высоты
        p.drawText(QRect(32, 41, self.width() - 36, 34), Qt.AlignRight | Qt.AlignVCenter, str(self.bot_score))
        p.end()


class BagBadge(QWidget):
    """Спрайт мешка с количеством оставшихся букв и поддержкой клика."""
    def __init__(self, count: int = 117, on_click=None, on_right_click=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.count = count
        self.on_click = on_click
        self.on_right_click = on_right_click
        self.is_open = False
        self.setFixedSize(78, 82)
        self._sync_state()

    @property
    def can_swap(self) -> bool:
        return self.count >= 7

    def _sync_state(self):
        if not self.can_swap:
            self.is_open = False
            self.setCursor(Qt.PointingHandCursor if self.on_right_click else Qt.ArrowCursor)
            self.setToolTip("Обмен недоступен (в мешке меньше 7 букв)\nПКМ — посмотреть оставшиеся в мешке фишки")
        else:
            self.setCursor(Qt.PointingHandCursor)
            base_tip = "Отменить обмен букв" if self.is_open else "Поменять буквы"
            self.setToolTip(f"{base_tip}\nПКМ — посмотреть оставшиеся в мешке фишки")

    def set_count(self, count: int):
        self.count = count
        self._sync_state()
        self.update()

    def set_open(self, is_open: bool):
        if not self.can_swap:
            is_open = False
        if self.is_open != is_open:
            self.is_open = is_open
            self._sync_state()
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.can_swap and self.on_click:
            self.on_click()
            return
        if event.button() == Qt.RightButton and self.on_right_click:
            self.on_right_click()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        if not self.can_swap:
            sprite_name = "bag_grey"
        elif self.is_open:
            sprite_name = "bag_red_open"
        else:
            sprite_name = "bag_red"

        bag = get_sprite(sprite_name) or get_sprite("bag_red")
        if bag:
            p.drawPixmap(self.rect(), bag)

        text_rect = QRect(-2, 38, 46, 24)
        p.setPen(QColor("#ffffff" if self.can_swap else "#cccccc"))
        p.setFont(QFont("Arial", 12, QFont.Bold))
        p.drawText(text_rect, Qt.AlignCenter, str(self.count))
        p.end()

class CenterAreaWidget(QWidget):
    """Центральная зона с фоном list_bg.png между доской и правой панелью."""
    def __init__(self, on_drop_callback=None, parent=None):
        super().__init__(parent)
        self.on_drop_callback = on_drop_callback
        if on_drop_callback is not None:
            self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            parts = event.mimeData().text().split("|")
            if len(parts) >= 3 and parts[2] == "board":
                event.acceptProposedAction()

    def dropEvent(self, event):
        if self.on_drop_callback and event.mimeData().hasText():
            self.on_drop_callback(event.mimeData().text(), ("rack_auto", None))
            event.acceptProposedAction()

    def paintEvent(self, event):
        p = QPainter(self)
        if config.ATLAS and config.ATLAS.center_bg and not config.ATLAS.center_bg.isNull():
            bg = config.ATLAS.center_bg.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            x = (bg.width() - self.width()) // 2
            y = (bg.height() - self.height()) // 2
            p.drawPixmap(0, 0, bg, x, y, self.width(), self.height())
        else:
            p.fillRect(self.rect(), QColor("#143638"))
        p.end()

class BotThinkingOverlay(QWidget):
    """Полупрозрачный оверлей с плавным золотым спиннером во время расчётов."""

    def __init__(self, parent=None, text: str = "Робот думает"):
        super().__init__(parent)
        self.setCursor(Qt.WaitCursor)
        self._text = text
        self._angle = 0
        self._tick = 0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._on_tick)
        self.hide()

    def set_text(self, text: str):
        self._text = text
        self.update()

    def _on_tick(self):
        self._angle = (self._angle + 12) % 360
        self._tick = (self._tick + 1) % 36
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._angle = 0
        self._tick = 0
        self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Затемнение всего окна
        painter.fillRect(self.rect(), QColor(0, 0, 0, 115))

        font = QFont("Arial", 13, QFont.Bold)
        painter.setFont(font)
        fm = painter.fontMetrics()

        # Вычисляем ширину по максимально длинной строке с 3 точками, чтобы рамка не дёргалась
        max_text_w = fm.horizontalAdvance(f"{self._text}...")
        spin_size = max(24, int(fm.height() * 1.4))
        pad_x = 22
        gap = 16
        pad_y = 20

        box_w = pad_x + spin_size + gap + max_text_w + pad_x
        box_h = max(spin_size, fm.height()) + pad_y * 2

        bx = (self.width() - box_w) // 2
        by = (self.height() - box_h) // 2
        box_rect = QRectF(bx, by, box_w, box_h)

        painter.setBrush(QColor("#2c1d11"))
        painter.setPen(QPen(QColor("#d4af37"), 2))
        painter.drawRoundedRect(box_rect, 12, 12)

        # Вращающееся кольцо-спиннер слева внутри карточки
        sx = bx + pad_x
        sy = by + (box_h - spin_size) / 2
        spin_rect = QRectF(sx, sy, spin_size, spin_size)

        track_pen = QPen(QColor(212, 175, 55, 55), 3.5)
        track_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(track_pen)
        painter.drawEllipse(spin_rect)

        arc_pen = QPen(QColor("#ffd54f"), 3.5)
        arc_pen.setCapStyle(Qt.RoundCap)
        painter.setPen(arc_pen)
        painter.drawArc(spin_rect, -self._angle * 16, 110 * 16)

        # Текст с анимированными точками
        dots_count = self._tick // 9
        dots = "." * dots_count + " " * (3 - dots_count)
        painter.setPen(QColor("#f5e6c8"))
        text_rect = QRectF(sx + spin_size + gap, by, max_text_w + 4, box_h)
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, f"{self._text}{dots}")
