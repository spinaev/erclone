# Эрудит (PyQt5) — Архитектура и соглашения проекта

Клон классического русского «Эрудита» (Scrabble) на Python 3 + PyQt5 с ботом-соперником.

## 1. Структура файлов
* **`config.py`**: `BONUS_MAP`, `cut_px(...)` и синглтон `SpriteAtlas` (`ATLAS`, `init_atlas()`).
* **`erdict.py`**: загрузка и нормализация словаря (`download_dictionary(out_file="ru_words.txt")`).
* **`engine.py`**: `RUSSIAN_BAG`, `TileBag` и `GameEngine` (правила, мешок, очки, `used_words`, быстрая локальная проверка связности в `validate_and_score_move`).
* **`bot_trie.py`**: `ALPHABET_BY_FREQ`, `GADDAG_SEP` (`'>'`), `make_fast_rack(...)`, `insert_gaddag_word(...)` и `TrieSearchMixin` — обход `dict`-GADDAG от якоря (`gaddag_candidates_from_empty_anchor`, `gaddag_branches_from_anchor`) и кешируемые `cross-checks` (`_cross_word_cache`).
* **`bot_multiword.py`**: `MultiWordMixin` — генерация базовых кандидатов через GADDAG (`_generate_valid_blocks`), достройка крестов (`_build_cross_blocks`), ветвления 1–2 уровня (`_extend_valid_blocks_with_branches`) и достройка до 7 фишек с быстрым `cross_check`-фильтром (`_try_finish_7_tiles`).
* **`bot.py`**: `EruditBot(TrieSearchMixin, MultiWordMixin)` — сборка `gaddag_root` (чистые вложенные `dict` с отключением `gc` на время построения) и выбор оптимального хода `find_best_move(rack)` через `dfs`.
* **`widgets.py`**: базовые PyQt5-виджеты (`TileWidget`, `BoardCell`, `BoardWidget`, `RackFrame`, `RackSlot`, `SpriteActionButton`, `ScoreBoard`, `BagBadge`, `CenterAreaWidget`, `SidebarFrame`).
* **`dialogs.py`**: модальные окна и хелперы (`BlankLetterDialog`, `show_message`, `ask_confirm`).
* **`board_logic.py`**: `BoardLogicMixin` — drag-and-drop, возврат фишек, забор звёзд (`*`) с поля (`reset_taken_stars`, `_find_bot_move_with_stars`) и подсветка хода бота (`highlight_bot_move`).
* **`turn_logic.py`**: `TurnLogicMixin` — цикл хода игрока и бота (`on_turn_clicked`, `make_bot_turn`), оверлей ожидания (`set_bot_thinking`), добор (`refill_rack`) и обмен букв через мешок (`toggle_swap_mode`).
* **`main.py`**: сборка главного окна `EruditMainWindow(QMainWindow, BoardLogicMixin, TurnLogicMixin)`, `start_new_game`, сортировка лотка `sort_rack_tiles` и точка входа.
* **`test_bot.py`**: проверка логики бота (один экземпляр `EruditBot` на прогон), набор из 16 тестовых положений/фишек и проверка максимального результата для них.

---

## 2. Ключевые структуры данных и контракты
* **Координаты поля**: кортежи `(row, col)` в диапазоне `0..14`, центр — `(7, 7)`.
* **Выложенные за ход фишки (`placed`)**: `list[tuple[int, int, str, int]]` -> `(r, c, letter, points)`.
* **Результат поиска бота (`find_best_move`)**: `tuple[placed, score, words, used_indices]` или `None`.
* **Структура GADDAG (`bot.gaddag_root`)**: чистые вложенные `dict` (без классов-узлов); разделитель разворота — `'>'` (`GADDAG_SEP`), признак конца слова — ключ `""` (`"" in node`).
* **Флаги `TileWidget`**:
  * `is_blank: bool` — пустышка (`'*'`). При постановке на доску `letter` меняется на выбранную букву, `points` — на её стоимость, рисуется красная `*` в левом верхнем углу. При возврате в лоток сбрасывается обратно в `'*'`.
  * `locked: bool` — фишка зафиксирована на доске.
  * `tile_style: str | None` — визуальная подсветка хода бота: `'bot'` (`tile_bot`, новые буквы бота), `'used'` (`tile_used`, задействованные буквы старых слов) или `None` (`tile_locked` / `tile_wood`).
  * `selected_for_swap: bool` — выбрана для обмена (рисуется `tile_swap`, слот сдвигается на `-5px` влево).
  * `star_board_pos: tuple[int, int] | None` — координаты клетки, откуда звезда была забрана в текущем ходу.
