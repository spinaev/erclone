# Эрудит (PyQt5) — Архитектура и соглашения проекта

Клон классического русского «Эрудита» (Scrabble) на Python 3 + PyQt5 с ботом-соперником.

## 1. Структура файлов
* **`config.py`**: `BONUS_MAP`, `cut_px(...)` и синглтон `SpriteAtlas` (`ATLAS`, `init_atlas()`).
* **`erdict.py`**: загрузка и нормализация словаря (`download_dictionary(out_file="ru_words.txt")`), загрузка толкования слова (`download_description(word, lang="", timeout=15.0) -> str`) и исключение `ErdictError`.
* **`engine.py`**: `RUSSIAN_BAG`, `TileBag` и `GameEngine` (правила, мешок, очки, `used_words`, проверка связности в `validate_and_score_move`, детализация очков по каждому слову в `_calc_word_scores` и `apply_move`).
* **`bot_trie.py`**: `ALPHABET_BY_FREQ`, `GADDAG_SEP` (`'>'`), `make_fast_rack(...)`, `insert_gaddag_word(...)` и `TrieSearchMixin` — обход `dict`-GADDAG от якоря (`gaddag_candidates_from_empty_anchor`, `gaddag_branches_from_anchor`) и кешируемые `cross-checks` (`_cross_word_cache`).
* **`bot_multiword.py`**: `MultiWordMixin` — генерация базовых кандидатов через GADDAG (`_generate_valid_blocks`), достройка крестов (`_build_cross_blocks`), ветвления 1–2 уровня (`_extend_valid_blocks_with_branches`) и достройка до 7 фишек с быстрым `cross_check`-фильтром (`_try_finish_7_tiles`).
* **`bot.py`**: `EruditBot(TrieSearchMixin, MultiWordMixin)` — сборка `gaddag_root` (чистые вложенные `dict` с отключением `gc` на время построения) и выбор оптимального хода `find_best_move(rack)` через `dfs`.
* **`widgets.py`**: базовые PyQt5-виджеты (`TileWidget` с поддержкой `on_swap_click` и `on_board_click`, `BoardCell`, `BoardWidget`, `RackFrame`, `RackSlot`, `SpriteActionButton`, кликабельный `ScoreBoard` с `clicked = pyqtSignal()`, `BagBadge`, `CenterAreaWidget`, `SidebarFrame`).
* **`dialogs.py`**: модальные окна и хелперы (`BlankLetterDialog`, `MoveHistoryDialog`, `WordDescriptionsDialog`, `show_message`, `ask_confirm`).
* **`board_logic.py`**: `BoardLogicMixin` — drag-and-drop, возврат фишек, забор звёзд (`*`) с поля (`reset_taken_stars`, `_find_bot_move_with_stars`), подсветка хода бота (`highlight_bot_move`) и просмотр толкований слов по клику на фишку поля (`on_board_tile_clicked`, `_get_words_through_cell`, `_get_word_description_cached`).
* **`turn_logic.py`**: `TurnLogicMixin` — цикл хода игрока и бота (`on_turn_clicked`, `make_bot_turn` с ожиданием инициализации `self.bot`), оверлей ожидания (`set_bot_thinking`), добор (`refill_rack`), обмен букв через мешок (`toggle_swap_mode`) и запись истории ходов (`record_history`).
* **`main.py`**: фоновый воркер `BotInitWorker(QThread)`, сборка главного окна `EruditMainWindow(QMainWindow, BoardLogicMixin, TurnLogicMixin)`, открытие истории ходов (`show_move_history`), `start_new_game`, сортировка лотка `sort_rack_tiles` и точка входа.
* **`test_bot.py`**: проверка логики бота (один экземпляр `EruditBot` на прогон), набор из 16 тестовых положений/фишек и проверка максимального результата для них.

---

## 2. Ключевые структуры данных и контракты
* **Координаты поля**: кортежи `(row, col)` в диапазоне `0..14`, центр — `(7, 7)`.
* **Выложенные за ход фишки (`placed`)**: `list[tuple[int, int, str, int]]` -> `(r, c, letter, points)`.
* **Результат поиска бота (`find_best_move`)**: `tuple[placed, score, words, used_indices]` или `None`.
* **Структура GADDAG (`bot.gaddag_root`)**: чистые вложенные `dict` (без классов-узлов); разделитель разворота — `'>'` (`GADDAG_SEP`), признак конца слова — ключ `""` (`"" in node`).
* **Детализация очков в `GameEngine`**:
  * `last_word_scores: list[tuple[str, int]]` — список `(слово, очки)` для всех слов последнего подтверждённого хода (заполняется в `apply_move` через `_calc_word_scores` до мутации `self.board`).
  * `last_bingo_bonus: int` — бонус за выкладку 7 новых фишек (`15` или `0`).
