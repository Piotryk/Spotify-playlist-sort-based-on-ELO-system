"""Kontroler aplikacji: wybor playlisty (F11) <-> sortowanie (F1-F10)."""

import queue
import threading
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from spotipy.exceptions import SpotifyException

from covers import CoverCache
from elo import EloConfig
from models import PlaylistSummary
from playback import PlaybackController
from playlist_loader import load_playlist
from publisher import Publisher
from repository import Repository
from sorter import SortSession
from spotify_service import SpotifyService, translate_fetch_error
from ui.app import (
    BASE_BG,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    SortApp,
)
from ui.chooser import LoadingScreen, PlaylistChooser


class AppController:
    """Zarzadza ekranami wyboru playlisty, ladowania i sortowania."""

    def __init__(
        self,
        root: tk.Tk,
        repo: Repository,
        service: SpotifyService,
        elo_config: EloConfig,
        cover_cache: CoverCache,
        img_size: int = 300,
        backup_dir: Optional[Path] = None,
    ):
        self.root = root
        self.repo = repo
        self.service = service
        self.elo_config = elo_config
        self.cover_cache = cover_cache
        self.img_size = int(img_size)
        self.backup_dir = backup_dir

        self._queue: "queue.Queue" = queue.Queue()
        self._poll_job: Optional[str] = None
        self._chooser: Optional[PlaylistChooser] = None
        self._loading: Optional[LoadingScreen] = None
        self._sort_app: Optional[SortApp] = None
        self._screen = "none"

        self._playlists: Optional[List[PlaylistSummary]] = None
        self._playlists_error: Optional[str] = None
        self._chooser_images: Dict[str, object] = {}
        self._list_token = 0
        self._playlist_token = 0
        self._auto_pending = False
        self._pending_open: Optional[Tuple[str, bool]] = None

        self._setup_window()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_window(self) -> None:
        self.root.title("Spotify Sorter ELO — wybór playlisty")
        self.root.configure(bg=BASE_BG)
        width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2 - 20)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

    # -- start / ladowanie listy playlist ------------------------------------

    def start(self) -> None:
        auto_id = self.repo.get_auto_open_playlist_id()
        self._auto_pending = bool(auto_id)
        self._playlists = None
        self._playlists_error = None
        self._pending_open = None

        self._list_token += 1
        list_token = self._list_token
        playlist_token: Optional[int] = None
        presorted = False
        if auto_id:
            presorted = (
                self.repo.get_playlist_rating_mode(auto_id) == "presorted"
            )
            self._playlist_token += 1
            playlist_token = self._playlist_token
            self._pending_open = (auto_id, presorted)

        status = (
            "Otwieranie playlisty…"
            if auto_id
            else "Pobieranie listy playlist ze Spotify…"
        )
        self._show_loading_screen("Spotify Sorter ELO", status)
        threading.Thread(
            target=self._startup_worker,
            args=(auto_id, presorted, list_token, playlist_token),
            daemon=True,
        ).start()
        self._poll_queues()

    def _startup_worker(
        self,
        auto_id: Optional[str],
        presorted: bool,
        list_token: int,
        playlist_token: Optional[int],
    ) -> None:
        try:
            playlists = self.service.list_user_playlists()
            self._queue.put(("playlists", list_token, playlists, None))
        except Exception as exc:
            self._queue.put(
                (
                    "playlists",
                    list_token,
                    None,
                    self._format_error(exc, "listy playlist"),
                )
            )
        if auto_id:
            try:
                data = self._sync_playlist(auto_id, presorted)
                self._queue.put(
                    ("playlist_ready", playlist_token, auto_id, data.name)
                )
            except Exception as exc:
                self._queue.put(
                    (
                        "playlist_error",
                        playlist_token,
                        auto_id,
                        self._format_error(exc, "playlistę"),
                    )
                )

    def _list_worker(self, token: int) -> None:
        try:
            playlists = self.service.list_user_playlists()
            self._queue.put(("playlists", token, playlists, None))
        except Exception as exc:
            self._queue.put(
                (
                    "playlists",
                    token,
                    None,
                    self._format_error(exc, "listy playlist"),
                )
            )

    def _refresh_playlists(self) -> None:
        self._auto_pending = False
        self._pending_open = None
        self._playlists = None
        self._playlists_error = None
        self._list_token += 1
        token = self._list_token
        self._show_loading_screen(
            "Spotify Sorter ELO", "Pobieranie listy playlist ze Spotify…"
        )
        threading.Thread(
            target=self._list_worker, args=(token,), daemon=True
        ).start()

    # -- otwieranie playlisty -------------------------------------------------

    def _sync_playlist(self, playlist_id: str, presorted: bool):
        data, _seeded = load_playlist(
            self.repo,
            self.service,
            playlist_id,
            presorted,
            initial_rating=self.elo_config.initial_rating,
        )
        self.repo.set_last_playlist_id(playlist_id)
        return data

    def _open_playlist_worker(
        self, token: int, playlist_id: str, presorted: bool
    ) -> None:
        try:
            data = self._sync_playlist(playlist_id, presorted)
            self._queue.put(("playlist_ready", token, playlist_id, data.name))
        except Exception as exc:
            self._queue.put(
                (
                    "playlist_error",
                    token,
                    playlist_id,
                    self._format_error(exc, "playlistę"),
                )
            )

    def _open_playlist_async(self, playlist_id: str, presorted: bool) -> None:
        self._playlist_token += 1
        token = self._playlist_token
        self._pending_open = (playlist_id, bool(presorted))
        on_cancel = (
            self._cancel_loading_open if self._playlists is not None else None
        )
        self._show_loading_screen(
            "Spotify Sorter ELO",
            "Pobieranie playlisty ze Spotify…",
            on_cancel=on_cancel,
        )
        threading.Thread(
            target=self._open_playlist_worker,
            args=(token, playlist_id, bool(presorted)),
            daemon=True,
        ).start()

    def _on_playlist_selected(self, playlist_id: str, presorted: bool) -> None:
        self._open_playlist_async(playlist_id, presorted)

    def _retry_pending_open(self) -> None:
        if self._pending_open is None:
            return
        playlist_id, presorted = self._pending_open
        self._open_playlist_async(playlist_id, presorted)

    def _cancel_loading_open(self) -> None:
        self._playlist_token += 1
        self._pending_open = None
        if self._playlists is not None:
            self._show_chooser()
        else:
            self._refresh_playlists()

    def _return_to_chooser(self) -> None:
        if self._playlists is None:
            self._refresh_playlists()
        else:
            self._show_chooser()

    # -- wyniki z watkow -------------------------------------------------------

    def _poll_queues(self) -> None:
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
        while True:
            try:
                event = self._queue.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "playlists":
                self._handle_playlists(event[1], event[2], event[3])
            elif kind == "playlist_ready":
                self._handle_playlist_ready(event[1], event[2], event[3])
            elif kind == "playlist_error":
                self._handle_playlist_error(event[1], event[2], event[3])
        try:
            self._poll_job = self.root.after(80, self._poll_queues)
        except tk.TclError:
            self._poll_job = None

    def _handle_playlists(
        self,
        token: int,
        playlists: Optional[List[PlaylistSummary]],
        error: Optional[str],
    ) -> None:
        if token != self._list_token:
            return
        if playlists is not None:
            self._playlists = playlists
            self._playlists_error = None
        else:
            self._playlists = None
            self._playlists_error = error
        if self._auto_pending:
            return
        if self._screen != "loading":
            return
        if playlists is not None:
            self._show_chooser()
        else:
            self._show_loading_error(
                error or "Nie udało się pobrać listy playlist.",
                retry=self._refresh_playlists,
            )

    def _handle_playlist_ready(self, token: int, playlist_id: str, name: str) -> None:
        if token != self._playlist_token:
            return
        self._auto_pending = False
        if self._screen != "loading":
            return
        self._open_sort_app(playlist_id, name)

    def _handle_playlist_error(self, token: int, playlist_id: str, message: str) -> None:
        if token != self._playlist_token:
            return
        self._auto_pending = False
        if self._playlists is not None:
            back: Optional[Callable[[], None]] = self._return_to_chooser
            back_text = "Wróć do wyboru playlist"
        else:
            back = self._refresh_playlists
            back_text = "Odśwież listę playlist"
        self._show_loading_error(
            message,
            retry=self._retry_pending_open,
            back=back,
            back_text=back_text,
        )

    # -- ekrany -----------------------------------------------------------------

    def _destroy_screen_frames(self) -> None:
        if self._chooser is not None:
            try:
                self._chooser.destroy()
            except tk.TclError:
                pass
            self._chooser = None
        if self._loading is not None:
            try:
                self._loading.destroy()
            except tk.TclError:
                pass
            self._loading = None

    def _show_loading_screen(
        self,
        title: str,
        status: str,
        on_cancel: Optional[Callable[[], None]] = None,
    ) -> None:
        self._destroy_screen_frames()
        self._loading = LoadingScreen(
            self.root,
            title=title,
            status=status,
            on_cancel=on_cancel,
        )
        self._loading.pack(fill="both", expand=True)
        self._screen = "loading"

    def _show_loading_error(
        self,
        message: str,
        retry: Optional[Callable[[], None]] = None,
        back: Optional[Callable[[], None]] = None,
        back_text: str = "Wróć do wyboru playlist",
    ) -> None:
        if self._loading is None:
            self._show_loading_screen("Spotify Sorter ELO", "")
        self._loading.show_error(
            message, on_retry=retry, on_back=back, back_text=back_text
        )
        self._screen = "loading"

    def _show_chooser(self, notice: Optional[str] = None) -> None:
        self._destroy_screen_frames()
        self.root.title("Spotify Sorter ELO — wybór playlisty")
        self._chooser = PlaylistChooser(
            self.root,
            playlists=self._playlists or [],
            last_playlist_id=self.repo.get_last_playlist_id(),
            cover_cache=self.cover_cache,
            on_select=self._on_playlist_selected,
            on_refresh=self._refresh_playlists,
            image_cache=self._chooser_images,
            notice=notice,
        )
        self._chooser.pack(fill="both", expand=True)
        self._screen = "chooser"

    def _open_sort_app(self, playlist_id: str, name: str) -> None:
        self._destroy_screen_frames()
        try:
            session = SortSession(
                self.repo, playlist_id, elo_config=self.elo_config
            )
            playback = PlaybackController(self.service, self.repo, playlist_id)
            publisher = Publisher(
                self.service,
                self.repo,
                playlist_id,
                initial_rating=self.elo_config.initial_rating,
            )
            self._sort_app = SortApp(
                self.root,
                session=session,
                playlist_name=name,
                cover_cache=self.cover_cache,
                playback=playback,
                publisher=publisher,
                img_size=self.img_size,
                backup_dir=self.backup_dir,
                on_back=self._back_to_chooser,
                manage_window=False,
            )
        except Exception as exc:
            self._sort_app = None
            self._show_loading_error(
                f"Nie udało się przygotować sortowania playlisty: {exc}",
                retry=self._retry_pending_open,
                back=self._return_to_chooser,
            )
            return
        self._screen = "sort"

    def _back_to_chooser(self) -> None:
        if self._sort_app is None:
            return
        try:
            self._sort_app.shutdown()
        finally:
            self._sort_app = None
        if self._playlists is not None:
            self._show_chooser()
        else:
            self._refresh_playlists()

    # -- zamykanie --------------------------------------------------------------

    def _on_close(self) -> None:
        if self._sort_app is not None and self._sort_app._publishing:
            self._sort_app._on_close()
            return
        if self._sort_app is not None:
            try:
                self._sort_app.shutdown()
            except tk.TclError:
                pass
            self._sort_app = None
        self._destroy_screen_frames()
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    @staticmethod
    def _format_error(exc: Exception, what: str) -> str:
        if isinstance(exc, SpotifyException):
            return translate_fetch_error(exc)
        return f"Nie udało się pobrać {what}: {exc}"
