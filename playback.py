"""Sterowanie odtwarzaniem Spotify: wybor urzadzenia, pamiec, czytelne bledy."""

import threading
from dataclasses import dataclass
from typing import List

# Kody bledow PlaybackError:
# - "local"           plik lokalny (playback nigdy nie dziala)
# - "device"          brak aktywnego/znanego urzadzenia -> warto pobrac liste i sprobowac inne
# - "premium_required" konto bez Premium
# - "unavailable"     utwor niedostepny w rynku uzytkownika (is_playable=False)
# - "restricted"      utwor/urzadzenie zablokowane przez Spotify
# - "auth"            wygasla autoryzacja
# - "rate_limit"      limit zapytan Spotify
# - "forbidden" / "unknown"


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    type: str = ""
    is_active: bool = False
    is_restricted: bool = False


class PlaybackError(Exception):
    def __init__(self, message: str, code: str = "error"):
        super().__init__(message)
        self.message = message
        self.code = code


class PlaybackController:
    """Wysokopoziomowe sterowanie odtwarzaniem w kontekscie playlisty.

    - start: probuje najpierw zapamietanego urzadzenia (`last_device_id`), a przy
      bledzie urzadzenia pobiera liste i wybiera w kolejnosci: aktywne,
      zapamietane, pierwsze dostepne (pomijajac zablokowane); wybrane zapisuje.
    - pauza: jak wyzej, z fallbackiem na liste urzadzen.
    """

    def __init__(self, service, repository, playlist_id: str):
        self.service = service
        self.repository = repository
        self.playlist_id = playlist_id
        self._lock = threading.Lock()

    def _ordered_devices(self) -> List[Device]:
        devices = [
            device
            for device in self.service.get_devices()
            if device.id and not device.is_restricted
        ]
        saved = self.repository.get_last_device_id()
        ordered: List[Device] = []
        seen = set()

        def add_matching(predicate) -> None:
            for device in devices:
                if device.id in seen or not predicate(device):
                    continue
                seen.add(device.id)
                ordered.append(device)

        add_matching(lambda d: d.is_active)
        if saved:
            add_matching(lambda d: d.id == saved)
        add_matching(lambda d: True)
        return ordered

    def play(self, track_uri: str, is_local: bool = False, position_ms: int = 0) -> str:
        if is_local or not track_uri:
            raise PlaybackError(
                "Pliki lokalne nie mogą być odtwarzane przez Spotify.",
                "local",
            )
        position_ms = max(0, int(position_ms))
        with self._lock:
            saved = self.repository.get_last_device_id()
            last_error = None
            if saved:
                try:
                    self.service.play_track(
                        self.playlist_id, track_uri, saved, position_ms
                    )
                    return saved
                except PlaybackError as exc:
                    if exc.code != "device":
                        raise
                    last_error = exc

            for device in self._ordered_devices():
                try:
                    self.service.play_track(
                        self.playlist_id, track_uri, device.id, position_ms
                    )
                    self.repository.set_last_device_id(device.id)
                    return device.id
                except PlaybackError as exc:
                    if exc.code != "device":
                        raise
                    last_error = exc

            if last_error is not None:
                raise PlaybackError(
                    "Nie udało się odtworzyć utworu na żadnym dostępnym urządzeniu "
                    "Spotify. Sprawdź, czy aplikacja Spotify jest otwarta i zalogowana.",
                    "device",
                ) from last_error
            raise PlaybackError(
                "Nie znaleziono urządzenia Spotify. Otwórz aplikację Spotify "
                "(telefon lub komputer), żeby mogła przejąć odtwarzanie, i spróbuj ponownie.",
                "device",
            )

    def pause(self) -> None:
        with self._lock:
            saved = self.repository.get_last_device_id()
            last_error = None
            if saved:
                try:
                    self.service.pause_playback(saved)
                    return
                except PlaybackError as exc:
                    if exc.code != "device":
                        raise
                    last_error = exc

            for device in self._ordered_devices():
                try:
                    self.service.pause_playback(device.id)
                    self.repository.set_last_device_id(device.id)
                    return
                except PlaybackError as exc:
                    if exc.code != "device":
                        raise
                    last_error = exc

            if last_error is not None:
                raise PlaybackError(
                    "Nie udało się zatrzymać odtwarzania na żadnym dostępnym "
                    "urządzeniu Spotify.",
                    "device",
                ) from last_error
            raise PlaybackError(
                "Nie znaleziono urządzenia Spotify, na którym można zatrzymać odtwarzanie.",
                "device",
            )
