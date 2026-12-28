# -*- coding: UTF-8 -*-
import os
import sys
import json
from PyQt5.QtGui import QPixmap, QImage, QColor, QPainter


BONUS_MAP = {
    (0, 0): "3W", (0, 3): "2L", (0, 7): "3W", (0, 11): "2L", (0, 14): "3W",
    (1, 1): "2W", (1, 5): "3L", (1, 9): "3L", (1, 13): "2W",
    (2, 2): "2W", (2, 6): "2L", (2, 8): "2L", (2, 12): "2W",
    (3, 0): "2L", (3, 3): "2W", (3, 7): "2L", (3, 11): "2W", (3, 14): "2L",
    (4, 4): "2W", (4, 10): "2W",
    (5, 1): "3L", (5, 5): "3L", (5, 9): "3L", (5, 13): "3L",
    (6, 2): "2L", (6, 6): "2L", (6, 8): "2L", (6, 12): "2L",
    (7, 0): "3W", (7, 3): "2L", (7, 7): "ST", (7, 11): "2L", (7, 14): "3W",
    (8, 2): "2L", (8, 6): "2L", (8, 8): "2L", (8, 12): "2L",
    (9, 1): "3L", (9, 5): "3L", (9, 9): "3L", (9, 13): "3L",
    (10, 4): "2W", (10, 10): "2W",
    (11, 0): "2L", (11, 3): "2W", (11, 7): "2L", (11, 11): "2W", (11, 14): "2L",
    (12, 2): "2W", (12, 6): "2L", (12, 8): "2L", (12, 12): "2W",
    (13, 1): "2W", (13, 5): "3L", (13, 9): "3L", (13, 13): "2W",
    (14, 0): "3W", (14, 3): "2L", (14, 7): "3W", (14, 11): "2L", (14, 14): "3W",
}

def resource_path(rel_path: str) -> str:
    """Возвращает абсолютный путь к ресурсу рядом с config.py (или внутри PyInstaller bundle)."""
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, rel_path)

def _load_pixmap(p_path, region=None):
    full_path = resource_path(p_path)
    if os.path.exists(full_path):
        if region:
            return QPixmap(full_path).copy(*region)
        return QPixmap(full_path)
    return None

class SpriteAtlas:
    def __init__(self):
        self.sprites = {}
        self.board_full = None
        self.rack_vert = None
        self.sidebar_bg = _load_pixmap("data/bg.png", (890, 0, 134, 800))
        self.center_bg = _load_pixmap("data/list_bg.png")
        self.sprites["settings"] = _load_pixmap("data/settings.png")

        board_path = resource_path("data/board_sheet.png")
        if os.path.exists(board_path):
            b = QPixmap(board_path)
            self.board_full = b.copy(44, 44, 677, 677)
            self.rack_vert = b.copy(881, 37, 94, 687)

        sprites_path = resource_path("data/sprites.png")
        if os.path.exists(sprites_path):
            s = QPixmap(sprites_path)

            rects = {
                # Текстура деревянной фишки
                "tile_wood": (107, 0, 103, 103),
                "tile_locked": (318, 0, 103, 103),
                "tile_used": (529, 0, 103, 103),
                "tile_bot": (951, 0, 103, 103),
                "tile_swap": (740, 0, 103, 103),
                # Иконки (2-й ряд)
                "hourglass": (140, 128, 60, 102),
                "hint_on": (236, 124, 96, 106),
                "search_on": (464, 120, 98, 104),
                "check_dark": (764, 134, 84, 90),
                "check_green": (868, 134, 84, 90),
                # Круглые кнопки (справа)
                "btn_round_pressed": (884, 222, 132, 128),
                "btn_round": (884, 354, 132, 128),
                # Нижний ряд: табло счёта, мешок, флаг
                "score_vs_bot": (4, 788, 122, 114),
                "flag_white": (892, 788, 98, 116),
                "bag_red_open": (530, 788, 118, 110),
                "bag_red": (408, 788, 118, 110),
            }

            for name, rect in rects.items():
                self.sprites[name] = s.copy(*rect)

            bag_grey = self.sprites["bag_red"].copy()
            painter = QPainter(bag_grey)
            painter.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            painter.fillRect(bag_grey.rect(), QColor(0, 0, 0, int(255 * 0.45)))
            painter.end()
            self.sprites["bag_grey"] = bag_grey

ATLAS = None

def init_atlas():
    global ATLAS
    ATLAS = SpriteAtlas()
    return ATLAS

import json

DEFAULT_SETTINGS = {
    "confirm_move": True,
    "humiliation_mode": False,
}

def get_settings_path() -> str:
    cfg_dir = os.path.expanduser("~/.local/share/erclone")
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "settings.json")

DEFAULT_SETTINGS = {
    "confirm_move": True,
    "humiliation_mode": False,
}

def _sanitize_geometry(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    try:
        x = int(raw["x"])
        y = int(raw["y"])
        w = int(raw["w"])
        h = int(raw["h"])
        maximized = bool(raw.get("maximized", False))
        if w < 620 or h < 460:
            return None
        return {"x": x, "y": y, "w": w, "h": h, "maximized": maximized}
    except (KeyError, TypeError, ValueError):
        return None

def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    path = get_settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data.update({k: bool(loaded[k]) for k in DEFAULT_SETTINGS if k in loaded})
                geom = _sanitize_geometry(loaded.get("window_geometry"))
                if geom is not None:
                    data["window_geometry"] = geom
        except Exception:
            pass
    return data

def save_settings(settings: dict) -> None:
    data = dict(DEFAULT_SETTINGS)
    data.update({k: bool(settings[k]) for k in DEFAULT_SETTINGS if k in settings})
    geom = _sanitize_geometry(settings.get("window_geometry"))
    if geom is not None:
        data["window_geometry"] = geom
    path = get_settings_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
