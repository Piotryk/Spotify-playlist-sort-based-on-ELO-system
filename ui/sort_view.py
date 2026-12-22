"""Okno Tkinter/ttk: porownywanie dwoch utworow, pasek postepu i status gotowosci."""

import queue
import re
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk

from covers import CoverCache
from defaults import SEED_MIN_RATING, TITLE_SANITIZE_DASHES, TITLE_SANITIZE_WORDS
from local_files import is_local_file_track
from matcher import get_matchmaking_method, get_matchmaking_methods
from playback import PlaybackController, PlaybackError
from publisher import Publisher, PublishError, PublishResult, describe_sync_changes
from seeding import position_offsets
from sorter import SortSession

BASE_BG = "#121212"
PANEL_BG = "#181818"
CARD_BG = "#1f1f1f"
CARD_BORDER = "#2c2c2c"
TEXT = "#f5f5f5"
MUTED = "#a7a7a7"
ACCENT = "#1DB954"
ACCENT_ACTIVE = "#1ed760"
ACCENT_PRESSED = "#169c46"
WARN = "#f0b232"
LOSS = "#f15e6c"

FONT_TITLE = ("Segoe UI", 20, "bold")
FONT_SUBTITLE = ("Segoe UI", 10)
FONT_TRACK = ("Segoe UI", 17, "bold")
FONT_ARTIST = ("Segoe UI", 12)
FONT_META = ("Segoe UI", 9)
FONT_STATUS = ("Segoe UI", 11, "bold")
FONT_SMALL = ("Segoe UI", 10)
FONT_VS = ("Segoe UI", 18, "bold")
FONT_RANKING = ("Segoe UI", 10)
FONT_RANKING_ELO = ("Segoe UI", 10, "bold")
FONT_RANKING_ARROW = ("Segoe UI", 9, "bold")

TITLE_WRAP_PX = 320
TITLE_MAX_LINES = 2
TITLE_ELLIPSIS = "[...]"
# Dwie linijki tytulu musza zmiescic sie w karcie razem z przyciskami playbacku.
DEFAULT_WINDOW_HEIGHT = 980
MIN_WINDOW_HEIGHT = 960
# Lewy panel rankingu (F6).
RANKING_CANVAS_WIDTH = 450
RANKING_ROW_HEIGHT = 28
RANKING_COVER_SIZE = 16
RANKING_PADDING_X = 10
RANKING_COVER_GAP = 8
RANKING_ELO_WIDTH = 82
RANKING_ELO_GAP = 8
RANKING_HEADER_HEIGHT = 24
# F15: numer pozycji jest w obu trybach; strzalka tylko w "Wstepnie posortowana".
RANKING_POSITION_COLUMN_WIDTH = 34
RANKING_POSITION_GAP = 6
RANKING_POSITION_RIGHT_X = RANKING_PADDING_X + RANKING_POSITION_COLUMN_WIDTH
RANKING_DEFAULT_COVER_X = RANKING_POSITION_RIGHT_X + RANKING_POSITION_GAP
RANKING_TEXT_X = RANKING_DEFAULT_COVER_X + RANKING_COVER_SIZE + RANKING_COVER_GAP
RANKING_TEXT_MAX_WIDTH = (
    RANKING_CANVAS_WIDTH
    - RANKING_TEXT_X
    - RANKING_ELO_WIDTH
    - RANKING_ELO_GAP
    - RANKING_PADDING_X
)
RANKING_ARROW_WIDTH = 12
RANKING_ARROW_GAP = 6
RANKING_ARROW_CENTER_X = (
    RANKING_POSITION_RIGHT_X + RANKING_POSITION_GAP + RANKING_ARROW_WIDTH // 2
)
RANKING_PRESORTED_COVER_X = (
    RANKING_PADDING_X
    + RANKING_POSITION_COLUMN_WIDTH
    + RANKING_POSITION_GAP
    + RANKING_ARROW_WIDTH
    + RANKING_ARROW_GAP
)
RANKING_PRESORTED_TEXT_X = (
    RANKING_PRESORTED_COVER_X + RANKING_COVER_SIZE + RANKING_COVER_GAP
)
RANKING_PRESORTED_TEXT_MAX_WIDTH = (
    RANKING_CANVAS_WIDTH
    - RANKING_PRESORTED_TEXT_X
    - RANKING_ELO_WIDTH
    - RANKING_ELO_GAP
    - RANKING_PADDING_X
)
POSITION_ARROW_UP = "↑"
POSITION_ARROW_DOWN = "↓"
POSITION_ARROW_SAME = "-"
RANKING_ROW_BG = "#242424"
RANKING_EMPTY_TEXT = "Brak utworów na playliście."
# Stały obszar na komunikaty (publikacja/reset): 2 linijki, żeby layout nie skakał.
NOTICE_LINES = 2
# Maks. szerokosc statusu odtwarzania w naglowku: zawsze jedna linia.
PLAYBACK_STATUS_MAX_PX = 460
DEFAULT_WINDOW_WIDTH = 1540
MIN_WINDOW_WIDTH = 1360


def format_duration(duration_ms: int) -> str:
    total_seconds = max(0, int(duration_ms) // 1000)
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes}:{seconds:02d}"


def format_elo(rating: float) -> str:
    """ELO do prezentacji w UI: liczba calkowita (obliczenia zostaja float)."""
    value = float(rating)
    rounded = int(value + 0.5) if value >= 0 else int(value - 0.5)
    if rounded == 0:
        rounded = 0
    return str(rounded)


def format_reset_success(
    track_count: int,
    initial_rating: float,
    backup_path,
    timestamp: Optional[str] = None,
    rating_mode: str = "default",
) -> str:
    """Komunikat po udanym resecie: godzina, liczba utworow, tryb startowy i kopia."""
    stamp = time.strftime("%H:%M") if timestamp is None else str(timestamp)
    backup = str(backup_path) if backup_path else "—"
    count = int(track_count)
    if rating_mode == "presorted":
        if count > 0:
            offsets = position_offsets(count)
            floor = float(SEED_MIN_RATING)
            top = max(floor, float(initial_rating) + offsets[0])
            bottom = max(floor, float(initial_rating) + offsets[-1])
            detail = (
                f"wg kolejności startowej "
                f"({format_elo(top)}–{format_elo(bottom)} ELO)"
            )
        else:
            detail = "wg kolejności startowej"
        return (
            f"[{stamp}] Zresetowano ratingi: {count} utworów {detail}. "
            f"Kopia bazy: {backup}"
        )
    return (
        f"[{stamp}] Zresetowano ratingi: {count} utworów po "
        f"{format_elo(initial_rating)} ELO. Kopia bazy: {backup}"
    )


def first_artist(artists) -> str:
    """Pierwszy wykonawca z pola 'A, B, C' (tylko prezentacja, baza bez zmian)."""
    text = " ".join(str(artists or "").split())
    if not text:
        return "Nieznany artysta"
    return text.split(", ", 1)[0].strip() or "Nieznany artysta"


_TITLE_PAREN_RE = re.compile(r"\(([^()]*)\)")
_TITLE_SANITIZE_WORD_RE = re.compile(
    "|".join(
        rf"(?<!\w){re.escape(word)}(?!\w)"
        for word in sorted(TITLE_SANITIZE_WORDS, key=len, reverse=True)
    ),
    re.IGNORECASE,
)


def _contains_title_sanitize_word(text: str) -> bool:
    return _TITLE_SANITIZE_WORD_RE.search(str(text or "")) is not None


def sanitize_title(title) -> str:
    """Skraca tytul tylko w prezentacji: nawiasy i koncowy segment po myslniku."""
    original = " ".join(str(title or "").split())
    if not original:
        return ""
    text = _TITLE_PAREN_RE.sub(
        lambda match: (
            "" if _contains_title_sanitize_word(match.group(1)) else match.group(0)
        ),
        original,
    )
    text = " ".join(text.split())
    while True:
        best_pos = -1
        best_sep = ""
        for sep in TITLE_SANITIZE_DASHES:
            pos = text.rfind(sep)
            if pos > best_pos:
                best_pos = pos
                best_sep = sep
        if best_pos <= 0:
            break
        tail = text[best_pos + len(best_sep):].strip()
        if not _contains_title_sanitize_word(tail):
            break
        text = text[:best_pos].rstrip()
    text = " ".join(text.split())
    for sep in TITLE_SANITIZE_DASHES:
        marker = sep.strip()
        if text.endswith(marker):
            text = text[: -len(marker)].rstrip()
    return text or original


def format_ranking_label(track) -> str:
    """Wiersz rankingu: 'Artysta - Tytuł' z bezpiecznymi fallbackami."""
    artist = first_artist(track.artists)
    title = sanitize_title(track.name) or "—"
    return f"{artist} - {title}"


def format_ranking_elo(track) -> str:
    """ELO oraz liczba porownan utworu."""
    elo, games = format_ranking_elo_parts(track)
    return f"{elo} {games}"


def format_ranking_elo_parts(track) -> Tuple[str, str]:
    """Oddziela ELO od licznika gier, by mozna je bylo kolorowac niezaleznie."""
    return format_elo(track.rating), f"({int(track.games)})"


def format_ranking_position(position: int) -> str:
    """Aktualna pozycja 1-based do prawej kolumny o stalej szerokosci 4 znakow."""
    return f"{int(position):>4d}"


def ranking_position_arrow(
    current_position: int,
    starting_position: Optional[int],
) -> Tuple[str, str]:
    """Zwraca `(znak, kolor)` wskaznika F15: wyzej nizej / bez zmian."""
    if starting_position is None:
        return POSITION_ARROW_SAME, MUTED
    current = int(current_position)
    starting = int(starting_position)
    if current < starting:
        return POSITION_ARROW_UP, ACCENT
    if current > starting:
        return POSITION_ARROW_DOWN, LOSS
    return POSITION_ARROW_SAME, MUTED


