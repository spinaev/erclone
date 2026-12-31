#!/usr/bin/python3
# -*- coding: UTF-8 -*-

import os
import sys
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QPainter, QTransform
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame,
    QLabel, QMessageBox, QStyle,
    QGraphicsView, QGraphicsScene
)
from collections import Counter 
from config import init_atlas, load_settings, save_settings
from widgets import (
    TileWidget, BoardWidget, RackFrame, RackSlot,
    SpriteActionButton, ScoreBoard, BagBadge,
    SidebarFrame, CenterAreaWidget,
    BotThinkingOverlay,
)
from board_logic import BoardLogicMixin
from bot import EruditBot
from dialogs import (
    show_message, ask_confirm, MoveHistoryDialog, GameStatsDialog,
    BagContentsDialog, DictSearchDialog, HintDialog, HelpDialog,
    SettingsDialog, show_toast
)
from engine import GameEngine, RUSSIAN_BAG
from erdict import download_classic_task, ErdictError
from save_state import save_game_dialog, load_game_dialog
from stats import GameStats, VOWELS
from turn_logic import TurnLogicMixin, BotMoveWorker

SPECIAL_CONSONANTS = {"Ъ": 0, "Ь": 1, "Й": 2}

class ScalableGameView(QGraphicsView):
    def __init__(self, widget: QWidget, parent=None):
        super().__init__(parent)
        self._container = widget
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setContentsMargins(0, 0, 0, 0)
        self.setStyleSheet("QGraphicsView { background: #143638; border: none; padding: 0px; }")

        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._proxy = self._scene.addWidget(widget)
        self._scene.setSceneRect(self._proxy.boundingRect())

    def _update_scale(self):
        rect = self._scene.sceneRect()
        if rect.isEmpty():
            return
        vw = self.viewport().width()
        vh = self.viewport().height()
        scale = min(vw / rect.width(), vh / rect.height())
        self.setTransform(QTransform.fromScale(scale, scale))

    def showEvent(self, event):
        super().showEvent(event)
        self._update_scale()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scale()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.RightButton and not event.isAccepted():
            win = self.window()
            if hasattr(win, "handle_right_click"):
                win.handle_right_click()
                event.accept()

    def _find_drop_target(self, view_pos):
        scene_pt = self.mapToScene(view_pos).toPoint()
        w = self._container.childAt(scene_pt)
        while w is not None:
            if hasattr(w, "row") and hasattr(w, "col"):
                can_drop = (w.tile is None) or (not w.locked) or w.tile.is_blank
                return ("board", (w.row, w.col)) if can_drop else None
            if hasattr(w, "index") and hasattr(w, "on_drop_callback"):
                return ("rack", w.index)
            if isinstance(w, CenterAreaWidget):
                return ("rack_auto", None)
            w = w.parentWidget()
        return None

    def dragLeaveEvent(self, event):
        event.accept()

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if not event.mimeData().hasText():
            return
        target = self._find_drop_target(event.pos())
        if target is None:
            event.ignore()
            return
        if target[0] == "rack_auto":
            parts = event.mimeData().text().split("|")
            if len(parts) < 3 or parts[2] != "board":
                event.ignore()
                return
        event.acceptProposedAction()

    def dropEvent(self, event):
        if not event.mimeData().hasText():
            return
        target = self._find_drop_target(event.pos())
        if target is None:
            return
        if target[0] == "rack_auto":
            parts = event.mimeData().text().split("|")
            if len(parts) < 3 or parts[2] != "board":
                return
        win = self.window()
        if hasattr(win, "handle_tile_move"):
            win.handle_tile_move(event.mimeData().text(), target)
            event.acceptProposedAction()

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
        self.swap_mode = False
        self.bot = None
        self._bot_init_scheduled = False

        self.setMinimumSize(620, 460)
        self.make_ui()
        self._restore_window_geometry()

        self.engine = GameEngine()
        self.stats = GameStats()
        self.start_new_game()

    def _restore_window_geometry(self):
        geom = self.settings.get("window_geometry")
        if not isinstance(geom, dict):
            self.resize(992, 736)
            return

        w = max(self.minimumWidth(), geom["w"])
        h = max(self.minimumHeight(), geom["h"])
        x, y = geom["x"], geom["y"]

        # Проверяем, что окно попадает в пределы доступных экранов
        desktop = QApplication.desktop()
        screen_rect = desktop.availableGeometry(desktop.screenNumber(self.pos()))
        for i in range(desktop.screenCount()):
            avail = desktop.availableGeometry(i)
            if avail.intersects(self.frameGeometry().translated(x - self.x(), y - self.y())):
                screen_rect = avail
                break

        w = min(w, screen_rect.width())
        h = min(h, screen_rect.height())
        x = max(screen_rect.left(), min(x, screen_rect.right() - w))
        y = max(screen_rect.top(), min(y, screen_rect.bottom() - h))

        self.move(x, y)
        self.resize(w, h)
        if geom.get("maximized"):
            self.showMaximized()

    def make_ui(self):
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

        # Контейнер игрового окна с нативными размерами спрайтов
        game_container = QWidget()
        main_layout = QHBoxLayout(game_container)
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

        buttons = [
            ("btn_flag", "flag_white", None, "🏳", "Сдаться", 34, (-2, 3), (37, 102), self.confirm_surrender),
            ("btn_hint", "hint_on", None, "💡", "Подсказка хода", 34, (1, 1), (37, 170), self.show_move_hint),
            ("btn_dict", "search_on", None, "🔍", "Поиск по словарю", 34, (1, 1), (37, 238), self.show_dict_search),
            ("btn_settings", "settings", None, "⚙", "Настройки", 28, (0, 1), (37, 306), self.show_settings),
            ("btn_help", None, self.style().standardIcon(QStyle.SP_DialogHelpButton).pixmap(28, 28),
                               "?", "Справка по управлению", 28, (0, 1), (37, 374), self.show_help),
        ]

        for attr, sprite_name, custom_pixmap, fallback, tip, icon_size, offset, pos, slot in buttons:
            btn = SpriteActionButton(sprite_name, fallback, tip, offset=offset,
                                     icon_size=icon_size, custom_pixmap=custom_pixmap,
                                     parent=sidebar)
            btn.move(*pos)
            btn.clicked.connect(slot)
            setattr(self, attr, btn)

        # Мешок со счётчиком (строго над кругом)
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

        game_container.setFixedSize(992, 736)
        self.game_view = ScalableGameView(game_container)
        self.setCentralWidget(self.game_view)

        # Полупрозрачный оверлей на время хода бота
        self.bot_overlay = BotThinkingOverlay(self)

    @staticmethod
    def sort_rack_fn(letters_with_points):
        def sort_key(item):
            ch, pts = item
            if ch == "*":
                return (2, 0, 0, ch)
            if ch in VOWELS:
                return (1, 0, -pts, ch)
            spec_order = SPECIAL_CONSONANTS.get(ch, 3)
            return (0, spec_order, -pts, ch)

        return sorted(letters_with_points, key=sort_key)

    def _step_window_scale(self, factor: float):
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        new_w = max(self.minimumWidth(), round(self.width() * factor))
        new_h = max(self.minimumHeight(), round(self.height() * factor))
        avail = QApplication.desktop().availableGeometry(self)
        new_w = min(new_w, avail.width())
        new_h = min(new_h, avail.height())
        self.resize(new_w, new_h)

    def keyPressEvent(self, event):
        mods = event.modifiers()
        if event.key() == Qt.Key_F2 and (mods & Qt.MetaModifier):
            self.show_game_stats()
        elif event.key() == Qt.Key_C and (mods & Qt.MetaModifier):
            self.start_classic_task()
        elif event.key() == Qt.Key_F1:
            self.show_help()
        elif (mods & Qt.ControlModifier) and event.key() == Qt.Key_S:
            save_game_dialog(self)
        elif (mods & Qt.ControlModifier) and event.key() == Qt.Key_L:
            load_game_dialog(self)
        elif (mods & Qt.ControlModifier) and event.key() in (Qt.Key_Plus, Qt.Key_Equal):
            self._step_window_scale(1.1)
        elif (mods & Qt.ControlModifier) and event.key() == Qt.Key_Minus:
            self._step_window_scale(1 / 1.1)
        elif (mods & Qt.ControlModifier) and event.key() == Qt.Key_0:
            if self.isMaximized() or self.isFullScreen():
                self.showNormal()
            self.resize(992, 736)
        elif (mods & Qt.ControlModifier) and event.key() == Qt.Key_Q:
            self.close()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def show_help(self):
        HelpDialog(self).exec_()

    def show_game_stats(self) -> None:
        GameStatsDialog(self.stats, parent=self).exec_()

    def show_settings(self):
        dlg = SettingsDialog(self.settings, self)
        if dlg.exec_():
            self.settings.update(dlg.result_settings)
            save_settings(self.settings)

    def show_move_hint(self):
        if self.game_over:
            return
        if self.swap_mode:
            show_message(self, "Подсказка", "Сначала завершите или отмените обмен фишек.", QMessageBox.Information)
            return
        if self.bot is None:
            show_message(self, "Подсказка", "Бот ещё загружается, подождите пару секунд.", QMessageBox.Information)
            return

        worker = getattr(self, "_bot_worker", None)
        if worker is not None and worker.isRunning():
            return

        player_rack, restored_stars = self._collect_player_turn_rack("show_move_hint")
        if not player_rack:
            return

        existing_tiles = {}
        for (r, c), (ltr, pts) in self.engine.board.items():
            if (r, c) in restored_stars:
                existing_tiles[(r, c)] = (restored_stars[(r, c)][0], 0, True)
            else:
                cell_tile = self.cells[(r, c)].tile
                is_blank = cell_tile.is_blank if cell_tile is not None else (pts == 0)
                existing_tiles[(r, c)] = (ltr, pts, is_blank)

        for (r, c), (orig_ltr, _) in restored_stars.items():
            if (r, c) not in existing_tiles:
                existing_tiles[(r, c)] = (orig_ltr, 0, True)

        self.set_bot_thinking(True, "Поиск лучшего хода")
        worker = BotMoveWorker(
            lambda: self._find_move_with_stars(player_rack, restored_stars=restored_stars),
            parent=self,
        )
        self._bot_worker = worker

        def _on_hint_ready(res):
            self._bot_worker = None
            self.set_bot_thinking(False)
            if getattr(self, "game_over", False):
                return

            self._hint_used_this_turn = True

            if res is None:
                show_message(self, "Подсказка", "Из ваших текущих фишек не удалось составить ни одного хода.", QMessageBox.Information)
                return

            placed, score, words, _, star_coords = res
            HintDialog(
                existing_tiles=existing_tiles,
                hint_placed=placed,
                score=score,
                words=words,
                star_coords=star_coords,
                desc_loader=self._get_word_description_cached,
                parent=self,
            ).exec_()

        worker.finished_move.connect(_on_hint_ready)
        worker.finished.connect(worker.deleteLater)
        worker.start()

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
        has_active_game = (
            not getattr(self, "game_over", True)
            and any(entry.get("turn") != "" for entry in getattr(self, "move_history", []))
        )
        if has_active_game:
            if not ask_confirm(self, "Выход из игры", "Партия ещё не завершена. Действительно выйти из игры?"):
                event.ignore()
                return

        x, y, w, h = getattr(
            self, "_last_normal_geom", (self.x(), self.y(), self.width(), self.height())
        )
        self.settings["window_geometry"] = {
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "maximized": self.isMaximized(),
        }
        save_settings(self.settings)
        worker = getattr(self, "_bot_worker", None)
        if worker is not None and worker.isRunning():
            worker.wait(500)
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

    def start_classic_task(self):
        """Загружает ежедневное задание «Классика» и инициализирует партию без хода."""
        if getattr(self, "_bot_worker", None) and self._bot_worker.isRunning():
            show_toast(self, "Дождитесь завершения расчёта")
            return

        if getattr(self, "swap_mode", False):
            self.exit_swap_mode()

        debug = False
        if not debug:
            try:
                task = download_classic_task()
            except ErdictError as exc:
                show_message(self, "Ошибка загрузки", str(exc))
                return
        else:
            raw_board = """
...............
СПРЕЙ..........
.Р.............
МОЙКА.Ф........
.С..ДЖЕБ.......
.Е....Т.В......
.КЕКС...ОР.....
....ИЗДЕЛИЕ....
...ЭРЕ..ЯН.....
..В..Б.Н.К.....
..О.АРКАН.К....
..ЙОТА.ДИНА....
..Т.О..Р..Л....
....М.СЕРВИЗ...
.......З..Й....
"""
            task = {
                "board": [line.strip() for line in raw_board.strip().splitlines()],
                "rack": "БОШАЯАЙ",
                "date": "DEBUG (Рекорд: 111)",
            }

        self._hint_used_this_turn = False
        self.classic_task_mode = True

        # 1. Очищаем поле и плашку игрока
        for cell in self.cells.values():
            if cell.tile is not None:
                cell.tile.hide()
                cell.tile.deleteLater()
                cell.tile = None
            cell.locked = False
            cell.was_star_cell = False

        for slot in self.rack_slots:
            if slot.tile is not None:
                slot.tile.hide()
                slot.tile.deleteLater()
                slot.tile = None

        # 2. Сбрасываем движок, статистику, счёт и историю
        self.engine.reset()
        self.engine.used_words.clear()
        self.stats.reset_game()
        self.score_board.set_scores(0, 0)
        self.move_history = []
        self.turn_counter = 0
        self.game_over = False
        self.final_turn_pending = False
        self.consecutive_passes = 0
        self.max_consecutive_passes = 4
        if hasattr(self, "btn_flag"):
            self.btn_flag.setToolTip("Сдаться")

        # 3. Расставляем фишки с доски задания
        tile_sz = self.board_widget.cell_size - 1
        used_bag_letters = []

        for r, row_str in enumerate(task["board"]):
            for c, raw_ch in enumerate(row_str):
                if raw_ch == ".":
                    continue
                is_blank = raw_ch == "*" or raw_ch.islower()
                letter = "*" if raw_ch == "*" else raw_ch.upper().replace("Ё", "Е")
                pts = 0 if is_blank else RUSSIAN_BAG.get(letter, (0, 0))[1]
                used_bag_letters.append("*" if is_blank else letter)

                self.engine.board[(r, c)] = (letter, pts)
                cell = self.cells[(r, c)]
                tile = TileWidget(letter, pts, "board", (r, c), size=tile_sz)
                if is_blank and letter != "*":
                    tile.is_blank = True
                tile.locked = True
                tile.render_tile()
                cell.locked = True
                self.place_tile_into_slot(tile, cell, "board", (r, c))

        # 4. Формируем лоток игрока
        player_rack = []
        for raw_ch in task["rack"]:
            is_blank = raw_ch == "*" or raw_ch.islower()
            letter = "*" if is_blank else raw_ch.upper().replace("Ё", "Е")
            pts = 0 if is_blank else RUSSIAN_BAG.get(letter, (0, 0))[1]
            used_bag_letters.append(letter)
            player_rack.append((letter, pts))

        # 5. В режиме задачи оставляем 0 фишек в мешке (это автоматически отключает обмен)
        self.engine.bag.tiles.clear()
        self.engine.bot_rack = []

        task_date = task.get("date", "")
        self.record_history(
            "Старт",
            f"Классика ({task_date})" if task_date else "Классика",
            score=None,
            count_turn=False,
            words=[],
        )

        self.stats.record_drawn("player", player_rack)
        self.spawn_test_tiles(self.sort_rack_fn(player_rack))
        self.bag_badge.set_count(self.engine.bag.remaining)
        self.update_action_states()
        self.stats.record_turn_start_hand("player", self._get_player_rack_letters())

    def start_new_game(self):
        self._hint_used_this_turn = False
        self.classic_task_mode = False
        if hasattr(self, "btn_turn"):
            self.btn_turn.setEnabled(True)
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
        self.spawn_test_tiles(self.sort_rack_fn(player_start))
        self.bag_badge.set_count(self.engine.bag.remaining)
        self.update_action_states()

        # Проверяем руку игрока перед самым первым ходом
        self.stats.record_turn_start_hand("player", self._get_player_rack_letters())

        self.engine.bot_rack = self.engine.bag.draw(7)
        self.stats.record_drawn("bot", self.engine.bot_rack)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "bot_overlay", None) and self.bot_overlay.isVisible():
            self.bot_overlay.setGeometry(self.rect())

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            if self.swap_mode:
                self.exit_swap_mode()
                self.update_action_states()
            else:
                self.recall_tiles()
        super().mousePressEvent(event)

    def _record_normal_geometry(self):
        if not self.isMaximized() and not self.isFullScreen() and self.isVisible():
            self._last_normal_geom = (self.x(), self.y(), self.width(), self.height())

    def moveEvent(self, event):
        super().moveEvent(event)
        self._record_normal_geometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._record_normal_geometry()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    init_atlas()
    window = EruditMainWindow()
    window.show()
    code = app.exec_()
    os._exit(code)
