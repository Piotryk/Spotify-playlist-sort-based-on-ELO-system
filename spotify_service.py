"""Klient Spotify: autoryzacja, pobieranie playlisty, playback (publikacja w F5)."""

from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import spotipy
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyOAuth

from models import PlaylistData, PlaylistItem, PlaylistSummary
from playback import Device, PlaybackError
from publisher import PublishError
from ui.translations import fetch_error_text


def _coerce_int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _track_id_from_uri(uri: Any) -> Optional[str]:
    """Zwraca ID utworu z URI `spotify:track:<id>` (inne URI -> None)."""
    text = str(uri or "").strip()
    prefix = "spotify:track:"
    if not text.startswith(prefix):
        return None
    track_id = text[len(prefix):].strip()
    if not track_id or ":" in track_id:
        return None
    return track_id


def _playlist_total(meta: Any) -> Optional[int]:
    """Odczyta liczbe pozycji playlisty z metadanych (tracks.total / items.total)."""
    if not isinstance(meta, Mapping):
        return None
    for container_key in ("tracks", "items"):
        container = meta.get(container_key)
        if isinstance(container, Mapping):
            total = _coerce_int(container.get("total"))
            if total is not None:
                return total
    return None


def _join_artists(artists: Any) -> str:
    if not isinstance(artists, (list, tuple)):
        return ""
    names = []
    for artist in artists:
        if isinstance(artist, Mapping):
            name = artist.get("name")
            if name:
                names.append(str(name))
    return ", ".join(names)


def _first_image(images: Any) -> Optional[str]:
    if not isinstance(images, list):
        return None
    for image in images:
        if isinstance(image, Mapping) and image.get("url"):
            return str(image["url"])
    return None


def _pick_image(track: Mapping[str, Any]) -> Optional[str]:
    album = track.get("album")
    if isinstance(album, Mapping):
        url = _first_image(album.get("images"))
        if url:
            return url
    # Odcinki podcastow i lokalne pliki (Spotify reprezentuje je jako odcinki
    # prywatnego show "Local Files") maja wlasne `images` oraz `show.images`.
    url = _first_image(track.get("images"))
    if url:
        return url
    show = track.get("show")
    if isinstance(show, Mapping):
        return _first_image(show.get("images"))
    return None


def _is_episode(track: Mapping[str, Any]) -> bool:
    return track.get("type") == "episode" or str(track.get("uri") or "").startswith(
        "spotify:episode:"
    )


def _resolve_artists(track: Mapping[str, Any]) -> str:
    artists = _join_artists(track.get("artists"))
    if artists:
        return artists
    # Odcinki nie maja pola `artists` — zamiast "Nieznany artysta" pokazujemy
    # nazwe show (dla lokalnych plikow to "Local Files"), a w braku nazwy wydawce.
    if _is_episode(track):
        show = track.get("show")
        if isinstance(show, Mapping):
            label = show.get("name") or show.get("publisher")
            if label:
                return str(label)
    return "Nieznany artysta"


def _parse_playability(wrapper: Mapping[str, Any], track: Mapping[str, Any]):
    """Odczytuje `is_playable` i powod ograniczenia z elementu playlisty.

    Spotify zwraca te pola na obiekcie utworu (gdy zapytanie ma `market`);
    akceptujemy tez wariant na wrapperze. Brak sygnalu -> `(None, None)`.
    """
    raw_playable = track.get("is_playable")
    if raw_playable is None:
        raw_playable = wrapper.get("is_playable")
    if raw_playable is None:
        is_playable = None
    else:
        is_playable = bool(raw_playable)

    restrictions = track.get("restrictions")
    if not isinstance(restrictions, Mapping):
        restrictions = wrapper.get("restrictions")
    reason = None
    if isinstance(restrictions, Mapping):
        raw_reason = str(restrictions.get("reason") or "").strip().lower()
        if raw_reason:
            reason = raw_reason
    return is_playable, reason


