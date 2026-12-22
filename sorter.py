"""Logika sesji sortowania: glos -> ELO -> zapis -> nastepna para + postep."""

import random
from dataclasses import dataclass
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from elo import EloConfig, update_ratings
from local_files import is_local_file_track
from matcher import (
    DEFAULT_MATCHMAKING_METHOD,
    MINI_TOURNAMENT_METHOD,
    MatchmakingState,
    PairCandidate,
    choose_pair,
    get_matchmaking_method,
)
from models import Rating
from repository import Repository


@dataclass(frozen=True)
class Progress:
    active_count: int
    votes: int
    min_games: int
    games_floor: int
    ready_count: int
    percent: float
    ready: bool
    local_count: int = 0


@dataclass(frozen=True)
class VoteResult:
    comparison_id: int
    winner_side: str
    winner_key: Optional[str]
    loser_key: Optional[str]
    winner_name: Optional[str]
    loser_name: Optional[str]
    winner_rating_before: Optional[float]
    winner_rating_after: Optional[float]
    loser_rating_before: Optional[float]
    loser_rating_after: Optional[float]
    is_draw: bool
    left: Optional[Rating]
    right: Optional[Rating]
    progress: Progress


@dataclass(frozen=True)
class RestartResult:
    track_count: int
    backup_path: Optional[Path]
    progress: Progress
    rating_mode: str = "default"


