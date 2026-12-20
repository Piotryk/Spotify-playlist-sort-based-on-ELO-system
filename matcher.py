"""Dobor pary do porownania.

Matchmaking w stylu szwajcarskim:
- pula = utwory z najmniejsza liczba gier (ew. +1, gdy w puli zostal <2),
- w puli sortujemy po ratingu (remisy losowo) i bierzemy pod uwage pary
  sasiadujace (z malym lookaheadem),
- preferujemy pary jeszcze nieporownywane, a sposrod nich najblizsze ratingiem.

Zlozonosc jednego wyboru: O(n log n) czasu i O(n) pamieci (brak macierzy par).
"""

import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

Pair = Tuple[str, str]
PairCountProvider = Callable[[Sequence[Pair]], Mapping[Pair, int]]


@dataclass(frozen=True)
class PairCandidate:
    track_key: str
    rating: float
    games: int


def _normalize_pair(a: str, b: str) -> Pair:
    return (a, b) if a <= b else (b, a)


def choose_pair(
    candidates: Sequence[PairCandidate],
    pair_count_provider: Optional[PairCountProvider] = None,
    rng: Optional[random.Random] = None,
    lookahead: int = 2,
    exclude_pair: Optional[Pair] = None,
) -> Optional[Pair]:
    """Zwraca pare (lewy, prawy) albo None, gdy jest mniej niz 2 utwory."""
    rng = rng or random.Random()

    unique: Dict[str, PairCandidate] = {}
    for candidate in candidates:
        unique.setdefault(candidate.track_key, candidate)
    if len(unique) < 2:
        return None
    candidates_list = list(unique.values())

    min_games = min(c.games for c in candidates_list)
    pool = [c for c in candidates_list if c.games <= min_games]
    if len(pool) < 2:
        pool = [c for c in candidates_list if c.games <= min_games + 1]
    if len(pool) < 2:
        pool = sorted(candidates_list, key=lambda c: (c.games, c.rating))[:2]

    # Losowa kolejnosc remisow, potem stabilne sortowanie po ratingu.
    pool = list(pool)
    rng.shuffle(pool)
    pool.sort(key=lambda c: c.rating)

    lookahead = max(1, int(lookahead))
    raw_pairs: List[Tuple[PairCandidate, PairCandidate, Pair, float]] = []
    seen = set()
    for i in range(len(pool)):
        for step in range(1, lookahead + 1):
            j = i + step
            if j >= len(pool):
                break
            a, b = pool[i], pool[j]
            normalized = _normalize_pair(a.track_key, b.track_key)
            if normalized in seen:
                continue
            seen.add(normalized)
            raw_pairs.append((a, b, normalized, abs(a.rating - b.rating)))

    if exclude_pair is not None:
        excluded = _normalize_pair(exclude_pair[0], exclude_pair[1])
        filtered = [p for p in raw_pairs if p[2] != excluded]
        if filtered:
            raw_pairs = filtered

    if not raw_pairs:
        return None

    counts: Mapping[Pair, int] = {}
    if pair_count_provider is not None:
        counts = pair_count_provider([p[2] for p in raw_pairs]) or {}

    min_count = min(int(counts.get(p[2], 0)) for p in raw_pairs)
    at_min_count = [p for p in raw_pairs if int(counts.get(p[2], 0)) == min_count]
    min_diff = min(p[3] for p in at_min_count)
    best = [p for p in at_min_count if p[3] <= min_diff + 1e-9]

    a, b, _, _ = rng.choice(best)
    if rng.random() < 0.5:
        return (b.track_key, a.track_key)
    return (a.track_key, b.track_key)
