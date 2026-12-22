"""Konfiguracja aplikacji SpotifySort ELO (sekrety tylko z .env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

from defaults import (
    INITIAL_RATING,
    K_MID,
    K_OLD,
    K_YOUNG,
    MID_UNTIL,
    MIN_GAMES,
    YOUNG_UNTIL,
)
from elo import EloConfig

# Dawny staly wybor playlisty; od F11 uzytkownik wybiera playliste w aplikacji
# (zapamietane w ustawieniach SQLite: last_playlist_id / auto_open_playlist_id).
PLAYLIST_ID = "7tf81h3cB1RYQAiRErIxX4"

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _require_env(name: str) -> str:
    value = (os.getenv(name) or "").strip()
    if not value:
        raise RuntimeError(
            f"Brakuje zmiennej {name} w pliku .env (wzor: .env.example)."
        )
    return value


SPOTIPY_CLIENT_ID = _require_env("SPOTIPY_CLIENT_ID")
SPOTIPY_CLIENT_SECRET = _require_env("SPOTIPY_CLIENT_SECRET")
SPOTIPY_CLIENT_URL = _require_env("SPOTIPY_CLIENT_URL")

REQUIRED_SCOPES = (
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-public",
    "playlist-modify-private",
    "user-read-playback-state",
    "user-modify-playback-state",
)
SCOPE_MASTER = (os.getenv("SCOPE_MASTER") or " ".join(REQUIRED_SCOPES)).strip()
_missing_scopes = [scope for scope in REQUIRED_SCOPES if scope not in SCOPE_MASTER.split()]
if _missing_scopes:
    raise RuntimeError(
        "SCOPE_MASTER w .env nie zawiera wymaganych uprawnien: "
        + ", ".join(_missing_scopes)
    )


# Pliki lokalne aplikacji (poza repozytorium)
DATA_DIR = BASE_DIR / "data"
COVER_CACHE_DIR = DATA_DIR / "cache" / "covers"
DB_PATH = DATA_DIR / "spotify_sort_elo.db"
BACKUP_DIR = DATA_DIR / "backups"
OAUTH_CACHE_PATH = DATA_DIR / "oauth_cache"

# Parametry ELO
ELO_CONFIG = EloConfig(
    initial_rating=INITIAL_RATING,
    min_games=MIN_GAMES,
    k_young=K_YOUNG,
    k_mid=K_MID,
    k_old=K_OLD,
    young_until=YOUNG_UNTIL,
    mid_until=MID_UNTIL,
)

# UI
IMG_SIZE = 300
