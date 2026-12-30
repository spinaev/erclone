# -*- coding: UTF-8 -*-
from collections import Counter
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtWidgets import QApplication, QMessageBox
from dialogs import (
    ask_confirm,
    ask_game_over,
    show_message,
    HintDialog,
    show_humiliation_dialog,
    show_toast
)
from widgets import TileWidget

class BotMoveWorker(QThread):
    """Фоновый поток для поиска хода бота без блокировки GUI."""
    finished_move = pyqtSignal(object)

    def __init__(self, find_fn, parent=None):
        super().__init__(parent)
        self._find_fn = find_fn

    def run(self):
        try:
            res = self._find_fn()
        except Exception:
            res = None
        self.finished_move.emit(res)

class TurnLogicMixin:
    """Миксин с логикой ходов игрока/бота, добора фишек и обмена букв через мешок."""

    @staticmethod
    def _select_bot_swap_indices(bot_rack: list[tuple[str, int]]) -> list[int]:
        """Выбирает индексы фишек для стратегического обмена при наличии Ъ (не трогая * и базовый баланс)."""
        vowels = set("АЕЁИОУЫЭЮЯ")
        seen_letters = Counter()
        swap_indices = []
        keep_indices = []

        for idx, (ch, _) in enumerate(bot_rack):
            if ch == "Ъ":
                swap_indices.append(idx)
            elif ch == "*":
                keep_indices.append(idx)
            else:
                seen_letters[ch] += 1
                # Дубликаты согласных или лишние редкие согласные (Й, Ы, Ь) отправляем в обмен вместе с Ъ
                if seen_letters[ch] > 1 and ch not in vowels:
                    swap_indices.append(idx)
                elif ch in ("Й", "Ь", "Ы") and seen_letters[ch] >= 1:
                    swap_indices.append(idx)
                else:
                    keep_indices.append(idx)

        # Оставляем на руке хотя бы 2–3 играбельные буквы (например, гласную + согласную), чтобы не набрать мусор вслепую
        while len(keep_indices) > 3:
            # Сбрасываем наименее гибкие из оставшихся (согласные, кроме С, Н, Т, Р, К, Л)
            flex = set("АЕИОУСНТРКЛ")
            drop_pos = next((i for i, r_idx in enumerate(keep_indices) if bot_rack[r_idx][0] not in flex), None)
            if drop_pos is None:
                break
            swap_indices.append(keep_indices.pop(drop_pos))

        return sorted(swap_indices)

    def _check_humiliation_move(self, actual_score: int, on_done=None):
        """Асинхронно проверяет лучший ход из исходных фишек игрока и вызывает on_done по завершении."""
        player_rack, restored_stars = self._collect_player_turn_rack("_check_humiliation_move")
        if not player_rack:
            if on_done:
                on_done()
            return

        # Заранее снимаем слепок доски для HintDialog в основном потоке
        existing_tiles = {}
        for (r, c), (ltr, pts) in self.engine.board.items():
            if (r, c) in restored_stars:
                existing_tiles[(r, c)] = (restored_stars[(r, c)][0], 0, True)
            else:
                cell_tile = self.cells[(r, c)].tile
                is_blank = cell_tile.is_blank if cell_tile is not None else (pts == 0)
                existing_tiles[(r, c)] = (ltr, pts, is_blank)

        self.set_bot_thinking(True, "Анализ хода")

        def _search():
            return self._find_move_with_stars(player_rack, restored_stars=restored_stars)

        worker = BotMoveWorker(_search, parent=self)
        self._bot_worker = worker

        def _on_ready(res):
            self._bot_worker = None
            self.set_bot_thinking(False)
            if getattr(self, "game_over", False):
                return

            if res is not None:
                best_placed, best_score, best_words, _, star_coords = res
                if best_score > actual_score:
                    def _open_hint():
                        HintDialog(
                            existing_tiles=existing_tiles,
                            hint_placed=best_placed,
                            score=best_score,
                            words=best_words,
                            star_coords=star_coords,
                            desc_loader=self._get_word_description_cached,
                            parent=self,
                        ).exec_()

                    show_humiliation_dialog(self, actual_score, best_score, _open_hint)

            if on_done:
                on_done()

        worker.finished_move.connect(_on_ready)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _get_player_rack_letters(self) -> list[str]:
        letters = []
        for slot in self.rack_slots:
            if slot.tile is not None:
                letters.append("*" if slot.tile.is_blank else slot.tile.letter)
        for _, _, tile in self.get_placed_tiles():
            letters.append("*" if tile.is_blank else tile.letter)
        return letters

    @staticmethod
    def _plural_ru(n: int, form1: str, form2: str, form5: str) -> str:
        """Склоняет фразу по числу n (1, 2-4, 5+)."""
        if 11 <= (n % 100) <= 19:
            return f"{n} {form5}"
        rem = n % 10
        if rem == 1:
            return f"{n} {form1}"
        if 2 <= rem <= 4:
            return f"{n} {form2}"
        return f"{n} {form5}"

    @classmethod
    def _plural_moves(cls, n: int) -> str:
        """Склоняет слово «ход» для любого целого числа n."""
        return cls._plural_ru(n, "ход", "хода", "ходов")

    def _register_non_word_turn(self) -> bool:
        """Увеличивает счётчик ходов без слов и завершает партию при достижении лимита."""
        max_passes = getattr(self, "max_consecutive_passes", 2)
        self.consecutive_passes = getattr(self, "consecutive_passes", 0) + 1
        if self.consecutive_passes >= max_passes:
            self.finish_game(f"{self._plural_moves(max_passes)} подряд без составления слов.")
            return True
        return False

    def _player_rack_empty(self) -> bool:
        return all(slot.tile is None for slot in self.rack_slots)

    def finish_game(self, reason: str):
        """Завершает партию без штрафов за оставшиеся фишки и объявляет победителя."""
        if getattr(self, "game_over", False):
            return
        self.game_over = True
        if hasattr(self, "btn_flag"):
            self.btn_flag.setToolTip("Новая игра")
        self.final_turn_pending = False
        self.set_bot_thinking(False)
        self.update_action_states()

        p_score = self.engine.player_score
        b_score = self.engine.bot_score

        if p_score > b_score:
            outcome = "Поздравляем! Вы победили!"
        elif b_score > p_score:
            outcome = "Победил робот."
        else:
            outcome = "Ничья!"

        self.record_history(
            "Старт",
            f"Партия окончена ({reason}). Счёт — Вы: {p_score}, Бот: {b_score}. {outcome}",
            score=None,
            count_turn=False,
        )

        self.stats.commit_game(p_score, b_score)

        msg = f"{reason}\n\nВаш счёт: {p_score}\nСчёт робота: {b_score}\n\n{outcome}\n\nНачать новую партию?"
        if ask_game_over(self, "Партия окончена", msg, self.stats):
            self.start_new_game()

    def record_history(
        self,
        actor: str,
        text: str,
        score: int | None = None,
        count_turn: bool = True,
        words: list[str] | None = None,
    ):
        """Добавляет запись в историю текущей партии."""
        if not hasattr(self, "move_history"):
            self.move_history = []
        if not hasattr(self, "turn_counter"):
            self.turn_counter = 0

        if count_turn:
            self.turn_counter += 1
            turn_num = self.turn_counter
        else:
            turn_num = ""

        self.move_history.append({
            "turn": turn_num,
            "actor": actor,
            "text": text,
            "score": score,
            "words": list(words) if words else [],
        })

    def _update_bot_thinking_anim(self):
        if not getattr(self, "bot_overlay", None) or not self.bot_overlay.isVisible():
            return
        self._thinking_dots = (getattr(self, "_thinking_dots", 0) + 1) % 4
        dots = "." * self._thinking_dots
        pad = " " * (3 - self._thinking_dots)
        text = f"Робот думает{dots}{pad}"

        if hasattr(self.bot_overlay, "setText"):
            self.bot_overlay.setText(text)
        else:
            lbl = self.bot_overlay.findChild(QLabel)
            if lbl is not None:
                lbl.setText(text)

    def set_bot_thinking(self, thinking: bool, text: str = "Робот думает"):
        if thinking:
            if hasattr(self.bot_overlay, "set_text"):
                self.bot_overlay.set_text(text)
            self.bot_overlay.setGeometry(self.rect())
            self.bot_overlay.raise_()
            self.bot_overlay.show()
        else:
            self.bot_overlay.hide()

    def update_swap_tile_positions(self):
        """Сдвигает выбранные для обмена фишки на 5 пикселей влево (через смещение слота)."""
        base_x = 16
        for slot in self.rack_slots:
            is_selected = slot.tile is not None and slot.tile.selected_for_swap
            offset_x = -5 if is_selected else 0
            slot.move(base_x + offset_x, slot.y())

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

    def on_tile_swap_clicked(self, tile: TileWidget) -> bool:
        """Обрабатывает клик по фишке в лотке в режиме обмена."""
        if not self.swap_mode:
            return False
        tile.selected_for_swap = not tile.selected_for_swap
        tile.render_tile()
        self.update_swap_tile_positions()
        self.update_action_states()
        return True

    def toggle_swap_mode(self):
        """Первый клик по мешку открывает режим обмена; второй — меняет выбранные буквы."""
        if getattr(self, "game_over", False):
            return

        if not self.swap_mode:
            if self.engine.bag.remaining < 7:
                return
            if self.get_placed_tiles():
                self.recall_tiles()
            unused_stars = self._get_unused_taken_star_positions()
            if unused_stars:
                for star_pos in unused_stars:
                    self.reset_taken_stars(star_pos)

            self.swap_mode = True
            self.bag_badge.set_open(True)
            for slot in self.rack_slots:
                if slot.tile:
                    slot.tile.setCursor(Qt.PointingHandCursor)
            self.update_action_states()
            return

        selected_slots = [s for s in self.rack_slots if s.tile and s.tile.selected_for_swap]
        if not selected_slots:
            self.exit_swap_mode()
            self.update_action_states()
            return

        # То, что должно произойти ПОСЛЕ проверки режима унижения:
        def _finish_player_swap():
            self._hint_used_this_turn = False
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
            self.stats.record_swap("player")
            self.stats.record_drawn("player", new_tiles)
            self.exit_swap_mode()
            self.spawn_test_tiles(self.sort_rack_fn(kept + new_tiles))
            self.bag_badge.set_count(self.engine.bag.remaining)
            self.update_action_states()

            self.record_history("Игрок", f"Обмен букв ({len(to_swap)} шт.)", score=None)
            self.highlight_bot_move([])
            if self._register_non_word_turn():
                return

            self.set_bot_thinking(True)
            QTimer.singleShot(150, self.make_bot_turn)

        humiliation_on = (
            getattr(self, "settings", {}).get("humiliation_mode", False)
            and getattr(self, "bot", None) is not None
            and not getattr(self, "_hint_used_this_turn", False)
        )
        if humiliation_on:
            self._check_humiliation_move(0, on_done=_finish_player_swap)
        else:
            _finish_player_swap()

    def refill_rack(self):
        """Добирает фишки из мешка и сортирует весь лоток."""
        empty_count = sum(1 for slot in self.rack_slots if slot.tile is None)
        if empty_count == 0:
            return

        remaining_letters = []
        for slot in self.rack_slots:
            if slot.tile is not None:
                tile = slot.tile
                if tile.is_blank:
                    remaining_letters.append(("*", 0))
                else:
                    remaining_letters.append((tile.letter, tile.points))
                slot.tile = None
                tile.deleteLater()

        new_letters = self.engine.bag.draw(empty_count)
        self.stats.record_drawn("player", new_letters)
        all_letters = self.sort_rack_fn(remaining_letters + new_letters)
        self.spawn_test_tiles(all_letters)
        self.bag_badge.set_count(self.engine.bag.remaining)

    def _get_unused_taken_star_positions(self) -> set[tuple[int, int]]:
        """Возвращает множество координат (r, c) забранных с поля звёзд, которые всё ещё лежат в лотке."""
        positions = set()
        for slot in self.rack_slots:
            if slot.tile and getattr(slot.tile, "star_board_pos", None) is not None:
                positions.add(slot.tile.star_board_pos)
        return positions

    def update_action_states(self):
        if getattr(self, "game_over", False):
            self.btn_turn.setEnabled(True)
            self.btn_turn.set_icon_sprite("hourglass")
            self.btn_turn.move(26, 630)
            self.btn_turn.setToolTip("Партия окончена")
            self.lbl_move_score.setText("")
            self.lbl_move_score.setToolTip("")
            return

        if getattr(self, "classic_task_mode", False):
            self.btn_turn.setEnabled(False)
            self.btn_turn.set_icon_sprite("hourglass")
            self.btn_turn.move(26, 630)
            self.btn_turn.setToolTip("Ход отключён в режиме задачи")

            unused_star_positions = self._get_unused_taken_star_positions()
            placed_widgets = [
                item for item in self.get_placed_tiles()
                if (item[0], item[1]) not in unused_star_positions
            ]
            if placed_widgets:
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
                self.lbl_move_score.setText("")
                self.lbl_move_score.setToolTip("")
            return

        self.btn_turn.setEnabled(True)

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

        unused_star_positions = self._get_unused_taken_star_positions()
        placed_widgets = [
            item for item in self.get_placed_tiles()
            if (item[0], item[1]) not in unused_star_positions
        ]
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

    def on_turn_clicked(self):
        if getattr(self, "classic_task_mode", False):
            return
        if self.swap_mode or getattr(self, "game_over", False):
            return

        confirm_move = getattr(self, "settings", {}).get("confirm_move", True)
        humiliation_on = (
            getattr(self, "settings", {}).get("humiliation_mode", False)
            and getattr(self, "bot", None) is not None
            and not getattr(self, "_hint_used_this_turn", False)
        )

        # Если какие-то звёзды (*) были забраны с поля, но так и остались в лотке — возвращаем их на места
        unused_stars = self._get_unused_taken_star_positions()
        if unused_stars:
            for star_pos in unused_stars:
                self.reset_taken_stars(star_pos)
            self.update_action_states()

        placed_widgets = self.get_placed_tiles()
        if not placed_widgets:
            if not confirm_move or ask_confirm(self, "Пропуск хода", "Действительно хотите пропустить ход?"):
                # То, что должно произойти ПОСЛЕ проверки режима унижения при пропуске хода:
                def _finish_player_pass():
                    self._hint_used_this_turn = False
                    self.record_history("Игрок", "Пропуск хода", score=None)
                    self.highlight_bot_move([])
                    if self._register_non_word_turn():
                        return
                    self.set_bot_thinking(True)
                    QTimer.singleShot(150, self.make_bot_turn)

                if humiliation_on:
                    self._check_humiliation_move(0, on_done=_finish_player_pass)
                else:
                    _finish_player_pass()
            return

        placed_data = [(r, c, tile.letter, tile.points) for r, c, tile in placed_widgets]
        ok, msg, score, formed_words = self.engine.validate_and_score_move(placed_data)
        if not ok:
            unknown = getattr(self.engine, "last_unknown_words", [])
            if unknown:
                words_fmt = ", ".join(f"«{w.upper()}»" for w in unknown)
                q_text = (
                    f"В словаре нет слова: {words_fmt}.\n\nДобавить в личный словарь и сделать ход?"
                    if len(unknown) == 1
                    else f"В словаре нет слов: {words_fmt}.\n\nДобавить их в личный словарь и сделать ход?"
                )
                if ask_confirm(self, "Неизвестное слово", q_text):
                    for w in unknown:
                        self.engine.add_user_word(w)
                        if getattr(self, "bot", None) is not None:
                            self.bot.add_word_live(w)
                    ok, msg, score, formed_words = self.engine.validate_and_score_move(placed_data)
                    self.update_action_states()
            if not ok:
                show_message(self, "Неверный ход", msg, QMessageBox.Warning)
                return

        word_scores = getattr(self.engine, "last_word_scores", [])
        if word_scores:
            parts = [f"{w.upper()} [+{pts}]" for w, pts in word_scores]
            if getattr(self.engine, "last_bingo_bonus", 0) > 0:
                parts.append(f"Бонус: +{self.engine.last_bingo_bonus}")
            words_str = ", ".join(parts)
        else:
            words_str = ", ".join(w.upper() for w in formed_words)

        if confirm_move:
            if not ask_confirm(self, "Подтверждение хода", f"Сделать ход: {words_str} (+{score})?"):
                return

        # То, что должно произойти ПОСЛЕ проверки режима унижения при обычном ходе:
        def _finish_player_move():
            self._hint_used_this_turn = False
            self.highlight_bot_move([])
            self.engine.apply_move(placed_data, score, formed_words, is_bot=False)
            stars_used = sum(1 for _, _, tile in placed_widgets if tile.is_blank)
            if stars_used:
                self.stats.record_star_placed("player", stars_used)
            self.score_board.set_scores(self.engine.player_score, self.engine.bot_score)
            self.record_history("Игрок", words_str, score=score, words=formed_words)

            for cell in self.cells.values():
                cell.was_star_cell = False

            for r, c, tile in placed_widgets:
                tile.locked = True
                tile.star_board_pos = None
                tile.render_tile()
                self.cells[(r, c)].locked = True

            self.refill_rack()
            self.update_action_states()
            self.consecutive_passes = 0
            if self.engine.bag.remaining == 0 and self._player_rack_empty():
                self.final_turn_pending = True

            self.set_bot_thinking(True)
            QTimer.singleShot(150, self.make_bot_turn)

        if humiliation_on:
            self._check_humiliation_move(score, on_done=_finish_player_move)
        else:
            _finish_player_move()

    def make_bot_turn(self):
        if self.bot is None:
            QTimer.singleShot(100, self.make_bot_turn)
            return

        if getattr(self, "_bot_worker", None) is not None and self._bot_worker.isRunning():
            return

        self.stats.record_turn_start_hand("bot", [ch for ch, _ in self.engine.bot_rack])
        self.set_bot_thinking(True)

        self._bot_worker = BotMoveWorker(self._find_bot_move_with_stars, parent=self)
        self._bot_worker.finished_move.connect(self._on_bot_move_ready)
        self._bot_worker.finished.connect(self._bot_worker.deleteLater)
        self._bot_worker.start()

    def _on_bot_move_ready(self, result):
        self._bot_worker = None
        if getattr(self, "game_over", False):
            self.set_bot_thinking(False)
            return

        try:
            # --- Блок стратегического обмена при наличии Ъ ---
            has_hard_in_rack = any(ch == "Ъ" for ch, _ in self.engine.bot_rack)
            used_hard_in_move = (
                result is not None
                and any(self.engine.bot_rack[idx][0] == "Ъ" for idx in result[3])
            )
            max_passes = getattr(self, "max_consecutive_passes", 2)
            cur_passes = getattr(self, "consecutive_passes", 0)
            can_safely_swap = (
                self.engine.bag.remaining >= 7
                and not getattr(self, "final_turn_pending", False)
                and cur_passes < max_passes - 1
            )

            if has_hard_in_rack and not used_hard_in_move and can_safely_swap:
                if result is None or result[1] < 10:
                    swap_indices = self._select_bot_swap_indices(self.engine.bot_rack)
                    if swap_indices:
                        to_swap = [self.engine.bot_rack[i] for i in swap_indices]
                        for i in sorted(swap_indices, reverse=True):
                            self.engine.bot_rack.pop(i)
                        drawn = self.engine.bag.swap(to_swap)
                        self.engine.bot_rack.extend(drawn)

                        self.stats.record_swap("bot")
                        self.stats.record_drawn("bot", drawn)
                        self.bag_badge.set_count(self.engine.bag.remaining)
                        self.highlight_bot_move([])
                        self.set_bot_thinking(False)
                        self.record_history("Бот", f"Обмен букв ({len(to_swap)} шт.)", score=None)
                        if self._register_non_word_turn():
                            return
                        phrase = self._plural_ru(len(to_swap), "неудобную букву", "неудобные буквы", "неудобных букв")
                        show_toast(self, f"Робот поменял {phrase}.")
                        return

            if result is None:
                self.highlight_bot_move([])
                self.set_bot_thinking(False)

                if getattr(self, "final_turn_pending", False):
                    self.record_history("Бот", "Пропуск хода", score=None)
                    self.finish_game("У вас закончились фишки, робот завершил ответный ход.")
                    return

                if self.engine.bag.remaining >= 7:
                    swap_cnt = len(self.engine.bot_rack)
                    self.engine.bot_rack = self.engine.bag.swap(self.engine.bot_rack)
                    self.stats.record_swap("bot")
                    self.stats.record_drawn("bot", self.engine.bot_rack)
                    self.bag_badge.set_count(self.engine.bag.remaining)
                    self.record_history("Бот", f"Обмен букв ({swap_cnt} шт.)", score=None)
                    if self._register_non_word_turn():
                        return
                    show_toast(self, "Робот не нашёл подходящего слова и поменял буквы.")
                else:
                    self.record_history("Бот", "Пропуск хода", score=None)
                    if self._register_non_word_turn():
                        return
                    show_toast(self, "Робот пропускает ход.")
                return

            placed, score, words, used_indices, star_coords = result
            self.engine.apply_move(placed, score, words, is_bot=True)
            self.score_board.set_scores(self.engine.player_score, self.engine.bot_score)

            word_scores = getattr(self.engine, "last_word_scores", [])
            bingo_bonus = getattr(self.engine, "last_bingo_bonus", 0)
            if word_scores:
                parts = [f"{w.upper()} [+{pts}]" for w, pts in word_scores]
                if bingo_bonus > 0:
                    parts.append(f"Бонус: +{bingo_bonus}")
                words_str = ", ".join(parts)
            else:
                words_str = ", ".join(w.upper() for w in words)
            self.record_history("Бот", words_str, score=score, words=words)

            star_coords_set = set(star_coords)
            new_only_placed = [item for item in placed if (item[0], item[1]) not in star_coords_set]

            all_used_chars = Counter(self.engine.bot_rack[idx][0] for idx in used_indices)
            all_used_chars["*"] += len(star_coords_set)
            for r, c, ch, pts in placed:
                if (r, c) in star_coords_set:
                    all_used_chars[ch] -= 1

            blank_slots = all_used_chars["*"]
            avail_letters = {k: v for k, v in all_used_chars.items() if k != "*"}

            tile_sz = self.board_widget.cell_size - 1
            bot_stars_placed = 0
            for r, c, ch, pts in placed:
                cell = self.cells[(r, c)]
                if (r, c) in star_coords_set:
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
                    bot_stars_placed += 1
                tile.locked = True
                tile.render_tile()
                cell.locked = True
                self.place_tile_into_slot(tile, cell, "board", (r, c))

            if bot_stars_placed:
                self.stats.record_star_placed("bot", bot_stars_placed)

            self.highlight_bot_move([(r, c) for r, c, _, _ in new_only_placed])

            for idx in sorted(used_indices, reverse=True):
                self.engine.bot_rack.pop(idx)
            need = 7 - len(self.engine.bot_rack)
            if need > 0:
                drawn_for_bot = self.engine.bag.draw(need)
                self.stats.record_drawn("bot", drawn_for_bot)
                self.engine.bot_rack.extend(drawn_for_bot)

            self.bag_badge.set_count(self.engine.bag.remaining)
            self.consecutive_passes = 0

            if getattr(self, "final_turn_pending", False):
                self.finish_game("У вас закончились фишки, робот сделал последний ответный ход.")
            elif self.engine.bag.remaining == 0 and len(self.engine.bot_rack) == 0:
                self.finish_game("У робота закончились фишки в конце раунда.")
            else:
                show_toast(self, f"Ход компьютера: +{score}")
        finally:
            self.set_bot_thinking(False)
            if not getattr(self, "game_over", False):
                self.stats.record_turn_start_hand("player", self._get_player_rack_letters())
