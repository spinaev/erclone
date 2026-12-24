# Эрудит (PyQt5) — Архитектура и соглашения проекта

Клон русского «Эрудита» (Scrabble) на Python 3 + PyQt5 с ботом-соперником.

## 1. Структура файлов
* **`config.py`**: `BONUS_MAP`, `cut_px(...)`, синглтон `SpriteAtlas` (`ATLAS`, `init_atlas()`).
* **`erdict.py`**: загрузка словаря (`download_dictionary(out_file="ru_words.txt")`), загрузка толкования (`download_description(word, lang="", timeout=15.0) -> str`) и `ErdictError`.
* **`engine.py`**: `RUSSIAN_BAG`, `TileBag`, личные словари (`get_user_dict_dir` -> `~/.local/share/erclone/inc.txt` и `exc.txt`), `GameEngine` (`validate_and_score_move` с `last_unknown_words`, `_calc_word_scores`, `apply_move`, `add_user_word`, `remove_user_word`).
* **`stats.py`**: `VOWELS`, `ALPHABET_ORDER`, `GameStats` — сбор статистики текущей партии и сохранение накопительной статистики за всё время в `~/.local/share/erclone/stats.json`.
* **`bot_trie.py`**: `ALPHABET_BY_FREQ`, `GADDAG_SEP` (`'>'`), `make_fast_rack(...)`, `insert_gaddag_word(...)`, `TrieSearchMixin` (обход GADDAG и `_cross_word_cache`).
* **`bot_multiword.py`**: `MultiWordMixin` (`_generate_valid_blocks`, `_build_cross_blocks`, `_extend_valid_blocks_with_branches`, `_try_finish_7_tiles`).
* **`bot.py`**: `EruditBot(TrieSearchMixin, MultiWordMixin)` — сборка `gaddag_root` (вложенные `dict`) с периодической отдачей GIL (`time.sleep(0.001)` каждые 2500 слов), обновление на лету (`add_word_live`, `clear_cache`) и поиск лучшего хода `find_best_move(rack)`.
* **`widgets.py`**: `TileWidget` (`on_swap_click`, `on_board_click`, контрастный красный угловой бейдж для `*`), `BoardCell`, `BoardWidget`, `RackFrame`, `RackSlot`, `SpriteActionButton`, кликабельный `ScoreBoard` (`clicked = pyqtSignal()`), `BagBadge` (`on_click` для обмена и `on_right_click` для просмотра остатка), `CenterAreaWidget`, `SidebarFrame`.
* **`dialogs.py`**: `BlankLetterDialog`, `MoveHistoryDialog`, `WordDescriptionsDialog` (с кнопкой «Удалить из словаря»), `GameStatsDialog`, `BagContentsDialog`, `show_message`, `ask_confirm`, `ask_game_over` (с кнопкой «Детали»).
* **`board_logic.py`**: `BoardLogicMixin` — drag-and-drop (блокируется при `swap_mode` / `game_over`), возврат фишек, забор звёзд (`reset_taken_stars`, `_find_bot_move_with_stars`), подсветка хода бота (`highlight_bot_move`), просмотр толкований по клику на поле (`on_board_tile_clicked`, `_get_words_through_cell`, `_get_word_description_cached`, `_remove_word_from_user_dict`).
* **`turn_logic.py`**: `TurnLogicMixin` — ходы игрока и бота (`on_turn_clicked` с добавлением новых слов в `inc.txt` и автосбросом неиспользованной `*`, `make_bot_turn`), оверлей (`set_bot_thinking`), добор (`refill_rack`), обмен через мешок (`toggle_swap_mode`), история ходов (`record_history`), обновление индикаторов (`update_action_states`, `_get_unused_taken_star_pos`), сбор событий статистики (`_get_player_rack_letters`) и завершение партии (`finish_game`, `_register_non_word_turn`, `_player_rack_empty`).
* **`main.py`**: `BotInitWorker(QThread)`, `EruditMainWindow(QMainWindow, BoardLogicMixin, TurnLogicMixin)` (отложенный запуск воркера из `showEvent`), `show_move_history`, `show_bag_contents`, `confirm_surrender`, `start_new_game`, `sort_rack_tiles` и точка входа.
* **`test_bot.py`**: тесты бота на 16 позициях.

