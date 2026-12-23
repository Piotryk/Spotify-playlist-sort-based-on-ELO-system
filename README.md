# SpotifySort ELO

[English version](README%20-%20en.md)

Aplikacja do sortowania playlisty Spotify przez porównywanie utworów parami. Każdy wybór aktualizuje lokalne ratingi ELO, a gdy kolejność jest już gotowa, możesz jednym przyciskiem zapisać ją z powrotem na Spotify. Dane (ratingi, historia, ustawienia) są przechowywane lokalnie w SQLite, więc możesz przerwać pracę i wrócić do niej później.

## Wymagania

- Windows i Python 3.11 (projekt korzysta z `.venv`).
- Konto Spotify Premium oraz otwarta aplikacja Spotify na telefonie lub komputerze — potrzebne do odtwarzania. Porównywanie, ranking i reset działają bez Premium; publikacja wymaga zalogowanego konta z uprawnieniami do modyfikacji playlisty.
- Aplikacja w [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) z redirect URI zgodnym z `.env` (domyślnie `http://127.0.0.1:8080/callback`).

## Konfiguracja

1. Skopiuj `.env.example` do `.env` i uzupełnij `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET` oraz `SPOTIPY_CLIENT_URL`.
2. `SCOPE_MASTER` w `.env` musi zawierać:
   `playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-read-playback-state user-modify-playback-state`.
3. Po zmianie zakresu uprawnień usuń plik `data/oauth_cache` i zaloguj się ponownie przy następnym starcie (Spotify otworzy przeglądarkę).

Sekrety są trzymane wyłącznie w `.env` (poza repozytorium). Token OAuth, baza `data/spotify_sort_elo.db`, kopie zapasowe `data/backups/` i cache okładek `data/cache/covers/` znajdują się w katalogu `data/`.


## Język i kopiowanie tekstu

Aplikacja domyślnie uruchamia się po angielsku. Mały przełącznik **EN | PL** na ekranie wyboru playlisty i w sorterze pozwala zmienić język; wybór jest zapisywany i przywracany po restarcie.
Obcenie dostępne są: polski i angielski. 

## Jak używać

### 1. Wybierz playlistę

Przy pierwszym uruchomieniu Spotify otworzy przeglądarkę w celu autoryzacji.

Po starcie zobaczysz listę swoich playlist (prywatnych i współdzielonych). Ostatnio wybrana playlista jest podświetlona. Kliknij **Wybierz**, aby przejść do widoku sortowania.

Nad listą znajduje się checkbox **Wstępnie posortowana**:

- Jeśli playlista nie ma jeszcze żadnej historii porównań, zaznaczenie nadaje ratingi startowe według kolejności utworów na playliście.
- Gdy playlista ma już historię porównań , checkbox jest ignorowany i obowiązują zapisane ratingi.
- Tryb startowy jest zapamiętywany per playlista — reset ratingów ponownie stosuje ten sam tryb i odświeża pozycje startowe do aktualnej kolejności playlisty.
- Zaznaczenie jest pamiętane w sesji po powrocie do wyboru playlist; przy starcie z włączonym „Otwieraj na tej playliście” checkbox odzwierciedla tryb, w jakim otwarto playlistę.

### 2. Porównuj utwory

W widoku sortowania widzisz dwie karty utworów. Wybierz ten utwór który bardziej lubisz przyciskiem **Wybieram** albo klawiszem `←` / `→`. Jeśli utwory są równe, kliknij **Remis** pod napisem „VS” albo naciśnij `↓`.

