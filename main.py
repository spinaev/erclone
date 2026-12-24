#!/usr/bin/python3

import os
import sys
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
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
from dialogs import show_message, ask_confirm, MoveHistoryDialog, GameStatsDialog
from engine import GameEngine, RUSSIAN_BAG
from stats import GameStats
from turn_logic import TurnLogicMixin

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

class BotInitWorker(QThread):
    """Фоновый поток для сборки GADDAG-структуры EruditBot без заморозки UI."""
    ready = pyqtSignal(object)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine

    def run(self):
        bot = EruditBot(self.engine)
        self.ready.emit(bot)

class EruditMainWindow(QMainWindow, BoardLogicMixin, TurnLogicMixin):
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
        self.score_board.setToolTip("Показать историю ходов")
        self.score_board.clicked.connect(self.show_move_history)
        self.score_board.setParent(sidebar)
        self.score_board.move(22, 8)

        # Кнопки действий
        self.btn_flag = SpriteActionButton("flag_white", "🏳", "Сдаться", offset=(-2, 3), parent=sidebar)
        self.btn_flag.move(37, 102)
        self.btn_flag.clicked.connect(self.confirm_surrender)

        self.btn_hint = SpriteActionButton("hint_on", "💡", "Подсказка хода", offset=(1, 1), parent=sidebar)
        self.btn_hint.move(37, 170)
        #self.btn_hint.clicked.connect(lambda: GameStatsDialog(self.stats, self).exec_())

        self.btn_dict = SpriteActionButton("search_on", "🔍", "Проверить слово", offset=(1, 1), parent=sidebar)
        self.btn_dict.move(37, 238)

        #self.btn_recall = SpriteActionButton("check_green", "↩", "Вернуть фишки на плашку", offset=(0, 6), parent=sidebar)
        #self.btn_recall.move(37, 306)
        #self.btn_recall.clicked.connect(self.recall_tiles)

        # Мешок со счётчиком (строго над кругом)
        self.swap_mode = False
        self.sort_rack_fn = sort_rack_tiles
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
        self.bot = None
        self.stats = GameStats()
        self._bot_init_scheduled = False
        self.start_new_game()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._bot_init_scheduled:
            self._bot_init_scheduled = True
            QApplication.processEvents()
            QTimer.singleShot(80, self._start_bot_init)

    def _start_bot_init(self):
        self._bot_worker = BotInitWorker(self.engine, self)
        self._bot_worker.ready.connect(self._on_bot_ready)
        self._bot_worker.start(QThread.LowPriority)

    def _on_bot_ready(self, bot):
        self.bot = bot

    def closeEvent(self, event):
        if hasattr(self, "_bot_worker") and self._bot_worker.isRunning():
            self._bot_worker.wait(2000)
        super().closeEvent(event)

    def show_move_history(self):
        dlg = MoveHistoryDialog(
            getattr(self, "move_history", []),
            player_score=self.engine.player_score,
            bot_score=self.engine.bot_score,
            desc_loader=self._get_word_description_cached,
            parent=self,
        )
        dlg.exec_()

    def spawn_test_tiles(self, letters_with_points):
        tile_sz = self.board_widget.cell_size - 1
        for i, (char, pts) in enumerate(letters_with_points):
            if i < len(self.rack_slots):
                tile = TileWidget(char, pts, "rack", i, size=tile_sz)
                tile.on_swap_click = self.on_tile_swap_clicked
                self.place_tile_into_slot(tile, self.rack_slots[i], "rack", i)

    def confirm_surrender(self):
        if getattr(self, "game_over", False):
            if ask_confirm(self, "Новая игра", "Начать новую партию?"):
                self.start_new_game()
            return

        if ask_confirm(self, "Сдаться", "Вы действительно хотите сдаться и начать новую партию?"):
            self.start_new_game()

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

        # 3. Сбрасываем движок, статистику, табло счёта и историю ходов
        self.engine.reset()
        self.stats.reset_game()
        self.score_board.set_scores(0, 0)
        self.move_history = []
        self.turn_counter = 0
        self.game_over = False
        if hasattr(self, "btn_flag"):
            self.btn_flag.setToolTip("Сдаться")
        self.final_turn_pending = False
        self.consecutive_passes = 0
        self.max_consecutive_passes = 4

        # 4. Ставим новое стартовое 7-буквенное слово по центру поля
        initial_tiles = self.engine.place_initial_word()
        start_word = "".join(ch for _, _, ch, _ in initial_tiles)
        if start_word:
            self.record_history(
                "Старт",
                f"Начальное слово: {start_word}",
                score=None,
                count_turn=False,
                words=[start_word],
            )

        tile_sz = self.board_widget.cell_size - 1
        for r, c, ch, pts in initial_tiles:
            cell = self.cells[(r, c)]
            tile = TileWidget(ch, pts, "board", (r, c), size=tile_sz)
            tile.locked = True
            tile.render_tile()
            cell.locked = True
            self.place_tile_into_slot(tile, cell, "board", (r, c))

        debug_start = False
        if debug_start:
            # Игроку: 1 звезда '*' + 6 обычных фишек
            player_start = [("*", 0)]
            for i, (ch, pts) in enumerate(self.engine.bag.tiles):
                if ch != "*":
                    player_start.append(self.engine.bag.tiles.pop(i))
                    if len(player_start) == 7:
                        break

            # Боту: 1 звезды '*' + 6 обычных фишек, чтобы он сразу выложил '*' на поле
            bot_start = [("*", 0)]
            for i, (ch, pts) in enumerate(self.engine.bag.tiles):
                if ch != "*":
                    bot_start.append(self.engine.bag.tiles.pop(i))
                    if len(bot_start) == 7:
                        break
        else:
            # Обычная раздача по 7 случайных фишек из мешка
            player_start = self.engine.bag.draw(7)
            bot_start = self.engine.bag.draw(7)

        self.stats.record_drawn("player", player_start)
        self.spawn_test_tiles(sort_rack_tiles(player_start))
        self.bag_badge.set_count(self.engine.bag.remaining)
        self.update_action_states()

        # Проверяем руку игрока перед самым первым ходом
        self.stats.record_turn_start_hand("player", self._get_player_rack_letters())

        self.engine.bot_rack = bot_start
        self.stats.record_drawn("bot", self.engine.bot_rack)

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
    code = app.exec_()
    os._exit(code)