def build_playlist_items(raw_items: Sequence[Any]) -> List[PlaylistItem]:
    """Zamienia surowe elementy playlisty Spotify na PlaylistItem.

    Obsluguje zarowno stary format (`track`), nowy (`item`), jak i brak danych
    (niedostepny utwor). Duplikaty po logicznym kluczu (ID utworu / URI lokalnego
    pliku) dostaja wspolny `track_key`; pierwsze wystapienie jest primary,
    kolejne maja `is_duplicate=True`.
    """
    result: List[PlaylistItem] = []
    occurrences: Dict[str, int] = {}

    for position, raw in enumerate(raw_items):
        wrapper = raw if isinstance(raw, Mapping) else {}
        track = wrapper.get("track")
        if not isinstance(track, Mapping):
            track = wrapper.get("item")
        if not isinstance(track, Mapping):
            if any(key in wrapper for key in ("uri", "name", "id", "is_local")):
                track = wrapper
            else:
                track = None

        if track is None:
            track_key = f"unavailable:{position}"
            occurrences[track_key] = 1
            result.append(
                PlaylistItem(
                    item_key=f"{track_key}#1",
                    position=position,
                    track_key=track_key,
                    track_id=None,
                    uri=None,
                    name="(niedostępny utwór)",
                    artists="",
                    image_url=None,
                    duration_ms=0,
                    is_local=False,
                    is_duplicate=False,
                )
            )
            continue

        is_local = bool(track.get("is_local") or wrapper.get("is_local"))
        track_id = track.get("id")
        uri = track.get("uri")

        if is_local:
            track_key = "local:" + str(uri or f"position:{position}")
        elif track_id:
            track_key = str(track_id)
        elif uri:
            track_key = "uri:" + str(uri)
        else:
            track_key = f"unknown:{position}"

        count = occurrences.get(track_key, 0) + 1
        occurrences[track_key] = count

        name = str(track.get("name") or "(bez tytułu)")
        artists = _resolve_artists(track)
        # Klasyczne pliki lokalne (`is_local=True`) nigdy nie maja okladki.
        image_url = None if is_local else _pick_image(track)
        try:
            duration_ms = int(track.get("duration_ms") or 0)
        except (TypeError, ValueError):
            duration_ms = 0
        is_playable, restriction_reason = _parse_playability(wrapper, track)

        result.append(
            PlaylistItem(
                item_key=f"{track_key}#{count}",
                position=position,
                track_key=track_key,
                track_id=str(track_id) if track_id else None,
                uri=str(uri) if uri else None,
                name=name,
                artists=artists,
                image_url=image_url,
                duration_ms=duration_ms,
                is_local=is_local,
                is_duplicate=count > 1,
                is_playable=is_playable,
                restriction_reason=restriction_reason,
            )
        )

    return result


def parse_playlist_summary(raw: Any) -> Optional[PlaylistSummary]:
    """Zamienia surowy obiekt playlisty z API na PlaylistSummary (F11)."""
    if not isinstance(raw, Mapping):
        return None
    playlist_id = raw.get("id")
    if not playlist_id:
        return None
    name = str(raw.get("name") or playlist_id)
    track_count: Optional[int] = None
    for container_key in ("tracks", "items"):
        container = raw.get(container_key)
        if not isinstance(container, Mapping):
            continue
        total = container.get("total")
        if total is None:
            continue
        try:
            track_count = int(total)
        except (TypeError, ValueError):
            track_count = None
        break
    owner = ""
    owner_raw = raw.get("owner")
    if isinstance(owner_raw, Mapping):
        owner = str(owner_raw.get("display_name") or owner_raw.get("id") or "")
    return PlaylistSummary(
        playlist_id=str(playlist_id),
        name=name,
        track_count=track_count,
        owner=owner,
        image_url=_first_image(raw.get("images")),
    )


def build_playlist_summaries(raw_items: Sequence[Any]) -> List[PlaylistSummary]:
    result: List[PlaylistSummary] = []
    for raw in raw_items:
        summary = parse_playlist_summary(raw)
        if summary is not None:
            result.append(summary)
    return result


def translate_fetch_error(exc: SpotifyException, language: str = "en") -> str:
    """Return a localized fetch error while retaining unknown API diagnostics."""
    raw_message = str(getattr(exc, "msg", "") or "")
    return fetch_error_text(int(exc.http_status or 0), raw_message, language)