def ranking_elo_color(
    track,
    initial_rating: float,
    highlight: Optional[str] = None,
) -> str:
    """Kolor ELO w rankingu.

    - kolor `highlight` dla utworow z ostatniego porownania, znika przy
      nastepnym porownaniu (zielony/czerwony dla wyboru, zolty dla remisu),
    - zolty dla utworow z domyslnym ELO (0 gier, rating startowy),
    - neutralny dla pozostalych.
    """
    if highlight is not None:
        return highlight
    if int(track.games) == 0 and abs(float(track.rating) - float(initial_rating)) < 1e-9:
        return WARN
    return TEXT


def _line_with_ellipsis(line: str, ellipsis: str, max_width: int, measure) -> str:
    """Skraca `line` tak, by po dodaniu ` [... ]` zmiescila sie w `max_width`."""
    suffix = f" {ellipsis}" if line else ellipsis
    if measure(line + suffix) <= max_width:
        return line + suffix

    words = line.split(" ") if line else []
    while words and measure(" ".join(words) + suffix) > max_width:
        words.pop()
    if words:
        return " ".join(words) + suffix

    base = line
    while base and measure(base + suffix) > max_width:
        base = base[:-1]
    base = base.rstrip()
    return f"{base}{suffix}" if base else ellipsis


def fit_title_lines(
    text: str,
    max_width: int,
    measure,
    max_lines: int = TITLE_MAX_LINES,
    ellipsis: str = TITLE_ELLIPSIS,
) -> str:
    """Zawija tytul do co najwyzej `max_lines` linii; nadmiar konczy `[...]`.

    Kazda zwrocona linia (poza skrajnie waskim kontenerem) ma szerokosc
    <= `max_width` wg `measure`. Zwraca linie rozdzielone znakiem nowej linii.
    """
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    if max_lines <= 0:
        return ""
    if measure(clean) <= max_width:
        return clean

    words = clean.split(" ")
    lines = []
    current = ""
    truncated = False
    index = 0
    while index < len(words):
        word = words[index]
        candidate = word if not current else f"{current} {word}"
        if measure(candidate) <= max_width:
            current = candidate
            index += 1
            continue
        if current:
            lines.append(current)
            current = ""
            if len(lines) >= max_lines:
                truncated = True
                break
            continue

        # Pojedyncze slowo szersze niz linia — dzielimy je na kawalki.
        cut = len(word)
        while cut > 1 and measure(word[:cut]) > max_width:
            cut -= 1
        prefix, rest = word[:cut], word[cut:]
        if not rest:
            current = prefix
            index += 1
            continue
        lines.append(prefix)
        if len(lines) >= max_lines:
            truncated = True
            break
        words[index] = rest

    if not truncated:
        if current:
            lines.append(current)
        return "\n".join(lines[:max_lines])

    # Po przerwaniu `lines` ma `max_lines` pelnych linii — ostatnia dostaje `[...]`.
    last = lines[-1] if lines else ""
    kept = lines[:-1] if lines else []
    kept.append(_line_with_ellipsis(last, ellipsis, max_width, measure))
    return "\n".join(kept[:max_lines])


class FixedLinesLabel:
    """Etykieta o stałej wysokości `max_lines` linijek.

    Wysokość jest zarezerwowana z góry i nie zależy od długości tekstu, więc
    pojawienie się/zmiana komunikatu nigdy nie przesuwa reszty layoutu. Tekst
    zmiennej `variable` jest zawijany do bieżącej szerokości i skracany znakiem
    `…`, jeśli nie mieści się w `max_lines`. Sama zmienna zachowuje pełny tekst.
    """

    def __init__(
        self,
        parent: tk.Misc,
        *,
        variable: tk.StringVar,
        font: tkfont.Font,
        max_lines: int,
        bg: str,
        fg: str = MUTED,
        anchor: str = "w",
    ):
        self._source = variable
        self._font = font
        self._max_lines = max(1, int(max_lines))
        self._width = 0
        self._shown = tk.StringVar(master=parent, value="")
        height = self._max_lines * int(font.metrics("linespace")) + 4
        # pack_propagate(False): wysokosc jest stala, a szerokosc narzuca rodzic.
        self.frame = tk.Frame(parent, bg=bg, height=height)
        self.frame.pack_propagate(False)
        self.label = tk.Label(
            self.frame,
            textvariable=self._shown,
            font=font,
            fg=fg,
            bg=bg,
            anchor=anchor,
            justify="left",
        )
        self.label.pack(fill="both", expand=True)
        self.frame.bind("<Configure>", self._on_configure)
        self._source.trace_add("write", lambda *_args: self._refresh())
        self._refresh()

    def _on_configure(self, event) -> None:
        width = int(event.width)
        if width != self._width:
            self._width = width
            self._refresh()

    def _refresh(self) -> None:
        raw = self._source.get()
        if self._width > 16 and raw:
            raw = fit_title_lines(
                raw,
                self._width - 8,
                self._font.measure,
                max_lines=self._max_lines,
                ellipsis="…",
            )
            self.label.configure(wraplength=self._width)
        self._shown.set(raw)


