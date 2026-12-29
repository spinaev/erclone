# -*- coding: UTF-8 -*-
import gc
import time
from collections import Counter
from bot_trie import insert_gaddag_word, TrieSearchMixin
from bot_multiword import MultiWordMixin

class EruditBot(TrieSearchMixin, MultiWordMixin):
    """Бот для Эрудита: быстрый поиск одиночных ходов, крестов и мульти-ходов."""

    def __init__(self, engine):
        self.engine = engine
        self.gaddag_root = {}
        self._cross_word_cache = {}

        was_enabled = gc.isenabled()
        if was_enabled:
            gc.disable()
        try:
            for idx, w in enumerate(engine.word_list):
                w_up = w.upper()
                if 2 <= len(w_up) <= 15:
                    insert_gaddag_word(self.gaddag_root, w_up)
                if idx % 2500 == 2499:
                    time.sleep(0.001)
        finally:
            if was_enabled:
                gc.enable()

    def add_word_live(self, word: str):
        w_up = word.strip().upper().replace("Ё", "Е")
        if 2 <= len(w_up) <= 15:
            insert_gaddag_word(self.gaddag_root, w_up)
            self._cross_word_cache.clear()

    def clear_cache(self):
        self._cross_word_cache.clear()

    def find_best_move(
        self,
        rack_tiles: list,
        prefer_dump_hard: bool = False,
        hard_dump_bonus: int = 6,
    ):
        """Быстро комбинирует готовые валидные блоки (включая кресты) с максимальным счётом."""
        if not rack_tiles:
            return None

        blocks = self._generate_valid_blocks(rack_tiles)
        if not blocks:
            return None

        init_rack = Counter(ch for ch, _ in rack_tiles)
        has_hard = init_rack["Ъ"] > 0

        by_ratio = blocks[:800]
        by_abs = sorted(blocks, key=lambda x: x[0], reverse=True)[:400]
        short_blocks = [b for b in blocks if len(b[1]) <= 2]
        multi_small = [b for b in blocks if len(b[2]) >= 2 and len(b[1]) <= 4]
        hard_blocks = [b for b in blocks if any(ltr == "Ъ" for _, _, ltr, _ in b[1])] if has_hard else []

        seen_pool = set()
        pool = []
        for b in by_ratio + by_abs + short_blocks + multi_small + hard_blocks:
            b_key = tuple(sorted((r, c, ltr) for r, c, ltr, _ in b[1]))
            if b_key not in seen_pool:
                seen_pool.add(b_key)
                pool.append(b)

        rack_len = len(rack_tiles)
        dump_bonus_per_tile = hard_dump_bonus if (prefer_dump_hard and has_hard) else 0
        max_dump_bonus = dump_bonus_per_tile * init_rack["Ъ"]

        pool_items = []
        for base_score, placed, words, coords, halo in pool:
            need = Counter()
            temp = init_rack.copy()
            ok = True
            for _, _, ltr, _ in placed:
                if temp[ltr] > 0:
                    temp[ltr] -= 1
                    need[ltr] += 1
                elif temp["*"] > 0:
                    temp["*"] -= 1
                    need["*"] += 1
                else:
                    ok = False
                    break
            if ok:
                ratio = base_score / len(placed)
                pool_items.append((ratio, base_score, placed, words, coords, halo, need))

        pool_items.sort(key=lambda x: x[0], reverse=True)
        best_eval = -1
        best_real_score = -1
        best_placed = []
        best_words = []

        def dfs(idx, rem_rack, rem_tiles, cur_score, cur_placed, cur_words, blocked_cells, used_hard):
            nonlocal best_eval, best_real_score, best_placed, best_words

            if cur_placed:
                eval_est = cur_score + (15 if rem_tiles == 0 and rack_len == 7 else 0) + used_hard * dump_bonus_per_tile
                if eval_est > best_eval:
                    ok, _, real_score, real_words = self.engine.validate_and_score_move(cur_placed)
                    if ok:
                        real_eval = real_score + used_hard * dump_bonus_per_tile
                        if real_eval > best_eval or (real_eval == best_eval and real_score > best_real_score):
                            best_eval = real_eval
                            best_real_score = real_score
                            best_placed = list(cur_placed)
                            best_words = list(real_words)

            if rem_tiles == 0 or idx >= len(pool_items):
                return

            if cur_score + pool_items[idx][0] * rem_tiles + (15 if rack_len == 7 else 0) + max_dump_bonus <= best_eval:
                return

            for i in range(idx, len(pool_items)):
                ratio, b_score, placed, words, coords, halo, need = pool_items[i]
                if cur_score + ratio * rem_tiles + (15 if rack_len == 7 else 0) + max_dump_bonus <= best_eval:
                    break
                if len(placed) > rem_tiles:
                    continue
                if coords & blocked_cells:
                    continue
                if any(rem_rack[k] < v for k, v in need.items()):
                    continue

                for k, v in need.items():
                    rem_rack[k] -= v
                dfs(
                    i + 1,
                    rem_rack,
                    rem_tiles - len(placed),
                    cur_score + b_score,
                    cur_placed + placed,
                    cur_words + words,
                    blocked_cells | halo,
                    used_hard + need["Ъ"],
                )
                for k, v in need.items():
                    rem_rack[k] += v

        dfs(0, init_rack.copy(), rack_len, 0, [], [], set(), 0)

        if not best_placed:
            return None

        used_indices = []
        avail = list(enumerate(rack_tiles))
        for _, _, ltr, _ in best_placed:
            found_idx = next((idx for idx, (ch, _) in avail if ch == ltr), None)
            if found_idx is None:
                found_idx = next((idx for idx, (ch, _) in avail if ch == "*"), None)
            if found_idx is not None:
                used_indices.append(found_idx)
                avail = [(i, item) for i, item in avail if i != found_idx]

        return best_placed, best_real_score, best_words, used_indices
