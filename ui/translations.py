"""Shared English and Polish UI text catalog."""

import re
from string import Formatter
from typing import FrozenSet, Optional

DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = ("en", "pl")
LANGUAGE_SETTING_KEY = "ui_language"


_TEXTS = {
    "app.chooser_title": {
        "en": "Spotify Sorter ELO — Playlists",
        "pl": "Spotify Sorter ELO — wybór playlisty",
    },
    "app.sort_title": {
        "en": "Spotify Sorter ELO — {name}",
        "pl": "Spotify Sorter ELO — {name}",
    },
    "language.english": {"en": "EN", "pl": "EN"},
    "language.polish": {"en": "PL", "pl": "PL"},
    "chooser.heading": {"en": "Your playlists", "pl": "Twoje playlisty"},
    "chooser.subtitle": {
        "en": "Choose a playlist to sort.",
        "pl": "Wybierz playlistę, którą chcesz sortować.",
    },
    "chooser.refresh": {"en": "Refresh", "pl": "Odśwież"},
    "chooser.presorted": {"en": "Pre-sorted", "pl": "Wstępnie posortowana"},
    "chooser.presorted_hint": {
        "en": "— seed ratings from playlist order (only for playlists with no comparison history)",
        "pl": "— ratingi startowe wg kolejności playlisty (tylko gdy playlista nie ma historii porównań)",
    },
    "chooser.empty": {
        "en": "No playlists were found in your Spotify account.",
        "pl": "Nie znaleziono playlist na Twoim koncie Spotify.",
    },
    "chooser.select": {"en": "Select", "pl": "Wybierz"},
    "playlist.count_unknown": {"en": "? tracks", "pl": "? utworów"},
    "playlist.count_one": {"en": "{count} track", "pl": "{count} utwór"},
    "playlist.count_many": {"en": "{count} tracks", "pl": "{count} utworów"},
    "playlist.count_few": {"en": "{count} tracks", "pl": "{count} utwory"},
    "loading.list_title": {
        "en": "Loading playlists",
        "pl": "Ładowanie listy playlist",
    },
    "loading.initial_list": {
        "en": "Connecting to Spotify…",
        "pl": "Łączenie ze Spotify…",
    },
    "loading.initial_playlist": {
        "en": "Loading playlist data…",
        "pl": "Pobieranie danych playlisty…",
    },
    "loading.list_progress_unknown": {
        "en": "Playlists loaded: {loaded}",
        "pl": "Pobrano playlist: {loaded}",
    },
    "loading.list_progress": {
        "en": "Loaded {loaded} of {total} playlists",
        "pl": "Załadowano {loaded} z {total} playlist",
    },
    "loading.track_progress_unknown": {
        "en": "Tracks loaded: {loaded}",
        "pl": "Załadowano {loaded} utworów",
    },
    "loading.track_progress": {
        "en": "Loaded {loaded} of {total} tracks",
        "pl": "Załadowano {loaded} z {total} utworów",
    },
    "loading.playlist_title": {
        "en": "Loading playlist {name}",
        "pl": "Ładowanie playlisty {name}",
    },
    "loading.playlist_title_empty": {
        "en": "Loading playlist",
        "pl": "Ładowanie playlisty",
    },
    "loading.title": {"en": "Loading…", "pl": "Ładowanie…"},
    "loading.retry": {"en": "Try again", "pl": "Spróbuj ponownie"},
    "loading.back": {
        "en": "Back to playlists",
        "pl": "Wróć do wyboru playlist",
    },
    "loading.refresh_list": {
        "en": "Refresh playlist list",
        "pl": "Odśwież listę playlist",
    },
    "loading.error": {
        "en": "Loading failed",
        "pl": "Nie udało się załadować",
    },
    "loading.list_error_title": {
        "en": "Could not load playlists",
        "pl": "Nie udało się pobrać listy playlist",
    },
    "loading.playlist_error_title": {
        "en": "Could not load playlist",
        "pl": "Nie udało się załadować playlisty",
    },
    "loading.list_error": {
        "en": "Could not load playlists.",
        "pl": "Nie udało się pobrać listy playlist.",
    },
    "loading.prepare_sort_error": {
        "en": "Could not prepare playlist sorting: {detail}",
        "pl": "Nie udało się przygotować sortowania playlisty: {detail}",
    },
    "error.fetch_list": {
        "en": "Could not load {what}: {detail}",
        "pl": "Nie udało się pobrać {what}: {detail}",
    },
    "error.what_playlists": {"en": "the playlist list", "pl": "listy playlist"},
    "error.what_playlist": {"en": "the playlist", "pl": "playlisty"},
    "error.fetch_http": {
        "en": "Could not load data from Spotify (HTTP {status}).",
        "pl": "Nie udało się pobrać danych ze Spotify (HTTP {status}).",
    },
    "error.spotify_request": {
        "en": "Spotify rejected the request: {detail}",
        "pl": "Spotify odrzuciło zapytanie: {detail}",
    },
    "error.auth": {
        "en": "Spotify authorization expired or is incomplete. Restart the app and sign in again.",
        "pl": "Autoryzacja Spotify wygasła lub jest niepełna — uruchom aplikację ponownie i zaloguj się.",
    },
    "error.playlist_read_scope": {
        "en": "Spotify denied access to the playlist or playlist list. Check the SCOPE_MASTER permissions in .env.",
        "pl": "Spotify odmówiło dostępu do playlisty lub listy playlist (sprawdź uprawnienia SCOPE_MASTER w .env).",
    },
    "error.playlist_not_found": {
        "en": "The playlist was not found on Spotify; it may have been deleted or its ID changed.",
        "pl": "Nie znaleziono playlisty na Spotify (mógł zostać usunięty lub zmienił się ID).",
    },
    "error.rate_limit": {
        "en": "Spotify is temporarily rate-limiting requests. Wait a moment and try again.",
        "pl": "Spotify chwilowo ograniczyło liczbę zapytań — odczekaj chwilę i spróbuj ponownie.",
    },
    "sync.new": {"en": "new tracks: {count}", "pl": "nowe utwory: {count}"},
    "sync.removed": {"en": "removed: {count}", "pl": "usunięte: {count}"},
    "sync.reactivated": {"en": "restored: {count}", "pl": "przywrócone: {count}"},
    "publish.error.empty": {
        "en": "The Spotify playlist is empty — there is nothing to sort.",
        "pl": "Playlista na Spotify jest pusta — nie ma czego sortować.",
    },
    "publish.error.unknown": {
        "en": "Could not publish the playlist order: {detail}",
        "pl": "Nie udało się opublikować kolejności: {detail}",
    },
    "sort.removal": {
        "en": "Mark for removal",
        "pl": "Zaznacz do usunięcia",
    },
    "sort.vote": {"en": "Choose", "pl": "Wybieram"},
    "sort.play_start": {"en": "▶  From 0:00 ({shortcut})", "pl": "▶  Od 0:00 ({shortcut})"},
    "sort.play_minute": {"en": "▶  From 1:00 ({shortcut})", "pl": "▶  Od 1:00 ({shortcut})"},
    "sort.back": {
        "en": "Back to playlists",
        "pl": "Powrót do wyboru playlist",
    },
    "sort.auto_open": {
        "en": "Open this playlist on startup",
        "pl": "Otwieraj na tej playliście",
    },
    "sort.matchmaking": {"en": "Pairing:", "pl": "Dobór par:"},
    "matchmaking.mini_tournament": {
        "en": "Mini-tournament (default)",
        "pl": "Mini-turniej (domyślny)",
    },
    "matchmaking.balanced": {"en": "Fewest games", "pl": "Najmniej gier"},
    "matchmaking.keep_one": {"en": "Keep one", "pl": "Zachowaj jedno"},
    "matchmaking.random": {"en": "Random", "pl": "Losowy"},
    "sort.auto_pause": {"en": "Auto-pause", "pl": "Auto-pauza"},
    "sort.pause": {"en": "⏸  Pause", "pl": "⏸  Pauza"},
    "sort.draw": {"en": "Draw (↓)", "pl": "Remis (↓)"},
    "sort.publish": {"en": "Update on Spotify", "pl": "Aktualizuj na Spotify"},
    "sort.reset_ratings": {"en": "Reset ratings…", "pl": "Reset ratingów…"},
    "sort.reset_marks": {"en": "Reset marks…", "pl": "Reset oznaczeń…"},
    "ranking.title": {"en": "ELO ranking", "pl": "Ranking ELO"},
    "ranking.position": {"en": "No.", "pl": "Nr"},
    "ranking.track": {"en": "Track", "pl": "Utwór"},
    "ranking.elo_games": {"en": "ELO (games)", "pl": "ELO (gry)"},
    "ranking.empty": {
        "en": "There are no tracks in this playlist.",
        "pl": "Brak utworów na playliście.",
    },
    "track.unknown_artist": {"en": "Unknown artist", "pl": "Nieznany artysta"},
    "cover.local": {"en": "LOCAL FILE", "pl": "PLIK LOKALNY"},
    "cover.missing": {"en": "NO COVER", "pl": "BRAK OKŁADKI"},
    "cover.loading": {"en": "LOADING…", "pl": "ŁADOWANIE..."},
    "progress.summary": {
        "en": "Progress: tracks with at least {min_games} games: {ready}/{active} • minimum games: {floor}",
        "pl": "Postęp: utwory z min. {min_games} grami: {ready}/{active} • min. gier: {floor}",
    },
    "progress.too_few": {
        "en": "Not enough tracks to compare (at least 2 are required).",
        "pl": "Za mało utworów do porównania (potrzebne co najmniej 2).",
    },
    "progress.ready": {
        "en": "✓ Ready to sort! You can keep comparing to refine the results.",
        "pl": "✓ Gotowe do sortowania! Możesz porównywać dalej, aby doprecyzować wyniki.",
    },
    "progress.collecting": {
        "en": "Collecting comparisons — choose the track you like more.",
        "pl": "Zbieranie porównań — wybierz utwór, który bardziej Ci się podoba.",
    },
    "progress.stats": {
        "en": "Comparisons: {votes} • active tracks: {active} • local files: {local}",
        "pl": "Porównania: {votes} • aktywne utwory: {active} • pliki lokalne: {local}",
    },
    "progress.header": {
        "en": "Playlist ID: {playlist_id} • {active} active tracks • {votes} comparisons",
        "pl": "ID playlisty: {playlist_id} • {active} aktywnych utworów • {votes} porównań",
    },
    "playback.unavailable": {
        "en": "Playback is unavailable.",
        "pl": "Odtwarzanie jest niedostępne.",
    },
    "playback.local": {
        "en": "Local files cannot be played through Spotify.",
        "pl": "Pliki lokalne nie mogą być odtwarzane przez Spotify.",
    },
    "playback.connecting": {"en": "Connecting to Spotify…", "pl": "Łączenie ze Spotify…"},
    "playback.stopping": {"en": "Pausing…", "pl": "Zatrzymywanie…"},
    "playback.playing": {"en": "▶ Playing: {name} (from {position})", "pl": "▶ Gra: {name} (od {position})"},
    "playback.paused": {"en": "⏸ Paused", "pl": "⏸ Zatrzymano"},
    "playback.auto_paused": {"en": "⏸ Paused after vote", "pl": "⏸ Zatrzymano po wyborze"},
    "playback.error.local": {"en": "Local files cannot be played through Spotify.", "pl": "Pliki lokalne nie mogą być odtwarzane przez Spotify."},
    "playback.error.premium_required": {"en": "Playback requires Spotify Premium.", "pl": "Odtwarzanie z aplikacji wymaga konta Spotify Premium."},
    "playback.error.device": {"en": "No available Spotify device was found. Open Spotify on a phone or computer and try again.", "pl": "Nie znaleziono aktywnego urządzenia Spotify. Otwórz aplikację Spotify na telefonie lub komputerze i spróbuj ponownie."},
    "playback.error.auth": {"en": "Spotify authorization expired or is incomplete. Restart the app and sign in again.", "pl": "Autoryzacja Spotify wygasła lub jest niepełna — uruchom aplikację ponownie."},
    "playback.error.rate_limit": {"en": "Spotify is temporarily rate-limiting requests. Wait a moment and try again.", "pl": "Spotify chwilowo ograniczyło liczbę zapytań — odczekaj chwilę i spróbuj ponownie."},
    "playback.error.unavailable": {"en": "This track is not available in your Spotify market{market}.", "pl": "Utwór nie jest dostępny w Twoim rynku Spotify{market}."},
    "playback.error.restricted": {"en": "Spotify rejected playback because the track or device is restricted.", "pl": "Spotify odrzuciło odtwarzanie (utwór niedostępny lub ograniczenie urządzenia/konta)."},
    "playback.error.forbidden": {"en": "Spotify denied playback. Check your Premium account and track availability.", "pl": "Spotify odmówiło odtwarzania (sprawdź konto Premium i dostępność utworu)."},
    "playback.error.unknown": {"en": "Could not complete the Spotify playback operation.", "pl": "Nie udało się wykonać operacji odtwarzania."},
    "playback.error.details": {"en": "Technical details: {detail}", "pl": "Szczegóły techniczne: {detail}"},
    "sort.busy_back": {
        "en": "Publishing is in progress. Wait for it to finish before returning to playlists.",
        "pl": "Publikowanie w toku — poczekaj na zakończenie, zanim wrócisz do wyboru playlist.",
    },
    "sort.busy_close": {
        "en": "Publishing is in progress. Wait for it to finish before closing the window.",
        "pl": "Publikowanie w toku — poczekaj na zakończenie, zanim zamkniesz okno.",
    },
    "dialog.reset_ratings_title": {"en": "Reset ratings", "pl": "Reset ratingów"},
    "dialog.reset_ratings_question": {
        "en": "Reset all ratings and comparison history for this playlist?\n\n",
        "pl": "Zresetować wszystkie ratingi i historię porównań tej playlisty?\n\n",
    },
    "dialog.reset_presorted": {
        "en": "• All active tracks will receive ratings based on the playlist's starting order (F9 positional seed) and 0 games.\n",
        "pl": "• Wszystkie aktywne utwory dostaną ratingi wg kolejności startowej playlisty (seed pozycyjny F9) i 0 gier.\n",
    },
    "dialog.reset_default": {
        "en": "• All active tracks will receive {rating} ELO and 0 games.\n",
        "pl": "• Wszystkie aktywne utwory dostaną {rating} ELO i 0 gier.\n",
    },
    "dialog.reset_history": {
        "en": "• Comparison history will be deleted and cannot be restored.\n",
        "pl": "• Historia porównań zostanie usunięta (nie da się jej cofnąć).\n",
    },
    "dialog.reset_backup": {
        "en": "• A database backup will be created in data/backups/ before resetting.\n",
        "pl": "• Przed resetem automatycznie powstanie kopia bazy w data/backups/.\n",
    },
    "dialog.reset_playlist": {
        "en": "• The playlist order on Spotify will not change.\n\n",
        "pl": "• Kolejność playlisty na Spotify pozostanie bez zmian.\n\n",
    },
    "dialog.continue": {"en": "Continue?", "pl": "Kontynuować?"},
    "dialog.reset_marks_title": {"en": "Reset removal marks", "pl": "Reset oznaczeń"},
    "dialog.reset_marks_question": {
        "en": "Clear all removal marks for this playlist?\n\n• Ratings and comparison history will remain unchanged.\n• Marks can be restored by marking tracks again.\n\nContinue?",
        "pl": "Wyczyścić wszystkie oznaczenia do usunięcia tej playlisty?\n\n• Ratingi i historia porównań pozostaną bez zmian.\n• Zmianę można cofnąć, ponownie oznaczając utwory.\n\nKontynuować?",
    },
    "dialog.cancel": {"en": "Cancel", "pl": "Anuluj"},
    "dialog.yes": {"en": "Yes", "pl": "Tak"},
    "dialog.no": {"en": "No", "pl": "Nie"},
    "dialog.ok": {"en": "OK", "pl": "OK"},
    "dialog.error_title": {"en": "Error", "pl": "Błąd"},
    "dialog.vote_save_title": {"en": "Save error", "pl": "Błąd zapisu"},
    "dialog.vote_save_error": {
        "en": "Could not save your choice:\n{detail}",
        "pl": "Nie udało się zapisać wyboru:\n{detail}",
    },
    "dialog.unremovable_title": {
        "en": "Some items could not be removed",
        "pl": "Niektórych pozycji nie usunięto",
    },
    "dialog.unremovable": {
        "en": "{count} marked local files or items without a Spotify track ID could not be removed from Spotify. They remain in the playlist and are still marked.",
        "pl": "{count} oznaczonych plików lokalnych lub pozycji bez Spotify track ID nie można usunąć ze Spotify. Pozostały na playliście i nadal są oznaczone.",
    },
    "status.reset_error": {
        "en": "⚠ Could not reset ratings: {detail}",
        "pl": "⚠ Nie udało się zresetować ratingów: {detail}",
    },
    "status.reset_marks_error": {
        "en": "⚠ Could not reset removal marks: {detail}",
        "pl": "⚠ Nie udało się zresetować oznaczeń: {detail}",
    },
    "status.reset_marks_success": {
        "en": "Cleared removal marks: {count} tracks.",
        "pl": "Wyczyszczono oznaczenia do usunięcia: {count} utworów.",
    },
    "status.publish_empty": {
        "en": "The playlist is empty — there is nothing to sort.",
        "pl": "Playlista jest pusta — nie ma czego sortować.",
    },
    "status.publish_start": {"en": "Publishing: connecting to Spotify…", "pl": "Publikowanie: łączenie ze Spotify…"},
    "status.publish_progress": {"en": "Publishing: moved {done}/{total} items…", "pl": "Publikowanie: przesunięto {done}/{total} pozycji…"},
    "status.publish_verify": {"en": "Publishing: order is already current — verifying…", "pl": "Publikowanie: kolejność już aktualna — weryfikuję…"},
    "status.publish_button_progress": {"en": "Publishing… {done}/{total}", "pl": "Publikowanie… {done}/{total}"},
    "status.publish_button": {"en": "Publishing…", "pl": "Publikowanie…"},
    "status.publish_error": {"en": "Publishing failed: {detail}", "pl": "Błąd publikacji: {detail}"},
    "status.publish_generic_error": {"en": "Could not publish the playlist order: {detail}", "pl": "Nie udało się opublikować kolejności: {detail}"},
    "status.publish_success": {"en": "Updated order: {items} items, {moves} moves", "pl": "Zaktualizowano kolejność: {items} pozycji, {moves} przesunięć"},
    "status.publish_removed": {"en": ", removed {count} marked occurrences", "pl": ", usunięto {count} oznaczonych wystąpień"},
    "status.publish_detected_before": {"en": "playlist changes were detected before publishing ({changes}) — new tracks received {rating} ELO and the order was recalculated", "pl": "przed publikacją wykryto zmiany playlisty ({changes}) — nowe utwory dostały {rating} ELO, a kolejność przeliczono"},
    "status.publish_detected_during": {"en": "the Spotify playlist changed during publishing ({changes}) — local state was synchronized with the read-back", "pl": "w trakcie publikacji playlista zmieniła się na Spotify ({changes}) — lokalny stan zsynchronizowano z odczytanym"},
    "status.publish_mismatch_position": {"en": "first mismatch at position {index}: expected {expected}, found {actual}", "pl": "pierwsza różnica na pozycji {index}: oczekiwano {expected}, jest {actual}"},
    "status.publish_mismatch_count": {"en": "the number of items does not match the expected count", "pl": "liczba pozycji różni się od oczekiwanej"},
    "status.publish_mismatch": {"en": "The Spotify order does not match the expected order ({where}). The playlist may have changed during publishing. Local state was synchronized with the read-back — try again.", "pl": "Kolejność na Spotify nie zgadza się z oczekiwaną ({where}). Playlista mogła zostać zmieniona w trakcie publikacji. Lokalny stan zsynchronizowano z odczytem — spróbuj ponownie."},
    "status.publish_extra_changes": {"en": " Detected playlist changes: {changes}.", "pl": " Wykryte zmiany playlisty: {changes}."},
    "status.reset.success_prefix": {"en": "[{stamp}] Ratings reset: {count} tracks", "pl": "[{stamp}] Zresetowano ratingi: {count} utworów"},
    "status.reset.initial": {"en": " after starting at {rating} ELO. Database backup: {backup}", "pl": " po {rating} ELO. Kopia bazy: {backup}"},
    "status.reset.positional": {"en": " using starting playlist order ({top}–{bottom} ELO). Database backup: {backup}", "pl": " wg kolejności startowej ({top}–{bottom} ELO). Kopia bazy: {backup}"},
    "status.reset.positional_empty": {"en": " using starting playlist order. Database backup: {backup}", "pl": " wg kolejności startowej. Kopia bazy: {backup}"},
    "status.last_draw": {"en": "Last comparison: draw — {left} • {right}", "pl": "Ostatnie porównanie: remis — {left} • {right}"},
    "status.last_vote": {"en": "Last choice: {winner} wins ({winner_before} → {winner_after} ELO) • {loser} loses ({loser_before} → {loser_after} ELO)", "pl": "Ostatni wybór: wygrywa {winner} ({winner_before} → {winner_after} ELO) • przegrywa {loser} ({loser_before} → {loser_after} ELO)"},
    "status.startup_title": {"en": "Spotify Sorter ELO — startup error", "pl": "Spotify Sorter ELO — błąd startu"},
    "status.startup_import_error": {"en": "Could not load configuration or modules:\n{detail}", "pl": "Nie udało się załadować konfiguracji lub modułów:\n{detail}"},
    "status.startup_hints": {
        "en": "\n\nTroubleshooting:\n• Check the values in .env.\n• Make sure SCOPE_MASTER includes all permissions from .env.example.\n• On first launch Spotify opens a browser — sign in and approve access.\n• Make sure the redirect URI in .env is registered in the Spotify Developer Dashboard.",
        "pl": "\n\nWskazówki:\n• sprawdź wartości w pliku .env,\n• sprawdź, czy SCOPE_MASTER zawiera wszystkie uprawnienia z .env.example,\n• przy pierwszym uruchomieniu Spotify otworzy przeglądarkę — zaloguj się i zaakceptuj dostęp,\n• sprawdź, czy redirect URI w .env jest dodany w Spotify Developer Dashboard.",
    },
}


