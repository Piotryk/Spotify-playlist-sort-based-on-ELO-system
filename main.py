"""Punkt wejscia aplikacji SpotifySort ELO."""

import sys
import tkinter as tk


def show_startup_error(message: str, language: str = "en") -> None:
    try:
        root = tk.Tk()
        root.withdraw()
        from ui.copyable_text import showerror
        from ui.translations import tr

        showerror(root, tr("status.startup_title", language), message, language)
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
        from ui.translations import tr

        show_startup_error(
            tr(
                "status.startup_import_error",
                "en",
                detail=f"{type(exc).__name__}: {exc}",
            ),
            "en",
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
        from ui.translations import get_saved_language, tr

        language = get_saved_language(repo) if repo is not None else "en"
        message = tr(
            "status.startup_import_error",
            language,
            detail=f"{type(exc).__name__}: {exc}",
        ) + tr("status.startup_hints", language)
        show_startup_error(message, language)
        return 1
    finally:
        if repo is not None:
            repo.close()


if __name__ == "__main__":
    sys.exit(main())
