# Эрудит (PyQt5) — Архитектура и соглашения

Клон русского «Эрудита» (Scrabble) на Python 3 + PyQt5 с ботом-соперником.

## 1. Структура файлов
* **`config.py`**: `BONUS_MAP`, `resource_path(rel_path)` (с поддержкой `sys._MEIPASS`), `cut_px(...)`, синглтон `SpriteAtlas` (`ATLAS`, `init_atlas()`, ресурсы из `data/` включая `settings.png`), настройки `DEFAULT_SETTINGS`, `get_settings_path`, `load_settings`, `save_settings` (включая валидацию `window_geometry`).
* **`erdict.py`**: `download_dictionary(out_file=...)`, `download_description(word, lang="", timeout=15.0) -> str`, `ErdictError`.
* **`engine.py`**: `RUSSIAN_BAG`, `TileBag`, `load_dictionary` (хранит/обновляет `ru_words.txt` в `~/.local/share/erclone/`, при отсутствии копирует из `data/ru_words.txt` через `resource_path`), личные словари (`inc.txt`, `exc.txt`), `GameEngine` (`validate_and_score_move` с `last_unknown_words`, `_calc_word_scores`, `apply_move`, `add_user_word`, `remove_user_word`).
* **`stats.py`**: `VOWELS`, `ALPHABET_ORDER`, `GameStats` — статистика текущей партии и накопительная в `~/.local/share/erclone/stats.json`.
* **`bot_trie.py`**: `ALPHABET_BY_FREQ`, `GADDAG_SEP` (`'>'`), `make_fast_rack`, `insert_gaddag_word`, `TrieSearchMixin` (`_cross_word_cache`).
* **`bot_multiword.py`**: `MultiWordMixin` (`_generate_valid_blocks`, `_build_cross_blocks`, `_extend_valid_blocks_with_branches`, `_try_finish_7_tiles`).
* **`bot.py`**: `EruditBot(TrieSearchMixin, MultiWordMixin)` — сборка `gaddag_root` (с `time.sleep(0.001)` каждые 2500 слов), `add_word_live`, `clear_cache`, `find_best_move(rack)`.
* **`widgets.py`**: `TileWidget` (красный угловой бейдж для `*`, масштабирование превью drag-and-drop по трансформации `QGraphicsView`), `BoardCell`, `BoardWidget`, `RackFrame`, `RackSlot`, `SpriteActionButton` (поддержка `custom_pixmap` для штатных иконок `QStyle`), кликабельный `ScoreBoard`, `BagBadge` (ЛКМ — обмен, ПКМ — остаток), `CenterAreaWidget`, `SidebarFrame`.
* **`dialogs.py`**:
  * База и хелперы: `StyledDialog` (палитра `#0e2a2c` + рамка `#d49b3b`), `make_action_button`, `make_styled_scroll_area`, `render_wood_tile_pixmap`, `_MiniBoardPreview`, `_StyledCheckBox`, `_build_styled_msgbox`.
  * Окна и сообщения: `BlankLetterDialog`, `MoveHistoryDialog`, `WordDescriptionsDialog` (кнопка «Удалить из словаря»), `DictSearchDialog` (3 режима поиска по словарю), `HintDialog` (подсказка хода на уменьшенной копии доски), `HelpDialog` (краткая справка по управлению и горячим клавишам), `SettingsDialog` (настройки игры), `GameStatsDialog`, `BagContentsDialog`, `show_message`, `ask_confirm`, `ask_game_over` (кнопка «Детали»), `show_humiliation_dialog` (кнопка «Показать»).
* **`board_logic.py`**: `BoardLogicMixin` — drag-and-drop, возврат фишек (`recall_tiles`), забор `*` с поля (`reset_taken_stars`, `_find_move_with_stars`, `_find_bot_move_with_stars`), `highlight_bot_move`, клик по фишке на поле (`on_board_tile_clicked`, `_get_word_description_cached`, `_remove_word_from_user_dict`).
* **`turn_logic.py`**: `TurnLogicMixin` — ходы (`on_turn_clicked`, `_check_humiliation_move`, `make_bot_turn`), `bot_overlay`, `refill_rack`, `toggle_swap_mode`, `record_history`, `update_action_states`, `finish_game`.
* **`main.py`**: `ScalableGameView(QGraphicsView)` (пропорциональное масштабирование базовой сцены `992x736` и проброс drag-and-drop/ПКМ), `BotInitWorker(QThread)`, `EruditMainWindow` (сохранение/восстановление геометрии окна, горячие клавиши, подтверждение выхода при активной партии), `show_move_history`, `show_bag_contents`, `show_dict_search`, `show_move_hint`, `show_settings`, `show_help`, `confirm_surrender`, `start_new_game`, `sort_rack_tiles`.
* **`test_bot.py`**: тесты бота на 16 позициях.

