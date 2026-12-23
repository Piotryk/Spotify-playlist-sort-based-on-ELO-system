"""Wspolne modele danych (bez zaleznosci od Spotify, GUI i bazy)."""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class PlaylistItem:
    """Pojedyncze wystapienie utworu na playliscie (pozycja na liscie)."""

    item_key: str
    position: int
    track_key: str
    track_id: Optional[str]
    uri: Optional[str]
    name: str
    artists: str
    image_url: Optional[str]
    duration_ms: int
    is_local: bool
    is_duplicate: bool
    # Sygnal dostepnosci z playlist_items(market=kraj); nie jest zapisywany w DB.
    is_playable: Optional[bool] = None
    restriction_reason: Optional[str] = None


@dataclass(frozen=True)
class PlaylistSummary:
    """Pozycja na liscie playlist uzytkownika (F11)."""

    playlist_id: str
    name: str
    track_count: Optional[int]
    owner: str
    image_url: Optional[str]


@dataclass(frozen=True)
class PlaylistData:
    playlist_id: str
    name: str
    snapshot_id: Optional[str]
    items: Tuple[PlaylistItem, ...]


@dataclass(frozen=True)
class Rating:
    """Stan logicznej piosenki (primary) wraz z metadanymi i ELO."""

    track_key: str
    track_id: Optional[str]
    uri: Optional[str]
    name: str
    artists: str
    image_url: Optional[str]
    duration_ms: int
    is_local: bool
    rating: float
    games: int
    wins: int
    losses: int
    active: bool = True
    marked_for_removal: bool = False


@dataclass(frozen=True)
class SyncResult:
    new_keys: Tuple[str, ...]
    reactivated_keys: Tuple[str, ...]
    removed_keys: Tuple[str, ...]
    active_count: int
    duplicate_count: int
    total_items: int
