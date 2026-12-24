import json
import os
from collections import Counter
from typing import Iterable, Tuple

from engine import get_user_dict_dir

VOWELS = frozenset("АЕЁИОУЫЭЮЯ")
ALPHABET_ORDER = [
    "А", "Б", "В", "Г", "Д", "Е", "Ж", "З", "И", "Й", "К",
    "Л", "М", "Н", "О", "П", "Р", "С", "Т", "У", "Ф", "Х",
    "Ц", "Ч", "Ш", "Щ", "Ъ", "Ы", "Ь", "Э", "Ю", "Я", "*",
]


def _empty_side_stats() -> dict:
    return {
        "drawn_tiles": {},
        "stars_placed": 0,
        "all_vowels_hands": 0,
        "all_consonants_hands": 0,
        "swaps_count": 0,
    }


def _empty_all_time() -> dict:
    return {
        "games_played": 0,
        "player_wins": 0,
        "bot_wins": 0,
        "draws": 0,
        "player": _empty_side_stats(),
        "bot": _empty_side_stats(),
    }


def _classify_hand(letters: Iterable[str]) -> str | None:
    """Возвращает 'vowels', 'consonants' или None. Звёздочка '*' не считается."""
    chars = list(letters)
    if not chars or "*" in chars:
        return None
    if all(ch in VOWELS for ch in chars):
        return "vowels"
    if all(ch not in VOWELS for ch in chars):
        return "consonants"
    return None


class GameStats:
    """Сбор статистики за текущую партию и накопление общей статистики в stats.json."""

    def __init__(self):
        self.stats_path = os.path.join(get_user_dict_dir(), "stats.json")
        self.all_time = self._load_all_time()
        self.current_game = {
            "player": _empty_side_stats(),
            "bot": _empty_side_stats(),
        }
        self._game_committed = False

    def _load_all_time(self) -> dict:
        data = _empty_all_time()
        if not os.path.exists(self.stats_path):
            return data
        try:
            with open(self.stats_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                return data
            for k in ("games_played", "player_wins", "bot_wins", "draws"):
                if isinstance(raw.get(k), int):
                    data[k] = raw[k]
            for side in ("player", "bot"):
                raw_side = raw.get(side)
                if isinstance(raw_side, dict):
                    if isinstance(raw_side.get("drawn_tiles"), dict):
                        data[side]["drawn_tiles"] = {
                            str(ch): int(cnt)
                            for ch, cnt in raw_side["drawn_tiles"].items()
                            if isinstance(cnt, int)
                        }
                    for field in ("stars_placed", "all_vowels_hands", "all_consonants_hands", "swaps_count"):
                        if isinstance(raw_side.get(field), int):
                            data[side][field] = raw_side[field]
        except (OSError, ValueError, TypeError):
            pass
        return data

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.stats_path), exist_ok=True)
            tmp_path = self.stats_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self.all_time, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.stats_path)
        except OSError:
            pass

    def reset_game(self):
        self.current_game = {
            "player": _empty_side_stats(),
            "bot": _empty_side_stats(),
        }
        self._game_committed = False

    def record_drawn(self, side: str, tiles: Iterable[Tuple[str, int]]):
        """Учитывает фишки (letter, points), выпавшие из мешка игроку ('player') или боту ('bot')."""
        drawn_map = self.current_game[side]["drawn_tiles"]
        for ch, _ in tiles:
            drawn_map[ch] = drawn_map.get(ch, 0) + 1

    def record_star_placed(self, side: str, count: int = 1):
        if count > 0:
            self.current_game[side]["stars_placed"] += count

    def record_turn_start_hand(self, side: str, letters: Iterable[str]):
        """Проверяет руку в начале хода: все гласные или все согласные (без '*')."""
        kind = _classify_hand(letters)
        if kind == "vowels":
            self.current_game[side]["all_vowels_hands"] += 1
        elif kind == "consonants":
            self.current_game[side]["all_consonants_hands"] += 1

    def record_swap(self, side: str):
        self.current_game[side]["swaps_count"] += 1

    def commit_game(self, player_score: int, bot_score: int):
        """Добавляет итоги завершённой партии в накопительную статистику и сохраняет на диск."""
        if self._game_committed:
            return
        self._game_committed = True

        self.all_time["games_played"] += 1
        if player_score > bot_score:
            self.all_time["player_wins"] += 1
        elif bot_score > player_score:
            self.all_time["bot_wins"] += 1
        else:
            self.all_time["draws"] += 1

        for side in ("player", "bot"):
            cur = self.current_game[side]
            tot = self.all_time[side]
            merged_tiles = Counter(tot["drawn_tiles"])
            merged_tiles.update(cur["drawn_tiles"])
            tot["drawn_tiles"] = dict(merged_tiles)

            for field in ("stars_placed", "all_vowels_hands", "all_consonants_hands", "swaps_count"):
                tot[field] += cur[field]

        self.save()
