from collections import Counter
from config import BONUS_MAP
from engine import RUSSIAN_BAG
from bot_trie import ALPHABET_BY_FREQ, CHAR_BITS, make_fast_rack

class MultiWordMixin:
    """Миксин для генерации многословных ходов, крестов и достройки до 7 фишек."""

    def _register_valid_block(self, full_placed, seen, valid_blocks):
        key = tuple(sorted((rr, cc, ll) for rr, cc, ll, _ in full_placed))
        if key in seen:
            return False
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
            return True
        return False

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
                            self._extend_right(
                                line, anchor, node, [], rack_counts, empty_checks, is_horiz, anchor, raw_candidates
                            )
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

        self._build_cross_blocks(broken_lines, rack_tiles, seen, valid_blocks)
        self._extend_valid_blocks_with_branches(valid_blocks, rack_tiles, seen)

        if len(rack_tiles) == 7:
            self._try_finish_7_tiles(valid_blocks, rack_tiles, seen)

        valid_blocks.sort(key=lambda x: (x[0] / len(x[1]), x[0]), reverse=True)
        return valid_blocks

    def _build_cross_blocks(self, broken_lines, rack_tiles, seen, valid_blocks):
        """Для каждого незавершённого слова пытается достроить перпендикулярные слова через его клетки."""
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)

        for placed in broken_lines:
            rows = {r for r, _, _, _ in placed}
            is_horiz = len(rows) == 1
            dr, dc = (1, 0) if is_horiz else (0, 1)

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

            extra_options = []
            ok_all = True
            for r, c, sr, sc, er, ec in bad_cells:
                opts_for_cell = []
                for step_r, step_c, base_r, base_c in ((dr, dc, er, ec), (-dr, -dc, sr, sc)):
                    nr, nc = base_r + step_r, base_c + step_c
                    if 0 <= nr < 15 and 0 <= nc < 15 and (nr, nc) not in temp_board:
                        for ch in ALPHABET_BY_FREQ:
                            if rem_rack[ch] == 0 and rem_rack["*"] == 0:
                                continue
                            pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                            temp_board[(nr, nc)] = (ch, pts)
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

            def combine_extras(idx, acc):
                if idx == len(extra_options):
                    full_placed = placed + acc
                    if len(full_placed) <= len(rack_tiles):
                        self._register_valid_block(full_placed, seen, valid_blocks)
                    return

                for opt in extra_options[idx]:
                    combine_extras(idx + 1, acc + opt)

            combine_extras(0, [])

    def _find_perp_branches(self, temp_board, anchor_r, anchor_c, perp_horiz, rem_rack):
        """Ищет перпендикулярные ветки через (anchor_r, anchor_c) с битовой маской и быстрым dict."""
        rem_count = sum(rem_rack.values())
        if rem_count == 0:
            return []

        fast_rack = {ch: 0 for ch in ALPHABET_BY_FREQ}
        fast_rack["*"] = 0
        for k, v in rem_rack.items():
            fast_rack[k] = v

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
            req_mask = 0
            for k in range(start_p, anchor + 1):
                rck = (line, k) if perp_horiz else (k, line)
                req_mask |= CHAR_BITS.get(temp_board[rck][0], 0)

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
                    self.root, [], fast_rack, get_check, perp_horiz, branches, req_mask
                )
        else:
            r_anc, c_anc = (line, anchor) if perp_horiz else (anchor, line)
            anc_bit = CHAR_BITS.get(temp_board[(r_anc, c_anc)][0], 0)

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
                    temp_board, line, anchor, anchor - left_len,
                    self.root, [], fast_rack, get_check, perp_horiz, branches, anc_bit
                )
        return branches

    def _select_branch_seeds(self, valid_blocks):
        """Отбирает перспективные базовые блоки для ветвления, сохраняя все короткие блоки (<=3 фишек)."""
        if len(valid_blocks) <= 2500:
            return list(valid_blocks)

        by_ratio = sorted(valid_blocks, key=lambda x: (x[0] / len(x[1]), x[0]), reverse=True)[:800]
        by_abs = sorted(valid_blocks, key=lambda x: x[0], reverse=True)[:600]
        short_blocks = [b for b in valid_blocks if len(b[1]) <= 3]

        seen_seeds = set()
        seeds = []
        for b in short_blocks + by_ratio + by_abs:
            k = tuple(sorted((r, c, ltr) for r, c, ltr, _ in b[1]))
            if k not in seen_seeds:
                seen_seeds.add(k)
                seeds.append(b)
        return seeds

    def _extend_valid_blocks_with_branches(self, valid_blocks, rack_tiles, seen):
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)

        if len(valid_blocks) <= 2500:
            base_snapshot = list(valid_blocks)
        else:
            short_blocks = [b for b in valid_blocks if len(b[1]) <= 3]
            long_blocks = [b for b in valid_blocks if len(b[1]) >= 4]
            top_long_abs = sorted(long_blocks, key=lambda x: x[0], reverse=True)[:450]
            top_long_ratio = sorted(long_blocks, key=lambda x: (x[0] / len(x[1]), x[0]), reverse=True)[:450]
            seen_seeds = set()
            base_snapshot = []
            for b in short_blocks + top_long_abs + top_long_ratio:
                k = tuple(sorted((r, c, ltr) for r, c, ltr, _ in b[1]))
                if k not in seen_seeds:
                    seen_seeds.add(k)
                    base_snapshot.append(b)

        seen_lvl1 = set()
        max_seed_len = len(rack_tiles) - 2 if len(rack_tiles) == 7 else len(rack_tiles) - 1

        for _, placed, _, _, _ in base_snapshot:
            if len(placed) > max_seed_len:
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
                        lvl1_key = (is_horiz, tuple(sorted((rr, cc, ll) for rr, cc, ll, _ in full_1)))
                        if lvl1_key in seen_lvl1:
                            continue
                        seen_lvl1.add(lvl1_key)

                        rem_rack_2 = rem_rack.copy()
                        temp_board_2 = dict(temp_board)
                        for br, bc, bltr, bpts in b1:
                            temp_board_2[(br, bc)] = (bltr, bpts)
                            if rem_rack_2[bltr] > 0:
                                rem_rack_2[bltr] -= 1
                            elif rem_rack_2["*"] > 0:
                                rem_rack_2["*"] -= 1

                        # Если на 2-й уровень всё ещё идут 2 пустышки, не раздуваем комбинаторный взрыв
                        if rem_rack_2["*"] >= 2:
                            continue

                        has_high_or_bonus = any(pts >= 8 for _, _, _, pts in full_1)
                        if not has_high_or_bonus:
                            for br, bc, _, _ in b1:
                                for d in range(-3, 4):
                                    rr, cc = (br, bc + d) if is_horiz else (br + d, bc)
                                    if 0 <= rr < 15 and 0 <= cc < 15:
                                        if BONUS_MAP.get((rr, cc)) in ("2W", "3W", "ST"):
                                            has_high_or_bonus = True
                                            break
                                if has_high_or_bonus:
                                    break
                        if rem_rack_2["*"] > 0 and not has_high_or_bonus:
                            continue

                        for br, bc, _, _ in b1:
                            branches_lvl2 = self._find_perp_branches(temp_board_2, br, bc, is_horiz, rem_rack_2)
                            for b2 in branches_lvl2:
                                if not b2:
                                    continue
                                full_2 = full_1 + b2
                                if len(full_2) < 6 and not any(
                                    BONUS_MAP.get((rr, cc)) in ("2W", "3W", "ST")
                                    for rr, cc, _, _ in full_2
                                ):
                                    continue
                                if not any(pts >= 8 or BONUS_MAP.get((rr, cc)) for rr, cc, _, pts in full_2):
                                    continue
                                self._register_valid_block(full_2, seen, valid_blocks)

    def _try_finish_7_tiles(self, valid_blocks, rack_tiles, seen):
        """Для блоков из 6 фишек быстро проверяет допустимые буквы в соседних клетках и доставляет 7-ю фишку."""
        board = self.engine.board
        init_rack = Counter(ch for ch, _ in rack_tiles)
        candidates_6 = [b for b in valid_blocks if len(b[1]) == 6]
        if not candidates_6:
            return
        best_6_score = max(b[0] for b in candidates_6)
        min_keep_score = max(0, best_6_score - 50)
        candidates_6 = [b for b in candidates_6 if b[0] >= min_keep_score]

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
            base_letters = set(ALPHABET_BY_FREQ) if ch_raw == "*" else {ch_raw}

            for nr, nc in adj_cells:
                chk_v = self._single_cell_cross_check(temp_board, nr, nc, True)
                chk_h = self._single_cell_cross_check(temp_board, nr, nc, False)

                if chk_v is None and chk_h is None:
                    continue

                allowed = set(base_letters)
                if chk_v is not None:
                    allowed &= chk_v
                if chk_h is not None:
                    allowed &= chk_h

                for ch in allowed:
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    self._register_valid_block(placed + [(nr, nc, ch, pts)], seen, valid_blocks)
