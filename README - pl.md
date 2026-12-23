# SpotifySorterELO

[English version](README.md)

SpotifySorterELO pomaga posortowć playlisty na Spotify po ulubionych utworach, porównując piosenki parami. Wybierasz utwór, który bardziej lubisz, a aplikacja aktualizuje lokalne ratingi ELO. Gdy kolejność topki jest gotowa, możesz zapisać ją z powrotem na Spotify. Postęp jest zapisywany lokalnie, więc możesz zamknąć apliakcję i wrócić do niej później.

## Wymagania

- Windows i Python 3.11 (projekt korzysta z `.venv`).
- Do odtwarzania potrzebne jest konto Spotify Premium oraz otwarta aplikacja Spotify na telefonie lub komputerze. Porównywanie, ranking, reset i publikacja działają bez Premium; publikacja wymaga konta z uprawnieniami do modyfikowania playlisty.
- Dostęp do Spotify API [Spotify Developer Dashboard](https://developer.spotify.com/dashboard).

## Konfiguracja

1. Skopiuj `.env.example` do `.env` i uzupełnij `SPOTIPY_CLIENT_ID`, `SPOTIPY_CLIENT_SECRET` oraz `SPOTIPY_CLIENT_URL` (Redirect URIs).
2. `SCOPE_MASTER` w `.env` musi zawierać:
   `playlist-read-private playlist-read-collaborative playlist-modify-public playlist-modify-private user-read-playback-state user-modify-playback-state`.
3. Po zmianie zakresu uprawnień usuń plik `data/oauth_cache` i zaloguj się ponownie przy następnym starcie (Spotify otworzy przeglądarkę).

Ustawienia, historia porównań, kopie zapasowe i okładki są przechowywane lokalnie w katalogu `data/`. Plik `.env` nie jest częścią repozytorium.
Jeśli chceszzmienić jakieś paramatry (np. parametry używane do liczenia ELO) to znajdują się wszyskie w `defaults.py` 

## Język i kopiowanie tekstu

- Aplikacja domyślnie uruchamia się po angielsku. Przełącznik **EN | PL** na ekranie wyboru playlisty i w widoku sortowania zmienia język; wybór jest zapamiętywany.

## Jak używać

### 1. Wybierz playlistę

Przy pierwszym uruchomieniu Spotify otworzy przeglądarkę w celu autoryzacji.

Po starcie zobaczysz listę swoich playlist (prywatnych i współdzielonych). Ostatnio wybrana playlista jest podświetlona. Kliknij **Odśwież**, aby ponownie pobrać listę, albo **Wybierz** na wybranej playliście, aby przejść do sortowania.

Nad listą znajduje się checkbox **Wstępnie posortowana**:

- Jeśli playlista nie ma jeszcze historii porównań, zaznaczenie nadaje utworom początkowe ratingi zgodnie z ich kolejnością na playliście.
- Jeśli playlista ma już historię porównań, ustawienie jest ignorowane i używane są zapisane ratingi.
- Tryb jest pamiętany dla każdej playlisty. Po resecie ratingów zostanie zastosowany ponownie.

### 2. Porównuj utwory

Na ekranie sortowania widzisz dwie karty utworów. Wybierz ten, który bardziej lubisz, przyciskiem **Wybieram** albo klawiszem `←` / `→`. Jeśli utwory są równie dobre, kliknij **Remis** albo naciśnij `↓`.

- Po każdym wyborze kolejna para pojawia się automatycznie.
- **Dobór par** oferuje cztery tryby: **Mini-turniej (domyślny)** porównuje mniejsze grupy utworów z najmniejszą liczbą gier, **Najmniej gier** dobiera pary na podstawie liczby gier i ratingu, **Losowy** wybiera pary przypadkowo, a **Zachowaj jedno** zostawia jeden utwór z poprzedniej pary i dobiera mu kolejnego przeciwnika.
- Pasek postępu pokazuje, ile utworów ma już minimalną liczbę porównań (domyślnie 5) do osiągnięcia sensownych wyników. Po osiągnięciu progu pojawia się status **Gotowe do sortowania** — nadal możesz porównywać dalej, aby doprecyzować wyniki.
- Po lewej stronie znajduje się panel **Ranking ELO** z aktualną kolejnością, która zostanie zapisana na Spotify. Panel służy tylko do podglądu. Kolory oznaczają: zielony — zwycięzca ostatniego porównania, czerwony — przegrany, żółty — utwór bez porównań, neutralny — pozostałe.
- W trybie **Wstępnie posortowana** ranking pokazuje też strzałkę zmiany względem pozycji startowej: zielona `↑` — awans, czerwona `↓` — spadek, neutralny `-` — bez zmian.
- Na każdej karcie możesz zaznaczyć **Zaznacz do usunięcia**. Wybór zapisuje się razem z głosem lub remisem; oznaczony utwór nadal bierze udział w porównaniach, a jego nazwa jest przekreślona w rankingu. Zostanie usunięty z playlisty podczas aktualizacji na Spotify. Oznaczenia możesz wyczyścić przyciskiem **Reset oznaczeń…**.
- Sesja każdej playlisty jest zapisywana lokalnie i wznawiana po ponownym uruchomieniu. Nowe utwory na playliście dostają rating startowy, a utwory usunięte z playlisty są pomijane.

### 3. Odtwarzanie (opcjonalnie)

Na każdej karcie są przyciski **▶ Od 0:00** i **▶ Od 1:00**. W nagłówku znajdziesz wspólną **⏸ Pauza**, checkbox **Auto-pauza** i status odtwarzania.

- Spotify musi być otwarty na aktywnym urządzeniu (telefonie lub komputerze). Aplikacja sama wybiera urządzenie i zapamiętuje ostatnie.
- **Auto-pauza** (domyślnie włączona) zatrzymuje muzykę po głosie lub remisie. Po odznaczeniu odtwarzanie trwa dalej.
- Utwory krótsze niż 75 sekund nie mają aktywnego przycisku **Od 1:00**.
- Klasyczne pliki lokalne nie mogą być odtwarzane przez Spotify — ich przyciski odtwarzania są nieaktywne. Współczesne pozycje „Local Files” Spotify działają jak zwykłe utwory.
- Błędy odtwarzania (brak Premium, brak aktywnego urządzenia, zamknięta aplikacja Spotify itp.) pojawiają się jako czytelny komunikat w nagłówku i nie blokują porównywania.
- Utwory niedostępne w Twoim rynku Spotify mają nieaktywne przyciski odtwarzania, a na karcie i w nagłówku pojawia się komunikat. Takie utwory nadal możesz porównywać i zapisywać na playliście. Nie dotyczy to odcinków ani plików lokalnych.

### 4. Zaktualizuj playlistę na Spotify

Przycisk **Aktualizuj na Spotify** po osiągnięciu progu jest wyróżniony kolorem, ale możesz go użyć w dowolnym momencie.

- Porządkuje pozycje utworów na Spotify według panelu rankingu oraz usuwa ze Spotify wszystkie wystąpienia utworów oznaczonych do usunięcia. Duplikaty piosenek zostaną umieszczone na końcu playlisty. 
- Zmiany dotyczą tylko obecnie wybranej playlisty.
- Oznaczone pliki lokalne i inne pozycje, których nie można usunąć, pozostają na playliście i nadal są oznaczone. Ze względu na ograniczenia API muszą one zostać usunięte z playlisty ręcznie.
- Przed zapisem aplikacja odświeża playlistę i uwzględnia ewentualne zmiany: nowe utwory dostają rating startowy, a usunięte znikają.
- W trybie **Wstępnie posortowana** publikacja zmienia kolejność na Spotify, ale strzałki w rankingu nadal pokazują zmianę względem pierwotnej pozycji startowej. 
- Po udanej publikacji przycisk pozostaje nieaktywny do następnego porównania; po błędzie możesz od razu spróbować ponownie. Na czas publikacji głosowanie, odtwarzanie i zamykanie okna są zablokowane.

### 5. Reset ratingów i oznaczeń

Przycisk **Reset ratingów…** znajduje się po prawej stronie wiersza akcji. Przydaje się, gdy zmienił się użytkownik albo cała playlista została wymieniona.

- Przed resetem automatycznie powstaje kopia zapasowa danych w `data/backups/`.
- Reset przywraca aktywnym utworom stan startowy, czyści historię porównań i ustawia postęp na 0%. W trybie **Wstępnie posortowana** wszystkie strzałki w rankingu stają się neutralne.
- Reset nie zmienia playlisty na Spotify ani innych playlist. Jeśli **Auto-pauza** jest włączona, zatrzymuje też muzykę.

Przycisk **Reset oznaczeń…** czyści wyłącznie oznaczenia do usunięcia na bieżącej playliście. Ratingi i historia porównań pozostają bez zmian.

### 6. Automatyczne otwieranie playlisty i inne ustawienia

- **Otwieraj na tej playliście** (checkbox w nagłówku widoku sortowania): przy następnym starcie aplikacja od razu otworzy tę playlistę i pominie listę playlist. Ustawienie jest zapamiętywane.
- **Powrót do wyboru playlist** wraca do listy playlist. Używa cache, jeśli była już wczytana w danej sesji. W przeciwnym razie lista zostanie pobrana aktualna ze Spotify.
- **Auto-pauza** jest zapamiętywana lokalnie.

### Skróty klawiszowe

| Klawisz | Działanie |
|---|---|
| `←` / `→` | wybór lewego / prawego utworu |
| `↓` | remis bieżącej pary |
| `Spacja` | pauza odtwarzania |
| `Shift` + `←` / `→` | odtwórz lewy / prawy utwór od 0:00 |
| `Ctrl` + `←` / `→` | odtwórz lewy / prawy utwór od 1:00 |
