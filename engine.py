# -*- coding: UTF-8 -*-
import os
import random
import shutil
import time
from erdict import download_dictionary
from config import BONUS_MAP, resource_path

# Классический состав мешка русского Эрудита (количество, очки)
RUSSIAN_BAG = {u"А": (10, 1),
               u"Б": (3, 3),
               u"В": (5, 2),
               u"Г": (3, 3),
               u"Д": (5, 2),
               u"Е": (9, 1),
               u"Ж": (2, 5),
               u"З": (2, 5),
               u"И": (8, 1),
               u"Й": (4, 2),
               u"К": (6, 2),
               u"Л": (4, 2),
               u"М": (5, 2),
               u"Н": (8, 1),
               u"О": (10, 1),
               u"П": (6, 2),
               u"Р": (6, 2),
               u"С": (6, 2),
               u"Т": (5, 2),
               u"У": (3, 3),
               u"Ф": (1, 10),
               u"Х": (2, 5),
               u"Ц": (1, 10),
               u"Ч": (2, 5),
               u"Ш": (1, 10),
               u"Щ": (1, 10),
               u"Ъ": (1, 10),
               u"Ы": (2, 5),
               u"Ь": (2, 5),
               u"Э": (1, 10),
               u"Ю": (1, 10),
               u"Я": (3, 3),
               u"*": (3, 0)}

def _write_user_word_list(file_path: str, words: list[str]):
    """Атомарно сохраняет отсортированный список уникальных слов пользователя."""
    unique_sorted = sorted(dict.fromkeys(w.strip().lower().replace("ё", "е") for w in words if w.strip()))
    with open(file_path, "w", encoding="utf-8") as f:
        if unique_sorted:
            f.write("\n".join(unique_sorted) + "\n")

def get_user_dict_dir(app_name: str = "erclone") -> str:
    """Возвращает каталог пользовательских данных (~/.local/share/erclone) и создаёт его при необходимости."""
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    user_dir = os.path.join(base, app_name)
    os.makedirs(user_dir, exist_ok=True)
    return user_dir


def _read_user_word_list(file_path: str) -> list[str]:
    """Читает список нормализованных слов из пользовательского файла (пропуская пустые строки и # комментарии)."""
    if not os.path.exists(file_path):
        return []
    words = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip().lower().replace("ё", "е")
            if line:
                words.append(line)
    return words


def load_dictionary(dict_path: str | None = None, max_age_sec: int = 86400, return_base: bool = False):
    """Готовит словарь в ~/.local/share/erclone/ru_words.txt (копируя из data/ при отсутствии),
    обновляет при устаревании и применяет личные inc.txt / exc.txt.
    """
    user_dir = get_user_dict_dir()
    if dict_path is None:
        dict_path = os.path.join(user_dir, "ru_words.txt")

    if not os.path.exists(dict_path):
        bundled = resource_path(os.path.join("data", os.path.basename(dict_path)))
        if os.path.isfile(bundled):
            shutil.copy2(bundled, dict_path)

    file_exists = os.path.exists(dict_path)
    is_outdated = True

    if file_exists:
        age = time.time() - os.path.getmtime(dict_path)
        is_outdated = age > max_age_sec

    if not file_exists or is_outdated:
        try:
            raw_words = download_dictionary(out_file=dict_path)
        except Exception:
            if not file_exists:
                raise
            with open(dict_path, "r", encoding="utf-8") as f:
                raw_words = [line.strip() for line in f if line.strip()]
    else:
        with open(dict_path, "r", encoding="utf-8") as f:
            raw_words = [line.strip() for line in f if line.strip()]

    inc_words = _read_user_word_list(os.path.join(user_dir, "inc.txt"))
    exc_words = set(_read_user_word_list(os.path.join(user_dir, "exc.txt")))

    merged = list(dict.fromkeys(w for w in (raw_words + inc_words) if w not in exc_words))
    if return_base:
        base_set = {w.strip().lower().replace("ё", "е") for w in raw_words if w.strip()}
        return merged, base_set
    return merged