## 2. Ключевые структуры данных и контракты
* **Координаты**: `(row, col)` в диапазоне `0..14`, центр — `(7, 7)`.
* **Выложенные фишки (`placed`)**: `list[tuple[int, int, str, int]]` -> `(r, c, letter, points)`.
* **Результат поиска бота (`find_best_move`)**: `tuple[placed, score, words, used_indices]` или `None`.
* **GADDAG (`bot.gaddag_root`)**: вложенные `dict`, разделитель `'>'`, конец слова — ключ `""`.
* **Детализация и ошибки проверки в `GameEngine`**:
  * `last_word_scores: list[tuple[str, int]]` и `last_bingo_bonus: int` (`15` за 7 по-настоящему новых фишек `truly_new_placed`, без учёта подменённых `*`, или `0`), заполняются в `validate_and_score_move` и в `apply_move` через `_calc_word_scores` до мутации `self.board`.
  * `last_unknown_words: list[str]` — список слов хода, отсутствующих в словаре при проверке в `validate_and_score_move`.
* **Пользовательские данные (`~/.local/share/erclone/`)**:
  * `inc.txt` (добавленные слова) и `exc.txt` (исключённые слова) — применяются при загрузке словаря и изменяются на лету через `add_user_word` / `remove_user_word`.
  * `stats.json` — накопительная статистика по всем партиям (`games_played`, `player_wins`, `bot_wins`, `draws`, а также по каждой стороне: `drawn_tiles`, `stars_placed`, `all_vowels_hands`, `all_consonants_hands`, `swaps_count`).
* **Состояние партии**:
  * `move_history`: `list[dict]` с полями `turn`, `actor` (`"Старт" | "Игрок" | "Бот"`), `text`, `score`, `words`.
  * `game_over: bool` — блокирует ходы/перетаскивание, переключает `btn_flag` в режим «Новая игра».
  * `final_turn_pending: bool` — игрок потратил все фишки при пустом мешке; боту даётся один ответный ход для равенства ходов.
  * `consecutive_passes: int` и `max_consecutive_passes: int` (по умолчанию `4`) — ходы подряд без составления слов.
* **LRU-кеш толкований (`self._desc_cache`)**: `OrderedDict[str, tuple[str, bool]]` с лимитом `MAX_DESC_CACHE = 200` (кеширует толкования и `"отсутствует в словаре"` при ответе `-2`; сетевые ошибки не кешируются).
* **Флаги `TileWidget`**: `is_blank`, `locked`, `tile_style` (`'bot' | 'used' | None`), `selected_for_swap`, `star_board_pos`, `on_swap_click`, `on_board_click`.
* **Спрайты `ATLAS.sprites`**: `tile_wood`, `tile_locked`, `tile_used`, `tile_bot`, `tile_swap`; `hourglass`, `hint_on`, `search_on`, `check_dark`, `check_green`, `btn_round`, `btn_round_pressed`, `flag_white`, `score_vs_bot`; `bag_red`, `bag_red_open`, `bag_grey`.

