"""Strategie wyboru par do porownania.

Domyslnie mini-turniej wybiera utwory z najmniejsza liczba gier, a nastepnie
przez skonfigurowana liczbe porownan stosuje na nich metode zbalansowana.
Pozostale strategie to dotychczasowy dobor zbalansowany, losowy i "zachowaj
jedno". Metody dzialaja na unikalnych aktywnych utworach.
"""

import random
from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from defaults import (
    KEEP_ONE_PROBABILITY,
    MINI_TOURNAMENT_GAMES,
    MINI_TOURNAMENT_TRACK_COUNT,
)

Pair = Tuple[str, str]
PairCountProvider = Callable[[Sequence[Pair]], Mapping[Pair, int]]


@dataclass(frozen=True)
class PairCandidate:
    track_key: str
    rating: float
    games: int


@dataclass(frozen=True)
class MatchmakingMethod:
    key: str
    label: str
    choose: Callable[..., Optional[Pair]]


@dataclass
class MatchmakingState:
    tournament_track_keys: Optional[frozenset[str]] = None
    tournament_games_played: int = 0

    def reset_tournament(self) -> None:
        self.tournament_track_keys = None
        self.tournament_games_played = 0


def _normalize_pair(a: str, b: str) -> Pair:
    return (a, b) if a <= b else (b, a)


