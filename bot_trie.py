from engine import RUSSIAN_BAG

ALPHABET_BY_FREQ = [
    ch for ch, _ in sorted(
        [(k, v[0]) for k, v in RUSSIAN_BAG.items() if k != "*"],
        key=lambda x: -x[1]
    )
]

CHAR_BITS = {ch: (1 << idx) for idx, ch in enumerate(ALPHABET_BY_FREQ)}


def make_fast_rack(rack_tiles) -> dict:
    """Создаёт обычный dict со всеми буквами алфавита и '*' (без накладных расходов Counter.__missing__)."""
    d = {ch: 0 for ch in ALPHABET_BY_FREQ}
    d["*"] = 0
    for ch, _ in rack_tiles:
        d[ch] = d.get(ch, 0) + 1
    return d


class TrieNode:
    __slots__ = ("children", "is_word", "mask")

    def __init__(self):
        self.children = {}
        self.is_word = False
        self.mask = 0


class TrieSearchMixin:
    """Миксин с базовыми алгоритмами обхода префиксного дерева и cross-checks."""

    def _single_cell_cross_check(self, board, r, c, is_horiz: bool):
        """Быстрая проверка допустимых букв для одной клетки (r, c) с глобальным кешем (p_str, s_str)."""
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

        p_str = "".join(reversed(pref))
        s_str = "".join(suff)
        key = (p_str, s_str)
        cached = self._cross_word_cache.get(key)
        if cached is not None:
            return cached

        res = {
            ch for ch in ALPHABET_BY_FREQ
            if self.engine.is_valid_word(p_str + ch + s_str)
        }
        self._cross_word_cache[key] = res
        return res

    def _build_left_and_extend(self, line, anchor, pos, node, partial, rack, checks, is_horiz, out):
        """Заполняет левую часть слева направо до anchor, затем расширяет вправо."""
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
            if rack[ch] > 0:
                rack[ch] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._build_left_and_extend(line, anchor, pos + 1, nxt, partial, rack, checks, is_horiz, out)
                partial.pop()
                rack[ch] += 1
            elif rack["*"] > 0:
                rack["*"] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._build_left_and_extend(line, anchor, pos + 1, nxt, partial, rack, checks, is_horiz, out)
                partial.pop()
                rack["*"] += 1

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
                if rack[ch] > 0:
                    rack[ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._extend_right(line, pos + 1, nxt, partial, rack, checks, is_horiz, anchor, out)
                    partial.pop()
                    rack[ch] += 1
                elif rack["*"] > 0:
                    rack["*"] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._extend_right(line, pos + 1, nxt, partial, rack, checks, is_horiz, anchor, out)
                    partial.pop()
                    rack["*"] += 1

    def _branch_before_segment_lazy(self, board, line, seg_start, anchor, pos, node, partial, rack, get_check, is_horiz, out, req_mask=0):
        """Достраивает приставку перед занятым сегментом [seg_start .. anchor] и идёт вправо."""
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
            if req_mask and (nxt.mask & req_mask) != req_mask:
                continue
            if allowed is not None and ch not in allowed:
                continue
            if rack[ch] > 0:
                rack[ch] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._branch_before_segment_lazy(
                    board, line, seg_start, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out, req_mask
                )
                partial.pop()
                rack[ch] += 1
            elif rack["*"] > 0:
                rack["*"] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._branch_before_segment_lazy(
                    board, line, seg_start, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out, req_mask
                )
                partial.pop()
                rack["*"] += 1

    def _branch_left_forward_lazy(self, board, line, anchor, pos, node, partial, rack, get_check, is_horiz, out, anc_bit=0):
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
            if anc_bit and not (nxt.mask & anc_bit):
                continue
            if allowed is not None and ch not in allowed:
                continue
            if rack[ch] > 0:
                rack[ch] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._branch_left_forward_lazy(
                    board, line, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out, anc_bit
                )
                partial.pop()
                rack[ch] += 1
            elif rack["*"] > 0:
                rack["*"] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._branch_left_forward_lazy(
                    board, line, anchor, pos + 1, nxt, partial, rack, get_check, is_horiz, out, anc_bit
                )
                partial.pop()
                rack["*"] += 1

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
                if rack[ch] > 0:
                    rack[ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._extend_right_lazy(
                        board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, start_pos, out
                    )
                    partial.pop()
                    rack[ch] += 1
                elif rack["*"] > 0:
                    rack["*"] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._extend_right_lazy(
                        board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, start_pos, out
                    )
                    partial.pop()
                    rack["*"] += 1