- Po każdym wyborze ELO jest przeliczane i zapisywane, a na ekranie pojawia się kolejna para.
- Dropdown **Dobór par** oferuje cztery tryby: domyślny **Mini-turniej** (do 10 utworów z najmniejszą liczbą gier, 3 porównania na podzbiór), obecny dobór oparty na liczbie gier i ratingu, **Losowy** oraz **Zachowaj jedno**. W mini-turnieju wartości 10 i 3, a w trybie „Zachowaj jedno” prawdopodobieństwo 100%, można zmienić w `defaults.py`.
- Pasek postępu pokazuje, ile utworów ma już minimalną liczbę gier (domyślnie 5). Po osiągnięciu progu pojawia się status **Gotowe do sortowania** — nadal możesz porównywać dalej, aby doprecyzować wyniki.
- Po lewej stronie znajduje się panel **Ranking ELO** z aktualną kolejnością (posortowaną tak samo, jak zapisze ją publikacja). Kolory oznaczają: zielony — zwycięzca ostatniego porównania, czerwony — przegrany, żółty — utwór bez gier z ratingiem startowym, neutralny — pozostałe. Panel jest tylko informacyjny.
- Na każdej karcie możesz zaznaczyć **Zaznacz do usunięcia**. Stan zapisuje się po głosie lub remisie; oznaczony utwór nadal bierze udział w porównaniach, a jego nazwa w rankingu jest przekreślona. Zmiana checkboxa bez rozstrzygnięcia pary nie jest jeszcze zapisana. Oznaczone uwory zostaną usunięte z playlisty w momeice użycia **Aktualizuj na Spotify**.
- Dla playlisty otwartej w trybie **Wstępnie posortowana** dochodzi strzałka zmiany względem pozycji startowej: zielona `↑` — utwór awansował, czerwona `↓` — spadł, neutralny `-` — bez zmiany. Pozycja startowa jest ustalana przy rozpoczęciu pracy w tym trybie i nie zmienia się po publikacji ani sortowaniu (nowe utwory są dopisywane na końcu kolejności startowej, usunięte pomijane).
- Obok liczby aktywnych utworów (w statystykach pod kartami i w nagłówku) pokazywany jest licznik **plików lokalnych**. Liczone są unikalne aktywne utwory logiczne (duplikaty tego samego utworu są zwijane): zarówno klasyczne pliki lokalne, jak i współczesne pozycje Spotify „Local Files” (odcinki prywatnego show). Zwykłe odcinki podcastów nie są wliczane. Licznik aktualizuje się po zmianie playlisty, publikacji i resecie.
- ELO w interfejsie jest pokazywane jako liczba całkowita (obliczenia i zapis pozostają liczbami zmiennoprzecinkowymi). Na kartach i w rankingu widać pierwszego wykonawcę, a tytuł jest skracany tylko na potrzeby prezentacji (usuwane są nawiasy oraz końcowe fragmenty po myślniku zawierające słowa typu `edit`, `remix`, `remaster`, `feat.`, `version`, `mix`).
- Sesja zapisuje się lokalnie dla każdej playlisty i wznawia po ponownym uruchomieniu. Nowe utwory na playliście dostają rating startowy i wchodzą do porównań, a usunięte są dezaktywowane z zachowaniem historii.

### 3. Odtwarzanie (opcjonalnie)

Na każdej karcie są przyciski **▶ Od 0:00** i **▶ Od 1:00**. W nagłówku znajdziesz wspólną **⏸ Pauza**, checkbox **Auto-pauza** i status odtwarzania.

- Spotify musi być otwarte na aktywnym urządzeniu (telefonie lub komputerze); aplikacja sama wybiera urządzenie i zapamiętuje ostatnie.
- **Auto-pauza** (domyślnie włączona) zatrzymuje muzykę po głosie lub remisie. Po odznaczeniu odtwarzanie trwa dalej. Ustawienie jest zapamiętywane.
- Reset ratingów również zatrzymuje muzykę tylko wtedy, gdy **Auto-pauza** jest włączona.
- Utwory krótsze niż 75 sekund nie mają aktywnego przycisku „Od 1:00”.
- Klasyczne pliki lokalne (`is_local`) nie mogą być odtwarzane przez Spotify — przyciski playbacku są dla nich nieaktywne. Współczesne pozycje „Local Files” Spotify działają jak zwykłe utwory. Oba formaty są wliczane do licznika „pliki lokalne” w statystykach i nagłówku.
- Błędy odtwarzania (brak Premium, brak aktywnego urządzenia, zamknięta aplikacja Spotify itp.) pojawiają się jako czytelny komunikat w nagłówku i nie blokują porównywania.
- Dostępność utworów w Twoim rynku jest sprawdzana już przy wczytywaniu playlisty (na podstawie danych Spotify dla kraju konta). Utwory oznaczone jako niedostępne mają od razu nieaktywne przyciski odtwarzania, a na karcie i w nagłówku pojawia się komunikat „Utwór nie jest dostępny w Twoim rynku Spotify”. Nie dotyczy to publikacji ani rankingu — takie utwory nadal można porównywać i zapisywać na playliście. Gdy playlista nie zawiera informacji o dostępności, sprawdzenie odbywa się przy pierwszej próbie odtworzenia (tylko dla `spotify:track:...`, z komunikatem zawierającym kraj); odcinki i pliki lokalne nie są blokowane w ten sposób, a błędy sprawdzania nie blokują odtwarzania.