class SortSession:
    def __init__(
        self,
        repository: Repository,
        playlist_id: str,
        elo_config: Optional[EloConfig] = None,
        rng: Optional[random.Random] = None,
        lookahead: int = 2,
        matchmaking_method: str = DEFAULT_MATCHMAKING_METHOD,
    ):
        self.repo = repository
        self.playlist_id = playlist_id
        self.elo_config = elo_config or EloConfig()
        self.rng = rng or random.Random()
        self.lookahead = lookahead
        get_matchmaking_method(matchmaking_method)
        self.matchmaking_method = matchmaking_method
        self._matchmaking_state = MatchmakingState()

        self._tracks: List[Rating] = []
        self._votes = 0
        self.left: Optional[Rating] = None
        self.right: Optional[Rating] = None
        self.progress = Progress(0, 0, self.elo_config.min_games, 0, 0, 0.0, False)
        self.reload()

    def reload(self) -> None:
        """Wczytuje aktywny stan z bazy i wybiera pierwsza pare (bez wykluczen)."""
        self._matchmaking_state.reset_tournament()
        self._tracks = self.repo.get_active_tracks(self.playlist_id)
        self._votes = self.repo.get_comparison_count(self.playlist_id)
        self.progress = self._compute_progress()
        self._advance_pair(exclude_pair=None)

    def refresh_current_pair(self) -> None:
        """Odswieza utwory z bazy, zachowujac biezaca pare."""
        left_key = self.left.track_key if self.left is not None else None
        right_key = self.right.track_key if self.right is not None else None
        self._tracks = self.repo.get_active_tracks(self.playlist_id)
        by_key = {track.track_key: track for track in self._tracks}
        self.left = by_key.get(left_key)
        self.right = by_key.get(right_key)
        self.progress = self._compute_progress()

    def restart(self, backup_dir=None) -> RestartResult:
        """Kopia bazy -> calkowity reset ratingow biezacej playlisty -> reload.

        Po resecie aktywne primary dostaja ratingi wg zapisanego trybu
        startowego playlisty: `default` -> `initial_rating` (domyslna wartosc z `defaults`),
        `presorted` -> ponowny seed z aktualnej kolejnosci playlisty (F9).
        Licznik gier i postep sesji zaczynaja sie od zera.
        """
        rating_mode = self.repo.get_playlist_rating_mode(self.playlist_id)
        backup_path = self.repo.backup_database(backup_dir)
        track_count = self.repo.reset_ratings(
            self.playlist_id, self.elo_config.initial_rating
        )
        self.reload()
        return RestartResult(
            track_count=track_count,
            backup_path=backup_path,
            progress=self.progress,
            rating_mode=rating_mode,
        )

    def _compute_progress(self) -> Progress:
        min_games = self.elo_config.min_games
        tracks = self._tracks
        if not tracks:
            return Progress(0, self._votes, min_games, 0, 0, 0.0, False, 0)
        capped_sum = sum(min(t.games, min_games) for t in tracks)
        percent = 100.0 * capped_sum / (len(tracks) * min_games) if min_games > 0 else 100.0
        ready_count = sum(1 for t in tracks if t.games >= min_games)
        floor = min(t.games for t in tracks)
        ready = ready_count == len(tracks)
        local_count = sum(
            1
            for t in tracks
            if is_local_file_track(t.is_local, t.uri, t.artists)
        )
        return Progress(
            active_count=len(tracks),
            votes=self._votes,
            min_games=min_games,
            games_floor=floor,
            ready_count=ready_count,
            percent=percent,
            ready=ready,
            local_count=local_count,
        )

    def _pair_counts(self, pairs):
        return self.repo.get_pair_counts(self.playlist_id, pairs)

    def _advance_pair(self, exclude_pair: Optional[Tuple[str, str]]) -> None:
        candidates = [
            PairCandidate(track_key=t.track_key, rating=t.rating, games=t.games)
            for t in self._tracks
        ]
        pair = choose_pair(
            candidates,
            pair_count_provider=self._pair_counts,
            rng=self.rng,
            lookahead=self.lookahead,
            exclude_pair=exclude_pair,
            method_key=self.matchmaking_method,
            state=self._matchmaking_state,
        )
        if pair is None:
            self.left = None
            self.right = None
            return
        by_key = {t.track_key: t for t in self._tracks}
        self.left = by_key[pair[0]]
        self.right = by_key[pair[1]]

    def set_matchmaking_method(self, method_key: str) -> bool:
        """Ustawia metode dla nastepnej pary; zwraca, czy metoda sie zmienila."""
        get_matchmaking_method(method_key)
        if method_key == self.matchmaking_method:
            return False
        self.matchmaking_method = method_key
        self._matchmaking_state.reset_tournament()
        return True

    def record_vote(
        self,
        winner_side: str,
        removal_marks: Optional[Mapping[str, bool]] = None,
    ) -> VoteResult:
        """Zapisuje wynik ('left'/'right'/'draw'), aktualizuje ELO i wybiera pare."""
        if self.left is None or self.right is None:
            raise RuntimeError("Brak pary do porownania (playlista ma mniej niz 2 aktywne utwory)")
        if winner_side not in ("left", "right", "draw"):
            raise ValueError("winner_side musi byc 'left', 'right' albo 'draw'")

        left_before, right_before = self.left, self.right
        winner_is_a = None if winner_side == "draw" else winner_side == "left"
        update = update_ratings(
            left_before.rating,
            left_before.games,
            right_before.rating,
            right_before.games,
            winner_is_a=winner_is_a,
            config=self.elo_config,
        )
        winner_key = (
            left_before.track_key if winner_is_a else right_before.track_key
        ) if winner_is_a is not None else None
        loser_key = (
            right_before.track_key if winner_is_a else left_before.track_key
        ) if winner_is_a is not None else None
        comparison_id = self.repo.record_vote(
            self.playlist_id,
            left_before.track_key,
            right_before.track_key,
            winner_key,
            left_before.rating,
            right_before.rating,
            update,
            removal_marks=removal_marks,
        )

        # Odswiezamy stan z bazy (spojnosc z zapisem) i wybieramy kolejna pare.
        self._tracks = self.repo.get_active_tracks(self.playlist_id)
        self._votes = self.repo.get_comparison_count(self.playlist_id)
        self.progress = self._compute_progress()
        played_pair = (left_before.track_key, right_before.track_key)
        if self.matchmaking_method == MINI_TOURNAMENT_METHOD:
            self._matchmaking_state.tournament_games_played += 1
        self._advance_pair(exclude_pair=played_pair)

        if winner_is_a is None:
            winner_name = loser_name = None
            winner_before = winner_after = loser_before = loser_after = None
        elif winner_is_a:
            winner_name = left_before.name
            loser_name = right_before.name
            winner_before, winner_after = left_before.rating, update.rating_a
            loser_before, loser_after = right_before.rating, update.rating_b
        else:
            winner_name = right_before.name
            loser_name = left_before.name
            winner_before, winner_after = right_before.rating, update.rating_b
            loser_before, loser_after = left_before.rating, update.rating_a

        return VoteResult(
            comparison_id=comparison_id,
            winner_side=winner_side,
            winner_key=winner_key,
            loser_key=loser_key,
            winner_name=winner_name,
            loser_name=loser_name,
            winner_rating_before=winner_before,
            winner_rating_after=winner_after,
            loser_rating_before=loser_before,
            loser_rating_after=loser_after,
            is_draw=winner_is_a is None,
            left=self.left,
            right=self.right,
            progress=self.progress,
        )
