"""Seed ratingow startowych z kolejnosci playlisty (F9).

Czysta logika bez I/O: liste pozycji zamienia na ratingi primary.
"""

from typing import Dict, Iterable, List

from defaults import INITIAL_RATING, SEED_MIN_RATING


def position_offsets(count: int) -> List[int]:
    """Zwraca przesuniecia ELO wzgledem `initial_rating` dla `count` utworow.

    Zawsze liczby calkowite, krok 1. Srodek przy nieparzystej liczbie trafia
    dokladnie w wartosc bazowa; przy parzystej liczba pozycji nad baza jest
    o jedna wieksza niz pod nia (N=4 -> +2, +1, 0, -1).
    """
    if count < 0:
        raise ValueError("Liczba utworow nie moze byc ujemna")
    top = count // 2
    return [top - index for index in range(count)]


def position_ratings(
    ordered_track_keys: Iterable[str],
    initial_rating: float = INITIAL_RATING,
) -> Dict[str, float]:
    """Mapuje klucze utworow (w kolejnosci playlisty) na ratingi startowe.

    Duplikaty (powtorzony `track_key`) sa zwijane: pozycje wyznacza pierwsze
    wystapienie, a kolejne nie tworza dodatkowych odstepow. Dolny limit seeda
    (`SEED_MIN_RATING`) dziala tylko tutaj, nie w obliczeniach ELO.
    """
    unique: List[str] = []
    seen = set()
    for key in ordered_track_keys:
        if key in seen:
            continue
        seen.add(key)
        unique.append(key)
    offsets = position_offsets(len(unique))
    base = float(initial_rating)
    floor = float(SEED_MIN_RATING)
    return {
        key: max(floor, base + offset) for key, offset in zip(unique, offsets)
    }
