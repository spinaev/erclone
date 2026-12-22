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
    SidebarFrame, CenterAreaWidget, BlankLetterDialog
)
from bot import EruditBot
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

class EruditMainWindow(QMainWindow):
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

    def place_tile_into_slot(self, tile: TileWidget, target_widget, target_type: str, target_pos):
        # Страховка: если в целевом слоте вдруг осталась другая фишка, убираем её с экрана
        if target_widget.tile is not None and target_widget.tile is not tile:
            target_widget.tile.hide()

        if target_type == "rack":
            tile.last_rack_pos = target_pos
            if tile.is_blank and tile.letter != "*":
                tile.letter = "*"
                tile.points = 0
                tile.render_tile()

        tile.setParent(target_widget)
        if target_type == "board":
            tile.move(1, 1)
        else:
            ox = (target_widget.width() - tile.width()) // 2
            oy = (target_widget.height() - tile.height()) // 2
            tile.move(ox, oy)
        tile.source_type = target_type
        tile.source_pos = target_pos
        tile.show()
        target_widget.tile = tile

    def get_placed_tiles(self):
        placed = []
        for (r, c), cell in self.cells.items():
            if cell.tile and not cell.locked:
                placed.append((r, c, cell.tile))
        return placed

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
        if self.ask_confirm("Сдаться", "Вы уверены, что хотите сдаться и начать новую игру?"):
            self.start_new_game()

    def reset_taken_stars(self):
        """Возвращает забранную с поля звезду (*) обратно на её место, а замещающую букву — в лоток."""
        taken_star = None
        for slot in self.rack_slots:
            if slot.tile and getattr(slot.tile, "star_board_pos", None) is not None:
                taken_star = slot.tile
                slot.tile = None
                break
        if taken_star is None:
            for cell in self.cells.values():
                if cell.tile and not cell.locked and getattr(cell.tile, "star_board_pos", None) is not None:
                    taken_star = cell.tile
                    cell.tile = None
                    break

        if taken_star is None:
            return

        orig_pos = taken_star.star_board_pos
        orig_cell = self.cells[orig_pos]

        # Возвращаем замещающую букву с orig_pos в лоток
        sub_tile = orig_cell.tile
        if sub_tile and sub_tile is not taken_star:
            orig_cell.tile = None
            target_idx = sub_tile.last_rack_pos
            if target_idx is None or not (0 <= target_idx < len(self.rack_slots)) or self.rack_slots[target_idx].tile is not None:
                target_idx = next((i for i, s in enumerate(self.rack_slots) if s.tile is None), 0)
            self.place_tile_into_slot(sub_tile, self.rack_slots[target_idx], "rack", target_idx)

        # Возвращаем звезду на orig_pos и снова блокируем её
        taken_star.letter = taken_star.star_orig_letter
        taken_star.points = 0
        taken_star.locked = True
        taken_star.star_board_pos = None
        taken_star.render_tile()
        orig_cell.locked = True
        orig_cell.was_star_cell = False
        self.place_tile_into_slot(taken_star, orig_cell, "board", orig_pos)

    def handle_tile_move(self, payload: str, destination):
        if self.swap_mode:
            return

        _, _, src_type, src_pos_str = payload.split("|")

        if src_type == "rack":
            src_pos = int(src_pos_str)
            src_widget = self.rack_slots[src_pos]
        else:
            r, c = map(int, src_pos_str.strip("()").split(","))
            src_pos = (r, c)
            src_widget = self.cells[src_pos]

        tile = src_widget.tile
        if not tile:
            return

        dst_type, dst_pos = destination

        # Если пытаются убрать в лоток фишку, которая подменила звезду — возвращаем всю пару назад
        if src_type == "board" and dst_type in ("rack", "rack_auto"):
            if getattr(src_widget, "was_star_cell", False):
                self.reset_taken_stars()
                self.update_action_states()
                return

        # Возврат фишки с поля в любое место центральной зоны -> кладем на прежнее место в лотке
        if dst_type == "rack_auto":
            src_widget.tile = None
            target_idx = tile.last_rack_pos
            if target_idx is None or not (0 <= target_idx < len(self.rack_slots)) or self.rack_slots[target_idx].tile is not None:
                target_idx = next((idx for idx, s in enumerate(self.rack_slots) if s.tile is None), 0)
            self.place_tile_into_slot(tile, self.rack_slots[target_idx], "rack", target_idx)
            self.update_action_states()
            return

        dst_widget = self.rack_slots[dst_pos] if dst_type == "rack" else self.cells[dst_pos]

        if src_widget is dst_widget:
            tile.show()
            return

        # На клетку с зафиксированной фишкой ставить нельзя, КРОМЕ заблокированной звезды (*)
        if dst_type == "board" and dst_widget.tile is not None and dst_widget.locked:
            existing_tile = dst_widget.tile
            already_took_star = any(getattr(c, "was_star_cell", False) for c in self.cells.values())
            if (
                existing_tile.is_blank
                and not tile.is_blank
                and src_type == "rack"
                and tile.letter == existing_tile.letter
                and not already_took_star
            ):
                existing_tile.star_board_pos = dst_pos
                existing_tile.star_orig_letter = existing_tile.letter
                existing_tile.locked = False
                existing_tile.set_tile_style(None)
                existing_tile.letter = "*"
                existing_tile.points = 0
                existing_tile.render_tile()

                dst_widget.locked = False
                dst_widget.was_star_cell = True
                dst_widget.tile = None
                src_widget.tile = None

                self.place_tile_into_slot(tile, dst_widget, "board", dst_pos)
                self.place_tile_into_slot(existing_tile, src_widget, "rack", src_pos)
                self.update_action_states()
                return

            tile.show()
            return

        # Нельзя перезаписывать на поле фишку, которая подменила звезду
        if dst_type == "board" and getattr(dst_widget, "was_star_cell", False):
            tile.show()
            return

        # Если ставим пустышку из лотка на доску — просим выбрать букву
        if dst_type == "board" and tile.is_blank:
            dlg = BlankLetterDialog(self)
            if dlg.exec_() != dlg.Accepted or not dlg.selected_letter:
                tile.show()
                return
            tile.letter = dlg.selected_letter
            tile.points = RUSSIAN_BAG.get(dlg.selected_letter, (0, 1))[1]
            tile.render_tile()

        src_widget.tile = None
        existing_tile = dst_widget.tile

        if dst_type == "board":
            dst_widget.tile = None
            if existing_tile is not None:
                self.place_tile_into_slot(existing_tile, src_widget, src_type, src_pos)
            self.place_tile_into_slot(tile, dst_widget, dst_type, dst_pos)

        elif dst_type == "rack":
            if existing_tile is None:
                self.place_tile_into_slot(tile, dst_widget, "rack", dst_pos)
            elif src_type == "rack":
                step = 1 if src_pos < dst_pos else -1
                for i in range(src_pos, dst_pos, step):
                    neighbor = self.rack_slots[i + step].tile
                    self.rack_slots[i + step].tile = None
                    if neighbor:
                        self.place_tile_into_slot(neighbor, self.rack_slots[i], "rack", i)
                self.place_tile_into_slot(tile, dst_widget, "rack", dst_pos)
            else:
                dst_widget.tile = None
                for idx, slot in enumerate(self.rack_slots):
                    if slot.tile is None and slot is not dst_widget:
                        self.place_tile_into_slot(existing_tile, slot, "rack", idx)
                        break
                self.place_tile_into_slot(tile, dst_widget, "rack", dst_pos)

        self.update_action_states()

    def recall_tiles(self):
        # Сначала возвращаем забранную с поля звезду (если она была)
        self.reset_taken_stars()

        tiles_to_return = []
        for cell in self.cells.values():
            cell.was_star_cell = False
            if cell.tile and not cell.locked:
                tiles_to_return.append(cell.tile)
                cell.tile = None

        remaining = []
        for tile in tiles_to_return:
            idx = tile.last_rack_pos
            if idx is not None and 0 <= idx < len(self.rack_slots) and self.rack_slots[idx].tile is None:
                self.place_tile_into_slot(tile, self.rack_slots[idx], "rack", idx)
            else:
                remaining.append(tile)

        for tile in remaining:
            for idx, slot in enumerate(self.rack_slots):
                if slot.tile is None:
                    self.place_tile_into_slot(tile, slot, "rack", idx)
                    break

        self.update_action_states()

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
            if self.ask_confirm("Пропуск хода", "Действительно хотите пропустить ход?"):
                self.highlight_bot_move([])
                self.set_bot_thinking(True)
                QTimer.singleShot(150, self.make_bot_turn)
            return

        # Проверяем, не осталась ли в лотке забранная с поля звезда
        for slot in self.rack_slots:
            if slot.tile and getattr(slot.tile, "star_board_pos", None) is not None:
                self.show_message(
                    "Неверный ход",
                    "Звезду (*), забранную с поля, обязательно нужно использовать в этом же ходу.",
                    QMessageBox.Warning
                )
                return

        placed_data = [(r, c, tile.letter, tile.points) for r, c, tile in placed_widgets]
        ok, msg, score, formed_words = self.engine.validate_and_score_move(placed_data)

        if not ok:
            self.show_message("Неверный ход", msg, QMessageBox.Warning)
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

    def show_message(self, title: str, text: str, icon=QMessageBox.Warning):
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setIcon(icon)
        btn_ok = msg.addButton("ОК", QMessageBox.AcceptRole)
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #143638;
            }
            QLabel {
                color: #ffffff;
                font: bold 14px Arial;
                background: transparent;
            }
            QPushButton {
                background-color: #f5ebd6;
                color: #140c05;
                font: bold 14px Arial;
                border: 2px solid #3d220a;
                border-radius: 5px;
                padding: 6px 24px;
                min-width: 70px;
            }
            QPushButton:hover {
                background-color: #ffffff;
            }
        """)
        msg.exec_()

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

    def ask_confirm(self, title: str, text: str) -> bool:
        """Показывает стилизованный диалог с кнопками 'Да' и 'Нет'."""
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setIcon(QMessageBox.Question)
        btn_yes = msg.addButton("Да", QMessageBox.YesRole)
        btn_no = msg.addButton("Нет", QMessageBox.NoRole)
        msg.setDefaultButton(btn_no)

        msg.setStyleSheet("""
            QMessageBox {
                background-color: #143638;
            }
            QLabel {
                color: #ffffff;
                font: bold 18px Arial;
                background: transparent;
            }
        """)

        base_btn_style = """
            QPushButton {{
                background-color: #f5ebd6;
                color: {color};
                font: bold 14px Arial;
                border: 2px solid #3d220a;
                border-radius: 5px;
                padding: 6px 20px;
                min-width: 65px;
            }}
            QPushButton:hover {{
                background-color: #ffffff;
            }}
            QPushButton:pressed {{
                background-color: #e0d0b0;
            }}
        """
        btn_yes.setStyleSheet(base_btn_style.format(color="#c62828"))
        btn_no.setStyleSheet(base_btn_style.format(color="#2e7d32"))

        msg.exec_()
        return msg.clickedButton() == btn_yes

    def _find_bot_move_with_stars(self):
        """
        Проверяет, можно ли забрать звёзды (*) с поля, подменив их буквами из bot_rack.
        Если да — пытается найти ход с обязательным использованием забранных звёзд.
        """
        # Ищем на доске все заблокированные пустышки по флагу is_blank
        board_stars = [
            (r, c, cell.tile.letter)
            for (r, c), cell in self.cells.items()
            if cell.tile is not None and cell.locked and cell.tile.is_blank
        ]

        # Подбираем, какие звёзды бот может забрать имеющимися у него буквами
        available_rack = list(enumerate(self.engine.bot_rack))  # [(orig_idx, (ch, pts)), ...]
        taken_stars = []  # [(r, c, ltr, pts, orig_rack_idx), ...]

        for r, c, star_ltr in board_stars:
            for i, (orig_idx, (ch, pts)) in enumerate(available_rack):
                if ch == star_ltr:
                    taken_stars.append((r, c, ch, pts, orig_idx))
                    available_rack.pop(i)
                    break

        if taken_stars:
            # Формируем виртуальный лоток: оставшиеся фишки бота + забранные '*'
            virtual_rack = [tile for _, tile in available_rack] + [("*", 0)] * len(taken_stars)
            # Сохраняем оригинальные баллы доски и временно ставим очки реальных букв на место звёзд
            orig_board_entries = { (r, c): self.engine.board[(r, c)] for r, c, _, _, _ in taken_stars }
            for r, c, ch, pts, _ in taken_stars:
                self.engine.board[(r, c)] = (ch, pts)

            try:
                res = self.bot.find_best_move(virtual_rack)
            finally:
                # Возвращаем доску в исходное состояние до apply_move
                for pos, old_val in orig_board_entries.items():
                    self.engine.board[pos] = old_val

            if res is not None:
                placed, score, words, virt_used = res
                rem_len = len(available_rack)
                # Проверяем, использовал ли бот ВСЕ забранные звёзды (их индексы в virtual_rack >= rem_len)
                used_star_indices = [idx for idx in virt_used if idx >= rem_len]
                if len(used_star_indices) == len(taken_stars):
                    # Переводим индексы обратно в реальный bot_rack
                    real_used_indices = [available_rack[idx][0] for idx in virt_used if idx < rem_len]
                    real_used_indices.extend(orig_idx for _, _, _, _, orig_idx in taken_stars)

                    # Добавляем в placed клетки подмены звёзд
                    star_replacements = [(r, c, ch, pts) for r, c, ch, pts, _ in taken_stars]
                    full_placed = star_replacements + placed
                    star_coords = [(r, c) for r, c, _, _, _ in taken_stars]
                    return full_placed, score, words, real_used_indices, star_coords

        # Если звёзд нет или бот не смог их пристроить в этом ходу — обычный поиск
        res = self.bot.find_best_move(self.engine.bot_rack)
        if res is None:
            return None
        placed, score, words, used_indices = res
        return placed, score, words, used_indices, []

    def make_bot_turn(self):
        try:
            result = self._find_bot_move_with_stars()
            if result is None:
                self.highlight_bot_move([])
                self.set_bot_thinking(False)
                if self.engine.bag.remaining >= 7:
                    self.engine.bot_rack = self.engine.bag.swap(self.engine.bot_rack)
                    self.bag_badge.set_count(self.engine.bag.remaining)
                    self.show_message("Ход робота", "Робот не нашёл подходящего слова и поменял буквы.", QMessageBox.Information)
                else:
                    self.show_message("Ход робота", "Робот пропускает ход.", QMessageBox.Information)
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

    def highlight_bot_move(self, bot_placed_coords):
        """
        Подсвечивает новые фишки бота (tile_bot) и все существующие фишки,
        вошедшие в слова, которые образовал бот (tile_used).
        """
        bot_set = set(bot_placed_coords)
        used_set = set()

        # 1. Сбрасываем прошлую подсветку на всей доске
        for (r, c), cell in self.cells.items():
            if cell.tile and cell.locked:
                cell.tile.set_tile_style(None)

        if not bot_set:
            return

        # 2. Проходим по горизонтали и вертикали от каждой новой буквы бота,
        #    чтобы найти все задействованные буквы слов
        for r, c in bot_set:
            # Горизонтальное слово
            has_horiz = (c > 0 and self.cells[(r, c - 1)].tile is not None) or \
                        (c < 14 and self.cells[(r, c + 1)].tile is not None)
            if has_horiz:
                cc = c - 1
                while cc >= 0 and self.cells[(r, cc)].tile is not None:
                    if (r, cc) not in bot_set:
                        used_set.add((r, cc))
                    cc -= 1
                cc = c + 1
                while cc < 15 and self.cells[(r, cc)].tile is not None:
                    if (r, cc) not in bot_set:
                        used_set.add((r, cc))
                    cc += 1

            # Вертикальное слово
            has_vert = (r > 0 and self.cells[(r - 1, c)].tile is not None) or \
                       (r < 14 and self.cells[(r + 1, c)].tile is not None)
            if has_vert:
                rr = r - 1
                while rr >= 0 and self.cells[(rr, c)].tile is not None:
                    if (rr, c) not in bot_set:
                        used_set.add((rr, c))
                    rr -= 1
                rr = r + 1
                while rr < 15 and self.cells[(rr, c)].tile is not None:
                    if (rr, c) not in bot_set:
                        used_set.add((rr, c))
                    rr += 1

        # 3. Применяем текстуры tile_bot и tile_used
        for r, c in bot_set:
            tile = self.cells[(r, c)].tile
            if tile:
                tile.set_tile_style("bot")

        for r, c in used_set:
            tile = self.cells[(r, c)].tile
            if tile:
                tile.set_tile_style("used")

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
