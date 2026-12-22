from collections import Counter
from engine import RUSSIAN_BAG

ALPHABET_BY_FREQ = [
    ch for ch, _ in sorted(
        [(k, v[0]) for k, v in RUSSIAN_BAG.items() if k != "*"],
        key=lambda x: -x[1]
    )
]

class TrieNode:
    __slots__ = ("children", "is_word")
    def __init__(self):
        self.children = {}
        self.is_word = False

class EruditBot:
    """Бот для Эрудита: быстрый поиск одиночных ходов, крестов и мульти-ходов."""
    def __init__(self, engine):
        self.engine = engine
        self.root = TrieNode()
        for w in engine.word_list:
            w_up = w.upper()
            if 2 <= len(w_up) <= 15:
                node = self.root
                for ch in w_up:
                    node = node.children.setdefault(ch, TrieNode())
                node.is_word = True

    def _cross_checks(self, board, is_horiz: bool):
        dr, dc = (1, 0) if is_horiz else (0, 1)
        checks = {}
        for r in range(15):
            for c in range(15):
                if (r, c) in board:
                    continue
                pr, pc = r - dr, c - dc
                pref = []
                while (pr, pc) in board:
                    pref.append(board[(pr, pc)][0])
                    pr -= dr
                    pc -= dc
                nr, nc = r + dr, c + dc
                suff = []
                while (nr, nc) in board:
                    suff.append(board[(nr, nc)][0])
                    nr += dr
                    nc += dc
                if not pref and not suff:
                    checks[(r, c)] = None
                else:
                    p_str, s_str = "".join(reversed(pref)), "".join(suff)
                    checks[(r, c)] = {
                        ch for ch in ALPHABET_BY_FREQ
                        if self.engine.is_valid_word(p_str + ch + s_str)
                    }
        return checks

    def _generate_valid_blocks(self, rack_tiles):
        board = self.engine.board
        rack_counts = Counter(ch for ch, _ in rack_tiles)
        raw_candidates = []

        for is_horiz in (True, False):
            empty_checks = {}
            for line in range(15):
                anchors = []
                for pos in range(15):
                    r, c = (line, pos) if is_horiz else (pos, line)
                    if (r, c) not in board:
                        if (not board and (r, c) == (7, 7)) or any(
                            (r + dr, c + dc) in board for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                        ):
                            anchors.append(pos)

                for anchor in anchors:
                    max_left = 0
                    p = anchor - 1
                    while p >= 0 and max_left < len(rack_tiles) - 1:
                        rc = (line, p) if is_horiz else (p, line)
                        if rc in board:
                            break
                        max_left += 1
                        p -= 1

                    start_p = anchor - 1
                    rc0 = (line, start_p) if is_horiz else (start_p, line)
                    if start_p >= 0 and rc0 in board:
                        while start_p > 0:
                            rcp = (line, start_p - 1) if is_horiz else (start_p - 1, line)
                            if rcp in board:
                                start_p -= 1
                            else:
                                break
                        node = self.root
                        for k in range(start_p, anchor):
                            rck = (line, k) if is_horiz else (k, line)
                            node = node.children.get(board[rck][0])
                            if not node:
                                break
                        if node:
                            self._extend_right(line, anchor, node, [], rack_counts, empty_checks, is_horiz, anchor, raw_candidates)
                    else:
                        limit = min(max_left, len(rack_tiles) - 1)
                        for left_len in range(limit + 1):
                            self._build_left_and_extend(
                                line, anchor, anchor - left_len, self.root, [], rack_counts, empty_checks, is_horiz, raw_candidates
                            )

        seen = set()
        valid_blocks = []
        broken_lines = []

        for placed in raw_candidates:
            key = tuple(sorted((r, c, ltr) for r, c, ltr, _ in placed))
            if key in seen:
                continue
            seen.add(key)

            ok, _, score, words = self.engine.validate_and_score_move(placed)
            if ok:
                base_score = score - (15 if len(placed) == 7 else 0)
                coords = {(r, c) for r, c, _, _ in placed}
                halo = coords | {
                    (r + dr, c + dc)
                    for r, c in coords
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                }
                valid_blocks.append((base_score, placed, words, coords, halo))
            elif len(placed) <= 5:
                broken_lines.append(placed)

        # 1. Достраиваем кресты для невалидных линий
        self._build_cross_blocks(broken_lines, rack_tiles, seen, valid_blocks)

        # 2. Достраиваем перпендикулярные ветки 1-го и 2-го уровня
        self._extend_valid_blocks_with_branches(valid_blocks, rack_tiles, seen)

        # 3. Если в руке 7 фишек, добиваем блоки из 6 фишек до полного сброса (бонус +15)
        if len(rack_tiles) == 7:
            self._try_finish_7_tiles(valid_blocks, rack_tiles, seen)

        valid_blocks.sort(key=lambda x: (x[0] / len(x[1]), x[0]), reverse=True)
        return valid_blocks

    def _build_cross_blocks(self, broken_lines, rack_tiles, seen, valid_blocks):
        """Для каждого незавершённого слова пытается достроить перпендикулярные слова через его клетки."""
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)

        for placed in broken_lines:
            # Определяем направление исходного слова
            rows = {r for r, _, _, _ in placed}
            is_horiz = len(rows) == 1
            dr, dc = (1, 0) if is_horiz else (0, 1)  # перпендикулярное направление

            temp_board = dict(board)
            rem_rack = init_rack.copy()
            possible = True
            for r, c, ltr, pts in placed:
                temp_board[(r, c)] = (ltr, pts)
                if rem_rack[ltr] > 0:
                    rem_rack[ltr] -= 1
                elif rem_rack["*"] > 0:
                    rem_rack["*"] -= 1
                else:
                    possible = False
                    break
            if not possible or sum(rem_rack.values()) == 0:
                continue

            # Находим все клетки в placed, которые образуют невалидные перпендикулярные фрагменты
            bad_cells = []
            for r, c, ltr, pts in placed:
                sr, sc = r, c
                while (sr - dr, sc - dc) in temp_board:
                    sr -= dr
                    sc -= dc
                er, ec = r, c
                while (er + dr, ec + dc) in temp_board:
                    er += dr
                    ec += dc
                if (sr, sc) != (er, ec):
                    w = []
                    cr, cc = sr, sc
                    while (cr, cc) in temp_board:
                        w.append(temp_board[(cr, cc)][0])
                        cr += dr
                        cc += dc
                    if not self.engine.is_valid_word("".join(w)):
                        bad_cells.append((r, c, sr, sc, er, ec))

            if not bad_cells or len(bad_cells) > 3:
                continue

            # Для каждой проблемной клетки подбираем короткое достраивание (1-2 буквы в конец/начало)
            extra_options = []
            ok_all = True
            for r, c, sr, sc, er, ec in bad_cells:
                opts_for_cell = []
                # Пробуем добавить 1 или 2 буквы после (er, ec) или перед (sr, sc)
                for step_r, step_c, base_r, base_c in ((dr, dc, er, ec), (-dr, -dc, sr, sc)):
                    nr, nc = base_r + step_r, base_c + step_c
                    if 0 <= nr < 15 and 0 <= nc < 15 and (nr, nc) not in temp_board:
                        for ch in ALPHABET_BY_FREQ:
                            if rem_rack[ch] == 0 and rem_rack["*"] == 0:
                                continue
                            pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                            temp_board[(nr, nc)] = (ch, pts)
                            # Проверяем слово вдоль (dr, dc)
                            tr, tc = nr, nc
                            while (tr - dr, tc - dc) in temp_board:
                                tr -= dr
                                tc -= dc
                            w = []
                            while (tr, tc) in temp_board:
                                w.append(temp_board[(tr, tc)][0])
                                tr += dr
                                tc += dc
                            del temp_board[(nr, nc)]
                            if self.engine.is_valid_word("".join(w)):
                                opts_for_cell.append([(nr, nc, ch, pts)])
                if not opts_for_cell:
                    ok_all = False
                    break
                extra_options.append(opts_for_cell)

            if not ok_all:
                continue

            # Собираем итоговый крест
            def combine_extras(idx, acc):
                if idx == len(extra_options):
                    full_placed = placed + acc
                    if len(full_placed) > len(rack_tiles):
                        return
                    key = tuple(sorted((r, c, ltr) for r, c, ltr, _ in full_placed))
                    if key in seen:
                        return
                    seen.add(key)
                    ok, _, score, words = self.engine.validate_and_score_move(full_placed)
                    if ok:
                        base_score = score - (15 if len(full_placed) == 7 else 0)
                        coords = {(r, c) for r, c, _, _ in full_placed}
                        halo = coords | {
                            (r + dr0, c + dc0)
                            for r, c in coords
                            for dr0, dc0 in ((-1, 0), (1, 0), (0, -1), (0, 1))
                        }
                        valid_blocks.append((base_score, full_placed, words, coords, halo))
                    return

                for opt in extra_options[idx]:
                    combine_extras(idx + 1, acc + opt)

            combine_extras(0, [])

    def _build_left_and_extend(self, line, anchor, pos, node, partial, rack, checks, is_horiz, out):
        """Заполняет левую часть строго слева направо (от anchor - left_len до anchor - 1), затем идёт вправо от anchor."""
        if pos == anchor:
            self._extend_right(line, anchor, node, partial, rack, checks, is_horiz, anchor, out)
            return

        r, c = (line, pos) if is_horiz else (pos, line)
        allowed = checks.get((r, c))
        if allowed is not None and not allowed:
            return

        for ch, nxt in node.children.items():
            if allowed is not None and ch not in allowed:
                continue
            for key_ch in (ch, "*"):
                if rack[key_ch] > 0:
                    rack[key_ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._build_left_and_extend(line, anchor, pos + 1, nxt, partial, rack, checks, is_horiz, out)
                    partial.pop()
                    rack[key_ch] += 1
                    break

    def _extend_right(self, line, pos, node, partial, rack, checks, is_horiz, anchor, out):
        if pos >= 15:
            if node.is_word and partial:
                out.append(list(partial))
            return
        r, c = (line, pos) if is_horiz else (pos, line)
        if (r, c) in self.engine.board:
            nxt = node.children.get(self.engine.board[(r, c)][0])
            if nxt:
                self._extend_right(line, pos + 1, nxt, partial, rack, checks, is_horiz, anchor, out)
        else:
            if node.is_word and pos > anchor and partial:
                out.append(list(partial))
            allowed = checks.get((r, c))
            if allowed is not None and not allowed:
                return
            for ch, nxt in node.children.items():
                if allowed is not None and ch not in allowed:
                    continue
                for key_ch in (ch, "*"):
                    if rack[key_ch] > 0:
                        rack[key_ch] -= 1
                        pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                        partial.append((r, c, ch, pts))
                        self._extend_right(line, pos + 1, nxt, partial, rack, checks, is_horiz, anchor, out)
                        partial.pop()
                        rack[key_ch] += 1
                        break

    def find_best_move(self, rack_tiles: list):
        """Быстро комбинирует готовые валидные блоки (включая кресты) с максимальным счётом."""
        if not rack_tiles:
            return None

        blocks = self._generate_valid_blocks(rack_tiles)
        if not blocks:
            return None

        by_ratio = blocks[:800]
        by_abs = sorted(blocks, key=lambda x: x[0], reverse=True)[:400]
        multi_small = [b for b in blocks if len(b[2]) >= 2 and len(b[1]) <= 4]

        seen_pool = set()
        pool = []
        for b in by_ratio + by_abs + multi_small:
            b_key = tuple(sorted((r, c, ltr) for r, c, ltr, _ in b[1]))
            if b_key not in seen_pool:
                seen_pool.add(b_key)
                pool.append(b)

        rack_len = len(rack_tiles)
        init_rack = Counter(ch for ch, _ in rack_tiles)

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
        best_total = -1
        best_placed = []
        best_words = []

        def dfs(idx, rem_rack, rem_tiles, cur_score, cur_placed, cur_words, blocked_cells):
            nonlocal best_total, best_placed, best_words

            if cur_placed:
                total = cur_score + (15 if rem_tiles == 0 and rack_len == 7 else 0)
                if total > best_total:
                    ok, _, real_score, real_words = self.engine.validate_and_score_move(cur_placed)
                    if ok and real_score > best_total:
                        best_total = real_score
                        best_placed = list(cur_placed)
                        best_words = list(real_words)

            if rem_tiles == 0 or idx >= len(pool_items):
                return

            if cur_score + pool_items[idx][0] * rem_tiles + (15 if rack_len == 7 else 0) <= best_total:
                return

            for i in range(idx, len(pool_items)):
                ratio, b_score, placed, words, coords, halo, need = pool_items[i]
                if cur_score + ratio * rem_tiles + (15 if rack_len == 7 else 0) <= best_total:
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
                )
                for k, v in need.items():
                    rem_rack[k] += v

        dfs(0, init_rack.copy(), rack_len, 0, [], [], set())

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

        return best_placed, best_total, best_words, used_indices

    def _register_valid_block(self, full_placed, seen, valid_blocks):
        key = tuple(sorted((rr, cc, ll) for rr, cc, ll, _ in full_placed))
        if key in seen:
            return
        seen.add(key)

        ok, _, score, words = self.engine.validate_and_score_move(full_placed)
        if ok:
            base_score = score - (15 if len(full_placed) == 7 else 0)
            coords = {(rr, cc) for rr, cc, _, _ in full_placed}
            halo = coords | {
                (rr + d_r, cc + d_c)
                for rr, cc in coords
                for d_r, d_c in ((-1, 0), (1, 0), (0, -1), (0, 1))
            }
            valid_blocks.append((base_score, full_placed, words, coords, halo))



    def _branch_left(self, board, line, anchor, node, partial, limit, rack, checks, is_horiz, out):
        # Пробуем пройти через саму клетку anchor (она гарантированно занята на board)
        r_anc, c_anc = (line, anchor) if is_horiz else (anchor, line)
        nxt_anc = node.children.get(board[(r_anc, c_anc)][0])
        if nxt_anc:
            self._extend_right_on_board(
                board, line, anchor + 1, nxt_anc, partial, rack, checks, is_horiz, anchor + 1, out
            )

        if limit <= 0:
            return
        pos = anchor - len(partial) - 1
        if pos < 0:
            return
        r, c = (line, pos) if is_horiz else (pos, line)
        if (r, c) in board:
            return
        allowed = checks.get((r, c))
        if allowed is not None and not allowed:
            return

        for ch, nxt in node.children.items():
            if allowed is not None and ch not in allowed:
                continue
            for key_ch in (ch, "*"):
                if rack[key_ch] > 0:
                    rack[key_ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.insert(0, (r, c, ch, pts))
                    self._branch_left(board, line, anchor, nxt, partial, limit - 1, rack, checks, is_horiz, out)
                    partial.pop(0)
                    rack[key_ch] += 1
                    break

    def _single_cell_cross_check(self, board, r, c, is_horiz: bool):
        """Быстрая проверка допустимых букв только для одной конкретной клетки (r, c)."""
        dr, dc = (1, 0) if is_horiz else (0, 1)
        pr, pc = r - dr, c - dc
        pref = []
        while (pr, pc) in board:
            pref.append(board[(pr, pc)][0])
            pr -= dr
            pc -= dc
        nr, nc = r + dr, c + dc
        suff = []
        while (nr, nc) in board:
            suff.append(board[(nr, nc)][0])
            nr += dr
            nc += dc
        if not pref and not suff:
            return None
        p_str, s_str = "".join(reversed(pref)), "".join(suff)
        return {
            ch for ch in ALPHABET_BY_FREQ
            if self.engine.is_valid_word(p_str + ch + s_str)
        }

    def _find_perp_branches(self, temp_board, anchor_r, anchor_c, perp_horiz, rem_rack):
        """Ищет перпендикулярные ветки через (anchor_r, anchor_c) с ленивым кешем cross-checks."""
        rem_count = sum(rem_rack.values())
        if rem_count == 0:
            return []

        checks_cache = {}
        def get_check(rr, cc):
            if (rr, cc) not in checks_cache:
                checks_cache[(rr, cc)] = self._single_cell_cross_check(temp_board, rr, cc, perp_horiz)
            return checks_cache[(rr, cc)]

        line = anchor_r if perp_horiz else anchor_c
        anchor = anchor_c if perp_horiz else anchor_r

        start_p = anchor - 1
        while start_p >= 0:
            rc = (line, start_p) if perp_horiz else (start_p, line)
            if rc in temp_board:
                start_p -= 1
            else:
                break
        start_p += 1

        branches = []
        if start_p < anchor:
            # Пробуем как без приставки перед start_p (left_len = 0), так и с приставкой перед start_p
            max_left = 0
            p = start_p - 1
            while p >= 0 and max_left < rem_count:
                rc = (line, p) if perp_horiz else (p, line)
                if rc in temp_board:
                    break
                max_left += 1
                p -= 1

            for left_len in range(max_left + 1):
                self._branch_before_segment_lazy(
                    temp_board, line, start_p, anchor, start_p - left_len,
                    self.root, [], rem_rack, get_check, perp_horiz, branches
                )
        else:
            max_left = 0
            p = anchor - 1
            while p >= 0 and max_left < rem_count:
                rc = (line, p) if perp_horiz else (p, line)
                if rc in temp_board:
                    break
                max_left += 1
                p -= 1

            for left_len in range(max_left + 1):
                self._branch_left_forward_lazy(
                    temp_board, line, anchor, anchor - left_len, self.root, [], rem_rack, get_check, perp_horiz, branches
                )
        return branches

    def _branch_before_segment_lazy(self, board, line, seg_start, anchor, pos, node, partial, rack, get_check, is_horiz, out):
        """Достраивает приставку перед уже занятым сегментом [seg_start .. anchor], проходит сегмент и идёт дальше."""
        if pos == seg_start:
            cur = node
            for k in range(seg_start, anchor + 1):
                rck = (line, k) if is_horiz else (k, line)
                cur = cur.children.get(board[rck][0])
                if not cur:
                    return
            self._extend_right_lazy(
                board, line, anchor + 1, cur, partial, rack, get_check, is_horiz, anchor + 1, out
            )
            return

        r, c = (line, pos) if is_horiz else (pos, line)
        allowed = get_check(r, c)
        if allowed is not None and not allowed:
            return

        for ch, nxt in node.children.items():
            if allowed is not None and ch not in allowed:
                continue
            for key_ch in (ch, "*"):
                if rack[key_ch] > 0:
                    rack[key_ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._branch_before_segment_lazy(
                        board, line, seg_start, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out
                    )
                    partial.pop()
                    rack[key_ch] += 1
                    break

    def _branch_left_forward_lazy(self, board, line, anchor, pos, node, partial, rack, get_check, is_horiz, out):
        if pos == anchor:
            r_anc, c_anc = (line, anchor) if is_horiz else (anchor, line)
            nxt_anc = node.children.get(board[(r_anc, c_anc)][0])
            if nxt_anc:
                self._extend_right_lazy(
                    board, line, anchor + 1, nxt_anc, partial, rack, get_check, is_horiz, anchor + 1, out
                )
            return

        r, c = (line, pos) if is_horiz else (pos, line)
        allowed = get_check(r, c)
        if allowed is not None and not allowed:
            return

        for ch, nxt in node.children.items():
            if allowed is not None and ch not in allowed:
                continue
            for key_ch in (ch, "*"):
                if rack[key_ch] > 0:
                    rack[key_ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._branch_left_forward_lazy(board, line, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out)
                    partial.pop()
                    rack[key_ch] += 1
                    break

    def _extend_right_lazy(self, board, line, pos, node, partial, rack, get_check, is_horiz, start_pos, out):
        if pos >= 15:
            if node.is_word and partial:
                out.append(list(partial))
            return
        r, c = (line, pos) if is_horiz else (pos, line)
        if (r, c) in board:
            nxt = node.children.get(board[(r, c)][0])
            if nxt:
                self._extend_right_lazy(board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, start_pos, out)
        else:
            if node.is_word and partial:
                out.append(list(partial))
            allowed = get_check(r, c)
            if allowed is not None and not allowed:
                return
            for ch, nxt in node.children.items():
                if allowed is not None and ch not in allowed:
                    continue
                for key_ch in (ch, "*"):
                    if rack[key_ch] > 0:
                        rack[key_ch] -= 1
                        pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                        partial.append((r, c, ch, pts))
                        self._extend_right_lazy(board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, start_pos, out)
                        partial.pop()
                        rack[key_ch] += 1
                        break

    def _extend_valid_blocks_with_branches(self, valid_blocks, rack_tiles, seen):
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)
        base_snapshot = list(valid_blocks)

        for _, placed, _, _, _ in base_snapshot:
            if len(placed) >= len(rack_tiles):
                continue

            rows = {r for r, _, _, _ in placed}
            cols = {c for _, c, _, _ in placed}
            if len(rows) > 1 and len(cols) > 1:
                continue

            is_horiz = len(rows) == 1
            perp_horiz = not is_horiz

            rem_rack = init_rack.copy()
            temp_board = dict(board)
            for r, c, ltr, pts in placed:
                temp_board[(r, c)] = (ltr, pts)
                if rem_rack[ltr] > 0:
                    rem_rack[ltr] -= 1
                elif rem_rack["*"] > 0:
                    rem_rack["*"] -= 1

            if sum(rem_rack.values()) == 0:
                continue

            for r, c, _, _ in placed:
                branches_lvl1 = self._find_perp_branches(temp_board, r, c, perp_horiz, rem_rack)
                for b1 in branches_lvl1:
                    if not b1:
                        continue
                    full_1 = placed + b1
                    self._register_valid_block(full_1, seen, valid_blocks)

                    if len(placed) <= 4 and 1 <= len(rack_tiles) - len(full_1) <= 3:
                        rem_rack_2 = rem_rack.copy()
                        temp_board_2 = dict(temp_board)
                        for br, bc, bltr, bpts in b1:
                            temp_board_2[(br, bc)] = (bltr, bpts)
                            if rem_rack_2[bltr] > 0:
                                rem_rack_2[bltr] -= 1
                            elif rem_rack_2["*"] > 0:
                                rem_rack_2["*"] -= 1

                        for br, bc, _, _ in b1:
                            branches_lvl2 = self._find_perp_branches(temp_board_2, br, bc, is_horiz, rem_rack_2)
                            for b2 in branches_lvl2:
                                if b2:
                                    self._register_valid_block(full_1 + b2, seen, valid_blocks)

    def _try_finish_7_tiles(self, valid_blocks, rack_tiles, seen):
        """Для блоков из 6 фишек пробует доставить 7-ю фишку в клетки, граничащие с самим блоком."""
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)
        candidates_6 = [b for b in valid_blocks if len(b[1]) == 6]

        for _, placed, _, _, _ in candidates_6:
            rem_rack = init_rack.copy()
            temp_board = dict(board)
            for r, c, ltr, pts in placed:
                temp_board[(r, c)] = (ltr, pts)
                if rem_rack[ltr] > 0:
                    rem_rack[ltr] -= 1
                elif rem_rack["*"] > 0:
                    rem_rack["*"] -= 1

            if sum(rem_rack.values()) != 1:
                continue

            adj_cells = set()
            for r, c, _, _ in placed:
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < 15 and 0 <= nc < 15 and (nr, nc) not in temp_board:
                        adj_cells.add((nr, nc))

            ch_raw = next(ch for ch, cnt in rem_rack.items() if cnt > 0)
            letters_to_try = ALPHABET_BY_FREQ if ch_raw == "*" else [ch_raw]
            for nr, nc in adj_cells:
                for ch in letters_to_try:
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    self._register_valid_block(placed + [(nr, nc, ch, pts)], seen, valid_blocks)
