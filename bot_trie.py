# -*- coding: UTF-8 -*-
from engine import RUSSIAN_BAG

ALPHABET_BY_FREQ = [
    ch for ch, _ in sorted(
        [(k, v[0]) for k, v in RUSSIAN_BAG.items() if k != "*"],
        key=lambda x: -x[1]
    )
]

GADDAG_SEP = ">"


def make_fast_rack(rack_tiles) -> dict:
    """Создаёт обычный dict со всеми буквами алфавита и '*'."""
    d = {ch: 0 for ch in ALPHABET_BY_FREQ}
    d["*"] = 0
    for ch, _ in rack_tiles:
        d[ch] = d.get(ch, 0) + 1
    return d


def insert_gaddag_word(root: dict, word: str):
    """Оптимизированная вставка слова в dict-GADDAG через срезы разворота."""
    n = len(word)
    rev = word[::-1]
    for i in range(n):
        node = root
        for ch in rev[n - 1 - i:]:
            try:
                node = node[ch]
            except KeyError:
                nxt = {}
                node[ch] = nxt
                node = nxt

        try:
            node = node[GADDAG_SEP]
        except KeyError:
            nxt = {}
            node[GADDAG_SEP] = nxt
            node = nxt

        for ch in word[i + 1:]:
            try:
                node = node[ch]
            except KeyError:
                nxt = {}
                node[ch] = nxt
                node = nxt

        node[""] = True


class TrieSearchMixin:
    """Миксин с алгоритмами обхода dict-GADDAG и cross-checks."""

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

    def gaddag_candidates_from_empty_anchor(self, board, line, anchor, rack, get_check, is_horiz, max_left, out):
        """Генерирует базовые слова, ставя первую фишку в пустую якорную клетку (line, anchor)."""
        r_anc, c_anc = (line, anchor) if is_horiz else (anchor, line)
        allowed = get_check(r_anc, c_anc)
        if allowed is not None and not allowed:
            return

        for ch, nxt in self.gaddag_root.items():
            if ch == GADDAG_SEP or ch == "":
                continue
            if allowed is not None and ch not in allowed:
                continue
            if rack[ch] > 0:
                rack[ch] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial = [(r_anc, c_anc, ch, pts)]
                self._gaddag_go_left(
                    board, line, anchor - 1, anchor + 1, nxt, partial, rack, get_check, is_horiz, max_left, out
                )
                rack[ch] += 1
            elif rack["*"] > 0:
                rack["*"] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial = [(r_anc, c_anc, ch, pts)]
                self._gaddag_go_left(
                    board, line, anchor - 1, anchor + 1, nxt, partial, rack, get_check, is_horiz, max_left, out
                )
                rack["*"] += 1

    def gaddag_branches_from_anchor(self, board, line, seg_start, anchor, rack, get_check, is_horiz, max_left, out):
        """Ищет все перпендикулярные ветки через занятую клетку (line, anchor) от якоря по dict-GADDAG."""
        r_anc, c_anc = (line, anchor) if is_horiz else (anchor, line)
        node = self.gaddag_root.get(board[(r_anc, c_anc)][0])
        if node is None:
            return

        for k in range(anchor - 1, seg_start - 1, -1):
            rck = (line, k) if is_horiz else (k, line)
            node = node.get(board[rck][0])
            if node is None:
                return

        self._gaddag_go_left(
            board, line, seg_start - 1, anchor + 1, node, [], rack, get_check, is_horiz, max_left, out
        )

    def _gaddag_go_left(self, board, line, pos, right_start, node, partial, rack, get_check, is_horiz, rem_left, out):
        """Движется влево от якоря по dict-GADDAG (включая проход через стоящие на поле фишки) и поворачивает вправо через '>'."""
        # Если прямо слева стоит фишка на доске — проходим весь непрерывный сегмент слева направо по GADDAG
        if pos >= 0:
            rc_prev = (line, pos) if is_horiz else (pos, line)
            if rc_prev in board:
                cur = node
                p = pos
                while p >= 0:
                    rcp = (line, p) if is_horiz else (p, line)
                    if rcp not in board:
                        break
                    cur = cur.get(board[rcp][0])
                    if cur is None:
                        return
                    p -= 1
                # После прохода сегмента [p+1 .. pos] мы стоим на пустой клетке p (или за краем поля)
                self._gaddag_go_left(
                    board, line, p, right_start, cur, partial, rack, get_check, is_horiz, rem_left, out
                )
                return

        # Слева пусто или край доски — можем повернуть вправо через '>'
        sep_node = node.get(GADDAG_SEP)
        if sep_node is not None:
            self._gaddag_go_right(
                board, line, right_start, sep_node, partial, rack, get_check, is_horiz, out
            )

        if pos < 0 or rem_left <= 0:
            return

        r, c = (line, pos) if is_horiz else (pos, line)
        allowed = get_check(r, c)
        if allowed is not None and not allowed:
            return

        for ch, nxt in node.items():
            if ch == GADDAG_SEP or ch == "":
                continue
            if allowed is not None and ch not in allowed:
                continue
            if rack[ch] > 0:
                rack[ch] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._gaddag_go_left(
                    board, line, pos - 1, right_start, nxt, partial, rack, get_check, is_horiz, rem_left - 1, out
                )
                partial.pop()
                rack[ch] += 1
            elif rack["*"] > 0:
                rack["*"] -= 1
                pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                partial.append((r, c, ch, pts))
                self._gaddag_go_left(
                    board, line, pos - 1, right_start, nxt, partial, rack, get_check, is_horiz, rem_left - 1, out
                )
                partial.pop()
                rack["*"] += 1

    def _gaddag_go_right(self, board, line, pos, node, partial, rack, get_check, is_horiz, out):
        """После разделителя '>' движется вправо от якоря по dict-GADDAG."""
        if pos >= 15:
            if "" in node and partial:
                out.append(list(partial))
            return

        r, c = (line, pos) if is_horiz else (pos, line)
        if (r, c) in board:
            nxt = node.get(board[(r, c)][0])
            if nxt is not None:
                self._gaddag_go_right(board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, out)
        else:
            if "" in node and partial:
                out.append(list(partial))

            allowed = get_check(r, c)
            if allowed is not None and not allowed:
                return

            for ch, nxt in node.items():
                if ch == "":
                    continue
                if allowed is not None and ch not in allowed:
                    continue
                if rack[ch] > 0:
                    rack[ch] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._gaddag_go_right(board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, out)
                    partial.pop()
                    rack[ch] += 1
                elif rack["*"] > 0:
                    rack["*"] -= 1
                    pts = RUSSIAN_BAG.get(ch, (0, 1))[1]
                    partial.append((r, c, ch, pts))
                    self._gaddag_go_right(board, line, pos + 1, nxt, partial, rack, get_check, is_horiz, out)
                    partial.pop()
                    rack["*"] += 1