def _choose_balanced_pair(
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


def _unique_candidates(candidates: Sequence[PairCandidate]) -> List[PairCandidate]:
    unique: Dict[str, PairCandidate] = {}
    for candidate in candidates:
        unique.setdefault(candidate.track_key, candidate)
    return list(unique.values())


def _orient_pair(a: str, b: str, rng: random.Random) -> Pair:
    if rng.random() < 0.5:
        return (b, a)
    return (a, b)


def _choose_random_pair(
    candidates: Sequence[PairCandidate],
    pair_count_provider: Optional[PairCountProvider] = None,
    rng: Optional[random.Random] = None,
    lookahead: int = 2,
    exclude_pair: Optional[Pair] = None,
) -> Optional[Pair]:
    del pair_count_provider, lookahead
    rng = rng or random.Random()
    unique = _unique_candidates(candidates)
    if len(unique) < 2:
        return None

    excluded = (
        _normalize_pair(*exclude_pair) if exclude_pair is not None else None
    )
    while True:
        a, b = rng.sample(unique, 2)
        if excluded is None or len(unique) == 2:
            break
        if _normalize_pair(a.track_key, b.track_key) != excluded:
            break
    return _orient_pair(a.track_key, b.track_key, rng)


def _choose_keep_one_pair(
    candidates: Sequence[PairCandidate],
    pair_count_provider: Optional[PairCountProvider] = None,
    rng: Optional[random.Random] = None,
    lookahead: int = 2,
    exclude_pair: Optional[Pair] = None,
) -> Optional[Pair]:
    del pair_count_provider, lookahead
    rng = rng or random.Random()
    unique = _unique_candidates(candidates)
    if len(unique) < 2:
        return None

    probability = min(1.0, max(0.0, float(KEEP_ONE_PROBABILITY)))
    by_key = {candidate.track_key: candidate for candidate in unique}
    previous_keys = (
        [key for key in exclude_pair if key in by_key]
        if exclude_pair is not None
        else []
    )
    if previous_keys and rng.random() < probability:
        retained_key = rng.choice(previous_keys)
        previous_other = next(
            (key for key in exclude_pair if key != retained_key), None
        )
        opponents = [
            candidate for candidate in unique
            if candidate.track_key != retained_key
        ]
        alternatives = [
            candidate
            for candidate in opponents
            if candidate.track_key != previous_other
        ]
        if alternatives:
            opponents = alternatives
        opponent = rng.choice(opponents)
        if exclude_pair.index(retained_key) == 0:
            return (retained_key, opponent.track_key)
        return (opponent.track_key, retained_key)

    return _choose_random_pair(unique, rng=rng, exclude_pair=exclude_pair)


def _select_tournament_tracks(
    candidates: Sequence[PairCandidate], rng: random.Random
) -> frozenset[str]:
    target_count = max(2, int(MINI_TOURNAMENT_TRACK_COUNT))
    ordered = sorted(candidates, key=lambda candidate: candidate.games)
    selected: List[PairCandidate] = []
    index = 0
    while index < len(ordered) and len(selected) < target_count:
        games = ordered[index].games
        end = index
        while end < len(ordered) and ordered[end].games == games:
            end += 1
        tied = ordered[index:end]
        needed = target_count - len(selected)
        if len(tied) > needed:
            selected.extend(rng.sample(tied, needed))
        else:
            selected.extend(tied)
        index = end
    return frozenset(candidate.track_key for candidate in selected)


def _choose_mini_tournament_pair(
    candidates: Sequence[PairCandidate],
    pair_count_provider: Optional[PairCountProvider] = None,
    rng: Optional[random.Random] = None,
    lookahead: int = 2,
    exclude_pair: Optional[Pair] = None,
    state: Optional[MatchmakingState] = None,
) -> Optional[Pair]:
    rng = rng or random.Random()
    unique = _unique_candidates(candidates)
    if len(unique) < 2:
        return None
    state = state if state is not None else MatchmakingState()
    active_keys = frozenset(candidate.track_key for candidate in unique)
    tournament_keys = state.tournament_track_keys
    tournament_games = max(1, int(MINI_TOURNAMENT_GAMES))

    if (
        tournament_keys is None
        or not tournament_keys <= active_keys
        or state.tournament_games_played >= tournament_games
    ):
        tournament_keys = _select_tournament_tracks(unique, rng)
        state.tournament_track_keys = tournament_keys
        state.tournament_games_played = 0

    tournament_candidates = [
        candidate for candidate in unique
        if candidate.track_key in tournament_keys
    ]
    return _choose_balanced_pair(
        tournament_candidates,
        pair_count_provider=pair_count_provider,
        rng=rng,
        lookahead=lookahead,
        exclude_pair=exclude_pair,
    )


BALANCED_MATCHMAKING_METHOD = "balanced"
MINI_TOURNAMENT_METHOD = "mini_tournament"
RANDOM_MATCHMAKING_METHOD = "random"
KEEP_ONE_MATCHMAKING_METHOD = "keep_one"
DEFAULT_MATCHMAKING_METHOD = MINI_TOURNAMENT_METHOD
MATCHMAKING_METHODS = {
    MINI_TOURNAMENT_METHOD: MatchmakingMethod(
        key=MINI_TOURNAMENT_METHOD,
        label="Mini-turniej (domyślny)",
        choose=_choose_mini_tournament_pair,
    ),
    BALANCED_MATCHMAKING_METHOD: MatchmakingMethod(
        key=BALANCED_MATCHMAKING_METHOD,
        label="Najmniej gier",
        choose=_choose_balanced_pair,
    ),
    KEEP_ONE_MATCHMAKING_METHOD: MatchmakingMethod(
        key=KEEP_ONE_MATCHMAKING_METHOD,
        label="Zachowaj jedno",
        choose=_choose_keep_one_pair,
    ),
    RANDOM_MATCHMAKING_METHOD: MatchmakingMethod(
        key=RANDOM_MATCHMAKING_METHOD,
        label="Losowy",
        choose=_choose_random_pair,
    ),
}


def get_matchmaking_methods() -> Tuple[MatchmakingMethod, ...]:
    return tuple(MATCHMAKING_METHODS.values())


def get_matchmaking_method(method_key: str) -> MatchmakingMethod:
    try:
        return MATCHMAKING_METHODS[method_key]
    except KeyError as exc:
        raise ValueError(f"Nieznana metoda matchmakingu: {method_key}") from exc


def choose_pair(
    candidates: Sequence[PairCandidate],
    pair_count_provider: Optional[PairCountProvider] = None,
    rng: Optional[random.Random] = None,
    lookahead: int = 2,
    exclude_pair: Optional[Pair] = None,
    method_key: str = DEFAULT_MATCHMAKING_METHOD,
    state: Optional[MatchmakingState] = None,
) -> Optional[Pair]:
    """Wybiera parę przez zarejestrowaną metodę matchmakingu."""
    method = get_matchmaking_method(method_key)
    return method.choose(
        candidates,
        pair_count_provider=pair_count_provider,
        rng=rng,
        lookahead=lookahead,
        exclude_pair=exclude_pair,
        **({"state": state} if method_key == MINI_TOURNAMENT_METHOD else {}),
    )
