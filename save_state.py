# -*- coding: UTF-8 -*-
import json
import os
from datetime import datetime
from PyQt5.QtWidgets import QFileDialog, QMessageBox
from widgets import TileWidget
from dialogs import show_message

SAVE_FORMAT_VERSION = 1


def _serialize_tile(tile: TileWidget) -> dict:
    return {
        "letter": tile.letter,
        "points": tile.points,
        "is_blank": bool(tile.is_blank),
        "locked": bool(getattr(tile, "locked", False)),
        "tile_style": getattr(tile, "tile_style", None),
        "last_rack_pos": getattr(tile, "last_rack_pos", None),
        "star_board_pos": list(tile.star_board_pos) if getattr(tile, "star_board_pos", None) is not None else None,
    }


def _restore_tile(data: dict, source_type: str, source_pos, tile_sz: int, win) -> TileWidget:
    is_blank = bool(data.get("is_blank", False))
    letter = str(data["letter"])
    points = int(data["points"])

    # TileWidget сам ставит is_blank=True, если передать letter="*"
    init_letter = "*" if (is_blank and letter == "*") else letter
    tile = TileWidget(init_letter, points, source_type, source_pos, size=tile_sz)
    tile.is_blank = is_blank
    tile.letter = letter
    tile.points = points
    tile.locked = bool(data.get("locked", False))
    if data.get("tile_style") is not None:
        tile.tile_style = data["tile_style"]
    tile.last_rack_pos = data.get("last_rack_pos")
    star_pos = data.get("star_board_pos")
    tile.star_board_pos = tuple(star_pos) if isinstance(star_pos, list) and len(star_pos) == 2 else None
    tile.on_swap_click = win.on_tile_swap_clicked
    tile.render_tile()
    return tile


def build_game_snapshot(win) -> dict:
    """Собирает полный снимок текущего состояния партии."""
    if getattr(win, "swap_mode", False):
        win.exit_swap_mode()

    board_cells = []
    for (r, c), cell in sorted(win.cells.items()):
        has_tile = cell.tile is not None
        was_star = bool(getattr(cell, "was_star_cell", False))
        if not has_tile and not was_star and not cell.locked:
            continue
        board_cells.append({
            "r": r,
            "c": c,
            "locked": bool(cell.locked),
            "was_star_cell": was_star,
            "tile": _serialize_tile(cell.tile) if has_tile else None,
        })

    rack_slots = []
    for i, slot in enumerate(win.rack_slots):
        rack_slots.append(_serialize_tile(slot.tile) if slot.tile is not None else None)

    engine_board = [
        {"r": r, "c": c, "letter": ltr, "points": pts}
        for (r, c), (ltr, pts) in sorted(win.engine.board.items())
    ]

    return {
        "version": SAVE_FORMAT_VERSION,
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "engine": {
            "board": engine_board,
            "bag_tiles": [[ltr, pts] for ltr, pts in win.engine.bag.tiles],
            "bot_rack": [[ltr, pts] for ltr, pts in win.engine.bot_rack],
            "used_words": sorted(win.engine.used_words),
            "player_score": int(win.engine.player_score),
            "bot_score": int(win.engine.bot_score),
        },
        "ui": {
            "board_cells": board_cells,
            "rack_slots": rack_slots,
            "move_history": list(getattr(win, "move_history", [])),
            "turn_counter": int(getattr(win, "turn_counter", 0)),
            "game_over": bool(getattr(win, "game_over", False)),
            "final_turn_pending": bool(getattr(win, "final_turn_pending", False)),
            "consecutive_passes": int(getattr(win, "consecutive_passes", 0)),
            "max_consecutive_passes": int(getattr(win, "max_consecutive_passes", 4)),
        },
        "stats": {
            "current_game": win.stats.current_game,
            "game_committed": bool(getattr(win.stats, "_game_committed", False)),
        },
    }


