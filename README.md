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

## Jak działa

1. Po starcie aplikacja pokazuje listę Twoich playlist (pobieraną raz na start). Karty mają okładkę, nazwę, liczbę utworów i właściciela; ostatnio wybrana playlista jest podświetlona. Wybierz playlistę przyciskiem **Wybierz**.
2. Nad listą znajduje się checkbox **Wstępnie posortowana**. Gdy playlista nie ma jeszcze żadnej historii porównań, zaznaczenie nadaje ratingi startowe według kolejności utworów na playliście (`1500 + N // 2 − pozycja`, np. dla 5 utworów: 1502, 1501, 1500, 1499, 1498). Gdy playlista ma już historię, checkbox jest ignorowany i obowiązują zapisane ratingi. Tryb startowy jest zapamiętywany — reset ratingów ponownie stosuje ten sam tryb.
3. W widoku sortowania wybierz lepszy utwór przyciskiem albo klawiszem `←` / `→`; jeśli to remis, użyj przycisku **Remis** pod „VS” (albo `↓`).
4. Obserwuj ranking ELO, ostatni wybór i postęp w panelu po lewej. Sesja zapisuje się lokalnie per playlista i wznawia po ponownym uruchomieniu.
5. Gdy zechcesz, wybierz **Aktualizuj na Spotify**. Aplikacja sprawdzi wynik publikacji i pokaże status w oknie (przycisk odblokuje się po następnym porównaniu).

Możesz odtwarzać utwory od początku lub od 1:00, pauzować je i zresetować ratingi. Checkbox **Auto-pauza** obok przycisku pauzy domyślnie zatrzymuje playback po głosie lub remisie; po odznaczeniu odtwarzanie trwa dalej, a wybór jest zapamiętywany lokalnie.

Przycisk **Powrót do wyboru playlist** wraca do listy playlist bez ponownego pobierania jej ze Spotify. Checkbox **Otwieraj na tej playliście** sprawia, że następny start pomija ekran wyboru i od razu otwiera sortowanie tej playlisty (listę playlist aplikacja i tak pobiera w tle, więc powrót do wyboru działa od razu).

Skróty: `←` / `→` — wybór utworu; `↓` — remis; `Spacja` — pauza; `Shift` + `←` / `→` — odtwarzanie od początku; `Ctrl` + `←` / `→` — odtwarzanie od 1:00.

Ranking uwzględnia duplikaty oraz pozycje lokalne Spotify; playback lokalnych pozycji zależy od sposobu, w jaki Spotify je udostępnia.

## Testy i szczegóły

Testy lokalne: `.venv\Scripts\python.exe -m unittest discover -s tests -v`.

Szczegóły działania i aktualny plan rozbudowy znajdują się w [`README - plan.md`](README%20-%20plan.md) oraz [`PLAN.md`](PLAN.md). Pozostałe funkcje z backlogu są planowane — nie są jeszcze zaimplementowane.
