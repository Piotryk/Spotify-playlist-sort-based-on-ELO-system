"""Domyślne wartości konfiguracyjne bez zależności od `.env`, Tk ani Spotify.

Wszystkie moduły (ELO, seeding, repozytorium, publisher, UI) korzystają z tych
stałych, żeby wartości startowe i progi nie były powielane w kodzie.
"""

INITIAL_RATING = 1500.0
MIN_GAMES = 5

MINI_TOURNAMENT_TRACK_COUNT = 10
MINI_TOURNAMENT_GAMES = 3
KEEP_ONE_PROBABILITY = 1.0

K_YOUNG = 40.0
K_MID = 20.0
K_OLD = 10.0
YOUNG_UNTIL = 10
MID_UNTIL = 30

# Dolny limit ratingu startowego przy seedzie pozycyjnym (F9).
SEED_MIN_RATING = 0.0

# Separatory końcowego segmentu tytułu (dywiz, półpauza, pauza) oraz słowa,
# których obecność w takim segmencie albo w nawiasie okrągłym pozwala ukryć
# ten fragment na potrzeby prezentacji (tylko UI; baza zachowuje pełny tytuł).
TITLE_SANITIZE_DASHES = (" - ", " – ", " — ")
TITLE_SANITIZE_WORDS = (
    "edit",
    "remix",
    "remaster",
    "remastered",
    "feat",
    "feat.",
    "version",
    "mix",
)