def normalize_language(language: Optional[str]) -> str:
    return language if language in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def get_saved_language(repository) -> str:
    return normalize_language(
        repository.get_setting(LANGUAGE_SETTING_KEY, DEFAULT_LANGUAGE)
    )


def tr(key: str, language: str = DEFAULT_LANGUAGE, **values) -> str:
    catalog = _TEXTS.get(key)
    if catalog is None:
        raise KeyError(f"Unknown translation key: {key}")
    text = catalog[normalize_language(language)]
    return text.format(**values) if values else text


def translation_keys() -> FrozenSet[str]:
    return frozenset(_TEXTS)


def validate_catalogs() -> None:
    expected = set(SUPPORTED_LANGUAGES)
    for key, translations in _TEXTS.items():
        if set(translations) != expected:
            raise ValueError(f"Incomplete translation for {key}")
        if any(not value for value in translations.values()):
            raise ValueError(f"Empty translation for {key}")
        placeholders = {
            language: {
                field_name
                for _, field_name, _, _ in Formatter().parse(translations[language])
                if field_name
            }
            for language in SUPPORTED_LANGUAGES
        }
        if len({frozenset(fields) for fields in placeholders.values()}) != 1:
            raise ValueError(f"Mismatched placeholders for {key}")


def matchmaking_label(method_key: str, language: str = DEFAULT_LANGUAGE) -> str:
    keys = {
        "mini_tournament": "matchmaking.mini_tournament",
        "balanced": "matchmaking.balanced",
        "keep_one": "matchmaking.keep_one",
        "random": "matchmaking.random",
    }
    return tr(keys[method_key], language)


