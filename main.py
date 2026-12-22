#!/usr/bin/python3

import sys
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame,
    QLabel, QMessageBox
)
from collections import Counter 
from config import init_atlas
from widgets import (
    TileWidget, BoardWidget, RackFrame, RackSlot,
    SpriteActionButton, ScoreBoard, BagBadge,
    SidebarFrame, CenterAreaWidget
)
from board_logic import BoardLogicMixin
from bot import EruditBot
from dialogs import BlankLetterDialog, show_message, ask_confirm
from engine import GameEngine, RUSSIAN_BAG

VOWELS = set("АЕИОУЫЭЮЯ")
SPECIAL_CONSONANTS = {"Ъ": 0, "Ь": 1, "Й": 2}

def sort_rack_tiles(letters_with_points):
    def sort_key(item):
        ch, pts = item
        if ch == "*":
            return (2, 0, 0, ch)
        if ch in VOWELS:
            return (1, 0, -pts, ch)
        spec_order = SPECIAL_CONSONANTS.get(ch, 3)
        return (0, spec_order, -pts, ch)

    return sorted(letters_with_points, key=sort_key)

class EruditMainWindow(QMainWindow, BoardLogicMixin):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Эрудит (PyQt5)")
        self.setStyleSheet("""
            QMainWindow {
                background-color: #143638;
            }
            QToolTip {
                background-color: #f5ebd6;
                color: #140c05;
                font: bold 13px Arial;
                border: 1.5px solid #3d220a;
                border-radius: 4px;
                padding: 4px 8px;
            }
        """)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 1. ЛЕВАЯ ЧАСТЬ: Оригинальное игровое поле из board_sheet.png
        self.board_widget = BoardWidget(self.handle_tile_move)
        self.cells = self.board_widget.cells
        main_layout.addWidget(self.board_widget)

        # 2. ЦЕНТРАЛЬНАЯ ЧАСТЬ: Изумрудный фон + вертикальная плашка
        center_area = CenterAreaWidget(self.handle_tile_move)
        center_area.setFixedWidth(160)
        center_layout = QVBoxLayout(center_area)
        center_layout.setAlignment(Qt.AlignCenter)

        self.rack_frame = RackFrame()
        rack_layout = QVBoxLayout(self.rack_frame)
        rack_layout.setSpacing(6)
        rack_layout.setContentsMargins(16, 22, 16, 22)

        self.rack_slots = []
        for i in range(7):
            slot = RackSlot(i, self.handle_tile_move)
            rack_layout.addWidget(slot)
            self.rack_slots.append(slot)

        center_layout.addWidget(self.rack_frame)
        main_layout.addWidget(center_area)

        # 3. ПРАВАЯ ЧАСТЬ: Деревянная панель управления и счёта
        sidebar = SidebarFrame()
        sidebar.setFixedWidth(120)

        # Индикатор очков текущего хода в правом верхнем углу центральной зоны (слева от табло счёта)
        self.lbl_move_score = QLabel("---", parent=center_area)
        self.lbl_move_score.setGeometry(40, 10, 90, 32)
        self.lbl_move_score.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_move_score.setStyleSheet("""
            color: #ffffff;
            font: bold 18px Arial;
            background: transparent;
        """)

        # Табло счёта: игрок сверху, робот снизу
        self.score_board = ScoreBoard("score_vs_bot")
        self.score_board.setParent(sidebar)
        self.score_board.move(22, 8)

        # Кнопки действий
        self.btn_flag = SpriteActionButton("flag_white", "🏳", "Сдаться", offset=(-2, 3), parent=sidebar)
        self.btn_flag.move(37, 102)
        self.btn_flag.clicked.connect(self.confirm_surrender)

        self.btn_hint = SpriteActionButton("hint_on", "💡", "Подсказка хода", offset=(1, 1), parent=sidebar)
        self.btn_hint.move(37, 170)

        self.btn_dict = SpriteActionButton("search_on", "🔍", "Проверить слово", offset=(1, 1), parent=sidebar)
        self.btn_dict.move(37, 238)

        #self.btn_recall = SpriteActionButton("check_green", "↩", "Вернуть фишки на плашку", offset=(0, 6), parent=sidebar)
        #self.btn_recall.move(37, 306)
        #self.btn_recall.clicked.connect(self.recall_tiles)

        # Мешок со счётчиком (строго над кругом)
        self.swap_mode = False
        self.bag_badge = BagBadge(117, on_click=self.toggle_swap_mode, parent=sidebar)
        self.bag_badge.move(29, 495)

        # Главная кнопка хода (в центре нижнего круга)
        self.btn_turn = SpriteActionButton(
            "hourglass", "⏳", "Пропустить ход",
            offset=(0, 0), has_round_bg=False, icon_size=86, parent=sidebar
        )
        self.btn_turn.move(26, 630)
        self.btn_turn.clicked.connect(self.on_turn_clicked)

        main_layout.addSpacing(-24)
        main_layout.addWidget(sidebar)

        # Полупрозрачный оверлей на время хода бота
        self.bot_overlay = QWidget(self)
        self.bot_overlay.setStyleSheet("background-color: rgba(0, 0, 0, 110);")
        self.bot_overlay.setCursor(Qt.WaitCursor)
        self.bot_overlay.hide()

        # Инициализируем игровой движок и словарь
        self.engine = GameEngine("ru_words.txt")
        self.bot = EruditBot(self.engine)
        self.start_new_game()

    def spawn_test_tiles(self, letters_with_points):
        tile_sz = self.board_widget.cell_size - 1
        for i, (char, pts) in enumerate(letters_with_points):
            if i < len(self.rack_slots):
                tile = TileWidget(char, pts, "rack", i, size=tile_sz)
                tile.on_swap_click = self.on_tile_swap_clicked
                self.place_tile_into_slot(tile, self.rack_slots[i], "rack", i)

    def update_action_states(self):
        if self.swap_mode:
            selected_count = sum(1 for s in self.rack_slots if s.tile and s.tile.selected_for_swap)
            self.btn_turn.set_icon_sprite("hourglass")
            self.btn_turn.move(26, 630)
            self.btn_turn.setToolTip("Завершите или отмените обмен букв")
            self.lbl_move_score.setText(f"⇄ {selected_count}")
            self.lbl_move_score.setStyleSheet("color: #ffd54f; font: bold 18px Arial; background: transparent;")
            self.lbl_move_score.setToolTip(f"Выбрано букв для обмена: {selected_count}")
            self.bag_badge.setToolTip(
                f"Поменять выбранные буквы ({selected_count})" if selected_count > 0 else "Отменить обмен букв"
            )
            return

        placed_widgets = self.get_placed_tiles()
        if placed_widgets:
            self.btn_turn.set_icon_sprite("check_green")
            self.btn_turn.move(20, 638)
            self.btn_turn.setToolTip("Подтвердить ход")

            placed_data = [(r, c, tile.letter, tile.points) for r, c, tile in placed_widgets]
            ok, msg, score, _ = self.engine.validate_and_score_move(placed_data)
            if ok:
                self.lbl_move_score.setText(f"+ {score}")
                self.lbl_move_score.setStyleSheet("color: #ffffff; font: bold 18px Arial; background: transparent;")
                self.lbl_move_score.setToolTip(f"Очки за ход: {score}")
            else:
                self.lbl_move_score.setText("---")
                self.lbl_move_score.setStyleSheet("color: #ff8a80; font: bold 18px Arial; background: transparent;")
                self.lbl_move_score.setToolTip(msg)
        else:
            self.btn_turn.set_icon_sprite("hourglass")
            self.btn_turn.move(26, 630)
            self.btn_turn.setToolTip("Пропустить ход")
            self.lbl_move_score.setText("")
            self.lbl_move_score.setToolTip("")

    def confirm_surrender(self):
        if ask_confirm(self, "Сдаться", "Вы уверены, что хотите сдаться и начать новую игру?"):
            self.start_new_game()

    def update_swap_tile_positions(self):
        """Сдвигает выбранные для обмена фишки на 5 пикселей влево (через смещение слота)."""
        base_x = 16  # левый отступ из rack_layout.setContentsMargins(16, 22, 16, 22)
        for slot in self.rack_slots:
            is_selected = slot.tile is not None and slot.tile.selected_for_swap
            offset_x = -5 if is_selected else 0
            slot.move(base_x + offset_x, slot.y())

    def on_turn_clicked(self):
        if self.swap_mode:
            return

        placed_widgets = self.get_placed_tiles()

        if not placed_widgets:
            if ask_confirm(self, "Пропуск хода", "Действительно хотите пропустить ход?"):
                self.highlight_bot_move([])
                self.set_bot_thinking(True)
                QTimer.singleShot(150, self.make_bot_turn)
            return

        # Проверяем, не осталась ли в лотке забранная с поля звезда
        for slot in self.rack_slots:
            if slot.tile and getattr(slot.tile, "star_board_pos", None) is not None:
                show_message(
                    self,
                    "Неверный ход",
                    "Звезду (*), забранную с поля, обязательно нужно использовать в этом же ходу.",
                    QMessageBox.Warning
                )
                return

        placed_data = [(r, c, tile.letter, tile.points) for r, c, tile in placed_widgets]
        ok, msg, score, formed_words = self.engine.validate_and_score_move(placed_data)

        if not ok:
            show_message(self, "Неверный ход", msg, QMessageBox.Warning)
            return

        self.highlight_bot_move([])

        # 1. Фиксируем ход в движке и обновляем табло счёта
        self.engine.apply_move(placed_data, score, formed_words, is_bot=False)
        self.score_board.set_scores(self.engine.player_score, self.engine.bot_score)

        # 2. Блокируем выложенные фишки и клетки на поле
        for r, c, tile in placed_widgets:
            tile.locked = True
            tile.star_board_pos = None
            tile.render_tile()
            self.cells[(r, c)].locked = True
            self.cells[(r, c)].was_star_cell = False

        # 3. Добираем фишки из мешка в освободившиеся слоты лотка и обновляем кнопки
        self.refill_rack()
        self.update_action_states()
        self.set_bot_thinking(True)
        QTimer.singleShot(150, self.make_bot_turn)

    def toggle_swap_mode(self):
        """Первый клик по мешку открывает режим обмена; второй — меняет выбранные буквы (или закрывает, если ничего не выбрано)."""
        if not self.swap_mode:
            if self.engine.bag.remaining < 7:
                return
            if self.get_placed_tiles():
                self.recall_tiles()

            self.swap_mode = True
            self.bag_badge.set_open(True)
            for slot in self.rack_slots:
                if slot.tile:
                    slot.tile.setCursor(Qt.PointingHandCursor)
            self.update_action_states()
            return

        # Если режим обмена уже активен — проверяем выбранные фишки
        selected_slots = [s for s in self.rack_slots if s.tile and s.tile.selected_for_swap]
        if not selected_slots:
            self.exit_swap_mode()
            self.update_action_states()
            return

        # Меняем выбранные буквы и передаём ход роботу
        to_swap = []
        kept = []
        for slot in self.rack_slots:
            if slot.tile is not None:
                t = slot.tile
                item = ("*", 0) if t.is_blank else (t.letter, t.points)
                if t.selected_for_swap:
                    to_swap.append(item)
                else:
                    kept.append(item)
                slot.tile = None
                t.deleteLater()

        new_tiles = self.engine.bag.swap(to_swap)
        self.exit_swap_mode()
        self.spawn_test_tiles(sort_rack_tiles(kept + new_tiles))
        self.bag_badge.set_count(self.engine.bag.remaining)
        self.update_action_states()

        self.highlight_bot_move([])
        self.set_bot_thinking(True)
        QTimer.singleShot(150, self.make_bot_turn)

    def on_tile_swap_clicked(self, tile: TileWidget) -> bool:
        """Обрабатывает клик по фишке в лотке. Возвращает True, если включён режим обмена."""
        if not self.swap_mode:
            return False
        tile.selected_for_swap = not tile.selected_for_swap
        tile.render_tile()
        self.update_swap_tile_positions()
        self.update_action_states()
        return True

    def exit_swap_mode(self):
        """Выходит из режима замены и сбрасывает выделение фишек."""
        self.swap_mode = False
        self.bag_badge.set_open(False)
        self.bag_badge.setToolTip("Поменять буквы")
        for slot in self.rack_slots:
            if slot.tile:
                slot.tile.selected_for_swap = False
                slot.tile.setCursor(Qt.OpenHandCursor)
                slot.tile.render_tile()
        self.update_swap_tile_positions()

    def start_new_game(self):
        # 1. Очищаем все клетки игрового поля
        for cell in self.cells.values():
            if cell.tile is not None:
                cell.tile.hide()
                cell.tile.deleteLater()
                cell.tile = None
            cell.locked = False
            cell.was_star_cell = False

        # 2. Очищаем слоты плашки игрока
        for slot in self.rack_slots:
            if slot.tile is not None:
                slot.tile.hide()
                slot.tile.deleteLater()
                slot.tile = None

        # 3. Сбрасываем движок и табло счёта
        self.engine.reset()
        self.score_board.set_scores(0, 0)

        # 4. Ставим новое стартовое 7-буквенное слово по центру поля
        initial_tiles = self.engine.place_initial_word()
        tile_sz = self.board_widget.cell_size - 1
        for r, c, ch, pts in initial_tiles:
            cell = self.cells[(r, c)]
            tile = TileWidget(ch, pts, "board", (r, c), size=tile_sz)
            tile.locked = True
            tile.render_tile()
            cell.locked = True
            self.place_tile_into_slot(tile, cell, "board", (r, c))

        debug_star = False
        if not debug_star:
            # 5. Раздаём 7 случайных фишек из мешка
            self.spawn_test_tiles(sort_rack_tiles(self.engine.bag.draw(7)))
            self.bag_badge.set_count(self.engine.bag.remaining)
            self.update_action_states()
        else:
            # 5. Раздаём фишки (пока оставляем отладку с одной '*')
            debug_tiles = []
            for i, (ch, pts) in enumerate(self.engine.bag.tiles):
                if ch == "*":
                    debug_tiles.append(self.engine.bag.tiles.pop(i))
                    break
            debug_tiles.extend(self.engine.bag.draw(7 - len(debug_tiles)))
            self.spawn_test_tiles(sort_rack_tiles(debug_tiles))
            self.bag_badge.set_count(self.engine.bag.remaining)
            self.update_action_states()

        self.engine.bot_rack = self.engine.bag.draw(7)

    def refill_rack(self):
        """Добирает фишки из мешка и сортирует весь лоток через sort_rack_tiles."""
        empty_count = sum(1 for slot in self.rack_slots if slot.tile is None)
        if empty_count == 0:
            return

        remaining_letters = []
        for slot in self.rack_slots:
            if slot.tile is not None:
                tile = slot.tile
                if tile.is_blank:
                    remaining_letters.append(('*', 0))
                else:
                    remaining_letters.append((tile.letter, tile.points))

                slot.tile = None
                tile.deleteLater()

        new_letters = self.engine.bag.draw(empty_count)
        all_letters = sort_rack_tiles(remaining_letters + new_letters)

        self.spawn_test_tiles(all_letters)
        self.bag_badge.set_count(self.engine.bag.remaining)

    def make_bot_turn(self):
        try:
            result = self._find_bot_move_with_stars()
            if result is None:
                self.highlight_bot_move([])
                self.set_bot_thinking(False)
                if self.engine.bag.remaining >= 7:
                    self.engine.bot_rack = self.engine.bag.swap(self.engine.bot_rack)
                    self.bag_badge.set_count(self.engine.bag.remaining)
                    show_message(self, "Ход робота", "Робот не нашёл подходящего слова и поменял буквы.", QMessageBox.Information)
                else:
                    show_message(self, "Ход робота", "Робот пропускает ход.", QMessageBox.Information)
                return

            placed, score, words, used_indices, star_coords = result
            self.engine.apply_move(placed, score, words, is_bot=True)
            self.score_board.set_scores(self.engine.player_score, self.engine.bot_score)

            star_coords_set = set(star_coords)
            new_only_placed = [item for item in placed if (item[0], item[1]) not in star_coords_set]

            # Считаем использованные буквы из лотка бота + забранные с поля звёзды '*'
            all_used_chars = Counter(self.engine.bot_rack[idx][0] for idx in used_indices)
            all_used_chars["*"] += len(star_coords_set)
            for r, c, ch, pts in placed:
                if (r, c) in star_coords_set:
                    all_used_chars[ch] -= 1

            blank_slots = all_used_chars["*"]
            avail_letters = {k: v for k, v in all_used_chars.items() if k != "*"}

            tile_sz = self.board_widget.cell_size - 1
            for r, c, ch, pts in placed:
                cell = self.cells[(r, c)]
                if (r, c) in star_coords_set:
                    # Подменяем старую фишку-звезду на обычную букву
                    if cell.tile is not None:
                        cell.tile.hide()
                        cell.tile.deleteLater()
                        cell.tile = None
                    is_blank_tile = False
                elif avail_letters.get(ch, 0) > 0:
                    avail_letters[ch] -= 1
                    is_blank_tile = False
                else:
                    is_blank_tile = blank_slots > 0
                    if is_blank_tile:
                        blank_slots -= 1

                tile = TileWidget("*" if is_blank_tile else ch, pts, "board", (r, c), size=tile_sz)
                if is_blank_tile:
                    tile.letter = ch
                tile.locked = True
                tile.render_tile()
                cell.locked = True
                self.place_tile_into_slot(tile, cell, "board", (r, c))

            # Подсвечиваем новые фишки бота (tile_bot) и задействованные слова (tile_used)
            self.highlight_bot_move([(r, c) for r, c, _, _ in new_only_placed])

            for idx in sorted(used_indices, reverse=True):
                self.engine.bot_rack.pop(idx)
            need = 7 - len(self.engine.bot_rack)
            if need > 0:
                self.engine.bot_rack.extend(self.engine.bag.draw(need))

            self.bag_badge.set_count(self.engine.bag.remaining)
        finally:
            self.set_bot_thinking(False)

    def set_bot_thinking(self, thinking: bool):
        if thinking:
            self.bot_overlay.setGeometry(self.rect())
            self.bot_overlay.raise_()
            self.bot_overlay.show()
            QApplication.processEvents()  # Принудительно отрисовываем затемнение до расчётов бота
        else:
            self.bot_overlay.hide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "bot_overlay"):
            self.bot_overlay.setGeometry(self.rect())

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            if self.swap_mode:
                self.exit_swap_mode()
                self.update_action_states()
            else:
                self.recall_tiles()
        super().mousePressEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    init_atlas()
    window = EruditMainWindow()
    window.show()
    sys.exit(app.exec_())