class TileBag:
    """Мешок с фишками."""
    def __init__(self):
        self.tiles = []
        for letter, (count, pts) in RUSSIAN_BAG.items():
            self.tiles.extend([(letter, pts)] * count)
        random.shuffle(self.tiles)

    def draw(self, count: int):
        drawn = self.tiles[:count]
        self.tiles = self.tiles[count:]
        return drawn

    def swap(self, returned_tiles):
        """Меняет выбранные игроком фишки на новые из мешка."""
        if len(self.tiles) < len(returned_tiles):
            return returned_tiles
        new_tiles = self.draw(len(returned_tiles))
        self.tiles.extend(returned_tiles)
        random.shuffle(self.tiles)
        return new_tiles

    @property
    def remaining(self) -> int:
        return len(self.tiles)

class GameEngine:
    """Логика проверки ходов, слов и подсчёта очков."""
    def __init__(self, dict_path: str | None = None):
        if dict_path:
            _, self.base_words = load_dictionary(dict_path, return_base=True)
            self.word_list = sorted(self.base_words)
        else:
            self.word_list, self.base_words = load_dictionary(dict_path, return_base=True)
        self.words = set(self.word_list)
        self.bag = TileBag()
        # Состояние доски: (r, c) -> (letter, points)
        self.board = {}
        self.used_words = set()
        self.player_score = 0
        self.bot_score = 0
        self.bot_rack = []


    def is_in_base_dict(self, word: str) -> bool:
        """Проверяет наличие слова в базовом словаре (без учёта inc.txt и exc.txt)."""
        w = word.strip().lower().replace("ё", "е")
        return w in self.base_words

    def add_user_word(self, word: str):
        """Добавляет слово в inc.txt (убирая из exc.txt при наличии) и в активный словарь."""
        w = word.strip().lower().replace("ё", "е")
        if not w:
            return
        user_dir = get_user_dict_dir()
        inc_path = os.path.join(user_dir, "inc.txt")
        exc_path = os.path.join(user_dir, "exc.txt")

        inc_list = _read_user_word_list(inc_path)
        if w not in inc_list:
            inc_list.append(w)
            _write_user_word_list(inc_path, inc_list)

        exc_list = [x for x in _read_user_word_list(exc_path) if x != w]
        _write_user_word_list(exc_path, exc_list)

        if w not in self.words:
            self.words.add(w)
            self.word_list.append(w)

    def remove_user_word(self, word: str):
        """Удаляет слово из inc.txt (и добавляет в exc.txt, если оно есть в базовом словаре)."""
        w = word.strip().lower().replace("ё", "е")
        if not w:
            return
        user_dir = get_user_dict_dir()
        inc_path = os.path.join(user_dir, "inc.txt")
        exc_path = os.path.join(user_dir, "exc.txt")

        inc_list = [x for x in _read_user_word_list(inc_path) if x != w]
        _write_user_word_list(inc_path, inc_list)

        exc_list = _read_user_word_list(exc_path)
        if w not in exc_list:
            exc_list.append(w)
            _write_user_word_list(exc_path, exc_list)

        self.words.discard(w)
        if w in self.word_list:
            self.word_list = [x for x in self.word_list if x != w]

    def is_valid_word(self, word: str) -> bool:
        return word.lower() in self.words

    def validate_and_score_move(self, placed: list):
        """
        placed: список кортежей (row, col, letter, points) для новых фишек текущего хода.
        Поддерживает выкладывание любого количества слов за один ход (правила русского Эрудита).
        Возвращает (ok: bool, message: str, score: int, formed_words: list).
        """
        self.last_unknown_words = []
        self.last_word_scores = []
        self.last_bingo_bonus = 0

        if not placed:
            return False, "Вы не выложили ни одной буквы.", 0, []

        board = self.board
        is_first_move = len(board) == 0
        new_map = {(r, c): (ltr, pts) for r, c, ltr, pts in placed}
        replaced_stars = {(r, c) for (r, c) in new_map if (r, c) in board}

        # 1. На первом ходу должна быть задействована центральная клетка (7, 7)
        if is_first_move:
            if (7, 7) not in new_map:
                return False, "Первое слово должно проходить через центральную звезду.", 0, []
            if len(placed) < 2:
                return False, "Первое слово должно состоять минимум из 2 букв.", 0, []

        # 2. Быстрая проверка связности новых фишек с учётом мостиков через board
        if is_first_move:
            visited = {(7, 7)}
            stack = [(7, 7)]
            while stack:
                r, c = stack.pop()
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nxt = (r + dr, c + dc)
                    if nxt in new_map and nxt not in visited:
                        visited.add(nxt)
                        stack.append(nxt)
            if len(visited) != len(new_map):
                return False, "Все буквы на поле должны быть связаны между собой.", 0, []
        else:
            unvisited_new = set(new_map.keys())
            while unvisited_new:
                start_new = next(iter(unvisited_new))
                unvisited_new.remove(start_new)
                stack = [start_new]
                touches_board = start_new in replaced_stars
                while stack:
                    r, c = stack.pop()
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nxt = (r + dr, c + dc)
                        if nxt in unvisited_new:
                            unvisited_new.remove(nxt)
                            stack.append(nxt)
                        elif not touches_board and nxt in board:
                            touches_board = True
                if not touches_board:
                    return False, "Все буквы на поле должны быть связаны между собой.", 0, []

        # 3. Сбор всех образованных слов (горизонтальных и вертикальных), затронутых новым ходом
        formed = []
        checked_spans = set()
        used_new_coords = set()

        def collect_word(start_r, start_c, dr, dc):
            r, c = start_r, start_c
            while (r - dr, c - dc) in new_map or (r - dr, c - dc) in board:
                r -= dr
                c -= dc
            span_start = (r, c, dr, dc)
            if span_start in checked_spans:
                return
            checked_spans.add(span_start)

            cells_seq = []
            has_truly_new_tile = False
            while True:
                is_new = (r, c) in new_map
                if is_new:
                    if (r, c) not in replaced_stars:
                        has_truly_new_tile = True
                    ltr, pts = new_map[(r, c)]
                elif (r, c) in board:
                    ltr, pts = board[(r, c)]
                else:
                    break
                cells_seq.append((r, c, ltr, pts, is_new))
                r += dr
                c += dc

            if len(cells_seq) > 1 and has_truly_new_tile:
                word_str = "".join(item[2] for item in cells_seq)
                formed.append((word_str, cells_seq))
                for cr, cc, _, _, is_new in cells_seq:
                    if is_new and (cr, cc) not in replaced_stars:
                        used_new_coords.add((cr, cc))

        truly_new_placed = [(r, c, ltr, pts) for r, c, ltr, pts in placed if (r, c) not in replaced_stars]
        for r, c, _, _ in truly_new_placed:
            collect_word(r, c, 0, 1)
            collect_word(r, c, 1, 0)

        if not formed or len(used_new_coords) != len(truly_new_placed):
            return False, "Каждая выложенная буква должна входить в слово.", 0, []

        # 4. Проверка всех слов по словарю и на отсутствие дублей за один ход
        seen_words_in_move = set()
        unknown_words = []
        for word_str, _ in formed:
            w_lower = word_str.lower()
            if w_lower in seen_words_in_move:
                return False, f"Слово «{word_str}» нельзя составить дважды за один ход.", 0, []
            if w_lower in self.used_words:
                return False, f"Слово «{word_str}» уже было использовано в этой игре.", 0, []
            seen_words_in_move.add(w_lower)

            if not self.is_valid_word(word_str):
                unknown_words.append(word_str)

        if unknown_words:
            self.last_unknown_words = unknown_words
            if len(unknown_words) == 1:
                return False, f"Слова «{unknown_words[0]}» нет в словаре.", 0, []
            words_list = ", ".join(f"«{w}»" for w in unknown_words)
            return False, f"Слов {words_list} нет в словаре.", 0, []

        # 5. Подсчёт очков с учётом бонусов новых клеток
        total_score = 0
        word_scores = []
        for word_str, cells_seq in formed:
            word_pts = 0
            word_mult = 1
            for r, c, _, pts, is_new in cells_seq:
                bonus = BONUS_MAP.get((r, c), "") if (is_new and (r, c) not in replaced_stars) else ""
                if bonus == "2L":
                    word_pts += pts * 2
                elif bonus == "3L":
                    word_pts += pts * 3
                else:
                    word_pts += pts
                    if bonus in ("2W", "ST"):
                        word_mult *= 2
                    elif bonus == "3W":
                        word_mult *= 3
            final_word_score = word_pts * word_mult
            word_scores.append((word_str, final_word_score))
            total_score += final_word_score

        bingo_bonus = 15 if len(truly_new_placed) == 7 else 0
        total_score += bingo_bonus

        self.last_word_scores = word_scores
        self.last_bingo_bonus = bingo_bonus

        return True, "OK", total_score, [w for w, _ in formed]

    def place_initial_word(self) -> list:
        """Выбирает 7-буквенное слово с перекосом в пользу начала словаря и ставит по центру (ряд 7, столбцы 4..10)."""
        seven_letter_words = [w for w in self.word_list if len(w) == 7]
        if not seven_letter_words:
            return []

        n = len(seven_letter_words)
        weights = [n - i for i in range(n)]
        word = random.choices(seven_letter_words, weights=weights, k=1)[0].upper()
        self.used_words.add(word.lower())

        placed = []
        for idx, ch in enumerate(word):
            col = 4 + idx
            pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
            self.board[(7, col)] = (ch, pts)
            placed.append((7, col, ch, pts))
        return placed

    def reset(self):
        """Сбрасывает партию (новый мешок, пустая доска, нулевой счёт) без перезагрузки словаря."""
        self.bag = TileBag()
        self.board = {}
        self.used_words = set()
        self.player_score = 0
        self.bot_score = 0
        self.bot_rack = []

    def _calc_word_scores(self, placed: list) -> tuple[list[tuple[str, int]], int]:
        """Считает очки по каждому составленному слову и бонус за 7 фишек до записи в self.board."""
        board = self.board
        new_map = {(r, c): (ltr, pts) for r, c, ltr, pts in placed}
        replaced_stars = {(r, c) for (r, c) in new_map if (r, c) in board}
        truly_new = [(r, c) for r, c, _, _ in placed if (r, c) not in replaced_stars]

        checked_spans = set()
        word_scores = []

        def collect(start_r, start_c, dr, dc):
            r, c = start_r, start_c
            while (r - dr, c - dc) in new_map or (r - dr, c - dc) in board:
                r -= dr
                c -= dc
            span_start = (r, c, dr, dc)
            if span_start in checked_spans:
                return
            checked_spans.add(span_start)

            cells_seq = []
            has_truly_new = False
            while True:
                is_new = (r, c) in new_map
                if is_new:
                    if (r, c) not in replaced_stars:
                        has_truly_new = True
                    ltr, pts = new_map[(r, c)]
                elif (r, c) in board:
                    ltr, pts = board[(r, c)]
                else:
                    break
                cells_seq.append((r, c, ltr, pts, is_new))
                r += dr
                c += dc

            if len(cells_seq) > 1 and has_truly_new:
                word_str = "".join(item[2] for item in cells_seq)
                word_pts = 0
                word_mult = 1
                for cr, cc, _, pts, is_new in cells_seq:
                    bonus = BONUS_MAP.get((cr, cc), "") if (is_new and (cr, cc) not in replaced_stars) else ""
                    if bonus == "2L":
                        word_pts += pts * 2
                    elif bonus == "3L":
                        word_pts += pts * 3
                    else:
                        word_pts += pts
                        if bonus in ("2W", "ST"):
                            word_mult *= 2
                        elif bonus == "3W":
                            word_mult *= 3
                word_scores.append((word_str, word_pts * word_mult))

        for r, c in truly_new:
            collect(r, c, 0, 1)
            collect(r, c, 1, 0)

        bingo_bonus = 15 if len(truly_new) == 7 else 0
        return word_scores, bingo_bonus

    def apply_move(self, placed: list, score: int, formed_words: list = [], is_bot: bool = False):
        """Фиксирует выложенные фишки на доске и начисляет очки."""
        self.last_word_scores, self.last_bingo_bonus = self._calc_word_scores(placed)

        for w in formed_words:
            self.used_words.add(w.lower())

        for r, c, ltr, pts in placed:
            self.board[(r, c)] = (ltr, pts)
        if is_bot:
            self.bot_score += score
        else:
            self.player_score += score
