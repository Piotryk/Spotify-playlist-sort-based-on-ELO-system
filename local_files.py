"""Rozpoznawanie plikow lokalnych w danych Spotify.

Klasyczne pliki lokalne maja `is_local=True` i URI `spotify:local:...`.
Wspolczesne pliki lokalne Spotify to odcinki prywatnego show "Local Files"
(`type="episode"`, `uri="spotify:episode:..."`), ktore nie maja `is_local=True`.
Zwyklych odcinkow podcastow nie traktujemy jak plikow lokalnych.
"""

from typing import Any, Optional

LOCAL_FILES_SHOW_NAME = "Local Files"


def _normalize_text(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def is_local_files_episode(uri: Optional[str], artists: Any) -> bool:
    """Czy pozycja to wspolczesny plik lokalny (odcinek show "Local Files")."""
    uri_text = str(uri or "").strip().lower()
    if not uri_text.startswith("spotify:episode:"):
        return False
    return _normalize_text(artists) == _normalize_text(LOCAL_FILES_SHOW_NAME)


def is_local_file_track(is_local: Any, uri: Optional[str], artists: Any = "") -> bool:
    """Czy logiczny utwor jest plikiem lokalnym (klasycznym albo Local Files)."""
    if bool(is_local):
        return True
    uri_text = str(uri or "").strip().lower()
    if uri_text.startswith("spotify:local:"):
        return True
    return is_local_files_episode(uri_text, artists)
