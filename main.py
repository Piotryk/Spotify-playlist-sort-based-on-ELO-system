"""Punkt wejscia aplikacji SpotifySort ELO."""

import sys
import tkinter as tk
from tkinter import messagebox


def show_startup_error(message: str) -> None:
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("SpotifySort ELO — błąd startu", message)
        root.destroy()
    except Exception:
        print(message, file=sys.stderr)


def main() -> int:
    repo = None
    try:
        import config
        from covers import CoverCache
        from playback import PlaybackController
        from publisher import Publisher
        from repository import Repository
        from sorter import SortSession
        from spotify_service import SpotifyService
        from ui.app import SortApp
    except Exception as exc:
        show_startup_error(f"Nie udało się załadować konfiguracji lub modułów:\n{type(exc).__name__}: {exc}")
        return 1

    try:
        repo = Repository(config.DB_PATH)
        service = SpotifyService(
            client_id=config.SPOTIPY_CLIENT_ID,
            client_secret=config.SPOTIPY_CLIENT_SECRET,
            redirect_uri=config.SPOTIPY_CLIENT_URL,
            scope=config.SCOPE_MASTER,
            cache_path=config.OAUTH_CACHE_PATH,
        )

        data = service.fetch_playlist(config.PLAYLIST_ID)
        sync = repo.sync_playlist(
            playlist_id=config.PLAYLIST_ID,
            name=data.name,
            items=data.items,
            snapshot_id=data.snapshot_id,
            initial_rating=config.ELO_CONFIG.initial_rating,
        )
        print(
            f"Zsynchronizowano playlistę '{data.name}': "
            f"{sync.active_count} aktywnych utworów, {sync.total_items} pozycji, "
            f"duplikaty: {sync.duplicate_count}, nowe: {len(sync.new_keys)}, "
            f"usunięte: {len(sync.removed_keys)}"
        )

        session = SortSession(repo, config.PLAYLIST_ID, elo_config=config.ELO_CONFIG)
        playback = PlaybackController(service, repo, config.PLAYLIST_ID)
        publisher = Publisher(
            service,
            repo,
            config.PLAYLIST_ID,
            initial_rating=config.ELO_CONFIG.initial_rating,
        )

        root = tk.Tk()
        app = SortApp(
            root,
            session=session,
            playlist_name=data.name,
            cover_cache=CoverCache(config.COVER_CACHE_DIR),
            playback=playback,
            publisher=publisher,
            img_size=config.IMG_SIZE,
            backup_dir=config.BACKUP_DIR,
        )
        root.mainloop()
        del app
        return 0
    except Exception as exc:
        show_startup_error(
            f"{type(exc).__name__}: {exc}\n\n"
            "Wskazówki:\n"
            "• sprawdź wartości w pliku .env,\n"
            "• sprawdź, czy SCOPE_MASTER zawiera wszystkie uprawnienia z .env.example,\n"
            "• przy pierwszym uruchomieniu Spotify otworzy przeglądarkę — zaloguj się i zaakceptuj dostęp,\n"
            "• sprawdź, czy redirect URI w .env jest dodany w Spotify Developer Dashboard."
        )
        return 1
    finally:
        if repo is not None:
            repo.close()


if __name__ == "__main__":
    sys.exit(main())
