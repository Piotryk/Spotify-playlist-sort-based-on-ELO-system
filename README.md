WORK IN PROGRESS
Yes, it was vibecoded.

# Spotify playlist sort based on ELO system

Aplikacja w Pythonie do sortowania playlist Spotify na podstawie porównań parami i ratingów ELO.

## Wymagania

- Windows z zainstalowanym Pythonem (3.11.2).
- Konto Spotify Premium do odtwarzania z poziomu aplikacji (porównywanie i system ELO działają bez Premium).
- Otwarta aplikacja Spotify na telefonie lub komputerze (wymagana do korzystania z funkcji odtwarzania).
- Skonfigurowane Spotify API (`SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET`, `SPOTIPY_CLIENT_URL`) – [Spotify Developer Dashboard](https://developer.spotify.com/dashboard). Dane należy ustawić w pliku `.env`.

## Konfiguracja

1. Skopiuj `.env.example` do `.env` (lub uzupełnij istniejący plik) i wpisz wartości `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET` oraz `SPOTIPY_CLIENT_URL`.
2. `SCOPE_MASTER` w pliku `.env` musi zawierać:
   `playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-read-playback-state user-modify-playback-state`.
3. Playlista (ID ze Spotify) jest ustawiona w pliku `config.py` (`PLAYLIST_ID`).

## Uruchomienie

Otwórz PowerShell w folderze projektu i wykonaj:

```powershell
python -m pip install -r requirements.txt
python main.py
```

Przy pierwszym uruchomieniu Spotify otworzy przeglądarkę w celu autoryzacji. Następnie aplikacja pobierze playlistę i otworzy okno porównywania.

- Wybierasz utwór za pomocą przycisku lub strzałek `←` / `→`.
- Po każdym wyborze ratingi ELO są aktualizowane w panelu po lewej stronie.
- Pasek postępu pokazuje, ile utworów osiągnęło już minimalną liczbę gier (domyślnie 5).
- Po osiągnięciu wymaganego progu pojawia się status „Gotowe do sortowania” – nadal można kontynuować porównywanie.
- Ponowne uruchomienie aplikacji wznawia sesję. Nowe utwory na playliście otrzymują 1500 ELO i 0 gier, a usunięte zostają dezaktywowane z zachowaniem historii.
- Na każdej karcie znajdują się przyciski **„▶ Od 0:00”** i **„▶ Od 1:00”**. W nagłówku okna dostępne są wspólny przycisk **„⏸ Pauza”** oraz status odtwarzania.
- Odtwarzanie startuje w kontekście playlisty (`context_uri=spotify:playlist:<id>`, `offset={"uri": ...}`, `position_ms`), dzięki czemu po zakończeniu utworu odtwarzany jest kolejny utwór z playlisty.
- Przycisk **„Zaktualizuj kolejność na Spotify”** znajduje się pod paskiem postępu. Po osiągnięciu wymaganego progu zostaje wyróżniony kolorem, ale nadal można oceniać kolejne utwory. Użycie przycisku aktualizuje kolejność utworów na playliście Spotify.
- Docelowa kolejność: utwory od najwyższego ratingu ELO, a w przypadku remisu – według liczby zwycięstw, a następnie pierwotnej pozycji na playliście. Duplikaty tego samego utworu trafiają na koniec playlisty.