def translate_playback_error(
    exc: SpotifyException, operation: str = "play"
) -> PlaybackError:
    """Zamienia wyjatek spotipy na PlaybackError z czytelnym komunikatem.

    `operation="pause"` tlumaczy najczestsze przyczyny bledu pauzy (nic nie jest
    odtwarzane / aplikacja Spotify zamknieta) bez dodatkowych zapytan do API.
    """
    reason = str(getattr(exc, "reason", "") or "").upper()
    raw_msg = str(getattr(exc, "msg", "") or "")
    message = raw_msg.splitlines()[-1].strip() if raw_msg else ""
    details = f"{message} {getattr(exc, 'reason', '') or ''}".lower()
    is_pause = operation == "pause"
    pause_hint = (
        "Nie udało się zatrzymać odtwarzania — Spotify nic teraz nie odtwarza "
        "albo aplikacja Spotify jest zamknięta. Otwórz aplikację Spotify "
        "i spróbuj ponownie."
    )

    if reason == "PREMIUM_REQUIRED" or "premium" in details:
        return PlaybackError(
            "Odtwarzanie z aplikacji wymaga konta Spotify Premium.",
            "premium_required",
        )
    if (
        reason in ("NO_ACTIVE_DEVICE", "DEVICE_NOT_FOUND")
        or "no active device" in details
        or "device not found" in details
    ):
        if is_pause:
            return PlaybackError(
                "Nie udało się zatrzymać odtwarzania — Spotify nie ma aktywnego "
                "urządzenia (aplikacja Spotify może być zamknięta).",
                "device",
            )
        return PlaybackError(
            "Nie znaleziono aktywnego urządzenia Spotify. Otwórz aplikację Spotify "
            "na telefonie lub komputerze i spróbuj ponownie.",
            "device",
        )
    if exc.http_status == 401:
        return PlaybackError(
            "Autoryzacja Spotify wygasła lub jest niepełna — uruchom aplikację ponownie.",
            "auth",
        )
    if exc.http_status == 429:
        return PlaybackError(
            "Spotify chwilowo ograniczyło liczbę zapytań — odczekaj chwilę i spróbuj ponownie.",
            "rate_limit",
        )
    if "restriction" in details or "restricted" in details:
        if is_pause:
            return PlaybackError(pause_hint, "restricted")
        return PlaybackError(
            "Spotify odrzuciło odtwarzanie (utwór niedostępny lub ograniczenie "
            "urządzenia/konta).",
            "restricted",
        )
    if exc.http_status == 403:
        if is_pause:
            return PlaybackError(pause_hint, "forbidden")
        return PlaybackError(
            "Spotify odmówiło odtwarzania (sprawdź konto Premium i dostępność utworu).",
            "forbidden",
        )
    if is_pause:
        if message:
            return PlaybackError(f"{pause_hint} Szczegóły: {message}", "unknown")
        return PlaybackError(pause_hint, "unknown")
    if message:
        return PlaybackError(
            f"Spotify odrzuciło operację odtwarzania: {message}",
            "unknown",
        )
    return PlaybackError(
        f"Nie udało się wykonać operacji odtwarzania (HTTP {exc.http_status}).",
        "unknown",
    )


def translate_publish_error(exc: SpotifyException) -> PublishError:
    """Zamienia wyjatek spotipy przy zmianie kolejnosci na PublishError."""
    reason = str(getattr(exc, "reason", "") or "")
    raw_msg = str(getattr(exc, "msg", "") or "")
    message = raw_msg.splitlines()[-1].strip() if raw_msg else ""
    details = f"{message} {reason}".lower()

    if exc.http_status == 401:
        return PublishError(
            "Autoryzacja Spotify wygasła lub jest niepełna — uruchom aplikację ponownie.",
            "auth",
        )
    if exc.http_status == 403:
        if "scope" in details:
            return PublishError(
                "Brak uprawnień do modyfikacji playlisty. Sprawdź, czy SCOPE_MASTER w .env "
                "zawiera playlist-modify-public i playlist-modify-private, usuń "
                "data/oauth_cache i zaloguj się ponownie.",
                "scope",
            )
        return PublishError(
            "Spotify odmówiło zmiany kolejności playlisty (brak uprawnień do edycji "
            "tej playlisty).",
            "forbidden",
        )
    if exc.http_status == 404:
        return PublishError(
            "Nie znaleziono playlisty na Spotify (sprawdź PLAYLIST_ID).",
            "not_found",
        )
    if "snapshot" in details:
        return PublishError(
            "Playlista zmieniła się w trakcie publikacji (nieaktualny snapshot) — "
            "spróbuj ponownie.",
            "snapshot",
        )
    if exc.http_status == 429:
        return PublishError(
            "Spotify chwilowo ograniczyło liczbę zapytań — odczekaj chwilę i spróbuj ponownie.",
            "rate_limit",
        )
    if message:
        return PublishError(
            f"Spotify odrzuciło zmianę kolejności: {message}",
            "unknown",
        )
    return PublishError(
        f"Nie udało się zmienić kolejności playlisty (HTTP {exc.http_status}).",
        "unknown",
    )


