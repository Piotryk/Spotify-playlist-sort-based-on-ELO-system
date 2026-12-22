"""Punkt wejscia aplikacji SpotifySort ELO."""

import sys
import tkinter as tk
from tkinter import messagebox


def show_startup_error(message: str) -> None:
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("SpotifySort ELO - błąd startu", message)
        root.destroy()
    except Exception:
        print(message, file=sys.stderr)


def main() -> int:
    repo = None
    root = None
    try:
        import config
        from covers import CoverCache
        from repository import Repository
        from spotify_service import SpotifyService
        from ui.app_controller import AppController
    except Exception as exc:
        show_startup_error(
            f"Nie udało się załadować konfiguracji lub modułów:\n"
            f"{type(exc).__name__}: {exc}"
        )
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
        root = tk.Tk()
        controller = AppController(
            root,
            repo=repo,
            service=service,
            elo_config=config.ELO_CONFIG,
            cover_cache=CoverCache(config.COVER_CACHE_DIR),
            img_size=config.IMG_SIZE,
            backup_dir=config.BACKUP_DIR,
        )
        controller.start()
        root.mainloop()
        del controller
        return 0
    except Exception as exc:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass
            root = None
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