* **Спрайты в `ATLAS.sprites`**:
  * Фишки: `tile_wood`, `tile_locked`, `tile_used`, `tile_bot`, `tile_swap`.
  * Кнопки/иконки: `hourglass`, `hint_on`, `search_on`, `check_dark`, `check_green`, `btn_round`, `btn_round_pressed`, `flag_white`, `score_vs_bot`.
  * Мешок: `bag_red`, `bag_red_open`, `bag_grey` (генерируется при старте затемнением `bag_red` с коэффициентом `0.45`).

---

## 3. Реализованные правила и механики
1. **Старт партии (`start_new_game`)**: по центру (ряд `7`, столбцы `4..10`) выставляется случайное 7-буквенное слово с перекосом весов в пользу начала словаря (записывается в `used_words`, не вычитается из мешка). Игроку и боту выдаётся по 7 фишек; лоток игрока сортируется через `sort_rack_tiles` (согласные по убыванию очков и алфавиту -> гласные -> `'*'`).
2. **Мульти-слова и уникальность**: за один ход можно составить несколько слов; каждое слово засчитывается только один раз за всю партию (`engine.used_words`). Бонус `+15` очков начисляется за выкладку всех 7 фишек.
3. **Подсветка хода бота (`highlight_bot_move`)**: новые буквы бота рисуются `tile_bot`, все существующие буквы образованных им слов — `tile_used`. Сбрасывается в `tile_locked` при следующем ходе или пропуске игрока.
4. **Забор звезды (`*`) с поля**:
   * Игрок может перетащить обычную букву из лотка на заблокированную звезду с той же буквой (`was_star_cell = True`), забрав `*` в лоток. Забранную `*` обязательно нужно использовать в этом же ходу; при отмене/ПКМ (`reset_taken_stars`) пара возвращается на исходные места.
   * Подмена звезды не считается составлением старого слова заново, если к нему не добавлены новые буквы на пустые клетки.
   * Бот (`_find_bot_move_with_stars`) автоматически забирает все доступные звёзды с поля, если у него есть совпадающие буквы и он может сразу встроить звёзды в свой ход.
5. **Обмен букв через мешок (`BagBadge` / `toggle_swap_mode`)**:
   * При `bag.remaining < 7` мешок рисуется тёмным (`bag_grey`), обмен заблокирован.
   * Первый клик открывает мешок (`bag_red_open`), клики по фишкам в лотке отмечают их для обмена; повторный клик по мешку меняет выбранные фишки и передаёт ход боту (или отменяет обмен, если ничего не выбрано).
6. **UI и управление**: ПКМ возвращает незафиксированные фишки с поля в лоток (или отменяет режим обмена); во время расчётов бота окно перекрывается полупрозрачным оверлеем `bot_overlay` с `Qt.WaitCursor`.

---

## 4. Что ещё не реализовано (план)
* Фоновая инициализация `EruditBot` при запуске окна в `main.py`, чтобы интерфейс открывался мгновенно без ожидания сборки GADDAG.
* Завершение партии (при пустом мешке или двух пропусках хода подряд, объявление победителя).
* Кнопка подсказки хода (`btn_hint` -> `hint_on`).
* Кнопка проверки слова по словарю (`btn_dict` -> `search_on`).