class SpotifyService:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, scope: str, cache_path):
        self._auth = SpotifyOAuth(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            scope=scope,
            cache_path=str(cache_path),
            open_browser=True,
        )
        self._client = spotipy.Spotify(auth_manager=self._auth)
        self._market: Optional[str] = None
        self._market_checked = False
        self._playability_cache: Dict[str, Optional[str]] = {}

    def list_user_playlists(
        self, on_progress: Optional[Callable[[int, Optional[int]], None]] = None
    ) -> List[PlaylistSummary]:
        """Pobiera wszystkie playlisty uzytkownika (z paginacja, F11).

        `on_progress(loaded, total)` jest wolane po kazdej stronie; `total`
        pochodzi z odpowiedzi Spotify (moze byc `None`, gdy API go nie poda).
        """
        summaries: List[PlaylistSummary] = []
        page = self._client.current_user_playlists(limit=50, offset=0)
        total: Optional[int] = None
        first_page = True
        while page:
            if first_page:
                first_page = False
                total = _coerce_int(page.get("total"))
                if on_progress is not None:
                    on_progress(0, total)
            summaries.extend(build_playlist_summaries(page.get("items") or []))
            if total is None:
                total = _coerce_int(page.get("total"))
            if on_progress is not None:
                on_progress(len(summaries), total)
            next_url = page.get("next")
            if not next_url:
                break
            page = self._client.next(page)
        if first_page and on_progress is not None:
            on_progress(0, 0)
        return summaries

    def fetch_playlist(
        self,
        playlist_id: str,
        on_progress: Optional[Callable[[int, Optional[int]], None]] = None,
    ) -> PlaylistData:
        """Pobiera metadane playlisty i wszystkie jej elementy (z paginacja).

        `on_progress(loaded, total)` jest wolane po metadanych (0, total) i po
        kazdej stronie elementow; `total` to liczba pozycji z API.
        """
        meta = self._client.playlist(playlist_id)
        name = str(meta.get("name") or playlist_id)
        snapshot_id = meta.get("snapshot_id")
        total = _playlist_total(meta)
        if on_progress is not None:
            on_progress(0, total)

        market = self._get_user_market()
        raw_items: List[Any] = []
        items_kwargs: Dict[str, Any] = {
            "limit": 100,
            "offset": 0,
            "additional_types": ("track", "episode"),
        }
        if market:
            items_kwargs["market"] = market
        page = self._client.playlist_items(playlist_id, **items_kwargs)
        while page:
            page_total = _coerce_int(page.get("total"))
            if total is None and page_total is not None:
                total = page_total
            raw_items.extend(page.get("items") or [])
            if on_progress is not None:
                on_progress(len(raw_items), total)
            next_url = page.get("next")
            if not next_url:
                break
            page = self._client.next(page)

        items = tuple(build_playlist_items(raw_items))
        self._remember_playability(items, market)
        return PlaylistData(
            playlist_id=playlist_id,
            name=name,
            snapshot_id=str(snapshot_id) if snapshot_id else None,
            items=items,
        )

    # -- playback ----------------------------------------------------------

    def get_devices(self) -> List[Device]:
        """Lista urzadzen Spotify uzytkownika (bez zablokowanych pol)."""
        try:
            payload = self._client.devices() or {}
        except SpotifyException as exc:
            raise translate_playback_error(exc) from exc

        raw_devices = payload.get("devices") if isinstance(payload, Mapping) else None
        result: List[Device] = []
        for raw in raw_devices or []:
            if not isinstance(raw, Mapping):
                continue
            device_id = raw.get("id")
            if not device_id:
                continue
            result.append(
                Device(
                    id=str(device_id),
                    name=str(raw.get("name") or "Urządzenie Spotify"),
                    type=str(raw.get("type") or ""),
                    is_active=bool(raw.get("is_active")),
                    is_restricted=bool(raw.get("is_restricted", False)),
                )
            )
        return result

    def _get_user_market(self) -> Optional[str]:
        """Kraj rynku uzytkownika z profilu Spotify (raz na sesje, gdy sie uda)."""
        if getattr(self, "_market_checked", False):
            return getattr(self, "_market", None)
        me = getattr(self._client, "me", None)
        if not callable(me):
            return None
        try:
            profile = me()
        except Exception:
            return None
        if not isinstance(profile, Mapping):
            return None
        self._market_checked = True
        country = str(profile.get("country") or "").strip().upper()
        self._market = country or None
        return self._market

    @staticmethod
    def _track_unavailable_message(
        market: Optional[str], restriction_reason: Optional[str]
    ) -> str:
        suffix = f" (kraj: {market})" if market else ""
        if restriction_reason == "market":
            return f"Utwór nie jest dostępny w Twoim rynku Spotify{suffix}."
        return (
            "Spotify oznacza ten utwór jako niedostępny do odtworzenia"
            f"{suffix}."
        )

    def _remember_playability(
        self, items: Sequence[PlaylistItem], market: Optional[str]
    ) -> None:
        """Seeduje cache playbacku sygnalem `is_playable` z pobranej playlisty.

        Dzieki temu sprawdzenie dostepnosci odbywa sie juz przy pobieraniu
        playlisty i nie wymaga pozniejszego `track()` przy pierwszej probie
        odtworzenia. Dotyczy tylko `spotify:track:<id>`.
        """
        cache = getattr(self, "_playability_cache", None)
        if cache is None:
            cache = {}
            self._playability_cache = cache
        updates: Dict[str, Optional[str]] = {}
        for item in items:
            if _track_id_from_uri(item.uri) is None or item.is_playable is None:
                continue
            if not item.is_playable:
                updates[item.uri] = self._track_unavailable_message(
                    market, item.restriction_reason
                )
            elif item.uri not in updates:
                updates[item.uri] = None
        cache.update(updates)

    def _check_track_playable(self, track_uri: str) -> None:
        """F16: blokuje playback tylko przy wiarygodnym sygnale API.

        Sprawdza `is_playable` dla rynku uzytkownika. Utwory oznaczone jako
        niedostepne (np. `is_playable=False`, `restrictions.reason="market"`)
        dostaja czytelny powod zamiast wywolania `start_playback`. Brak danych,
        blad sprawdzania lub zwykle utwory/epizody -> brak blokady.
        """
        track_id = _track_id_from_uri(track_uri)
        if not track_id:
            return
        cache = getattr(self, "_playability_cache", None)
        if cache is None:
            cache = {}
            self._playability_cache = cache
        if track_uri in cache:
            reason = cache[track_uri]
            if reason:
                raise PlaybackError(reason, "unavailable")
            return

        market = self._get_user_market()
        if not market:
            return
        try:
            raw = self._client.track(track_id, market=market)
        except SpotifyException:
            return
        if not isinstance(raw, Mapping):
            return
        if "is_playable" not in raw or raw.get("is_playable") is None:
            return
        if bool(raw.get("is_playable")):
            cache[track_uri] = None
            return

        restrictions = raw.get("restrictions")
        reason_code = ""
        if isinstance(restrictions, Mapping):
            reason_code = str(restrictions.get("reason") or "").strip().lower()
        message = self._track_unavailable_message(market, reason_code)
        cache[track_uri] = message
        raise PlaybackError(message, "unavailable")

    def play_track(
        self,
        playlist_id: str,
        track_uri: str,
        device_id: Optional[str],
        position_ms: int = 0,
    ) -> None:
        """Odtwarza utwor w kontekscie playlisty od podanej pozycji."""
        self._check_track_playable(track_uri)
        try:
            self._client.start_playback(
                device_id=device_id,
                context_uri=f"spotify:playlist:{playlist_id}",
                offset={"uri": track_uri},
                position_ms=int(position_ms),
            )
        except SpotifyException as exc:
            raise translate_playback_error(exc) from exc

    def pause_playback(self, device_id: Optional[str] = None) -> None:
        try:
            self._client.pause_playback(device_id=device_id)
        except SpotifyException as exc:
            raise translate_playback_error(exc, operation="pause") from exc

    # -- publikacja --------------------------------------------------------

    def remove_playlist_items(
        self,
        playlist_id: str,
        items: Sequence[Mapping[str, Any]],
        snapshot_id: Optional[str] = None,
    ) -> Optional[str]:
        """Usuwa wskazane wystapienia pozycji; zwraca nowy snapshot_id."""
        try:
            response = self._client.playlist_remove_specific_occurrences_of_items(
                playlist_id,
                list(items),
                snapshot_id=snapshot_id,
            )
        except SpotifyException as exc:
            raise translate_publish_error(exc) from exc
        if isinstance(response, Mapping):
            new_snapshot = response.get("snapshot_id")
            return str(new_snapshot) if new_snapshot else None
        return None

    def reorder_playlist_items(
        self,
        playlist_id: str,
        range_start: int,
        insert_before: int,
        range_length: int = 1,
        snapshot_id: Optional[str] = None,
    ) -> Optional[str]:
        """Przesuwa fragment playlisty; zwraca nowy snapshot_id (jesli jest)."""
        try:
            response = self._client.playlist_reorder_items(
                playlist_id,
                range_start=int(range_start),
                insert_before=int(insert_before),
                range_length=int(range_length),
                snapshot_id=snapshot_id,
            )
        except SpotifyException as exc:
            raise translate_publish_error(exc) from exc
        if isinstance(response, Mapping):
            new_snapshot = response.get("snapshot_id")
            return str(new_snapshot) if new_snapshot else None
        return None