def apply_game_snapshot(win, data: dict):
    """Восстанавливает состояние партии из словаря снимка."""
    if not isinstance(data, dict) or "engine" not in data or "ui" not in data:
        raise ValueError("Некорректный формат файла сохранения.")

    if getattr(win, "swap_mode", False):
        win.exit_swap_mode()

    win._hint_used_this_turn = False
    win.classic_task_mode = False
    # 1. Очистка доски и слотов игрока
    for cell in win.cells.values():
        if cell.tile is not None:
            cell.tile.hide()
            cell.tile.deleteLater()
            cell.tile = None
        cell.locked = False
        cell.was_star_cell = False

    for slot in win.rack_slots:
        if slot.tile is not None:
            slot.tile.hide()
            slot.tile.deleteLater()
            slot.tile = None

    # 2. Восстановление движка
    eng = data["engine"]
    win.engine.board = {
        (int(item["r"]), int(item["c"])): (str(item["letter"]), int(item["points"]))
        for item in eng.get("board", [])
    }
    win.engine.bag.tiles = [(str(ltr), int(pts)) for ltr, pts in eng.get("bag_tiles", [])]
    win.engine.bot_rack = [(str(ltr), int(pts)) for ltr, pts in eng.get("bot_rack", [])]
    win.engine.used_words = set(str(w) for w in eng.get("used_words", []))
    win.engine.player_score = int(eng.get("player_score", 0))
    win.engine.bot_score = int(eng.get("bot_score", 0))

    # 3. Восстановление UI и флагов партии
    ui = data["ui"]
    tile_sz = win.board_widget.cell_size - 1

    for item in ui.get("board_cells", []):
        r, c = int(item["r"]), int(item["c"])
        cell = win.cells.get((r, c))
        if cell is None:
            continue
        cell.locked = bool(item.get("locked", False))
        cell.was_star_cell = bool(item.get("was_star_cell", False))
        t_data = item.get("tile")
        if isinstance(t_data, dict):
            tile = _restore_tile(t_data, "board", (r, c), tile_sz, win)
            win.place_tile_into_slot(tile, cell, "board", (r, c))

    for i, t_data in enumerate(ui.get("rack_slots", [])):
        if i >= len(win.rack_slots) or not isinstance(t_data, dict):
            continue
        tile = _restore_tile(t_data, "rack", i, tile_sz, win)
        win.place_tile_into_slot(tile, win.rack_slots[i], "rack", i)

    win.move_history = list(ui.get("move_history", []))
    win.turn_counter = int(ui.get("turn_counter", 0))
    win.game_over = bool(ui.get("game_over", False))
    win.final_turn_pending = bool(ui.get("final_turn_pending", False))
    win.consecutive_passes = int(ui.get("consecutive_passes", 0))
    win.max_consecutive_passes = int(ui.get("max_consecutive_passes", 4))

    # 4. Восстановление статистики текущей партии
    win.stats.reset_game()
    st = data.get("stats", {})
    cur = st.get("current_game")
    if isinstance(cur, dict):
        for side in ("player", "bot"):
            if isinstance(cur.get(side), dict):
                win.stats.current_game[side].update(cur[side])
    win.stats._game_committed = bool(st.get("game_committed", False))

    # 5. Обновление индикаторов
    win.score_board.set_scores(win.engine.player_score, win.engine.bot_score)
    win.bag_badge.set_count(win.engine.bag.remaining)
    if hasattr(win, "btn_flag"):
        win.btn_flag.setToolTip("Новая игра" if win.game_over else "Сдаться")
    win.update_action_states()


def save_game_dialog(win):
    """Открывает диалог сохранения партии в JSON-файл."""
    default_dir = getattr(win, "_last_save_dir", os.path.expanduser("~"))
    default_name = f"erudit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    path, _ = QFileDialog.getSaveFileName(
        win,
        "Сохранить состояние партии",
        os.path.join(default_dir, default_name),
        "Файлы сохранения Эрудит (*.json);;Все файлы (*)",
    )
    if not path:
        return
    if not path.lower().endswith(".json"):
        path += ".json"

    win._last_save_dir = os.path.dirname(path)
    try:
        snapshot = build_game_snapshot(win)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        show_message(win, "Ошибка сохранения", f"Не удалось сохранить файл:\n{exc}", QMessageBox.Critical)


def load_game_dialog(win):
    """Открывает диалог загрузки партии из JSON-файла."""
    default_dir = getattr(win, "_last_save_dir", os.path.expanduser("~"))
    path, _ = QFileDialog.getOpenFileName(
        win,
        "Загрузить состояние партии",
        default_dir,
        "Файлы сохранения Эрудит (*.json);;Все файлы (*)",
    )
    if not path:
        return

    win._last_save_dir = os.path.dirname(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        apply_game_snapshot(win, data)
    except Exception as exc:
        show_message(win, "Ошибка загрузки", f"Не удалось загрузить файл:\n{exc}", QMessageBox.Critical)
