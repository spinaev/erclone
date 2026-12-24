import os
import sys
import json
from PyQt5.QtGui import QPixmap, QImage, QColor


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

def cut_px(sheet: QPixmap, x: int, y: int, w: int, h: int, clear_white=True, trim=True) -> QPixmap:
    sub = sheet.copy(x, y, w, h)
    img = sub.toImage().convertToFormat(QImage.Format_ARGB32)

    if clear_white:
        for py in range(img.height()):
            for px in range(img.width()):
                c = QColor(img.pixel(px, py))
                lum = (c.red() + c.green() + c.blue()) // 3
                if c.red() > 220 and c.green() > 220 and c.blue() > 220:
                    alpha = max(0, min(255, (255 - lum) * 7))
                    img.setPixelColor(px, py, QColor(c.red(), c.green(), c.blue(), alpha))

    if trim:
        min_x, min_y = img.width(), img.height()
        max_x, max_y = 0, 0
        for py in range(img.height()):
            for px in range(img.width()):
                if QColor(img.pixel(px, py)).alpha() > 80:
                    if px < min_x: min_x = px
                    if py < min_y: min_y = py
                    if px > max_x: max_x = px
                    if py > max_y: max_y = py
        if max_x >= min_x and max_y >= min_y:
            img = img.copy(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)

    return QPixmap.fromImage(img)

class SpriteAtlas:
    def __init__(self):
        self.sprites = {}
        self.board_full = None
        self.rack_vert = None
        self.sidebar_bg = None
        self.center_bg = None

        board_path = resource_path("data/board_sheet.png")
        if os.path.exists(board_path):
            b = QPixmap(board_path)
            self.board_full = b.copy(44, 44, 677, 677)
            # Вертикальная плашка справа
            self.rack_vert = cut_px(b, 881, 37, 94, 687, True)

        sprites_path = resource_path("data/sprites.png")
        if os.path.exists(sprites_path):
            s = QPixmap(sprites_path)

            # Текстура деревянной фишки (верхний ряд, размер плашек 110x110)
            self.sprites["tile_wood"] = cut_px(s, 107, 0, 103, 103, False)
            self.sprites["tile_locked"] = cut_px(s, 318, 0, 103, 103, False)
            self.sprites["tile_used"] = cut_px(s, 529, 0, 103, 103, False)
            self.sprites["tile_bot"] = cut_px(s, 951, 0, 103, 103, False)
            self.sprites["tile_swap"] = cut_px(s, 740, 0, 103, 103, False)

            # Иконки (2-й ряд)
            self.sprites["hourglass"] = cut_px(s, 140, 128, 60, 102, False)
            self.sprites["hint_on"] = cut_px(s, 236, 124, 96, 106, False)
            self.sprites["search_on"] = cut_px(s, 464, 120, 98, 104, False)
            self.sprites["check_dark"] = cut_px(s, 764, 134, 84, 90, False)
            self.sprites["check_green"] = cut_px(s, 868, 134, 84, 90, False)

            # Круглые кнопки (справа)
            self.sprites["btn_round_pressed"] = cut_px(s, 884, 222, 132, 128, False)
            self.sprites["btn_round"] = cut_px(s, 884, 354, 132, 128, False)

            # Нижний ряд: табло счёта, мешок, флаг
            self.sprites["score_vs_bot"] = cut_px(s, 4, 788, 122, 114, False)
            self.sprites["flag_white"] = cut_px(s, 892, 788, 98, 116, False)
            self.sprites["bag_red_open"] = cut_px(s, 530, 788, 118, 110, False, False)
            self.sprites["bag_red"] = cut_px(s, 408, 788, 118, 110, False, False)

            bag_img = self.sprites["bag_red"].toImage().convertToFormat(QImage.Format_ARGB32)
            for py in range(bag_img.height()):
                for px in range(bag_img.width()):
                    c = bag_img.pixelColor(px, py)
                    if c.alpha() > 0:
                        bag_img.setPixelColor(
                            px,
                            py,
                            QColor(
                                int(c.red() * 0.45),
                                int(c.green() * 0.45),
                                int(c.blue() * 0.45),
                                c.alpha(),
                            ),
                        )
            self.sprites["bag_grey"] = QPixmap.fromImage(bag_img)

        bg_path = resource_path("data/bg.png")
        if os.path.exists(bg_path):
            bg_sheet = QPixmap(bg_path)
            # Вертикальная деревянная панель с круглым гнездом внизу
            self.sidebar_bg = bg_sheet.copy(890, 0, 134, 800)

        list_bg_path = resource_path("data/list_bg.png")
        if os.path.exists(list_bg_path):
            self.center_bg = QPixmap(list_bg_path)

        settings_path = resource_path("data/settings.png")
        if os.path.exists(settings_path):
            self.sprites["settings"] = QPixmap(settings_path)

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

def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    path = get_settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data.update({k: bool(loaded[k]) for k in DEFAULT_SETTINGS if k in loaded})
        except Exception:
            pass
    return data

def save_settings(settings: dict) -> None:
    data = dict(DEFAULT_SETTINGS)
    data.update({k: bool(settings[k]) for k in DEFAULT_SETTINGS if k in settings})
    path = get_settings_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
