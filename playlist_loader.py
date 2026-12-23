"""Ladowanie playlisty z Spotify do SQLite z regula startowa F9/F11.

Czysty przeplyw (bez Tk): pobranie danych z API, synchronizacja lokalnej bazy
i - tylko gdy playlista nie ma zadnego porownania - nadanie ratingow startowych.
"""

from typing import Callable, Dict, Optional, Sequence, Tuple

from defaults import INITIAL_RATING
from models import PlaylistData, PlaylistItem
from repository import Repository
from spotify_service import SpotifyService


def build_track_availability(items: Sequence[PlaylistItem]) -> Dict[str, bool]:
    """Mapuje `track_key` na dostepnosc utworu z sygnalu `is_playable`.

    Brak sygnalu oznacza brak wpisu (fail-open). Przy duplikatach przewaza
    informacja o niedostepnosci. Mapowanie jest ulotne (bez zmian w DB).
    """
    availability: Dict[str, bool] = {}
    for item in items:
        if item.is_playable is None:
            continue
        playable = bool(item.is_playable)
        if item.track_key in availability:
            availability[item.track_key] = (
                availability[item.track_key] and playable
            )
        else:
            availability[item.track_key] = playable
    return availability


def load_playlist(
    repo: Repository,
    service: SpotifyService,
    playlist_id: str,
    presorted: bool,
    initial_rating: float = INITIAL_RATING,
    on_progress: Optional[Callable[[int, Optional[int]], None]] = None,
) -> Tuple[PlaylistData, bool]:
    """Pobiera playliste, synchronizuje ja i stosuje seed tylko przy 0 porownan.

    Zwraca `(dane_playlisty, czy_zastosowano_seed)`. Gdy playlista ma juz
    jakiekolwiek porownanie, zaznaczony checkbox jest ignorowany: ratingi z
    bazy zostaja nietkniete, a tryb startowy sie nie zmienia.
    """
    data = service.fetch_playlist(playlist_id, on_progress=on_progress)
    repo.sync_playlist(
        playlist_id=playlist_id,
        name=data.name,
        items=data.items,
        snapshot_id=data.snapshot_id,
        initial_rating=initial_rating,
    )
    seeded = False
    if repo.get_comparison_count(playlist_id) == 0:
        repo.initialize_playlist_ratings(
            playlist_id,
            presorted=bool(presorted),
            initial_rating=initial_rating,
        )
        seeded = bool(presorted)
    return data, seeded
