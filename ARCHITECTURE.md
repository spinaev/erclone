# Эрудит (PyQt5) — Архитектура и соглашения

Клон русского «Эрудита» (Scrabble) на Python 3 + PyQt5 с ботом-соперником.

## 1. Структура файлов
* **`config.py`**: `BONUS_MAP`, `resource_path` (`sys._MEIPASS`), `cut_px`, `SpriteAtlas` (`ATLAS`, `init_atlas()`, `data/`), `DEFAULT_SETTINGS`, `load_settings`/`save_settings` (с `window_geometry`).
* **`erdict.py`**: `download_dictionary`, `download_description`, `ErdictError`.
* **`engine.py`**: `RUSSIAN_BAG`, `TileBag`, `load_dictionary` (`~/.local/share/erclone/ru_words.txt`, `inc.txt`, `exc.txt`), `GameEngine` (`base_words`, `words`, `validate_and_score_move`, `last_unknown_words`, `last_word_scores`, `last_bingo_bonus`, `apply_move`, `add_user_word`, `remove_user_word`).
* **`stats.py`**: `VOWELS`, `ALPHABET_ORDER`, `GameStats` (`stats.json`).
* **`bot_trie.py` / `bot_multiword.py` / `bot.py`**: `EruditBot(TrieSearchMixin, MultiWordMixin)` — GADDAG (`'>'`), `add_word_live`, `clear_cache`, `find_best_move(rack, prefer_dump_hard=False, hard_dump_bonus=6)` (сохраняет и приоритизирует блоки с `Ъ`).
* **`widgets.py`**: `TileWidget`, `BoardCell`, `BoardWidget`, `RackFrame`, `RackSlot`, `SpriteActionButton`, `ScoreBoard`, `BagBadge`, `CenterAreaWidget`, `SidebarFrame`, `BotThinkingOverlay` (спиннер + текст, размер по `QFontMetrics`).
* **`dialog_base.py` / `dialogs.py`**: палитра, `StyledDialog`, `BlankLetterDialog`, `show_message`, `ask_confirm`, `show_humiliation_dialog`, `ToastNotification`, `show_toast`.
* **`dialog_dict.py` / `dialog_game.py` / `dialog_info.py`**: `WordDescriptionsDialog` (пометка `(нет в словаре Эрудит)`), `DictSearchDialog` (`MAX_RESULTS = 300`), `BagContentsDialog`, `GameStatsDialog`, `ask_game_over`, `MoveHistoryDialog`, `HintDialog` (`450x450`), `HelpDialog`, `SettingsDialog`.
* **`board_logic.py`**: `BoardLogicMixin` — drag-and-drop, `recall_tiles`, забор `*` (`reset_taken_stars`, `_find_move_with_stars`, `_find_bot_move_with_stars` с `prefer_dump_hard=True`), `highlight_bot_move`, `on_board_tile_clicked`, `_get_word_description_cached`.
* **`turn_logic.py`**: `BotMoveWorker(QThread)`, `TurnLogicMixin` — `on_turn_clicked`, асинхронный `_check_humiliation_move`, `make_bot_turn`, `_on_bot_move_ready`, `_select_bot_swap_indices` (умный обмен `Ъ`), `set_bot_thinking`, `refill_rack`, `toggle_swap_mode`, `record_history`, `update_action_states`, `finish_game`.
* **`save_state.py`**: `SAVE_FORMAT_VERSION`, `build_game_snapshot`, `apply_game_snapshot` (сброс `_hint_used_this_turn`), `save_game_dialog`, `load_game_dialog`.
* **`main.py`**: `ScalableGameView` (`992x736`, мин. `620x460`), `BotInitWorker`, `EruditMainWindow` (геометрия, хоткеи, `closeEvent` с ожиданием `_bot_worker`), асинхронный `show_move_hint` (`_hint_used_this_turn`), `show_move_history`, `show_bag_contents`, `show_dict_search`, `show_settings`, `show_help`, `confirm_surrender`, `start_new_game`, `sort_rack_fn`.
* **`test_bot.py`**: тесты бота на 16 позициях.

## 2. Контракты и данные
* **Поле и фишки**: сцена `992x736`; `(row, col)` в `0..14` (центр `(7, 7)`); `placed`: `list[tuple[r, c, letter, points]]`; `find_best_move(...)` -> `tuple[placed, score, words, used_indices] | None`.
* **Файлы (`~/.local/share/erclone/`)**: `ru_words.txt`, `inc.txt`, `exc.txt`, `stats.json`, `settings.json` (`confirm_move`, `humiliation_mode`, `window_geometry`).
* **Состояние партии**: `move_history`, `game_over`, `final_turn_pending`, `consecutive_passes` (лимит `4`), `_hint_used_this_turn` (`bool`), `_bot_worker` (`BotMoveWorker | None`), `_desc_cache` (LRU 200).

## 3. Ключевые механики
1. **Масштаб и хоткеи**: `ScalableGameView` масштабирует сцену `992x736` (`Ctrl++`/`Ctrl+-`/`Ctrl+0`); `Ctrl+S` — сохранение JSON, `Ctrl+L` — загрузка JSON, `F1` — справка, `Win+F2` — статистика, `Ctrl+Q` — выход.
2. **Асинхронность и UI-уведомления**: `BotInitWorker` грузит словарь в фоне; `make_bot_turn`, `show_move_hint` и `_check_humiliation_move` работают через `BotMoveWorker(QThread)` с оверлеем `BotThinkingOverlay`; ходы/пасы/обмены бота выводятся через неблокирующий `show_toast`.
3. **Стратегия бота для `Ъ`**: для хода бота `prefer_dump_hard=True` (`hard_dump_bonus=6`, в конце мешка `10`) и сохраняются блоки с `Ъ`; если `Ъ` не пристроен и лучший ход `< 10` очков (при безопасном мешке и пасах), бот меняет `Ъ` и неудобные согласные через `_select_bot_swap_indices`.
4. **Правила и `*`**: старт со слова из 7 букв в ряду `7` (`4..10`); слова уникальны за партию; `*` с буквой имеет красный бейдж и подменяется совпадающей буквой с поля; обмен при `remaining >= 7` засчитывается как пас; финал при пустом мешке и опустошении лотка (с равенством ходов) или при 4 пасах подряд без штрафа за остаток.
5. **Подсказка и режим унижения**: `show_move_hint` ставит `_hint_used_this_turn = True` (независимо от результата), чтобы после хода игрока не запускался повторный расчёт в `_check_humiliation_move`; флаг сбрасывается после хода/паса/обмена, при новой игре и загрузке сохранения.