## 2. Контракты и данные
* **Поле и фишки**: базовый размер сцены `992x736` (минимум окна `620x460`); координаты `(row, col)` в `0..14` (центр `(7, 7)`); `placed`: `list[tuple[r, c, letter, points]]`; `find_best_move` -> `tuple[placed, score, words, used_indices] | None`.
* **GADDAG (`bot.gaddag_root`)**: вложенные `dict`, разделитель `'>'`, конец слова — `""`.
* **Проверка в `GameEngine`**: `last_word_scores`, `last_bingo_bonus` (`15` за 7 новых фишек без учёта подменённых `*`), `last_unknown_words`.
* **Файлы пользователя (`~/.local/share/erclone/`)**: `ru_words.txt`, `inc.txt`, `exc.txt`, `stats.json`, `settings.json` (`confirm_move`: `bool`, `humiliation_mode`: `bool`, `window_geometry`: `dict[x, y, w, h, maximized]`); ресурсы и базовый словарь лежат в `data/` и разрешаются через `resource_path()`.
* **Состояние партии**: `move_history` (`turn`, `actor`, `text`, `score`, `words`), `game_over`, `final_turn_pending`, `consecutive_passes` (лимит `4`), LRU-кеш толкований `self._desc_cache` (200 записей).
* **Поиск (`DictSearchDialog`)**: `_last_query`, `_last_mode`, `MAX_RESULTS = 300`.

## 3. Ключевые механики
1. **Масштабирование и окно**: `ScalableGameView` рендерит контейнер `992x736` через `QGraphicsScene` с сохранением пропорций (`QTransform.fromScale`), пересчитывая drag-and-drop по `mapToScene()` и масштабируя превью фишки в `TileWidget`; позиция внешней рамки (`x`, `y`) и размер (`w`, `h`) сохраняются в `settings.json` при закрытии.
2. **Горячие клавиши**: `Ctrl++` / `Ctrl+-` — изменение масштаба окна на `10%`, `Ctrl+0` — сброс в `992x736`, `F1` — справка (`HelpDialog`), `Win+F2` — статистика (`GameStatsDialog`), `Ctrl+Q` — выход (с запросом подтверждения при незавершённой партии с ходами).
3. **Фоновая сборка бота**: `BotInitWorker` стартует из `showEvent` с отдачей GIL; `make_bot_turn()` ждёт готовности через `QTimer`.
4. **Старт и правила**: в ряд `7` (`4..10`) ставится случайное слово из 7 букв; слова уникальны за партию (`used_words`); при неизвестных словах игрока предлагается добавить их в `inc.txt`.
5. **Звёзды (`*`) и подсветка**: на поле `*` с буквой имеет красный бейдж; заблокированную `*` можно подменить совпадающей буквой (при неиспользовании `*` возвращается на поле; бот, подсказка и проверка упущенной выгоды учитывают забранные `*` через `_find_move_with_stars`). Ход бота подсвечивается `tile_bot` и `tile_used`.
6. **Мешок и финал**: ЛКМ по мешку — обмен (при `remaining >= 7`, засчитывается как пас), ПКМ — `BagContentsDialog`. Конец партии при пустом мешке и опустошении лотка (с соблюдением равенства ходов) или при 4 пасах подряд; остаток фишек не вычитается.
7. **Словарь, история, толкования, подсказка, справка и настройки**: клик по фишке на поле или слову/счёту в `MoveHistoryDialog` открывает `WordDescriptionsDialog`. `DictSearchDialog` (`btn_dict`) ищет по маске (`*`/`?`), `re` и анаграммам из букв (включая кнопку «Из лотка») и запоминает запрос/режим. `HintDialog` (`btn_hint`) рассчитывает лучший ход для полных 7 фишек руки без изменения текущей раскладки на поле и отображает его на уменьшенной копии доски `450x450`. `HelpDialog` (`btn_help`) показывает краткую справку по управлению и горячим клавишам. `SettingsDialog` (`btn_settings`) управляет подтверждением хода (`confirm_move`) и «режимом унижения» (`humiliation_mode`), который после хода игрока сравнивает набранные очки с лучшим доступным ходом и при упущенной выгоде открывает `show_humiliation_dialog` с переходом в `HintDialog`.