def playback_error_text(code: str, detail: str, language: str) -> str:
    known_codes = {
        "local",
        "premium_required",
        "device",
        "auth",
        "rate_limit",
        "unavailable",
        "restricted",
        "forbidden",
    }
    if code == "unavailable":
        key = "playback.error.unavailable"
        match = re.search(
            r"(?:kraj(?:u)?(?:\s+konta)?|market)(?:\s*[:=])\s*([A-Za-z]{2})",
            detail or "",
            re.IGNORECASE,
        )
        market = f" ({match.group(1).upper()})" if match else ""
        return tr(key, language, market=market)
    known = code in known_codes
    key = f"playback.error.{code}" if known else "playback.error.unknown"
    message = tr(key, language)
    if not known and detail:
        return f"{message} {tr('playback.error.details', language, detail=detail)}"
    return message


def fetch_error_text(status: int, raw_message: str, language: str) -> str:
    if status == 401:
        return tr("error.auth", language)
    if status == 403:
        return tr("error.playlist_read_scope", language)
    if status == 404:
        return tr("error.playlist_not_found", language)
    if status == 429:
        return tr("error.rate_limit", language)
    message = raw_message.splitlines()[-1].strip() if raw_message else ""
    if message:
        return tr("error.spotify_request", language, detail=message)
    return tr("error.fetch_http", language, status=status)