* **Запись истории ходов (`self.move_history`)**: список словарей `{"turn": int | "", "actor": "Старт" | "Игрок" | "Бот", "text": str, "score": int | None, "words": list[str]}`.
* **LRU-кеш толкований (`self._desc_cache`)**: `OrderedDict[str, tuple[str, bool]]` с лимитом `MAX_DESC_CACHE = 200` (вытесняет самые старые записи). Кеширует найденные толкования и статус `"отсутствует в словаре"` (при ответе сервера `-2` или пустом ответе); временные сетевые ошибки не кешируются.
* **Флаги и колбэки `TileWidget`**:
  * `is_blank: bool` — пустышка (`'*'`). При постановке на доску `letter` меняется на выбранную букву, `points` — на её стоимость, рисуется красная `*` в левом верхнем углу. При возврате в лоток сбрасывается обратно в `'*'`.
  * `locked: bool` — фишка зафиксирована на доске.
  * `tile_style: str | None` — визуальная подсветка хода бота: `'bot'` (`tile_bot`, новые буквы бота), `'used'` (`tile_used`, задействованные буквы старых слов) или `None` (`tile_locked` / `tile_wood`).
  * `selected_for_swap: bool` — выбрана для обмена (рисуется `tile_swap`, слот сдвигается на `-5px` влево).
  * `star_board_pos: tuple[int, int] | None` — координаты клетки, откуда звезда была забрана в текущем ходу.
  * `on_swap_click` / `on_board_click` — обработчики кликов в лотке (режим обмена) и на доске (просмотр толкований).
* **Спрайты в `ATLAS.sprites`**:
  * Фишки: `tile_wood`, `tile_locked`, `tile_used`, `tile_bot`, `tile_swap`.
  * Кнопки/иконки: `hourglass`, `hint_on`, `search_on`, `check_dark`, `check_green`, `btn_round`, `btn_round_pressed`, `flag_white`, `score_vs_bot`.
  * Мешок: `bag_red`, `bag_red_open`, `bag_grey` (генерируется при старте затемнением `bag_red` с коэффицитом `0.45`).

---

## 3. Реализованные правила и механики
1. **Фоновая инициализация бота (`BotInitWorker`)**: при запуске `EruditMainWindow` интерфейс открывается сразу (`self.bot = None`), а сборка `EruditBot(self.engine)` выполняется в отдельном `QThread`. Если игрок завершает первый ход до окончания сборки, `make_bot_turn()` ожидает готовности через `QTimer.singleShot(100, ...)` при активном `bot_overlay`.
2. **Старт партии (`start_new_game`)**: по центру (ряд `7`, столбцы `4..10`) выставляется случайное 7-буквенное слово с перекосом весов в пользу начала словаря (записывается в `used_words`, не вычитается из мешка). Игроку и боту выдаётся по 7 фишек; лоток игрока сортируется через `sort_rack_tiles` (согласные по убыванию очков и алфавиту -> гласные -> `'*'`).
3. **Мульти-слова и уникальность**: за один ход можно составить несколько слов; каждое слово засчитывается только один раз за всю партию (`engine.used_words`). Бонус `+15` очков начисляется за выкладку всех 7 новых фишек (`truly_new`).
4. **Подсветка хода бота (`highlight_bot_move`)**: новые буквы бота рисуются `tile_bot`, все существующие буквы образованных им слов — `tile_used`. Сбрасывается в `tile_locked` при следующем ходе или пропуске игрока.
5. **Забор звезды (`*`) с поля**:
   * Игрок может перетащить обычную букву из лотка на заблокированную звезду с той же буквой (`was_star_cell = True`), забрав `*` в лоток. Забранную `*` обязательно нужно использовать в этом же ходу; при отмене/ПКМ (`reset_taken_stars`) пара возвращается на исходные места.
   * Подмена звезды не считается составлением старого слова заново, если к нему не добавлены новые буквы на пустые клетки.
   * Бот (`_find_bot_move_with_stars`) автоматически забирает все доступные звёзды с поля, если у него есть совпадающие буквы и он может сразу встроить звёзды в свой ход.
6. **Обмен букв через мешок (`BagBadge` / `toggle_swap_mode`)**:
   * При `bag.remaining < 7` мешок рисуется тёмным (`bag_grey`), обмен заблокирован.
   * Первый клик открывает мешок (`bag_red_open`), клики по фишкам в лотке отмечают их для обмена; повторный клик по мешку меняет выбранные фишки и передаёт ход боту (или отменяет обмен, если ничего не выбрано).
7. **История ходов (`ScoreBoard` -> `MoveHistoryDialog`)**:
   * Клик по табло счёта открывает окно истории в стиле мессенджера (бот слева, игрок справа, стартовое слово по центру).
   * Для результативных ходов отображается общий балл (`+103`) и детализация по словам (`КУШ [+35], ШИ [+31], Бонус: +15`).
   * И отдельные слова, и общий счёт хода кликабельны: открывают `WordDescriptionsDialog` (для одного слова или для всех слов хода разом) через общий LRU-кеш `_get_word_description_cached`; кастомные тултипы отрисовываются через `eventFilter` (`QEvent.ToolTip` -> `QToolTip.showText`).
8. **Толкования слов по клику на поле (`on_board_tile_clicked` -> `WordDescriptionsDialog`)**:
   * Клик без перетаскивания по любой букве на поле находит горизонтальное и/или вертикальное слово, проходящее через эту клетку, запрашивает толкования через `erdict.download_description` с курсором ожидания и кеширует результат в `_desc_cache` (LRU до 200 записей).
9. **UI и управление**: ПКМ возвращает незафиксированные фишки с поля в лоток (или отменяет режим обмена); во время расчётов бота окно перекрывается полупрозрачным оверлеем `bot_overlay` с `Qt.WaitCursor`.

---

## 4. Что ещё не реализовано (план)
* Завершение партии (при пустом мешке или двух пропусках хода подряд, объявление победителя).
* Кнопка подсказки хода (`btn_hint` -> `hint_on`).
* Кнопка проверки слова по словарю (`btn_dict` -> `search_on`).