### 4. Zaktualizuj playlistę na Spotify

Przycisk **Aktualizuj na Spotify** znajduje się po lewej stronie wiersza akcji pod paskiem postępu. Po osiągnięciu progu jest wyróżniony kolorem, ale możesz go użyć w dowolnym momencie.

- Usuwa ze Spotify wszystkie wystąpienia oznaczonych utworów z identyfikatorem track, a następnie sortuje pozostałe pozycje według panelu rankingu: najwyższe ELO, przy remisie więcej wygranych, potem pierwotna pozycja. Zmiany dotyczą tylko tej playlisty.
- Oznaczone pliki lokalne i inne pozycje bez Spotify track ID nie mogą być usunięte; pozostają na playliście i nadal są oznaczone. Podczas aktualizacji aplikacja ostrzega o nich również wtedy, gdy publikacja zakończy się błędem.
- Przed zapisem aplikacja odświeża playlistę i uwzględnia ewentualne zmiany (nowe utwory dostają rating startowy, usunięte są pomijane).
- Po usunięciu i zmianie kolejności aplikacja sprawdza, czy playlista na Spotify rzeczywiście ma oczekiwaną zawartość i kolejność. Wynik pokazuje się pod przyciskami; jeśli nie można było usunąć oznaczonych pozycji bez track ID, pojawia się ostrzegawcze okno dialogowe.
- W trybie „Wstępnie posortowana” publikacja zmienia kolejność na Spotify, ale nie zmienia zapisanych pozycji startowych używanych do strzałek w rankingu.
- Po udanej publikacji przycisk blokuje się do następnego porównania (po błędzie możesz od razu ponowić). Na czas publikacji głosowanie, playback i zamykanie okna są zablokowane.

### 5. Reset ratingów

Przycisk **Reset ratingów…** znajduje się po prawej stronie wiersza akcji, z dala od publikacji. Przydaje się, gdy zmienił się użytkownik albo cała playlista została wymieniona.

- Po kliknięciu pojawia się potwierdzenie z domyślnym **Anuluj**.
- Przed resetem automatycznie powstaje kopia bazy w `data/backups/`.
- Reset przywraca aktywnym utworom stan startowy (rating domyślny albo ponowny seed pozycyjny, jeśli playlista była w trybie „Wstępnie posortowana”), czyści historię porównań i ustawia postęp na 0%. W trybie „Wstępnie posortowana” pozycje startowe strzałek są odświeżane do aktualnej kolejności (po resecie wszystkie strzałki są neutralne). Nie zmienia playlisty na Spotify ani innych playlist w bazie.
- Wynik resetu pojawia się w obszarze komunikatów i znika po następnym porównaniu.

### 6. Automatyczne otwieranie playlisty i inne ustawienia

- **Otwieraj na tej playliście** (checkbox w nagłówku widoku sortowania): przy następnym starcie aplikacja od razu otworzy tę playlistę i pominie listę playlist. Ustawienie jest zapamiętywane; odznaczenie przywraca start od listy playlist.
- **Powrót do wyboru playlist** wraca do listy playlist bez ponownego pobierania jej ze Spotify, jeśli była już wczytana w danej sesji. Gdy lista nie była jeszcze ładowana (np. przy starcie z włączonym „Otwieraj na tej playliście”), zostanie pobrana ze Spotify.
- **Auto-pauza** jest zapamiętywana lokalnie (opisana wyżej).

### Skróty klawiszowe

| Klawisz | Działanie |
|---|---|
| `←` / `→` | wybór lewego / prawego utworu |
| `↓` | remis bieżącej pary |
| `Spacja` | pauza odtwarzania |
| `Shift` + `←` / `→` | odtwórz lewy / prawy utwór od 0:00 |
| `Ctrl` + `←` / `→` | odtwórz lewy / prawy utwór od 1:00 |

## Testy

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

Testy nie wymagają połączenia ze Spotify ani konta Premium.