## 3. Реализованные правила и механики
1. **Фоновая инициализация бота (`BotInitWorker`)**: сборка `EruditBot` запускается в `QThread` (`QThread.LowPriority`) из `showEvent` после `QApplication.processEvents()`; внутри цикла сборки каждые 2500 слов выполняется `time.sleep(0.001)` для отдачи GIL, чтобы UI не замирал; при раннем ходе `make_bot_turn()` ждёт готовности через `QTimer`.
2. **Старт партии (`start_new_game`)**: в ряд `7` (столбцы `4..10`) ставится случайное 7-буквенное слово (записывается в `used_words` и историю); игроку и боту раздаётся по 7 фишек, лоток игрока сортируется (`sort_rack_tiles`).
3. **Мульти-слова и уникальность**: каждое слово засчитывается один раз за партию (`engine.used_words`); бонус `+15` даётся только за 7 новых фишек (`truly_new_placed`, подменённые на поле `*` в это число не входят).
4. **Редактирование словаря на лету (`inc.txt` / `exc.txt`)**: при попытке игрока сделать ход с отсутствующими в словаре словами (`last_unknown_words`) предлагается добавить их в личный словарь (`inc.txt`, `bot.add_word_live`) и сразу засчитать ход; в окне толкований для любого слова из словаря доступна кнопка «Удалить из словаря» (`exc.txt`, `bot.clear_cache`).
5. **Подсветка хода бота и отображение звёзд (`highlight_bot_move`, `TileWidget.render_tile`)**: новые буквы — `tile_bot`, задействованные буквы старых слов — `tile_used` (сбрасывается при следующем ходе/пропуске игрока); пустышки (`*`) с назначенной буквой выделяются в левом верхнем углу красным круглым бейджем (`#ff0000`) со светлой обводкой и белой `*`.
6. **Забор звезды (`*`) с поля**: игрок может подменить заблокированную `*` совпадающей буквой (замещающая буква сразу блокируется на поле как `tile_locked`); если забранная `*` осталась в лотке и не использована в ходу, предпросмотр очков (`update_action_states`) игнорирует подмену, а при нажатии хода (`on_turn_clicked`), отмене или ПКМ звезда автоматически возвращается на поле (`reset_taken_stars`); бот (`_find_bot_move_with_stars`) использует забранные звёзды автоматически.
7. **Обмен и просмотр остатка в мешке (`BagBadge` -> `toggle_swap_mode` / `BagContentsDialog`)**: ЛКМ по мешку запускает обмен (доступен при `bag.remaining >= 7`, передаёт ход боту и увеличивает `consecutive_passes`); ПКМ открывает окно `BagContentsDialog` в стиле деревянных костяшек с остатком по каждой букве (`bag.tiles + bot_rack`).
8. **Завершение партии (`finish_game` / `ask_game_over`)**: оставшиеся фишки из счёта не вычитаются; соблюдается равное число ходов (`final_turn_pending` при пустом лотке игрока или завершение сразу после опустошения лотка бота); партия также завершается при `consecutive_passes >= max_consecutive_passes`. В диалоге окончания партии доступна кнопка «Детали» (`GameStatsDialog`).
9. **Статистика (`GameStats` / `GameStatsDialog`)**: ведётся за текущую партию и суммарно за все партии в `stats.json` (выпавшие из мешка буквы поштучно, выставленные `*` на поле, руки в начале хода только с гласными или только с согласными без учёта `*`, количество обменов фишек).
10. **История ходов (`ScoreBoard` -> `MoveHistoryDialog`)**: чат-стиль (бот слева, игрок справа, старт/итог по центру) с автопрокруткой вниз; клики по словам или общему счёту хода открывают `WordDescriptionsDialog`; кастомные тултипы работают через `eventFilter`.
11. **Толкования по клику на поле (`on_board_tile_clicked`)**: открывает `WordDescriptionsDialog` для всех слов, проходящих через выбранную клетку.
12. **UI и управление**: ПКМ возвращает незафиксированные фишки в лоток (или отменяет обмен); на время расчётов бота окно перекрывается `bot_overlay` с `Qt.WaitCursor`.

## 4. Что ещё не реализовано (план)
* Кнопка подсказки хода (`btn_hint` -> `hint_on`).
* Кнопка проверки слова по словарю (`btn_dict` -> `search_on`).
