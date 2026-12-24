#!/usr/bin/python3

import os
import sys
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame,
    QLabel, QMessageBox, QStyle
)
from collections import Counter 
from config import init_atlas, load_settings, save_settings
from widgets import (
    TileWidget, BoardWidget, RackFrame, RackSlot,
    SpriteActionButton, ScoreBoard, BagBadge,
    SidebarFrame, CenterAreaWidget
)
from board_logic import BoardLogicMixin
from bot import EruditBot
from dialogs import (
    show_message, ask_confirm, MoveHistoryDialog, GameStatsDialog,
    BagContentsDialog, DictSearchDialog, HintDialog, HelpDialog,
    SettingsDialog
)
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
        self.settings = load_settings()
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
        self.btn_hint.clicked.connect(self.show_move_hint)

        self.btn_dict = SpriteActionButton("search_on", "🔍", "Поиск по словарю", offset=(1, 1), parent=sidebar)
        self.btn_dict.move(37, 238)
        self.btn_dict.clicked.connect(self.show_dict_search)

        self.btn_settings = SpriteActionButton(
            "settings",
            "⚙",
            "Настройки",
            offset=(0, 1),
            icon_size=28,
            parent=sidebar,
        )
        self.btn_settings.move(37, 306)
        self.btn_settings.clicked.connect(self.show_settings)

        help_pix = self.style().standardIcon(QStyle.SP_DialogHelpButton).pixmap(28, 28)
        self.btn_help = SpriteActionButton(
            "",
            "?",
            "Справка по управлению",
            offset=(0, 1),
            icon_size=28,
            custom_pixmap=help_pix,
            parent=sidebar,
        )
        self.btn_help.move(37, 374)
        self.btn_help.clicked.connect(self.show_help)

        # Мешок со счётчиком (строго над кругом)
        self.swap_mode = False
        self.sort_rack_fn = sort_rack_tiles
        self.bag_badge = BagBadge(
            117,
            on_click=self.toggle_swap_mode,
            on_right_click=self.show_bag_contents,
            parent=sidebar,
        )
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
        self.engine = GameEngine()
        self.bot = None
        self.stats = GameStats()
        self._bot_init_scheduled = False
        self.start_new_game()

    def show_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec_():
            self.settings = dlg.result_settings
            save_settings(self.settings)

    def show_help(self):
        HelpDialog(self).exec_()

    def show_move_hint(self):
        if self.game_over:
            return
        if self.swap_mode:
            show_message(self, "Подсказка", "Сначала завершите или отмените обмен фишек.", QMessageBox.Information)
            return
        if self.bot is None:
            show_message(self, "Подсказка", "Бот ещё загружается, подождите пару секунд.", QMessageBox.Information)
            return

        player_rack = []
        restored_stars = {}

        # 1. Фишки из слотов лотка (кроме временно забранных с поля звёзд)
        for slot in self.rack_slots:
            t = slot.tile
            if t is None:
                continue
            if getattr(t, "star_board_pos", None) is not None:
                restored_stars[t.star_board_pos] = (t.letter, 0)
                continue
            ltr = "*" if t.is_blank else t.letter
            pts = 0 if t.is_blank else t.points
            player_rack.append((ltr, pts))

        # 2. Незафиксированные фишки на доске (отсутствующие в self.engine.board) + подмены *
        for (r, c), cell in self.cells.items():
            t = cell.tile
            if t is None:
                continue
            if (r, c) not in self.engine.board:
                if getattr(t, "star_board_pos", None) is not None:
                    restored_stars[t.star_board_pos] = (t.letter, 0)
                else:
                    ltr = "*" if t.is_blank else t.letter
                    pts = 0 if t.is_blank else t.points
                    player_rack.append((ltr, pts))
            elif getattr(cell, "was_star_cell", False):
                player_rack.append((t.letter, t.points))

        if not player_rack:
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = self._find_move_with_stars(player_rack, restored_stars=restored_stars)
        finally:
            QApplication.restoreOverrideCursor()

        if res is None:
            show_message(self, "Подсказка", "Из ваших текущих фишек не удалось составить ни одного хода.", QMessageBox.Information)
            return

        placed, score, words, _, star_coords = res
        existing_tiles = {}
        for (r, c), (ltr, pts) in self.engine.board.items():
            if (r, c) in restored_stars:
                existing_tiles[(r, c)] = (restored_stars[(r, c)][0], 0, True)
            else:
                cell_tile = self.cells[(r, c)].tile
                is_blank = cell_tile.is_blank if cell_tile is not None else (pts == 0)
                existing_tiles[(r, c)] = (ltr, pts, is_blank)

        HintDialog(
            existing_tiles=existing_tiles,
            hint_placed=placed,
            score=score,
            words=words,
            star_coords=star_coords,
            desc_loader=self._get_word_description_cached,
            parent=self,
        ).exec_()

    def show_dict_search(self):
        dlg = DictSearchDialog(
            words_provider=lambda: self.engine.words,
            desc_loader=self._get_word_description_cached,
            rack_letters_fn=self._get_player_rack_letters,
            parent=self,
        )
        dlg.exec_()

    def show_bag_contents(self):
        unseen_tiles = list(self.engine.bag.tiles) + list(self.engine.bot_rack)
        dlg = BagContentsDialog(unseen_tiles, self)
        dlg.exec_()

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

        player_start = self.engine.bag.draw(7)

        self.stats.record_drawn("player", player_start)
        self.spawn_test_tiles(sort_rack_tiles(player_start))
        self.bag_badge.set_count(self.engine.bag.remaining)
        self.update_action_states()

        # Проверяем руку игрока перед самым первым ходом
        self.stats.record_turn_start_hand("player", self._get_player_rack_letters())

        self.engine.bot_rack = self.engine.bag.draw(7)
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
