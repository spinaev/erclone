# -*- coding: UTF-8 -*-
import sys
from collections import OrderedDict
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from engine import RUSSIAN_BAG
from dialogs import BlankLetterDialog, WordDescriptionsDialog
from widgets import TileWidget
from erdict import download_description, ErdictError


class BoardLogicMixin:
    """Миксин с логикой доски: размещение фишек, drag-and-drop, забор звёзд и подсветка хода бота."""

    MAX_DESC_CACHE = 200

    def _collect_player_turn_rack(self, context: str = "") -> tuple[list[tuple[str, int]], dict[tuple[int, int], tuple[str, int]]]:
        """Собирает исходный лоток игрока до текущего хода с учётом забранных с поля звёзд (*)."""
        player_rack = []
        restored_stars = {}

        def _tile_to_item(tile):
            ltr = "*" if tile.is_blank else tile.letter
            pts = 0 if tile.is_blank else tile.points
            return (ltr, pts)

        # 1. Фишки из слотов лотка
        for slot in self.rack_slots:
            t = slot.tile
            if t is None:
                continue
            star_pos = getattr(t, "star_board_pos", None)
            if star_pos is not None:
                orig_ltr = getattr(t, "star_orig_letter", None) or t.letter
                restored_stars[star_pos] = (orig_ltr, 0)
            else:
                player_rack.append(_tile_to_item(t))

        # 2. Новые фишки текущего хода на доске (собираем остаток player_rack и все перенесённые звёзды)
        for (r, c), cell in self.cells.items():
            t = cell.tile
            if t is None or (r, c) in self.engine.board:
                continue
            star_pos = getattr(t, "star_board_pos", None)
            if star_pos is not None:
                orig_ltr = getattr(t, "star_orig_letter", None) or t.letter
                restored_stars[star_pos] = (orig_ltr, 0)
            else:
                player_rack.append(_tile_to_item(t))

        # 3. Реальные фишки, положенные на старые места снятых с поля звёзд
        for star_pos in restored_stars:
            cell = self.cells.get(star_pos)
            if cell is not None and cell.tile is not None:
                player_rack.append((cell.tile.letter, cell.tile.points))

        if len(player_rack) > 7:
            self._log_rack_overflow(context, player_rack, restored_stars)

        return player_rack, restored_stars

    def _log_rack_overflow(self, context: str, player_rack: list, restored_stars: dict):
        """Пишет в stderr подробный дамп состояния лотка и поля при len(player_rack) > 7."""

        rack_dump = [
            (
                i,
                s.tile.letter,
                s.tile.points,
                s.tile.is_blank,
                getattr(s.tile, "star_board_pos", None),
            )
            for i, s in enumerate(self.rack_slots)
            if s.tile is not None
        ]
        unplaced_dump = [
            (
                (r, c),
                cell.tile.letter,
                cell.tile.points,
                cell.tile.is_blank,
                getattr(cell.tile, "star_board_pos", None),
            )
            for (r, c), cell in self.cells.items()
            if cell.tile is not None and (r, c) not in self.engine.board
        ]
        star_cells_dump = [
            (
                (r, c),
                cell.tile.letter if cell.tile else None,
                cell.tile.is_blank if cell.tile else None,
                getattr(cell, "was_star_cell", False),
                (r, c) in self.engine.board,
            )
            for (r, c), cell in self.cells.items()
            if getattr(cell, "was_star_cell", False)
            or (cell.tile is not None and cell.tile.is_blank)
        ]
        board_rows = [
            "".join(
                self.engine.board[(r, c)][0] if (r, c) in self.engine.board else "."
                for c in range(15)
            )
            for r in range(15)
        ]

        print(
            f"\n=== [WARN] {context or '_collect_player_turn_rack'}: len(player_rack) > 7 ===\n"
            f"player_rack ({len(player_rack)}): {player_rack}\n"
            f"restored_stars: {restored_stars}\n"
            f"rack_slots: {rack_dump}\n"
            f"unplaced_board_tiles: {unplaced_dump}\n"
            f"star_cells: {star_cells_dump}\n"
            f"bag_remaining: {self.engine.bag.remaining}, "
            f"turn: {len(self.move_history)}\n"
            "board:\n" + "\n".join(board_rows) + "\n"
            "=============================================================\n",
            file=sys.stderr,
        )

    def _get_word_description_cached(self, word: str) -> tuple[str, bool]:
        """Возвращает (текст, is_error) с LRU-кешем на 200 записей (включая отсутствующие слова)."""
        if not hasattr(self, "_desc_cache"):
            self._desc_cache = OrderedDict()

        key = word.strip().lower().replace("ё", "е")
        if key in self._desc_cache:
            self._desc_cache.move_to_end(key)
            return self._desc_cache[key]

        def _put_cache(val: tuple[str, bool]) -> tuple[str, bool]:
            self._desc_cache[key] = val
            self._desc_cache.move_to_end(key)
            if len(self._desc_cache) > self.MAX_DESC_CACHE:
                self._desc_cache.popitem(last=False)
            return val

        try:
            text = download_description(key).strip()
            if not text:
                return _put_cache(("отсутствует в словаре", True))
            return _put_cache((text, False))
        except ErdictError as exc:
            err_msg = str(exc)
            if "Ответ сервера: -2" in err_msg or err_msg.strip() == "-2":
                return _put_cache(("отсутствует в словаре", True))
            return err_msg, True

    def _get_words_through_cell(self, row: int, col: int) -> list[str]:
        """Находит горизонтальное и/или вертикальное слово на поле, проходящее через (row, col)."""
        def read_dir(dr: int, dc: int) -> str:
            r, c = row, col
            while (r - dr, c - dc) in self.cells and self.cells[(r - dr, c - dc)].tile is not None:
                r -= dr
                c -= dc
            letters = []
            while (r, c) in self.cells and self.cells[(r, c)].tile is not None:
                ch = self.cells[(r, c)].tile.letter
                if not ch or ch == "*":
                    return ""
                letters.append(ch)
                r += dr
                c += dc
            return "".join(letters) if len(letters) > 1 else ""

        words = []
        for dr, dc in ((0, 1), (1, 0)):
            w = read_dir(dr, dc)
            if w and w not in words:
                words.append(w)
        return words

    def on_board_tile_clicked(self, tile: TileWidget):
        """По клику на фишку на поле показывает толкования всех проходящих через неё слов."""
        if tile.source_type != "board" or not isinstance(tile.source_pos, tuple):
            return

        row, col = tile.source_pos
        words = self._get_words_through_cell(row, col)
        if not words:
            return

        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            items = []
            for w in words:
                desc, is_err = self._get_word_description_cached(w)
                items.append((w, desc, is_err))
        finally:
            QApplication.restoreOverrideCursor()

        dlg = WordDescriptionsDialog(
            items,
            is_user_word_fn=self.engine.is_valid_word,
            on_remove_word_fn=self._remove_word_from_user_dict,
            is_base_word_fn=self.engine.is_in_base_dict,
            parent=self,
        )
        dlg.exec_()

    def place_tile_into_slot(self, tile: TileWidget, target_widget, target_type: str, target_pos):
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
        tile.on_board_click = self.on_board_tile_clicked if target_type == "board" else None
        tile.show()
        target_widget.tile = tile

    def reset_taken_stars(self, orig_pos: tuple[int, int] | None = None):
        """Возвращает забранную с поля звезду (*) обратно на её место, а замещающую букву — в лоток.
        Если orig_pos is None, возвращает все забранные за текущий ход звёзды.
        """
        taken_stars = []
        for slot in self.rack_slots:
            t = slot.tile
            pos = getattr(t, "star_board_pos", None) if t else None
            if pos is not None and (orig_pos is None or pos == orig_pos):
                taken_stars.append((slot, t))
        for cell in self.cells.values():
            t = cell.tile
            pos = getattr(t, "star_board_pos", None) if (t and not cell.locked) else None
            if pos is not None and (orig_pos is None or pos == orig_pos):
                taken_stars.append((cell, t))

        for container, taken_star in taken_stars:
            container.tile = None
            pos = taken_star.star_board_pos
            orig_cell = self.cells[pos]

            sub_tile = orig_cell.tile
            if sub_tile and sub_tile is not taken_star:
                orig_cell.tile = None
                sub_tile.locked = False
                sub_tile.render_tile()
                target_idx = sub_tile.last_rack_pos
                if (
                    target_idx is None
                    or not (0 <= target_idx < len(self.rack_slots))
                    or self.rack_slots[target_idx].tile is not None
                ):
                    target_idx = next((i for i, s in enumerate(self.rack_slots) if s.tile is None), 0)
                self.place_tile_into_slot(sub_tile, self.rack_slots[target_idx], "rack", target_idx)

            taken_star.letter = taken_star.star_orig_letter
            taken_star.points = 0
            taken_star.locked = True
            taken_star.star_board_pos = None
            taken_star.render_tile()
            orig_cell.locked = True
            orig_cell.was_star_cell = False
            self.place_tile_into_slot(taken_star, orig_cell, "board", pos)

    def handle_tile_move(self, payload: str, destination):
        if self.swap_mode or getattr(self, "game_over", False):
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
                self.reset_taken_stars(src_pos)
                self.update_action_states()
                return

        # Возврат фишки с поля в любое место центральной зоны -> кладем на прежнее место в лотке
        if dst_type == "rack_auto":
            src_widget.tile = None
            target_idx = tile.last_rack_pos
            if (
                target_idx is None
                or not (0 <= target_idx < len(self.rack_slots))
                or self.rack_slots[target_idx].tile is not None
            ):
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
            if (
                existing_tile.is_blank
                and not tile.is_blank
                and not getattr(src_widget, "was_star_cell", False)
                and tile.letter == existing_tile.letter
            ):
                # Определяем целевой слот лотка для забираемой звезды
                if src_type == "rack":
                    target_slot = src_widget
                    target_idx = src_pos
                else:
                    target_idx = tile.last_rack_pos
                    if (
                        target_idx is None
                        or not (0 <= target_idx < len(self.rack_slots))
                        or self.rack_slots[target_idx].tile is not None
                    ):
                        target_idx = next(
                            (idx for idx, s in enumerate(self.rack_slots) if s.tile is None),
                            None,
                        )
                    if target_idx is None:
                        tile.show()
                        return
                    target_slot = self.rack_slots[target_idx]

                existing_tile.star_board_pos = dst_pos
                existing_tile.star_orig_letter = existing_tile.letter
                existing_tile.locked = False
                existing_tile.set_tile_style(None)
                existing_tile.letter = "*"
                existing_tile.points = 0
                existing_tile.render_tile()

                dst_widget.locked = True
                dst_widget.was_star_cell = True
                dst_widget.tile = None

                src_widget.tile = None
                if src_type == "board":
                    src_widget.locked = False

                tile.locked = True
                tile.render_tile()
                self.place_tile_into_slot(tile, dst_widget, "board", dst_pos)
                self.place_tile_into_slot(existing_tile, target_slot, "rack", target_idx)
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

    def get_placed_tiles(self):
        placed = []
        for (r, c), cell in self.cells.items():
            if cell.tile and not cell.locked:
                placed.append((r, c, cell.tile))
        return placed

    def recall_tiles(self):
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

    def highlight_bot_move(self, bot_placed_coords):
        """Подсвечивает новые буквы бота (tile_bot) и задействованные буквы слов (tile_used)."""
        bot_set = set(bot_placed_coords)
        used_set = set()

        for (r, c), cell in self.cells.items():
            if cell.tile and cell.locked:
                cell.tile.set_tile_style(None)

        if not bot_set:
            return

        for r, c in bot_set:
            has_horiz = (c > 0 and self.cells[(r, c - 1)].tile is not None) or (
                c < 14 and self.cells[(r, c + 1)].tile is not None
            )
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

            has_vert = (r > 0 and self.cells[(r - 1, c)].tile is not None) or (
                r < 14 and self.cells[(r + 1, c)].tile is not None
            )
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

        for r, c in bot_set:
            tile = self.cells[(r, c)].tile
            if tile:
                tile.set_tile_style("bot")

        for r, c in used_set:
            tile = self.cells[(r, c)].tile
            if tile:
                tile.set_tile_style("used")

    def _find_move_with_stars(
        self,
        rack: list[tuple[str, int]],
        restored_stars: dict[tuple[int, int], tuple[str, int]] | None = None,
        prefer_dump_hard: bool = False,
        hard_dump_bonus: int = 6,
    ):
        """Проверяет, можно ли забрать звёзды (*) с поля для заданного лотка, и ищет лучший ход."""
        restored_stars = restored_stars or {}
        orig_restored = {}
        for pos, star_val in restored_stars.items():
            if pos in self.engine.board:
                orig_restored[pos] = self.engine.board[pos]
                self.engine.board[pos] = star_val

        try:
            board_stars = []
            for (r, c), cell in self.cells.items():
                if (r, c) in restored_stars:
                    board_stars.append((r, c, restored_stars[(r, c)][0]))
                elif cell.tile is not None and cell.locked and cell.tile.is_blank:
                    board_stars.append((r, c, cell.tile.letter))

            available_rack = list(enumerate(rack))
            taken_stars = []

            for r, c, star_ltr in board_stars:
                for i, (orig_idx, (ch, pts)) in enumerate(available_rack):
                    if ch == star_ltr:
                        taken_stars.append((r, c, ch, pts, orig_idx))
                        available_rack.pop(i)
                        break

            if taken_stars:
                virtual_rack = [tile for _, tile in available_rack] + [("*", 0)] * len(taken_stars)
                orig_board_entries = {(r, c): self.engine.board[(r, c)] for r, c, _, _, _ in taken_stars}
                for r, c, ch, pts, _ in taken_stars:
                    self.engine.board[(r, c)] = (ch, pts)

                try:
                    res = self.bot.find_best_move(
                        virtual_rack,
                        prefer_dump_hard=prefer_dump_hard,
                        hard_dump_bonus=hard_dump_bonus,
                    )
                finally:
                    for pos, old_val in orig_board_entries.items():
                        self.engine.board[pos] = old_val

                if res is not None:
                    placed, score, words, virt_used = res
                    rem_len = len(available_rack)
                    used_star_indices = [idx for idx in virt_used if idx >= rem_len]
                    if len(used_star_indices) == len(taken_stars):
                        real_used_indices = [available_rack[idx][0] for idx in virt_used if idx < rem_len]
                        real_used_indices.extend(orig_idx for _, _, _, _, orig_idx in taken_stars)

                        star_replacements = [(r, c, ch, pts) for r, c, ch, pts, _ in taken_stars]
                        full_placed = star_replacements + placed
                        star_coords = [(r, c) for r, c, _, _, _ in taken_stars]
                        return full_placed, score, words, real_used_indices, star_coords

            res = self.bot.find_best_move(
                rack,
                prefer_dump_hard=prefer_dump_hard,
                hard_dump_bonus=hard_dump_bonus,
            )
            if res is None:
                return None
            placed, score, words, used_indices = res
            return placed, score, words, used_indices, []
        finally:
            for pos, old_val in orig_restored.items():
                self.engine.board[pos] = old_val

    def _find_bot_move_with_stars(self):
        """Проверяет, можно ли забрать звёзды (*) с поля, и ищет ход бота с их использованием."""
        bonus = 10 if self.engine.bag.remaining <= 10 else 6
        return self._find_move_with_stars(
            self.engine.bot_rack,
            prefer_dump_hard=True,
            hard_dump_bonus=bonus,
        )

    def _remove_word_from_user_dict(self, word: str):
        self.engine.remove_user_word(word)
        if getattr(self, "bot", None) is not None:
            self.bot.clear_cache()
        self.update_action_states()
