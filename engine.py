import os
import random
import time
from erdict import download_dictionary
from config import BONUS_MAP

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

def load_dictionary(dict_path: str = "ru_words.txt", max_age_sec: int = 86400) -> list:
    """Скачивает словарь, если файла нет или он старше суток. Возвращает список слов в исходном порядке."""
    file_exists = os.path.exists(dict_path)
    is_outdated = True

    if file_exists:
        age = time.time() - os.path.getmtime(dict_path)
        is_outdated = age > max_age_sec

    if not file_exists or is_outdated:
        try:
            raw_words = download_dictionary(out_file=dict_path)
            return list(dict.fromkeys(raw_words))
        except Exception:
            if not file_exists:
                raise

    with open(dict_path, "r", encoding="utf-8") as f:
        raw_words = [line.strip() for line in f if line.strip()]

    return list(dict.fromkeys(raw_words))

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
    def __init__(self, dict_path: str = "ru_words.txt"):
        self.word_list = load_dictionary(dict_path)
        self.words = set(self.word_list)
        self.bag = TileBag()
        # Состояние доски: (r, c) -> (letter, points)
        self.board = {}
        self.used_words = set()
        self.player_score = 0
        self.bot_score = 0
        self.bot_rack = []

    def is_valid_word(self, word: str) -> bool:
        return word.lower() in self.words

    def validate_and_score_move(self, placed: list):
        """
        placed: список кортежей (row, col, letter, points) для новых фишек текущего хода.
        Поддерживает выкладывание любого количества слов за один ход (правила русского Эрудита).
        Возвращает (ok: bool, message: str, score: int, formed_words: list).
        """
        if not placed:
            return False, "Вы не выложили ни одной буквы.", 0, []

        is_first_move = len(self.board) == 0
        new_map = {(r, c): (ltr, pts) for r, c, ltr, pts in placed}
        all_cells = set(self.board.keys()) | set(new_map.keys())
        # Клетки, где игрок заменил заблокированную звезду (*) своей буквой:
        replaced_stars = {
            (r, c) for (r, c) in new_map
            if (r, c) in self.board
        }

        # 1. На первом ходу должна быть задействована центральная клетка (7, 7)
        if is_first_move:
            if (7, 7) not in new_map:
                return False, "Первое слово должно проходить через центральную звезду.", 0, []
            if len(placed) < 2:
                return False, "Первое слово должно состоять минимум из 2 букв.", 0, []

        # 2. Проверка связности: все фишки на поле должны образовывать единый связный кластер
        start_cell = (7, 7) if is_first_move else next(iter(self.board.keys()))
        visited = {start_cell}
        stack = [start_cell]
        while stack:
            r, c = stack.pop()
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nxt = (r + dr, c + dc)
                if nxt in all_cells and nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)

        if len(visited) != len(all_cells):
            return False, "Все буквы на поле должны быть связаны между собой.", 0, []

        # 3. Сбор всех образованных слов (горизонтальных и вертикальных), затронутых новым ходом
        formed = []
        checked_spans = set()
        used_new_coords = set()

        def collect_word(start_r, start_c, dr, dc):
            r, c = start_r, start_c
            while (r - dr, c - dc) in all_cells:
                r -= dr
                c -= dc
            span_start = (r, c, dr, dc)
            if span_start in checked_spans:
                return
            checked_spans.add(span_start)

            cells_seq = []
            has_truly_new_tile = False
            while (r, c) in all_cells:
                is_new = (r, c) in new_map
                if is_new and (r, c) not in replaced_stars:
                    has_truly_new_tile = True
                ltr, pts = new_map[(r, c)] if is_new else self.board[(r, c)]
                cells_seq.append((r, c, ltr, pts, is_new))
                r += dr
                c += dc

            # Слово считается составленным в этом ходу, только если в нём есть хотя бы одна
            # фишка, поставленная на ПУСТУЮ клетку (а не только подмена звезды на ту же букву)
            if len(cells_seq) > 1 and has_truly_new_tile:
                word_str = "".join(item[2] for item in cells_seq)
                formed.append((word_str, cells_seq))
                for cr, cc, _, _, is_new in cells_seq:
                    if is_new and (cr, cc) not in replaced_stars:
                        used_new_coords.add((cr, cc))

        # Запускаем сбор слов только от фишек, поставленных на пустые клетки
        truly_new_placed = [(r, c, ltr, pts) for r, c, ltr, pts in placed if (r, c) not in replaced_stars]
        for r, c, _, _ in truly_new_placed:
            collect_word(r, c, 0, 1)  # по горизонтали
            collect_word(r, c, 1, 0)  # по вертикали

        if not formed or len(used_new_coords) != len(truly_new_placed):
            return False, "Каждая выложенная буква должна входить в слово.", 0, []

        # 4. Проверка всех слов по словарю и на отсутствие дублей за один ход
        seen_words_in_move = set()
        for word_str, _ in formed:
            w_lower = word_str.lower()
            if w_lower in seen_words_in_move:
                return False, f"Слово «{word_str}» нельзя составить дважды за один ход.", 0, []
            if w_lower in self.used_words:
                return False, f"Слово «{word_str}» уже было использовано в этой игре.", 0, []
            seen_words_in_move.add(w_lower)

            if not self.is_valid_word(word_str):
                return False, f"Слова «{word_str}» нет в словаре.", 0, []

        # 5. Подсчёт очков с учётом бонусов новых клеток
        total_score = 0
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
            total_score += word_pts * word_mult

        # Бонус +15 очков за использование всех 7 фишек за один ход
        if len(placed) == 7:
            total_score += 15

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

    def apply_move(self, placed: list, score: int, formed_words: list = [], is_bot: bool = False):
        """Фиксирует выложенные фишки на доске и начисляет очки."""
        for w in formed_words:
            self.used_words.add(w.lower())

        for r, c, ltr, pts in placed:
            self.board[(r, c)] = (ltr, pts)
        if is_bot:
            self.bot_score += score
        else:
            self.player_score += score
