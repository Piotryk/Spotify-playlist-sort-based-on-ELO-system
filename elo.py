"""Czysta matematyka systemu ELO (bez I/O)."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class EloConfig:
    initial_rating: float = 1500.0
    min_games: int = 5
    k_young: float = 40.0
    k_mid: float = 20.0
    k_old: float = 10.0
    young_until: int = 10
    mid_until: int = 30


@dataclass(frozen=True)
class EloUpdate:
    rating_a: float
    rating_b: float
    k_a: float
    k_b: float
    expected_a: float
    expected_b: float
    score_a: float
    score_b: float


def expected_score(rating_a: float, rating_b: float) -> float:
    """Oczekiwany wynik utworu A przeciwko B wg standardowego wzoru ELO."""
    return 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))


def k_factor(games_played: int, config: EloConfig) -> float:
    """Wspolczynnik K zalezny od liczby rozegranych gier utworu (przed pojedynkiem)."""
    if games_played < config.young_until:
        return config.k_young
    if games_played < config.mid_until:
        return config.k_mid
    return config.k_old


def update_ratings(
    rating_a: float,
    games_a: int,
    rating_b: float,
    games_b: int,
    winner_is_a: Optional[bool],
    config: EloConfig,
) -> EloUpdate:
    """Zwraca nowe ratingi i skladniki obliczen dla pojedynku A vs B."""
    expected_a = expected_score(rating_a, rating_b)
    expected_b = 1.0 - expected_a
    score_a = 0.5 if winner_is_a is None else 1.0 if winner_is_a else 0.0
    score_b = 1.0 - score_a
    k_a = k_factor(games_a, config)
    k_b = k_factor(games_b, config)
    new_a = rating_a + k_a * (score_a - expected_a)
    new_b = rating_b + k_b * (score_b - expected_b)
    return EloUpdate(
        rating_a=new_a,
        rating_b=new_b,
        k_a=k_a,
        k_b=k_b,
        expected_a=expected_a,
        expected_b=expected_b,
        score_a=score_a,
        score_b=score_b,
    )