class SortView:
    def __init__(
        self,
        root: tk.Tk,
        session: SortSession,
        playlist_name: str,
        cover_cache: CoverCache,
        playback: Optional[PlaybackController] = None,
        publisher: Optional[Publisher] = None,
        img_size: int = 300,
        backup_dir: Optional[Path] = None,
        on_back: Optional[Callable[[], None]] = None,
        manage_window: bool = True,
    ):
        self.root = root
        self.session = session
        self.playlist_name = playlist_name
        self.cover_cache = cover_cache
        self.playback = playback
        self.publisher = publisher
        self.img_size = int(img_size)
        self.backup_dir = backup_dir
        self._on_back_callback = on_back
        self._manage_window = bool(manage_window)
        self._shutdown = False
        self.auto_pause_var = tk.BooleanVar(
            master=self.root, value=self._load_auto_pause_preference()
        )
        self.auto_open_var = tk.BooleanVar(
            master=self.root, value=self._load_auto_open_preference()
        )
        matchmaking_methods = get_matchmaking_methods()
        self._matchmaking_label_to_key = {
            method.label: method.key for method in matchmaking_methods
        }
        current_matchmaking_method = get_matchmaking_method(
            self.session.matchmaking_method
        )
        self.matchmaking_var = tk.StringVar(
            master=self.root, value=current_matchmaking_method.label
        )
        self._matchmaking_labels = [method.label for method in matchmaking_methods]

        self.cards: Dict[str, dict] = {}
        self._card_images: Dict[str, ImageTk.PhotoImage] = {}
        self._placeholder_photos: Dict[str, ImageTk.PhotoImage] = {}
        self._placeholder_font = None
        self._cover_generation = {"left": 0, "right": 0}
        self._displayed_key = {"left": None, "right": None}
        self._cover_queue: "queue.Queue" = queue.Queue()
        self._poll_job: Optional[str] = None
        self._last_vote_ts = 0.0
        self._playback_queue: "queue.Queue" = queue.Queue()
        self._playback_pending = 0
        self._playback_active = False
        self._publish_queue: "queue.Queue" = queue.Queue()
        self._publishing = False
        self._publish_waiting_for_vote = False

        # Lewy panel rankingu (F6): stan kolorow i mini okladek.
        self._ranking_tracks: List = []
        self._ranking_highlights: Dict[str, str] = {}
        self._mini_photos: Dict[str, ImageTk.PhotoImage] = {}
        self._mini_placeholder: Optional[ImageTk.PhotoImage] = None
        self._mini_fetch_queue: "queue.Queue" = queue.Queue()
        self._mini_result_queue: "queue.Queue" = queue.Queue()
        self._mini_requested: set = set()
        self._mini_failed: set = set()
        self._mini_fetching = False
        self._ranking_photo_items: Dict[str, List[int]] = {}
        self._ranking_content_height = 0
        # Wspolny obszar komunikatow: aktywny jest ostatnio ustawiony niepusty tekst.
        self._notice_source: Optional[str] = None

        self.header_stats_var = tk.StringVar(value="")
        self.progress_text_var = tk.StringVar(value="")
        self.percent_var = tk.StringVar(value="0%")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.ready_text_var = tk.StringVar(value="")
        self.stats_text_var = tk.StringVar(value="")
        self.last_vote_var = tk.StringVar(value="")
        self.playback_status_var = tk.StringVar(value="")
        self.publish_status_var = tk.StringVar(value="")
        self.reset_status_var = tk.StringVar(value="")

        self._title_font = tkfont.Font(root=self.root, font=FONT_TRACK)
        self._header_title_font = tkfont.Font(root=self.root, font=FONT_TITLE)
        self._ranking_font = tkfont.Font(root=self.root, font=FONT_RANKING)
        self._ranking_elo_font = tkfont.Font(root=self.root, font=FONT_RANKING_ELO)
        self._ranking_arrow_font = tkfont.Font(root=self.root, font=FONT_RANKING_ARROW)
        self._small_font = tkfont.Font(root=self.root, font=FONT_SMALL)
        self._status_font = tkfont.Font(root=self.root, font=FONT_STATUS)
        self._small_linespace = int(self._small_font.metrics("linespace"))
        # Rezerwacja stalej wysokosci na komunikaty (2 linie + margines).
        self._notice_height = NOTICE_LINES * self._small_linespace + 4
        self._setup_window()
        self._build_styles()
        self._build_layout()
        self._bind_events()
        self._render_pair(self.session.left, self.session.right)
        self._render_ranking()
        self._update_controls()
        self._poll_queues()

    # -- okno i styl -------------------------------------------------------

    def _setup_window(self) -> None:
        self.root.title(f"Spotify Sorter ELO — {self.playlist_name}")
        self.root.configure(bg=BASE_BG)
        if not self._manage_window:
            return
        width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2 - 20)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

    def _build_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Vote.TButton",
            font=("Segoe UI", 12, "bold"),
            padding=(18, 10),
            background=ACCENT,
            foreground="#000000",
            borderwidth=0,
            focuscolor=ACCENT,
        )
        style.map(
            "Vote.TButton",
            background=[
                ("disabled", "#343434"),
                ("pressed", ACCENT_PRESSED),
                ("active", ACCENT_ACTIVE),
            ],
            foreground=[("disabled", "#777777")],
        )
        style.configure(
            "Green.Horizontal.TProgressbar",
            troughcolor="#2a2a2a",
            background=ACCENT,
            bordercolor="#2a2a2a",
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=14,
        )
        style.configure(
            "Play.TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 5),
            background="#2b2b2b",
            foreground=TEXT,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "Play.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Draw.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(10, 5),
            background="#2b2b2b",
            foreground=TEXT,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "Draw.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Pause.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 6),
            background="#2b2b2b",
            foreground=TEXT,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "Pause.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Removal.TCheckbutton",
            font=FONT_SMALL,
            background=CARD_BG,
            foreground=MUTED,
        )
        style.map(
            "Removal.TCheckbutton",
            background=[("active", CARD_BG)],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Reset.TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 5),
            background="#2b2b2b",
            foreground=WARN,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "Reset.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Ranking.Vertical.TScrollbar",
            background="#3a3a3a",
            troughcolor=PANEL_BG,
            bordercolor=PANEL_BG,
            darkcolor="#3a3a3a",
            lightcolor="#3a3a3a",
            arrowcolor=MUTED,
        )
        style.map(
            "Ranking.Vertical.TScrollbar",
            background=[("pressed", "#565656"), ("active", "#4a4a4a")],
        )
        style.configure(
            "Publish.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=(16, 8),
            background=ACCENT,
            foreground="#000000",
            borderwidth=0,
            focuscolor=ACCENT,
        )
        style.map(
            "Publish.TButton",
            background=[
                ("disabled", "#343434"),
                ("pressed", ACCENT_PRESSED),
                ("active", ACCENT_ACTIVE),
            ],
            foreground=[("disabled", "#777777")],
        )
        style.configure(
            "PublishIdle.TButton",
            font=("Segoe UI", 11, "bold"),
            padding=(16, 8),
            background="#2b2b2b",
            foreground=TEXT,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "PublishIdle.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Back.TButton",
            font=("Segoe UI", 9, "bold"),
            padding=(10, 5),
            background="#2b2b2b",
            foreground=TEXT,
            borderwidth=0,
            focuscolor="#2b2b2b",
        )
        style.map(
            "Back.TButton",
            background=[
                ("disabled", "#232323"),
                ("pressed", "#3d3d3d"),
                ("active", "#363636"),
            ],
            foreground=[("disabled", "#666666")],
        )
        style.configure(
            "Choose.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(14, 7),
            background=ACCENT,
            foreground="#000000",
            borderwidth=0,
            focuscolor=ACCENT,
        )
        style.map(
            "Choose.TButton",
            background=[
                ("disabled", "#343434"),
                ("pressed", ACCENT_PRESSED),
                ("active", ACCENT_ACTIVE),
            ],
            foreground=[("disabled", "#777777")],
        )

    def _make_card(self, parent: tk.Frame, side: str) -> dict:
        frame = tk.Frame(
            parent,
            bg=CARD_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
            padx=20,
            pady=18,
        )
        inner = tk.Frame(frame, bg=CARD_BG)
        inner.pack(fill="both", expand=True)
        inner.grid_columnconfigure(0, weight=1)
        # Wiersz 5 to elastyczny odstep: okładka i tytuł są zawsze na górze,
        # a przyciski zawsze na dole karty — niezaleznie od dlugosci tekstow.
        inner.grid_rowconfigure(5, weight=1)

        remove_var = tk.BooleanVar(value=False)
        remove_checkbox = ttk.Checkbutton(
            inner,
            text="Zaznacz do usunięcia",
            variable=remove_var,
            style="Removal.TCheckbutton",
        )
        remove_checkbox.grid(row=0, column=0, sticky="e", pady=(0, 5))

        cover = tk.Label(inner, bg=CARD_BG, bd=0)
        cover.grid(row=1, column=0, pady=(0, 12))

        title = tk.Label(
            inner,
            text="",
            font=self._title_font,
            fg=TEXT,
            bg=CARD_BG,
            wraplength=TITLE_WRAP_PX,
            justify="center",
            height=TITLE_MAX_LINES,
        )
        title.grid(row=2, column=0)

        artist = tk.Label(
            inner,
            text="",
            font=FONT_ARTIST,
            fg=MUTED,
            bg=CARD_BG,
            wraplength=320,
            justify="center",
            pady=3,
        )
        artist.grid(row=3, column=0)

        meta = tk.Label(
            inner,
            text="",
            font=FONT_META,
            fg=MUTED,
            bg=CARD_BG,
            wraplength=320,
            justify="center",
        )
        meta.grid(row=4, column=0, pady=(0, 10))

        key_hint = "←" if side == "left" else "→"
        button = ttk.Button(
            inner,
            text="Wybieram",
            style="Vote.TButton",
            command=lambda: self._vote(side),
        )
        button.grid(row=6, column=0, pady=(4, 0))

        play_row = tk.Frame(inner, bg=CARD_BG)
        play_row.grid(row=7, column=0, pady=(10, 0))

        play0 = ttk.Button(
            play_row,
            text=f"▶  Od 0:00 (Shift+{key_hint})",
            style="Play.TButton",
            command=lambda: self._play(side, 0),
        )
        play0.pack(side="left", padx=(0, 6))

        play1 = ttk.Button(
            play_row,
            text=f"▶  Od 1:00 (Ctrl+{key_hint})",
            style="Play.TButton",
            command=lambda: self._play(side, 60000),
        )
        play1.pack(side="left")

        return {
            "frame": frame,
            "inner": inner,
            "remove_var": remove_var,
            "remove_checkbox": remove_checkbox,
            "cover": cover,
            "title": title,
            "artist": artist,
            "meta": meta,
            "button": button,
            "play0": play0,
            "play1": play1,
        }

    def _build_layout(self) -> None:
        self.container = tk.Frame(self.root, bg=BASE_BG)
        self.container.pack(fill="both", expand=True)
        header = tk.Frame(self.container, bg=BASE_BG)
        header.pack(side="top", fill="x", padx=28, pady=(16, 6))

        header_left = tk.Frame(header, bg=BASE_BG)
        self._header_title_text: Optional[str] = None
        self.title_label = tk.Label(
            header_left,
            text=self.playlist_name,
            font=FONT_TITLE,
            fg=TEXT,
            bg=BASE_BG,
            anchor="w",
        )
        self.title_label.pack(side="top", anchor="w")
        tk.Label(
            header_left,
            textvariable=self.header_stats_var,
            font=FONT_SUBTITLE,
            fg=MUTED,
            bg=BASE_BG,
            anchor="w",
        ).pack(side="top", anchor="w", pady=(2, 0))
        header_left.bind("<Configure>", self._on_header_left_configure)

        header_right = tk.Frame(header, bg=BASE_BG)
        header_right.pack(side="right", anchor="ne")
        self.playback_status_label = tk.Label(
            header_right,
            textvariable=self.playback_status_var,
            font=FONT_SMALL,
            fg=MUTED,
            bg=BASE_BG,
            anchor="e",
            justify="right",
        )
        self.playback_status_label.pack(side="top", anchor="e")
        pause_controls = tk.Frame(header_right, bg=BASE_BG)
        pause_controls.pack(side="top", anchor="e", pady=(4, 0))
        if self._on_back_callback is not None:
            self.back_button = ttk.Button(
                pause_controls,
                text="Powrót do wyboru playlist",
                style="Back.TButton",
                command=self._request_back,
            )
            self.back_button.pack(side="left", padx=(0, 10))
            self.auto_open_checkbox = tk.Checkbutton(
                pause_controls,
                text="Otwieraj na tej playliście",
                variable=self.auto_open_var,
                command=self._save_auto_open_preference,
                font=FONT_SMALL,
                fg=MUTED,
                bg=BASE_BG,
                activeforeground=TEXT,
                activebackground=BASE_BG,
                selectcolor="#2b2b2b",
                highlightthickness=0,
                bd=0,
                padx=4,
            )
            self.auto_open_checkbox.pack(side="left", padx=(0, 10))
        self.matchmaking_label = tk.Label(
            pause_controls,
            text="Dobór par:",
            font=FONT_SMALL,
            fg=MUTED,
            bg=BASE_BG,
        )
        self.matchmaking_label.pack(side="left", padx=(0, 4))
        self.matchmaking_selector = ttk.Combobox(
            pause_controls,
            textvariable=self.matchmaking_var,
            values=self._matchmaking_labels,
            state="readonly",
            width=31,
        )
        self.matchmaking_selector.pack(side="left", padx=(0, 10))
        self.matchmaking_selector.bind(
            "<<ComboboxSelected>>", self._on_matchmaking_selected
        )
        self.auto_pause_checkbox = tk.Checkbutton(
            pause_controls,
            text="Auto-pauza",
            variable=self.auto_pause_var,
            command=self._save_auto_pause_preference,
            font=FONT_SMALL,
            fg=MUTED,
            bg=BASE_BG,
            activeforeground=TEXT,
            activebackground=BASE_BG,
            selectcolor="#2b2b2b",
            highlightthickness=0,
            bd=0,
            padx=4,
        )
        self.auto_pause_checkbox.pack(side="left", padx=(0, 6))
        self.pause_button = ttk.Button(
            pause_controls,
            text="⏸  Pauza",
            style="Pause.TButton",
            command=self._pause,
        )
        self.pause_button.pack(side="left")
        # Prawa strona pakowana pierwsza, zeby przyciski nigdy nie byly ucinane;
        # lewa strona (z elipsa tytulu) dostaje pozostala szerokosc.
        header_left.pack(side="left", fill="x", expand=True, padx=(0, 16))

        body = tk.Frame(self.container, bg=BASE_BG)
        body.pack(side="top", fill="both", expand=True)
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # Lewa kolumna: ranking na calej wysokosci, pod naglowkiem.
        self.ranking_panel = self._make_ranking_panel(body)
        self.ranking_panel.grid(
            row=0, column=0, sticky="nsew", padx=(16, 12), pady=(8, 12)
        )

        # Prawa kolumna: karty porownania na gorze, sterowanie pod nimi.
        right = tk.Frame(body, bg=BASE_BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(0, 24), pady=(8, 12))

        # Sterowanie pakujemy jako pierwsze (side="bottom"), zeby karty dostaly
        # cala reszte miejsca.
        controls = self._build_controls(right)
        controls.pack(side="bottom", fill="x", pady=(10, 0))

        comparison = tk.Frame(right, bg=BASE_BG)
        comparison.pack(side="top", fill="both", expand=True)
        comparison.grid_columnconfigure(0, weight=1, uniform="cards")
        comparison.grid_columnconfigure(2, weight=1, uniform="cards")
        comparison.grid_columnconfigure(1, weight=0)
        comparison.grid_rowconfigure(0, weight=1)

        self.cards["left"] = self._make_card(comparison, "left")
        self.cards["left"]["frame"].grid(row=0, column=0, sticky="nsew")
        versus = tk.Frame(comparison, bg=BASE_BG)
        versus.grid(row=0, column=1, padx=16)
        tk.Label(versus, text="VS", font=FONT_VS, fg=MUTED, bg=BASE_BG).pack()
        self.draw_button = ttk.Button(
            versus,
            text="Remis (↓)",
            style="Draw.TButton",
            command=lambda: self._vote("draw"),
        )
        self.draw_button.pack(pady=(12, 0))
        self.cards["right"] = self._make_card(comparison, "right")
        self.cards["right"]["frame"].grid(row=0, column=2, sticky="nsew")

    def _on_header_left_configure(self, event) -> None:
        width = max(80, int(event.width) - 2)
        fitted = fit_title_lines(
            self.playlist_name,
            width,
            self._header_title_font.measure,
            max_lines=1,
            ellipsis="…",
        )
        if fitted != self._header_title_text:
            self._header_title_text = fitted
            self.title_label.configure(text=fitted)

    def _build_controls(self, parent: tk.Frame) -> tk.Frame:
        """Kompaktowy panel sterowania (postep, akcje, komunikaty) pod kartami.

        Wysokosc panelu jest stala: wszystkie komunikaty maja z gory
        zarezerwowane miejsce, wiec ich pojawienie sie nie przesuwa kart ani
        rankingu.
        """
        controls = tk.Frame(
            parent,
            bg=PANEL_BG,
            padx=24,
            pady=10,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
        )

        progress_row = tk.Frame(controls, bg=PANEL_BG)
        progress_row.pack(fill="x")
        tk.Label(
            progress_row,
            textvariable=self.progress_text_var,
            font=FONT_SMALL,
            fg=TEXT,
            bg=PANEL_BG,
            anchor="w",
        ).pack(side="left")
        tk.Label(
            progress_row,
            textvariable=self.percent_var,
            font=FONT_STATUS,
            fg=ACCENT,
            bg=PANEL_BG,
            anchor="e",
        ).pack(side="right")
        tk.Label(
            progress_row,
            textvariable=self.stats_text_var,
            font=FONT_SMALL,
            fg=MUTED,
            bg=PANEL_BG,
            anchor="e",
        ).pack(side="right", padx=(0, 16))

        self.progress_bar = ttk.Progressbar(
            controls,
            variable=self.progress_var,
            maximum=100.0,
            mode="determinate",
            style="Green.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill="x", pady=(4, 8))

        action_row = tk.Frame(controls, bg=PANEL_BG)
        action_row.pack(fill="x")
        self.publish_button = ttk.Button(
            action_row,
            text="Aktualizuj na Spotify",
            style="PublishIdle.TButton",
            command=self._publish,
        )
        self.publish_button.pack(side="left")
        self.reset_button = ttk.Button(
            action_row,
            text="Reset ratingów…",
            style="Reset.TButton",
            command=self._reset_ratings,
        )
        self.reset_button.pack(side="right", padx=(8, 0))
        self.reset_removal_button = ttk.Button(
            action_row,
            text="Reset oznaczeń…",
            style="Reset.TButton",
            command=self._reset_removal_marks,
        )
        self.reset_removal_button.pack(side="right", padx=(8, 0))
        # Status gotowosci: zawsze jedna linia (skracany wielokropkiem).
        ready_notice = FixedLinesLabel(
            action_row,
            variable=self.ready_text_var,
            font=self._status_font,
            max_lines=1,
            bg=PANEL_BG,
            fg=TEXT,
        )
        ready_notice.frame.pack(
            side="left", fill="x", expand=True, padx=(14, 0)
        )
        self.ready_label = ready_notice.label

        # Wspolny, staly obszar komunikatow publikacji/resetu (2 linijki).
        # Obie etykiety istnieja rownoczesnie w tej samej komorce grida;
        # widoczna jest ta, ktora zostala ostatnio ustawiona (lift).
        notice = tk.Frame(controls, bg=PANEL_BG, height=self._notice_height)
        notice.pack_propagate(False)
        notice.pack(fill="x", pady=(4, 0))
        notice.grid_rowconfigure(0, weight=1)
        notice.grid_columnconfigure(0, weight=1)
        publish_notice = FixedLinesLabel(
            notice,
            variable=self.publish_status_var,
            font=self._small_font,
            max_lines=NOTICE_LINES,
            bg=PANEL_BG,
        )
        publish_notice.frame.grid(row=0, column=0, sticky="nsew")
        reset_notice = FixedLinesLabel(
            notice,
            variable=self.reset_status_var,
            font=self._small_font,
            max_lines=NOTICE_LINES,
            bg=PANEL_BG,
        )
        reset_notice.frame.grid(row=0, column=0, sticky="nsew")
        self.publish_status_label = publish_notice.label
        self.reset_status_label = reset_notice.label
        self._notice_frames = {
            "publish": publish_notice.frame,
            "reset": reset_notice.frame,
        }
        self._refresh_notice()

        last_vote_notice = FixedLinesLabel(
            controls,
            variable=self.last_vote_var,
            font=self._small_font,
            max_lines=NOTICE_LINES,
            bg=PANEL_BG,
            fg=TEXT,
            anchor="nw",
        )
        last_vote_notice.frame.pack(fill="x", pady=(2, 0))
        self.last_vote_label = last_vote_notice.label
        return controls

    def _make_ranking_panel(self, parent: tk.Frame) -> tk.Frame:
        panel = tk.Frame(
            parent,
            bg=PANEL_BG,
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
        )
        tk.Label(
            panel,
            text="Ranking ELO",
            font=FONT_STATUS,
            fg=TEXT,
            bg=PANEL_BG,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 6))

        list_frame = tk.Frame(panel, bg=PANEL_BG)
        list_frame.pack(fill="both", expand=True, padx=(8, 4), pady=(0, 8))

        header_canvas = tk.Canvas(
            list_frame,
            bg=PANEL_BG,
            highlightthickness=0,
            bd=0,
            width=RANKING_CANVAS_WIDTH,
            height=RANKING_HEADER_HEIGHT,
        )
        header_canvas.pack(fill="x")
        self.ranking_header_canvas = header_canvas

        canvas = tk.Canvas(
            list_frame,
            bg=PANEL_BG,
            highlightthickness=0,
            bd=0,
            width=RANKING_CANVAS_WIDTH,
            height=200,
            yscrollincrement=RANKING_ROW_HEIGHT,
        )
        scrollbar = ttk.Scrollbar(
            list_frame,
            orient="vertical",
            command=canvas.yview,
            style="Ranking.Vertical.TScrollbar",
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        # Przy zmianie wysokosci panelu scrollregion musi nadazac za oknem.
        canvas.bind(
            "<Configure>", lambda e: self._update_ranking_scrollregion(e.height)
        )
        canvas.bind("<MouseWheel>", self._on_ranking_mousewheel)
        canvas.bind("<Button-4>", lambda _e: self._scroll_ranking(-3))
        canvas.bind("<Button-5>", lambda _e: self._scroll_ranking(3))
        self.ranking_canvas = canvas
        self.ranking_scrollbar = scrollbar
        return panel

    def _update_ranking_scrollregion(self, view_height: Optional[int] = None) -> None:
        """Ustawia scrollregion nie nizszy niz widoczny obszar listy.

        Gdy region jest nizszy niz okno (krotka lista), Tk pozwala przewinac
        widok powyzej pierwszego wiersza i pokazuje puste pole. Region o
        wysokosci co najmniej okna calkiem wylacza wtedy przewijanie.
        """
        canvas = self.ranking_canvas
        if view_height is None:
            view_height = canvas.winfo_height()
        view_height = max(1, int(view_height))
        content = int(self._ranking_content_height)
        canvas.configure(
            scrollregion=(0, 0, RANKING_CANVAS_WIDTH, max(content, view_height))
        )
        if content <= view_height:
            canvas.yview_moveto(0.0)

    def _scroll_ranking(self, units: int) -> str:
        canvas = self.ranking_canvas
        top, bottom = canvas.yview()
        # Na krawedzi (lub gdy lista miesci sie w oknie) nie ma dokad przewijac.
        if (units < 0 and top <= 1e-9) or (units > 0 and bottom >= 1.0 - 1e-9):
            return "break"
        canvas.yview_scroll(units, "units")
        return "break"

    def _on_ranking_mousewheel(self, event) -> str:
        if event.delta:
            return self._scroll_ranking(-3 if event.delta > 0 else 3)
        return "break"

    # -- lewy panel rankingu (F6, tylko odczyt) ----------------------------

    def _mini_placeholder_photo(self) -> ImageTk.PhotoImage:
        if self._mini_placeholder is None:
            image = Image.new(
                "RGB", (RANKING_COVER_SIZE, RANKING_COVER_SIZE), (44, 44, 48)
            )
            draw = ImageDraw.Draw(image)
            color = (130, 130, 138)
            draw.ellipse((3, 8, 8, 13), fill=color)
            draw.rectangle((7, 4, 9, 11), fill=color)
            draw.polygon([(9, 4), (13, 5), (13, 8), (9, 6)], fill=color)
            self._mini_placeholder = ImageTk.PhotoImage(image, master=self.root)
        return self._mini_placeholder

    def _mini_photo_from_path(self, path) -> Optional[ImageTk.PhotoImage]:
        try:
            with Image.open(path) as image:
                fitted = ImageOps.fit(
                    image.convert("RGB"),
                    (RANKING_COVER_SIZE, RANKING_COVER_SIZE),
                    method=Image.Resampling.LANCZOS,
                )
                return ImageTk.PhotoImage(fitted, master=self.root)
        except Exception:
            try:
                Path(path).unlink()
            except OSError:
                pass
            return None

    def _queue_mini_cover(self, url: str) -> None:
        if (
            not url
            or url in self._mini_photos
            or url in self._mini_failed
            or url in self._mini_requested
        ):
            return
        self._mini_requested.add(url)
        self._mini_fetch_queue.put(url)
        if not self._mini_fetching:
            self._mini_fetching = True
            worker = threading.Thread(target=self._mini_cover_worker, daemon=True)
            worker.start()

    def _mini_cover_worker(self) -> None:
        while True:
            try:
                url = self._mini_fetch_queue.get_nowait()
            except queue.Empty:
                break
            path_str = None
            try:
                path = self.cover_cache.fetch_to_cache(url)
                if path is not None:
                    path_str = str(path)
            except Exception:
                path_str = None
            self._mini_result_queue.put((url, path_str))
        self._mini_result_queue.put(("__done__", None))

    def _drain_mini_cover_results(self) -> None:
        while True:
            try:
                url, path_str = self._mini_result_queue.get_nowait()
            except queue.Empty:
                break
            if url == "__done__":
                self._mini_fetching = False
                if not self._mini_fetch_queue.empty():
                    self._mini_fetching = True
                    worker = threading.Thread(
                        target=self._mini_cover_worker, daemon=True
                    )
                    worker.start()
                continue
            self._mini_requested.discard(url)
            if path_str is None:
                self._mini_failed.add(url)
                continue
            photo = self._mini_photo_from_path(path_str)
            if photo is None:
                self._mini_failed.add(url)
                continue
            self._mini_photos[url] = photo
            for item_id in self._ranking_photo_items.get(url, []):
                try:
                    self.ranking_canvas.itemconfigure(item_id, image=photo)
                except tk.TclError:
                    pass

    def _render_ranking(self) -> None:
        canvas = self.ranking_canvas
        try:
            old_view = float(canvas.yview()[0])
        except tk.TclError:
            old_view = 0.0

        rows = self.session.repo.get_ranked_tracks(self.session.playlist_id)
        self._ranking_tracks = rows
        canvas.delete("all")
        self._ranking_photo_items = {}

        presorted = (
            self.session.repo.get_playlist_rating_mode(self.session.playlist_id)
            == "presorted"
        )
        self._render_ranking_headers(presorted)

        if not rows:
            canvas.create_text(
                RANKING_CANVAS_WIDTH // 2,
                26,
                text=RANKING_EMPTY_TEXT,
                font=self._ranking_font,
                fill=MUTED,
                tags=("ranking_empty",),
            )
            self._ranking_content_height = RANKING_ROW_HEIGHT * 2
            self._update_ranking_scrollregion()
            canvas.yview_moveto(0.0)
            return

        current_keys = set()
        if self.session.left is not None:
            current_keys.add(self.session.left.track_key)
        if self.session.right is not None:
            current_keys.add(self.session.right.track_key)
        initial_rating = self.session.elo_config.initial_rating
        start_positions = (
            self.session.repo.get_ranking_start_positions(self.session.playlist_id)
            if presorted
            else {}
        )
        cover_x = (
            RANKING_PRESORTED_COVER_X if presorted else RANKING_DEFAULT_COVER_X
        )
        text_x = RANKING_PRESORTED_TEXT_X if presorted else RANKING_TEXT_X
        text_max_width = (
            RANKING_PRESORTED_TEXT_MAX_WIDTH if presorted else RANKING_TEXT_MAX_WIDTH
        )

        for index, track in enumerate(rows):
            position = index + 1
            y = index * RANKING_ROW_HEIGHT
            center_y = y + RANKING_ROW_HEIGHT // 2
            if track.track_key in current_keys:
                canvas.create_rectangle(
                    0,
                    y,
                    RANKING_CANVAS_WIDTH,
                    y + RANKING_ROW_HEIGHT,
                    fill=RANKING_ROW_BG,
                    outline="",
                    tags=("ranking_current", f"key:{track.track_key}"),
                )

            # Numer porzadkowy jest w obu trybach; strzalka tylko w presorted.
            canvas.create_text(
                RANKING_POSITION_RIGHT_X,
                center_y,
                anchor="e",
                text=format_ranking_position(position),
                font=self._ranking_font,
                fill=TEXT,
                tags=("ranking_position", f"key:{track.track_key}"),
            )
            if presorted:
                arrow, arrow_color = ranking_position_arrow(
                    position, start_positions.get(track.track_key)
                )
                canvas.create_text(
                    RANKING_ARROW_CENTER_X,
                    center_y,
                    anchor="center",
                    text=arrow,
                    font=self._ranking_arrow_font,
                    fill=arrow_color,
                    tags=("ranking_arrow", f"key:{track.track_key}"),
                )

            label = format_ranking_label(track)
            fitted_label = fit_title_lines(
                label,
                text_max_width,
                self._ranking_font.measure,
                max_lines=1,
                ellipsis="…",
            )
            url = None if track.is_local else track.image_url
            if url:
                photo = self._mini_photos.get(url)
                if photo is None:
                    photo = self._mini_placeholder_photo()
                    self._queue_mini_cover(url)
            else:
                photo = self._mini_placeholder_photo()
            image_id = canvas.create_image(
                cover_x,
                center_y,
                anchor="w",
                image=photo,
                tags=("ranking_cover", f"key:{track.track_key}"),
            )
            if url:
                self._ranking_photo_items.setdefault(url, []).append(image_id)

            canvas.create_text(
                text_x,
                center_y,
                anchor="w",
                text=fitted_label,
                font=self._ranking_font,
                fill=TEXT,
                tags=("ranking_label", f"key:{track.track_key}"),
            )
            if track.marked_for_removal:
                canvas.create_line(
                    text_x,
                    center_y,
                    text_x + self._ranking_font.measure(fitted_label),
                    center_y,
                    fill=TEXT,
                    width=1,
                    tags=("ranking_strikethrough", f"key:{track.track_key}"),
                )
            color = ranking_elo_color(
                track,
                initial_rating,
                self._ranking_highlights.get(track.track_key),
            )
            elo_text, games_text = format_ranking_elo_parts(track)
            elo_right_x = (
                RANKING_CANVAS_WIDTH
                - RANKING_PADDING_X
                - self._ranking_elo_font.measure(games_text)
                - self._ranking_elo_font.measure(" ")
            )
            canvas.create_text(
                RANKING_CANVAS_WIDTH - RANKING_PADDING_X,
                center_y,
                anchor="e",
                text=games_text,
                font=self._ranking_elo_font,
                fill=TEXT,
                tags=("ranking_games", f"key:{track.track_key}"),
            )
            canvas.create_text(
                elo_right_x,
                center_y,
                anchor="e",
                text=elo_text,
                font=self._ranking_elo_font,
                fill=color,
                tags=("ranking_elo", f"key:{track.track_key}"),
            )

        self._ranking_content_height = len(rows) * RANKING_ROW_HEIGHT
        self._update_ranking_scrollregion()
        view_height = max(1, int(canvas.winfo_height()))
        region_height = max(self._ranking_content_height, view_height)
        if region_height > view_height:
            max_top = (region_height - view_height) / region_height
            canvas.yview_moveto(max(0.0, min(old_view, max_top)))
        else:
            canvas.yview_moveto(0.0)

    def _render_ranking_headers(self, presorted: bool) -> None:
        canvas = self.ranking_header_canvas
        canvas.delete("all")
        text_x = RANKING_PRESORTED_TEXT_X if presorted else RANKING_TEXT_X
        center_y = RANKING_HEADER_HEIGHT // 2
        canvas.create_text(
            RANKING_POSITION_RIGHT_X,
            center_y,
            anchor="e",
            text="Nr",
            font=self._small_font,
            fill=MUTED,
            tags=("ranking_header", "ranking_position_header"),
        )
        canvas.create_text(
            text_x,
            center_y,
            anchor="w",
            text="Utwór",
            font=self._small_font,
            fill=MUTED,
            tags=("ranking_header", "ranking_track_header"),
        )
        canvas.create_text(
            RANKING_CANVAS_WIDTH - RANKING_PADDING_X,
            center_y,
            anchor="e",
            text="ELO (gry)",
            font=self._small_font,
            fill=MUTED,
            tags=("ranking_header", "ranking_elo_header"),
        )

    def _bind_events(self) -> None:
        if getattr(self, "_manage_window", True):
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind(
            "<Left>", lambda _event: self._run_shortcut(self._vote, "left")
        )
        self.root.bind(
            "<Right>", lambda _event: self._run_shortcut(self._vote, "right")
        )
        self.root.bind(
            "<Down>", lambda _event: self._run_shortcut(self._vote, "draw")
        )
        self.root.bind(
            "<space>", lambda _event: self._run_shortcut(self._pause)
        )
        self.root.bind(
            "<Shift-Left>",
            lambda _event: self._run_shortcut(self._play, "left", 0),
        )
        self.root.bind(
            "<Control-Left>",
            lambda _event: self._run_shortcut(self._play, "left", 60000),
        )
        self.root.bind(
            "<Shift-Right>",
            lambda _event: self._run_shortcut(self._play, "right", 0),
        )
        self.root.bind(
            "<Control-Right>",
            lambda _event: self._run_shortcut(self._play, "right", 60000),
        )

    @staticmethod
    def _run_shortcut(action, *args) -> str:
        action(*args)
        return "break"

    # -- okładki -----------------------------------------------------------

    def _get_placeholder_font(self):
        if self._placeholder_font is None:
            font = None
            for filename in ("segoeuib.ttf", "arialbd.ttf", "arial.ttf"):
                try:
                    font = ImageFont.truetype(filename, 20)
                    break
                except OSError:
                    continue
            if font is None:
                font = ImageFont.load_default()
            self._placeholder_font = font
        return self._placeholder_font

    def _placeholder_photo(self, text: str) -> ImageTk.PhotoImage:
        photo = self._placeholder_photos.get(text)
        if photo is not None:
            return photo

        image = Image.new("RGB", (self.img_size, self.img_size), (36, 36, 40))
        draw = ImageDraw.Draw(image)
        font = self._get_placeholder_font()
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
        except Exception:
            bbox = (0, 0, 0, 0)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = (self.img_size - text_w) / 2 - bbox[0]
        y = (self.img_size - text_h) / 2 - bbox[1]
        draw.text((x, y), text, font=font, fill=(150, 150, 155))

        photo = ImageTk.PhotoImage(image)
        self._placeholder_photos[text] = photo
        return photo

    def _set_image(self, side: str, photo: ImageTk.PhotoImage) -> None:
        self.cards[side]["cover"].configure(image=photo)
        self._card_images[side] = photo

    def _photo_from_path(self, path) -> Optional[ImageTk.PhotoImage]:
        try:
            with Image.open(path) as image:
                rgb = image.convert("RGB")
                fitted = ImageOps.fit(
                    rgb,
                    (self.img_size, self.img_size),
                    method=Image.Resampling.LANCZOS,
                )
                return ImageTk.PhotoImage(fitted)
        except Exception:
            # Uszkodzony plik w cache usuwamy, zeby mozna bylo pobrac ponownie.
            try:
                Path(path).unlink()
            except OSError:
                pass
            return None

    def _load_cover(self, side: str, track) -> None:
        self._cover_generation[side] += 1
        generation = self._cover_generation[side]

        if track is None:
            self._displayed_key[side] = None
            self._set_image(side, self._placeholder_photo("—"))
            return

        self._displayed_key[side] = track.track_key
        if track.is_local:
            self._set_image(side, self._placeholder_photo("PLIK LOKALNY"))
            return
        url = track.image_url
        if not url:
            self._set_image(side, self._placeholder_photo("BRAK OKŁADKI"))
            return

        cached = self.cover_cache.get_cached(url)
        if cached is not None:
            photo = self._photo_from_path(cached)
            if photo is not None:
                self._set_image(side, photo)
                return

        self._set_image(side, self._placeholder_photo("ŁADOWANIE..."))
        worker = threading.Thread(
            target=self._cover_worker,
            args=(side, generation, track.track_key, url),
            daemon=True,
        )
        worker.start()

    def _cover_worker(self, side: str, generation: int, track_key: str, url: str) -> None:
        path_str = None
        try:
            path = self.cover_cache.fetch_to_cache(url)
            if path is not None:
                path_str = str(path)
        except Exception:
            path_str = None
        self._cover_queue.put((side, generation, track_key, path_str))

    def _poll_queues(self) -> None:
        if self._shutdown:
            return
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return

        while True:
            try:
                side, generation, track_key, path_str = self._cover_queue.get_nowait()
            except queue.Empty:
                break
            if generation != self._cover_generation.get(side):
                continue
            if track_key != self._displayed_key.get(side):
                continue
            if path_str is None:
                self._set_image(side, self._placeholder_photo("BRAK OKŁADKI"))
                continue
            photo = self._photo_from_path(path_str)
            if photo is None:
                self._set_image(side, self._placeholder_photo("BRAK OKŁADKI"))
            else:
                self._set_image(side, photo)

        self._drain_mini_cover_results()
        self._drain_playback_results()
        self._drain_publish_results()

        try:
            self._poll_job = self.root.after(100, self._poll_queues)
        except tk.TclError:
            self._poll_job = None

    # -- playback ----------------------------------------------------------

    def _fit_one_line(self, text: str, max_px: int) -> str:
        """Skraca tekst do jednej linii o szerokosci <= max_px (koniec: `…`)."""
        return fit_title_lines(
            text,
            max_px,
            self._small_font.measure,
            max_lines=1,
            ellipsis="…",
        )

    def _set_playback_status(self, text: str, color: str = MUTED) -> None:
        # Status jest zawsze jedna linia, wiec naglowek (i reszta layoutu) nie skacze.
        self.playback_status_var.set(self._fit_one_line(text, PLAYBACK_STATUS_MAX_PX))
        self.playback_status_label.configure(fg=color)

    def _play(self, side: str, position_ms: int) -> None:
        if self._publishing:
            return
        if self.playback is None:
            self._set_playback_status("Odtwarzanie jest niedostępne.", WARN)
            return
        if self._playback_pending > 0:
            return
        track = self.session.left if side == "left" else self.session.right
        if track is None:
            return
        if position_ms >= 60000 and 0 < track.duration_ms < 75000:
            return
        if track.is_local or not track.uri:
            self._set_playback_status(
                "Pliki lokalne nie mogą być odtwarzane przez Spotify.", WARN
            )
            return

        self._playback_pending += 1
        # Optymistycznie: jesli play sie uda, auto-pauza po glosie zadziala.
        self._playback_active = True
        self._set_playback_status("Łączenie ze Spotify…", MUTED)
        worker = threading.Thread(
            target=self._play_worker,
            args=(track.name, track.uri, int(position_ms)),
            daemon=True,
        )
        worker.start()

    def _load_auto_pause_preference(self) -> bool:
        value = self.session.repo.get_setting("auto_pause_after_vote", "1")
        return value != "0"

    def _save_auto_pause_preference(self) -> None:
        value = "1" if self.auto_pause_var.get() else "0"
        self.session.repo.set_setting("auto_pause_after_vote", value)

    def _load_auto_open_preference(self) -> bool:
        return self.session.repo.get_auto_open_playlist_id() == self.session.playlist_id

    def _save_auto_open_preference(self) -> None:
        playlist_id = self.session.playlist_id
        if self.auto_open_var.get():
            self.session.repo.set_auto_open_playlist_id(playlist_id)
        elif self.session.repo.get_auto_open_playlist_id() == playlist_id:
            self.session.repo.set_auto_open_playlist_id(None)

    def _request_back(self) -> None:
        if self._publishing:
            self._set_publish_status(
                "Publikowanie w toku — poczekaj na zakończenie, zanim wrócisz do wyboru playlist.",
                WARN,
            )
            return
        if self._on_back_callback is not None:
            self._on_back_callback()

    def shutdown(self) -> None:
        """Zatrzymuje petle UI tej instancji i usuwa jej widgety (F11)."""
        self._shutdown = True
        if self._poll_job is not None:
            try:
                self.root.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None
        for sequence in (
            "<Left>",
            "<Right>",
            "<Down>",
            "<space>",
            "<Shift-Left>",
            "<Control-Left>",
            "<Shift-Right>",
            "<Control-Right>",
        ):
            try:
                self.root.unbind(sequence)
            except tk.TclError:
                pass
        try:
            self.container.destroy()
        except tk.TclError:
            pass

    def _play_worker(self, name: str, uri: str, position_ms: int) -> None:
        try:
            self.playback.play(uri, position_ms=position_ms)
            self._playback_queue.put(("playing", name, position_ms))
        except PlaybackError as exc:
            self._playback_queue.put(("play_error", exc.message))
        except Exception as exc:
            self._playback_queue.put(
                ("play_error", f"Nie udało się odtworzyć utworu: {exc}")
            )

    def _pause(self) -> None:
        if self._publishing:
            return
        if self.playback is None or self._playback_pending > 0:
            return
        self._request_pause(silent=False)

    def _request_pause(self, silent: bool) -> None:
        if self.playback is None:
            return
        self._playback_pending += 1
        self._playback_active = False
        if not silent:
            self._set_playback_status("Zatrzymywanie…", MUTED)
        worker = threading.Thread(
            target=self._pause_worker, args=(silent,), daemon=True
        )
        worker.start()

    def _pause_worker(self, silent: bool) -> None:
        try:
            self.playback.pause()
            self._playback_queue.put(("auto_paused" if silent else "paused",))
        except PlaybackError as exc:
            self._playback_queue.put(
                ("auto_pause_error" if silent else "pause_error", exc.message)
            )
        except Exception as exc:
            self._playback_queue.put(
                (
                    "auto_pause_error" if silent else "pause_error",
                    f"Nie udało się zatrzymać odtwarzania: {exc}",
                )
            )

    def _drain_playback_results(self) -> None:
        while True:
            try:
                event = self._playback_queue.get_nowait()
            except queue.Empty:
                break
            self._playback_pending = max(0, self._playback_pending - 1)
            kind = event[0]
            if kind == "playing":
                _, name, position_ms = event
                self._playback_active = True
                total_seconds = max(0, int(position_ms)) // 1000
                position = f"{total_seconds // 60}:{total_seconds % 60:02d}"
                prefix, suffix = "▶ Gra: ", f" (od {position})"
                # Skracamy sam tytul (nie koniec komunikatu), zeby "(od m:ss)"
                # zawsze zostalo widoczne; zapas na kerning przy laczeniu tekstow.
                measure = self._small_font.measure
                name_budget = (
                    PLAYBACK_STATUS_MAX_PX
                    - measure(prefix)
                    - measure(suffix)
                    - 8
                )
                short_name = (
                    self._fit_one_line(name, name_budget) if name_budget > 0 else name
                )
                self._set_playback_status(f"{prefix}{short_name}{suffix}", ACCENT)
            elif kind == "play_error":
                self._playback_active = False
                self._set_playback_status(f"⚠ {event[1]}", WARN)
            elif kind == "paused":
                self._playback_active = False
                self._set_playback_status("⏸ Zatrzymano", MUTED)
            elif kind == "auto_paused":
                self._playback_active = False
                self._set_playback_status("⏸ Zatrzymano po wyborze", MUTED)
            elif kind == "pause_error":
                self._set_playback_status(f"⚠ {event[1]}", WARN)
            elif kind == "auto_pause_error":
                # Auto-pauza nie moze blokowac ani zasmiecac przeplywu glosowania.
                pass

    # -- publikacja --------------------------------------------------------

    def _set_publish_status(self, text: str, color: str = MUTED) -> None:
        self.publish_status_var.set(text)
        self.publish_status_label.configure(fg=color)
        if text:
            self._notice_source = "publish"
        elif self._notice_source == "publish":
            self._notice_source = "reset" if self.reset_status_var.get() else None
        self._refresh_notice()

    def _set_reset_status(self, text: str, color: str = MUTED) -> None:
        self.reset_status_var.set(text)
        self.reset_status_label.configure(fg=color)
        if text:
            self._notice_source = "reset"
        elif self._notice_source == "reset":
            self._notice_source = "publish" if self.publish_status_var.get() else None
        self._refresh_notice()

    def _refresh_notice(self) -> None:
        """Pokazuje w wspolnym obszarze komunikat publikacji albo resetu."""
        source = self._notice_source
        if source not in ("publish", "reset"):
            source = "publish"
        self._notice_frames[source].lift()

    # -- reset ratingow (F5.5) ---------------------------------------------

    def _reset_ratings(self) -> None:
        if self._publishing:
            return
        presorted = (
            self.session.repo.get_playlist_rating_mode(self.session.playlist_id)
            == "presorted"
        )
        reset_rule = (
            "• Wszystkie aktywne utwory dostaną ratingi wg kolejności startowej "
            "playlisty (seed pozycyjny F9) i 0 gier.\n"
            if presorted
            else (
                "• Wszystkie aktywne utwory dostaną "
                f"{format_elo(self.session.elo_config.initial_rating)} ELO i 0 gier.\n"
            )
        )
        confirmed = messagebox.askokcancel(
            "Reset ratingów",
            "Zresetować wszystkie ratingi i historię porównań tej playlisty?\n\n"
            f"{reset_rule}"
            "• Historia porównań zostanie usunięta (nie da się jej cofnąć).\n"
            "• Przed resetem automatycznie powstanie kopia bazy w data/backups/.\n"
            "• Kolejność playlisty na Spotify pozostanie bez zmian.\n\n"
            "Kontynuować?",
            icon="warning",
            default=messagebox.CANCEL,
            parent=self.root,
        )
        if not confirmed:
            return
        try:
            result = self.session.restart(backup_dir=self.backup_dir)
        except Exception as exc:
            self._set_reset_status(
                f"⚠ Nie udało się zresetować ratingów: {exc}", WARN
            )
            return

        if self.auto_pause_var.get() and self._playback_active:
            self._request_pause(silent=True)
        self._publish_waiting_for_vote = False
        self._ranking_highlights = {}
        self.last_vote_var.set("")
        self._render_pair(self.session.left, self.session.right)
        self._render_ranking()
        self._update_controls()
        self._set_publish_status("", MUTED)
        self._set_reset_status(
            format_reset_success(
                result.track_count,
                self.session.elo_config.initial_rating,
                result.backup_path,
                rating_mode=result.rating_mode,
            ),
            ACCENT,
        )

    def _reset_removal_marks(self) -> None:
        if self._publishing:
            return
        confirmed = messagebox.askokcancel(
            "Reset oznaczeń",
            "Wyczyścić wszystkie oznaczenia do usunięcia tej playlisty?\n\n"
            "• Ratingi i historia porównań pozostaną bez zmian.\n"
            "• Zmianę można cofnąć, ponownie oznaczając utwory.\n\n"
            "Kontynuować?",
            icon="warning",
            default=messagebox.CANCEL,
            parent=self.root,
        )
        if not confirmed:
            return
        try:
            cleared_count = self.session.repo.reset_removal_marks(
                self.session.playlist_id
            )
        except Exception as exc:
            self._set_reset_status(
                f"⚠ Nie udało się zresetować oznaczeń: {exc}", WARN
            )
            return

        self.session.refresh_current_pair()
        self._render_pair(self.session.left, self.session.right)
        self._render_ranking()
        self._set_reset_status(
            f"Wyczyszczono oznaczenia do usunięcia: {cleared_count} utworów.",
            ACCENT,
        )

    def _update_publish_button(self) -> None:
        if self.publisher is None:
            self.publish_button.configure(state="disabled", style="PublishIdle.TButton")
            return
        if self._publishing:
            return
        style = (
            "Publish.TButton"
            if self.session.progress.ready
            else "PublishIdle.TButton"
        )
        state = "disabled" if self._publish_waiting_for_vote else "normal"
        self.publish_button.configure(
            state=state,
            style=style,
            text="Aktualizuj na Spotify",
        )

    def _set_controls_locked(self, locked: bool) -> None:
        self._publishing = locked
        for side in ("left", "right"):
            track = self.session.left if side == "left" else self.session.right
            card = self.cards[side]
            card["remove_checkbox"].configure(
                state="normal" if (not locked and track is not None) else "disabled"
            )
            card["button"].configure(
                state="normal" if (not locked and track is not None) else "disabled"
            )
            playable = (
                not locked
                and self.playback is not None
                and track is not None
                and not track.is_local
                and bool(track.uri)
            )
            card["play0"].configure(state="normal" if playable else "disabled")
            can_seek_1m = (
                playable
                and track is not None
                and (track.duration_ms <= 0 or track.duration_ms >= 75000)
            )
            card["play1"].configure(state="normal" if can_seek_1m else "disabled")
        self.pause_button.configure(state="disabled" if locked else "normal")
        self.reset_button.configure(state="disabled" if locked else "normal")
        self.reset_removal_button.configure(
            state="disabled" if locked else "normal"
        )
        has_pair = self.session.left is not None and self.session.right is not None
        self.draw_button.configure(
            state="normal" if (not locked and has_pair) else "disabled"
        )
        if locked:
            self.publish_button.configure(state="disabled")
        else:
            self._update_publish_button()

    def _publish(self) -> None:
        if (
            self.publisher is None
            or self._publishing
            or self._publish_waiting_for_vote
        ):
            return
        if self.session.progress.active_count == 0:
            self._set_publish_status(
                "Playlista jest pusta — nie ma czego sortować.", WARN
            )
            return

        self._publish_local_marked_count = sum(
            1
            for track in self.session.repo.get_active_tracks(self.session.playlist_id)
            if track.marked_for_removal
            and is_local_file_track(track.is_local, track.uri, track.artists)
        )

        if self._playback_active:
            self._request_pause(silent=True)
        self._set_controls_locked(True)
        self._set_publish_status("Publikowanie: łączenie ze Spotify…", MUTED)
        self.publish_button.configure(text="Publikowanie…")
        worker = threading.Thread(target=self._publish_worker, daemon=True)
        worker.start()

    def _publish_worker(self) -> None:
        def on_progress(done: int, total: int) -> None:
            self._publish_queue.put(("progress", done, total))

        try:
            result = self.publisher.publish(progress_callback=on_progress)
            self._publish_queue.put(("done", result))
        except PublishError as exc:
            self._publish_queue.put(("error", exc.message))
        except Exception as exc:
            self._publish_queue.put(
                ("error", f"Nie udało się opublikować kolejności: {exc}")
            )

    def _drain_publish_results(self) -> None:
        while True:
            try:
                event = self._publish_queue.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "progress":
                _, done, total = event
                if total > 0:
                    self._set_publish_status(
                        f"Publikowanie: przesunięto {done}/{total} pozycji…", MUTED
                    )
                    self.publish_button.configure(
                        text=f"Publikowanie… {done}/{total}"
                    )
                else:
                    self._set_publish_status(
                        "Publikowanie: kolejność już aktualna — weryfikuję…", MUTED
                    )
                    self.publish_button.configure(text="Publikowanie…")
            elif kind == "done":
                self._finish_publish(result=event[1], error_message=None)
            elif kind == "error":
                self._finish_publish(result=None, error_message=event[1])

    def _finish_publish(
        self,
        result: Optional[PublishResult],
        error_message: Optional[str],
    ) -> None:
        if error_message is None:
            # Po udanej publikacji przycisk zostaje zablokowany do nastepnego glosu.
            self._publish_waiting_for_vote = True
        self._set_controls_locked(False)
        self.session.reload()
        self._render_pair(self.session.left, self.session.right)
        self._render_ranking()
        self._update_controls()

        if error_message is not None:
            self._set_publish_status(f"Błąd publikacji: {error_message}", WARN)
            local_marked_count = getattr(self, "_publish_local_marked_count", 0)
            if local_marked_count:
                self._show_unremovable_warning(local_marked_count)
            self._publish_local_marked_count = 0
            return
        if result is None:
            return
        if result.verified:
            summary = (
                f"Zaktualizowano kolejność: {result.total_items} pozycji, "
                f"{result.operations} przesunięć"
            )
            if result.removed_count:
                summary += (
                    f", usunięto {result.removed_count} oznaczonych wystąpień"
                )
            summary += "."
            notes = []
            changes = describe_sync_changes(result.sync)
            if changes:
                notes.append(
                    f"przed publikacją wykryto zmiany playlisty ({changes}) — "
                    "nowe utwory dostały "
                    f"{format_elo(self.session.elo_config.initial_rating)} ELO, "
                    "a kolejność przeliczono"
                )
            during = describe_sync_changes(result.readback_sync)
            if during:
                notes.append(
                    f"w trakcie publikacji playlista zmieniła się na Spotify ({during}) — "
                    "lokalny stan zsynchronizowano z odczytanym"
                )
            text = f"✓ {summary}"
            if notes:
                text += " " + " • ".join(notes) + "."
            self._set_publish_status(text, ACCENT)
        else:
            if result.first_mismatch_index is not None:
                index = result.first_mismatch_index
                expected = (
                    f"„{result.expected_title}”" if result.expected_title else "—"
                )
                actual = f"„{result.actual_title}”" if result.actual_title else "—"
                where = (
                    f"pierwsza różnica na pozycji {index + 1}: "
                    f"oczekiwano {expected}, jest {actual}"
                )
            else:
                where = "liczba pozycji różni się od oczekiwanej"
            summary = (
                f"Kolejność na Spotify nie zgadza się z oczekiwaną ({where}). "
                "Playlista mogła zostać zmieniona w trakcie publikacji. "
                "Lokalny stan zsynchronizowano z odczytem — spróbuj ponownie."
            )
            during = describe_sync_changes(result.readback_sync)
            extra = f" Wykryte zmiany playlisty: {during}." if during else ""
            self._set_publish_status(f"⚠ {summary}{extra}", WARN)
        unremovable_count = max(
            result.unremovable_count,
            getattr(self, "_publish_local_marked_count", 0),
        )
        self._publish_local_marked_count = 0
        if unremovable_count:
            self._show_unremovable_warning(unremovable_count)

    def _show_unremovable_warning(self, count: int) -> None:
        messagebox.showwarning(
            "Niektórych pozycji nie usunięto",
            f"{count} oznaczonych plików lokalnych lub pozycji bez Spotify track ID "
            "nie można usunąć ze Spotify. Pozostały na playliście i nadal są oznaczone.",
            parent=self.root,
        )

    # -- renderowanie i glosy ---------------------------------------------

    def _fit_title(self, title: str) -> str:
        return fit_title_lines(
            title,
            TITLE_WRAP_PX,
            self._title_font.measure,
            max_lines=TITLE_MAX_LINES,
            ellipsis=TITLE_ELLIPSIS,
        )

    def _render_pair(self, left, right) -> None:
        self._render_card("left", left)
        self._render_card("right", right)

    def _render_card(self, side: str, track) -> None:
        card = self.cards[side]
        arrow = "◀" if side == "left" else "▶"
        key_hint = "←" if side == "left" else "→"

        if track is None:
            card["title"].configure(text="—")
            card["artist"].configure(text="")
            card["meta"].configure(text="")
            card["remove_var"].set(False)
            card["remove_checkbox"].configure(state="disabled")
            card["button"].configure(
                text=f"{arrow}  Wybieram ({key_hint})", state="disabled"
            )
            card["play0"].configure(state="disabled")
            card["play1"].configure(state="disabled")
            self._load_cover(side, None)
            return

        card["remove_var"].set(bool(track.marked_for_removal))
        card["remove_checkbox"].configure(state="normal")
        card["title"].configure(text=self._fit_title(sanitize_title(track.name)))
        card["artist"].configure(text=first_artist(track.artists))
        meta = format_duration(track.duration_ms)
        if track.is_local:
            meta = "PLIK LOKALNY" + (f" • {meta}" if track.duration_ms else "")
        card["meta"].configure(text=meta)
        card["button"].configure(
            text=f"{arrow}  Wybieram ({key_hint})", state="normal"
        )
        playable = (
            self.playback is not None
            and not track.is_local
            and bool(track.uri)
        )
        card["play0"].configure(state="normal" if playable else "disabled")
        can_seek_1m = track.duration_ms <= 0 or track.duration_ms >= 75000
        card["play1"].configure(
            state="normal" if (playable and can_seek_1m) else "disabled"
        )
        self._load_cover(side, track)

    def _on_matchmaking_selected(self, _event=None) -> None:
        if self._publishing:
            current_method = get_matchmaking_method(
                self.session.matchmaking_method
            )
            self.matchmaking_var.set(current_method.label)
            return
        method_key = self._matchmaking_label_to_key.get(self.matchmaking_var.get())
        if method_key is None:
            return
        if not self.session.set_matchmaking_method(method_key):
            return
        self._render_pair(self.session.left, self.session.right)
        self._render_ranking()

    def _vote(self, side: str) -> None:
        if self._publishing:
            return
        if self.session.left is None or self.session.right is None:
            return
        left_track, right_track = self.session.left, self.session.right
        now = time.monotonic()
        if now - self._last_vote_ts < 0.15:
            return
        self._last_vote_ts = now

        try:
            result = self.session.record_vote(
                side,
                removal_marks={
                    self.session.left.track_key: bool(
                        self.cards["left"]["remove_var"].get()
                    ),
                    self.session.right.track_key: bool(
                        self.cards["right"]["remove_var"].get()
                    ),
                },
            )
        except Exception as exc:
            messagebox.showerror(
                "Błąd zapisu",
                f"Nie udało się zapisać wyboru:\n{exc}",
                parent=self.root,
            )
            return

        if self.auto_pause_var.get() and self._playback_active:
            self._request_pause(silent=True)
        self._publish_waiting_for_vote = False
        if self.reset_status_var.get():
            # Powiadomienie o resecie znika po nastepnym udanym porownaniu.
            self._set_reset_status("", MUTED)
        if result.is_draw:
            self._ranking_highlights = {
                left_track.track_key: WARN,
                right_track.track_key: WARN,
            }
            self.last_vote_var.set(
                f"Ostatnie porównanie: remis — {left_track.name} • {right_track.name}"
            )
        else:
            self._ranking_highlights = {
                result.winner_key: ACCENT,
                result.loser_key: LOSS,
            }
            self.last_vote_var.set(
                f"Ostatni wybór: wygrywa {result.winner_name}  "
                f"({format_elo(result.winner_rating_before)} → "
                f"{format_elo(result.winner_rating_after)} ELO)"
                f"  •  przegrywa {result.loser_name}  "
                f"({format_elo(result.loser_rating_before)} → "
                f"{format_elo(result.loser_rating_after)} ELO)"
            )
        self._render_pair(result.left, result.right)
        self._render_ranking()
        self._update_controls()

    def _update_controls(self) -> None:
        progress = self.session.progress
        min_games = self.session.elo_config.min_games
        percent = max(0.0, min(100.0, float(progress.percent)))

        self.progress_var.set(percent)
        self.percent_var.set(f"{percent:.0f}%")
        self.progress_text_var.set(
            f"Postęp: utwory z min. {min_games} grami: "
            f"{progress.ready_count}/{progress.active_count} • "
            f"min. gier: {progress.games_floor}"
        )

        if progress.active_count < 2:
            self.ready_text_var.set(
                "Za mało utworów do porównania (potrzebne co najmniej 2)."
            )
            self.ready_label.configure(fg=WARN)
        elif progress.ready:
            self.ready_text_var.set(
                "✓ Gotowe do sortowania! Możesz porównywać dalej, "
                "aby doprecyzować wyniki."
            )
            self.ready_label.configure(fg=ACCENT)
        else:
            self.ready_text_var.set(
                "Zbieranie porównań — wybierz utwór, który bardziej Ci się podoba."
            )
            self.ready_label.configure(fg=TEXT)

        self.stats_text_var.set(
            f"Porównania: {progress.votes} • aktywne utwory: {progress.active_count}"
            f" • pliki lokalne: {progress.local_count}"
        )
        has_pair = self.session.left is not None and self.session.right is not None
        self.draw_button.configure(
            state="normal" if (not self._publishing and has_pair) else "disabled"
        )
        self.header_stats_var.set(
            f"ID playlisty: {self.session.playlist_id} • "
            f"{progress.active_count} aktywnych utworów • "
            f"pliki lokalne: {progress.local_count} • "
            f"{progress.votes} porównań"
        )
        self._update_publish_button()

    def _on_close(self) -> None:
        if self._publishing:
            self._set_publish_status(
                "Publikowanie w toku — poczekaj na zakończenie, zanim zamkniesz okno.",
                WARN,
            )
            return
        self.root.destroy()