# SpotifySort ELO

Sortuj playlistę Spotify, porównując po dwa utwory. Aplikacja zapisuje wyniki ELO lokalnie i może opublikować uzyskaną kolejność z powrotem na Spotify.

## Wymagania

- Windows i Python 3.11.
- Konto Spotify Premium oraz aktywne urządzenie Spotify — tylko do odtwarzania; porównywanie i ranking działają bez Premium.
- Aplikacja Spotify w Spotify Developer Dashboard oraz dane API w pliku `.env`.

## Uruchomienie

Uzupełnij `.env` wartościami `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET` i `SPOTIPY_CLIENT_URL`. Zakres `SCOPE_MASTER` powinien zawierać uprawnienia do odczytu playlist, ich modyfikacji i playbacku. Przy pierwszym uruchomieniu zaloguj się w przeglądarce.

W PowerShell, w katalogu projektu:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Obecnie ID playlisty ustawia się w `config.py` (`PLAYLIST_ID`).

## Jak działa

1. Wybierz lepszy utwór z pary przyciskiem albo klawiszem `←` / `→`; jeśli to remis, użyj przycisku **Remis** pod „VS”.
2. Obserwuj ranking ELO, ostatni wybór i postęp w panelu po lewej. Sesja zapisuje się lokalnie i wznawia po ponownym uruchomieniu.
3. Gdy zechcesz, wybierz **Aktualizuj na Spotify**. Aplikacja sprawdzi wynik publikacji i pokaże status w oknie (przycisk odblokuje się po następnym porównaniu).

Możesz odtwarzać utwory od początku lub od 1:00, pauzować je i zresetować ratingi. Checkbox **Auto-pauza** obok przycisku pauzy domyślnie zatrzymuje playback po głosie lub remisie; po odznaczeniu odtwarzanie trwa dalej, a wybór jest zapamiętywany lokalnie.

Skróty: `←` / `→` — wybór utworu; `↓` — remis; `Spacja` — pauza; `Shift` + `←` / `→` — odtwarzanie od początku; `Ctrl` + `←` / `→` — odtwarzanie od 1:00.

Ranking uwzględnia duplikaty oraz pozycje lokalne Spotify; playback lokalnych pozycji zależy od sposobu, w jaki Spotify je udostępnia.

## Testy i szczegóły

Testy lokalne: `.venv\Scripts\python.exe -m unittest discover -s tests -v`.

Szczegóły działania i aktualny plan rozbudowy znajdują się w [`README - plan.md`](README%20-%20plan.md) oraz [`PLAN.md`](PLAN.md). Pozostałe funkcje z backlogu są planowane — nie są jeszcze zaimplementowane.