"""Widok wyboru playlisty (F11) oraz ekran ladowania (F12 - wersja podstawowa)."""

import queue
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk
from typing import Callable, Dict, List, Optional

from PIL import Image, ImageDraw, ImageOps, ImageTk

from covers import CoverCache
from models import PlaylistSummary
from ui.copyable_text import CopyableText
from ui.language_toggle import LanguageToggle
from ui.sort_view import (
    ACCENT,
    ACCENT_ACTIVE,
    ACCENT_PRESSED,
    BASE_BG,
    CARD_BG,
    CARD_BORDER,
    FONT_META,
    FONT_SMALL,
    FONT_SUBTITLE,
    FONT_TITLE,
    MUTED,
    TEXT,
    WARN,
    fit_title_lines,
)
from ui.translations import normalize_language, tr

COVER_SIZE = 64
GRID_COLUMNS = 3
GRID_PAD = 8
NAME_FONT = ("Segoe UI", 11, "bold")


def format_track_count(count: Optional[int], language: str = "pl") -> str:
    """Format the number of playlist tracks in the selected language."""
    language = normalize_language(language)
    if count is None:
        return tr("playlist.count_unknown", language)
    value = int(count)
    if value == 1:
        key = "playlist.count_one"
    elif language == "pl" and value % 10 in (2, 3, 4) and value % 100 not in (12, 13, 14):
        key = "playlist.count_few"
    else:
        key = "playlist.count_many"
    return tr(key, language, count=value)


def format_playlist_meta(summary: PlaylistSummary, language: str = "pl") -> str:
    count_text = format_track_count(summary.track_count, language)
    if summary.owner:
        return f"{count_text} • {summary.owner}"
    return count_text


def format_playlist_list_progress(
    loaded: int, total: Optional[int], language: str = "pl"
) -> str:
    """Tekst postępu ładowania listy playlist (F12)."""
    if total is None:
        return tr("loading.list_progress_unknown", language, loaded=loaded)
    return tr("loading.list_progress", language, loaded=loaded, total=total)


def format_playlist_items_progress(
    loaded: int, total: Optional[int], language: str = "pl"
) -> str:
    """Tekst postępu ładowania utworów wybranej playlisty (F12)."""
    if total is None:
        return tr("loading.track_progress_unknown", language, loaded=loaded)
    return tr("loading.track_progress", language, loaded=loaded, total=total)


def format_playlist_loading_title(
    name: Optional[str],
    measure: Optional[Callable[[str], int]] = None,
    max_width: int = 780,
    language: str = "pl",
) -> str:
    """Tytuł ekranu ładowania playlisty z opcjonalnym skróceniem nazwy."""
    base = (
        tr("loading.playlist_title", language, name=name)
        if name
        else tr("loading.playlist_title_empty", language)
    )
    if measure is None:
        return base
    return fit_title_lines(base, max_width, measure, max_lines=1, ellipsis="…")


def configure_chooser_styles(root) -> None:
    """Style ttk potrzebne w widoku wyboru playlisty i na ekranie ladowania."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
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
        "Loading.Horizontal.TProgressbar",
        troughcolor="#2a2a2a",
        background=ACCENT,
        bordercolor="#2a2a2a",
        lightcolor=ACCENT,
        darkcolor=ACCENT,
        thickness=8,
    )


class PlaylistChooser(tk.Frame):
    """Przewijana siatka 3 kolumn z kartami playlist i wspolnym checkboxem F9."""

    def __init__(
        self,
        parent,
        playlists: List[PlaylistSummary],
        last_playlist_id: Optional[str],
        cover_cache: Optional[CoverCache],
        on_select: Callable[[str, bool], None],
        on_refresh: Optional[Callable[[], None]] = None,
        image_cache: Optional[Dict[str, ImageTk.PhotoImage]] = None,
        notice: Optional[str] = None,
        presorted: bool = False,
        on_presorted_change: Optional[Callable[[bool], None]] = None,
        language: str = "en",
        on_language_change: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(parent, bg=BASE_BG)
        configure_chooser_styles(self.winfo_toplevel())
        self.playlists = list(playlists)
        self.last_playlist_id = last_playlist_id
        self.cover_cache = cover_cache
        self._on_select = on_select
        self._on_refresh = on_refresh
        self._on_presorted_change = on_presorted_change
        self.language = normalize_language(language)
        self._on_language_change = on_language_change
        self._images: Dict[str, ImageTk.PhotoImage] = (
            image_cache if image_cache is not None else {}
        )
        self.cards: Dict[str, dict] = {}
        self._cover_labels: Dict[str, List[tk.Label]] = {}
        self._cover_queue: "queue.Queue" = queue.Queue()
        self._cover_results: "queue.Queue" = queue.Queue()
        self._cover_fetching = False
        self._requested_urls = set()
        self._failed_urls = set()
        self._poll_job: Optional[str] = None
        self._name_wrap_px = -1
        self._placeholder = self._make_placeholder()
        self.presorted_var = tk.BooleanVar(master=self, value=bool(presorted))
        self._name_font = tkfont.Font(
            root=self.winfo_toplevel(), font=NAME_FONT
        )
        self._meta_font = tkfont.Font(
            root=self.winfo_toplevel(), font=FONT_META
        )

        self._build(notice)
        self._start_cover_poll()

    # -- budowa widoku -----------------------------------------------------

    def _build(self, notice: Optional[str]) -> None:
        header = tk.Frame(self, bg=BASE_BG)
        header.pack(side="top", fill="x", padx=28, pady=(18, 6))
        left = tk.Frame(header, bg=BASE_BG)
        left.pack(side="left", fill="x", expand=True)
        self.heading_label = tk.Label(
            left,
            text=tr("chooser.heading", self.language),
            font=FONT_TITLE,
            fg=TEXT,
            bg=BASE_BG,
            anchor="w",
        )
        self.heading_label.pack(side="top", anchor="w")
        self.subtitle_label = tk.Label(
            left,
            text=tr("chooser.subtitle", self.language),
            font=FONT_SUBTITLE,
            fg=MUTED,
            bg=BASE_BG,
            anchor="w",
        )
        self.subtitle_label.pack(side="top", anchor="w", pady=(2, 0))
        if self._on_refresh is not None:
            self.refresh_button = ttk.Button(
                header,
                text=tr("chooser.refresh", self.language),
                style="Back.TButton",
                command=self._on_refresh,
            )
            self.refresh_button.pack(side="right", anchor="ne")
        self.language_toggle = LanguageToggle(
            header, self.language, self._language_selected
        )
        self.language_toggle.pack(side="right", anchor="ne", padx=(0, 8))

        options = tk.Frame(self, bg=BASE_BG)
        options.pack(side="top", fill="x", padx=28, pady=(6, 4))
        self.presorted_checkbox = tk.Checkbutton(
            options,
            text=tr("chooser.presorted", self.language),
            variable=self.presorted_var,
            command=self._on_presorted_toggled,
            font=("Segoe UI", 10, "bold"),
            fg=TEXT,
            bg=BASE_BG,
            activeforeground=TEXT,
            activebackground=BASE_BG,
            selectcolor="#2b2b2b",
            highlightthickness=0,
            bd=0,
            padx=0,
        )
        self.presorted_checkbox.pack(side="left")
        self.presorted_hint = tk.Label(
            options,
            text=tr("chooser.presorted_hint", self.language),
            font=FONT_META,
            fg=MUTED,
            bg=BASE_BG,
            anchor="w",
        )
        self.presorted_hint.pack(side="left", padx=(8, 0))

        if notice:
            self.notice_label = tk.Label(
                self,
                text=notice,
                font=FONT_SMALL,
                fg=WARN,
                bg=BASE_BG,
                anchor="w",
                justify="left",
                wraplength=1200,
            )
            self.notice_label.pack(side="top", fill="x", padx=28, pady=(2, 0))

        body = tk.Frame(self, bg=BASE_BG)
        body.pack(side="top", fill="both", expand=True, padx=20, pady=(4, 16))
        self.canvas = tk.Canvas(
            body,
            bg=BASE_BG,
            highlightthickness=0,
            bd=0,
        )
        self.scrollbar = ttk.Scrollbar(
            body, orient="vertical", command=self.canvas.yview
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.grid_frame = tk.Frame(self.canvas, bg=BASE_BG)
        for column in range(GRID_COLUMNS):
            self.grid_frame.grid_columnconfigure(
                column, weight=1, uniform="playlist_cards"
            )
        self._window_id = self.canvas.create_window(
            (0, 0), window=self.grid_frame, anchor="nw"
        )
        self.grid_frame.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self._bind_wheel(self.canvas)

        if not self.playlists:
            self.empty_label = tk.Label(
                self.grid_frame,
                text=tr("chooser.empty", self.language),
                font=FONT_SUBTITLE,
                fg=MUTED,
                bg=BASE_BG,
            )
            self.empty_label.grid(row=0, column=0, columnspan=GRID_COLUMNS, pady=48)
        else:
            for index, summary in enumerate(self.playlists):
                self._make_card(summary, index)

        self._wrap_names(1200)
        self.after_idle(self._update_scrollregion)

    def _make_card(self, summary: PlaylistSummary, index: int) -> None:
        highlighted = summary.playlist_id == self.last_playlist_id
        border = ACCENT if highlighted else CARD_BORDER
        frame = tk.Frame(
            self.grid_frame,
            bg=CARD_BG,
            highlightbackground=border,
            highlightcolor=border,
            highlightthickness=2,
            bd=0,
            padx=12,
            pady=10,
        )
        row, column = divmod(index, GRID_COLUMNS)
        frame.grid(
            row=row,
            column=column,
            sticky="nsew",
            padx=GRID_PAD,
            pady=GRID_PAD,
        )
        frame.grid_columnconfigure(1, weight=1)

        cover = tk.Label(frame, bg=CARD_BG, bd=0)
        cover.grid(row=0, column=0, rowspan=2, sticky="w", padx=(0, 12))
        self._attach_cover(cover, summary.image_url)

        name = CopyableText(
            frame,
            text="",
            font=self._name_font,
            fg=TEXT,
            bg=CARD_BG,
            height=2,
            width=28,
            wrap="word",
            justify="left",
            takefocus=1,
        )
        name.grid(row=0, column=1, sticky="new")

        meta = tk.Label(
            frame,
            text=format_playlist_meta(summary, self.language),
            font=FONT_META,
            fg=MUTED,
            bg=CARD_BG,
            anchor="w",
            justify="left",
        )
        meta.grid(row=1, column=1, sticky="w", pady=(2, 0))

        button = ttk.Button(
            frame,
            text=tr("chooser.select", self.language),
            style="Choose.TButton",
            command=lambda pid=summary.playlist_id: self._select(pid),
        )
        button.grid(row=0, column=2, rowspan=2, padx=(12, 0))

        self.cards[summary.playlist_id] = {
            "frame": frame,
            "cover": cover,
            "name": name,
            "meta": meta,
            "button": button,
            "raw_name": summary.name or summary.playlist_id,
            "raw_meta": format_playlist_meta(summary, self.language),
            "summary": summary,
        }
        for widget in (frame, cover, name, meta):
            self._bind_wheel(widget)

    def _on_presorted_toggled(self) -> None:
        if self._on_presorted_change is not None:
            self._on_presorted_change(bool(self.presorted_var.get()))

    def _select(self, playlist_id: str) -> None:
        self._on_select(playlist_id, bool(self.presorted_var.get()))

    def update_highlight(self, playlist_id: Optional[str]) -> None:
        self.last_playlist_id = playlist_id
        for pid, card in self.cards.items():
            border = ACCENT if pid == playlist_id else CARD_BORDER
            card["frame"].configure(highlightbackground=border, highlightcolor=border)

    def _language_selected(self, language: str) -> None:
        if self._on_language_change is not None:
            self._on_language_change(language)
        else:
            self.set_language(language)

    def set_language(self, language: str) -> None:
        self.language = normalize_language(language)
        self.language_toggle.set_language(self.language)
        self.heading_label.configure(text=tr("chooser.heading", self.language))
        self.subtitle_label.configure(text=tr("chooser.subtitle", self.language))
        if hasattr(self, "refresh_button"):
            self.refresh_button.configure(text=tr("chooser.refresh", self.language))
        self.presorted_checkbox.configure(text=tr("chooser.presorted", self.language))
        self.presorted_hint.configure(text=tr("chooser.presorted_hint", self.language))
        if hasattr(self, "empty_label"):
            self.empty_label.configure(text=tr("chooser.empty", self.language))
        for card in self.cards.values():
            card["raw_meta"] = format_playlist_meta(card["summary"], self.language)
            card["button"].configure(text=tr("chooser.select", self.language))
        self._name_wrap_px = -1
        self._wrap_names(max(1, self.canvas.winfo_width()))

    # -- przewijanie i rozmiar -------------------------------------------------

    def _bind_wheel(self, widget) -> None:
        widget.bind("<MouseWheel>", self._on_mousewheel)
        widget.bind("<Button-4>", lambda _e: self._scroll(-3))
        widget.bind("<Button-5>", lambda _e: self._scroll(3))

    def _on_mousewheel(self, event) -> str:
        if event.delta:
            self._scroll(-3 if event.delta > 0 else 3)
        return "break"

    def _scroll(self, units: int) -> str:
        canvas = self.canvas
        top, bottom = canvas.yview()
        if (units < 0 and top <= 1e-9) or (units > 0 and bottom >= 1.0 - 1e-9):
            return "break"
        canvas.yview_scroll(units, "units")
        return "break"

    def _update_scrollregion(self, view_height: Optional[int] = None) -> None:
        try:
            canvas = self.canvas
            if not canvas.winfo_exists():
                return
            if view_height is None:
                view_height = canvas.winfo_height()
            view_height = max(1, int(view_height))
            width = max(1, int(canvas.winfo_width()))
            content = int(self.grid_frame.winfo_reqheight())
            canvas.configure(
                scrollregion=(0, 0, width, max(content, view_height))
            )
            if content <= view_height:
                canvas.yview_moveto(0.0)
        except tk.TclError:
            pass

    def _on_inner_configure(self, _event=None) -> None:
        self._update_scrollregion()

    def _on_canvas_configure(self, event) -> None:
        width = max(1, int(event.width))
        self.canvas.itemconfigure(self._window_id, width=width)
        self._wrap_names(width)
        self._update_scrollregion(event.height)

    def _wrap_names(self, width: int) -> None:
        cell = width / float(GRID_COLUMNS)
        wrap = max(140, int(cell) - 16 - 4 - 24 - COVER_SIZE - 12 - 92 - 12)
        if wrap == self._name_wrap_px:
            return
        self._name_wrap_px = wrap
        for card in self.cards.values():
            fitted = fit_title_lines(
                card["raw_name"],
                max(80, wrap - 4),
                self._name_font.measure,
                max_lines=2,
                ellipsis="[...]",
            )
            card["name"].set_text(fitted, copy_text=card["raw_name"])
            card["name"].configure(width=max(12, int(wrap / 7)))
            fitted_meta = fit_title_lines(
                card["raw_meta"],
                max(80, wrap - 4),
                self._meta_font.measure,
                max_lines=1,
                ellipsis="…",
            )
            card["meta"].configure(text=fitted_meta, wraplength=wrap)

    # -- okladki playlist ------------------------------------------------------

    def _make_placeholder(self) -> ImageTk.PhotoImage:
        image = Image.new("RGB", (COVER_SIZE, COVER_SIZE), (44, 44, 48))
        draw = ImageDraw.Draw(image)
        color = (130, 130, 138)
        scale = COVER_SIZE / 16.0

        def s(value: float) -> float:
            return value * scale

        draw.ellipse((s(3), s(8), s(8), s(13)), fill=color)
        draw.rectangle((s(7), s(4), s(9), s(11)), fill=color)
        draw.polygon(
            [(s(9), s(4)), (s(13), s(5)), (s(13), s(8)), (s(9), s(6))],
            fill=color,
        )
        return ImageTk.PhotoImage(image, master=self)

    def _attach_cover(self, label: tk.Label, url: Optional[str]) -> None:
        if not url or self.cover_cache is None:
            label.configure(image=self._placeholder)
            return
        photo = self._images.get(url)
        if photo is not None:
            label.configure(image=photo)
            return
        label.configure(image=self._placeholder)
        self._cover_labels.setdefault(url, []).append(label)
        if url in self._requested_urls or url in self._failed_urls:
            return
        self._requested_urls.add(url)
        self._cover_queue.put(url)
        if not self._cover_fetching:
            self._cover_fetching = True
            worker = threading.Thread(target=self._cover_worker, daemon=True)
            worker.start()

    def _cover_worker(self) -> None:
        while True:
            try:
                url = self._cover_queue.get_nowait()
            except queue.Empty:
                self._cover_fetching = False
                if self._cover_queue.empty():
                    return
                continue
            try:
                path = self.cover_cache.fetch_to_cache(url)
            except Exception:
                path = None
            self._cover_results.put((url, str(path) if path else None))

    def _photo_from_path(self, path_str: str) -> Optional[ImageTk.PhotoImage]:
        try:
            with Image.open(path_str) as image:
                fitted = ImageOps.fit(
                    image.convert("RGB"),
                    (COVER_SIZE, COVER_SIZE),
                    method=Image.Resampling.LANCZOS,
                )
                return ImageTk.PhotoImage(fitted, master=self)
        except Exception:
            try:
                Path(path_str).unlink()
            except OSError:
                pass
            return None

    def _start_cover_poll(self) -> None:
        try:
            self._poll_job = self.after(80, self._poll_covers)
        except tk.TclError:
            self._poll_job = None

    def _poll_covers(self) -> None:
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        while True:
            try:
                url, path_str = self._cover_results.get_nowait()
            except queue.Empty:
                break
            photo = self._photo_from_path(path_str) if path_str else None
            if photo is None:
                self._failed_urls.add(url)
                continue
            self._images[url] = photo
            for label in self._cover_labels.get(url, []):
                try:
                    if label.winfo_exists():
                        label.configure(image=photo)
                except tk.TclError:
                    pass
        try:
            self._poll_job = self.after(80, self._poll_covers)
        except tk.TclError:
            self._poll_job = None

    def destroy(self) -> None:
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except tk.TclError:
                pass
            self._poll_job = None
        super().destroy()


class LoadingScreen(tk.Frame):
    """Prosty ekran ladowania z animowanym paskiem, bledem i przyciskami."""

    def __init__(
        self,
        parent,
        title: Optional[str] = None,
        status: str = "",
        on_cancel: Optional[Callable[[], None]] = None,
        cancel_text: Optional[str] = None,
        language: str = "en",
    ):
        super().__init__(parent, bg=BASE_BG)
        configure_chooser_styles(self.winfo_toplevel())
        self._animating = False
        self._progress_determinate = False
        self._retry_cb: Optional[Callable[[], None]] = None
        self._back_cb: Optional[Callable[[], None]] = None
        self.language = normalize_language(language)
        title = title if title is not None else tr("loading.title", self.language)
        cancel_text = cancel_text or tr("loading.back", self.language)
        self._title_font = tkfont.Font(
            root=self.winfo_toplevel(), font=FONT_TITLE
        )

        center = tk.Frame(self, bg=BASE_BG)
        center.place(relx=0.5, rely=0.44, anchor="center")
        self.title_text = CopyableText(
            center,
            title,
            font=FONT_TITLE,
            fg=TEXT,
            bg=BASE_BG,
            height=1,
            width=60,
            justify="center",
            takefocus=1,
        )
        self.title_text.pack()
        self.status_label = CopyableText(
            center,
            status,
            font=FONT_SUBTITLE,
            fg=MUTED,
            bg=BASE_BG,
            height=1,
            width=60,
            justify="center",
            takefocus=1,
        )
        self.status_label.pack(pady=(8, 18))
        self.progress = ttk.Progressbar(
            center,
            mode="indeterminate",
            length=420,
            style="Loading.Horizontal.TProgressbar",
        )
        self.progress.pack()
        self.error_frame = tk.Frame(center, bg=BASE_BG)
        self.error_scrollbar = ttk.Scrollbar(
            self.error_frame,
            orient="vertical",
            command=lambda *args: self.error_label.yview(*args),
        )
        self.error_label = CopyableText(
            self.error_frame,
            font=FONT_SMALL,
            fg=WARN,
            bg=BASE_BG,
            justify="center",
            height=7,
            width=88,
            yscrollcommand=lambda first, last: self.error_scrollbar.set(first, last),
            takefocus=1,
        )
        self.error_label.pack(side="left", fill="both", expand=True)
        self.error_scrollbar.pack(side="right", fill="y")
        self.buttons = tk.Frame(center, bg=BASE_BG)
        self.retry_button = ttk.Button(
            self.buttons,
            text=tr("loading.retry", self.language),
            style="Choose.TButton",
            command=self._on_retry,
        )
        self.back_button = ttk.Button(
            self.buttons,
            text=cancel_text,
            style="Back.TButton",
            command=self._on_back,
        )

        if status is not None:
            self.set_loading(title, status, on_cancel=on_cancel, cancel_text=cancel_text)

    def fit_title(self, text: str, max_width: int = 780) -> str:
        return fit_title_lines(
            text,
            max_width,
            self._title_font.measure,
            max_lines=1,
            ellipsis="…",
        )

    def _start_anim(self) -> None:
        if not self._animating:
            try:
                self.progress.configure(mode="indeterminate")
                self.progress.start(12)
                self._animating = True
                self._progress_determinate = False
            except tk.TclError:
                pass

    def _stop_anim(self) -> None:
        if self._animating:
            try:
                self.progress.stop()
            except tk.TclError:
                pass
            self._animating = False

    def set_progress(self, loaded: int, total: Optional[int], text: str) -> None:
        """Ustawia pasek postępu: deterministyczny gdy znamy total, inaczej animowany."""
        self.status_label.set_text(text)
        if total is None:
            try:
                if self._progress_determinate:
                    self.progress.stop()
                    self.progress.configure(mode="indeterminate")
                    self._progress_determinate = False
            except tk.TclError:
                pass
            self._start_anim()
            return
        self._stop_anim()
        try:
            safe_total = max(0, int(total))
            safe_loaded = max(0, min(int(loaded), safe_total))
            maximum = float(safe_total) if safe_total > 0 else 1.0
            value = float(safe_loaded) if safe_total > 0 else 0.0
            self.progress.stop()
            self.progress.configure(
                mode="determinate", maximum=maximum, value=value
            )
            self._progress_determinate = True
        except tk.TclError:
            pass

    def set_loading(
        self,
        title: Optional[str],
        status: str,
        on_cancel: Optional[Callable[[], None]] = None,
        cancel_text: Optional[str] = None,
    ) -> None:
        cancel_text = cancel_text or tr("loading.back", self.language)
        if title is not None:
            self.title_text.set_text(title)
        self.status_label.set_text(status)
        self.error_frame.pack_forget()
        self.buttons.pack_forget()
        self.retry_button.pack_forget()
        self.back_button.pack_forget()
        # Ustaw stałą kolejność: tytuł, status, pasek, ewentualny błąd/przyciski.
        self.status_label.pack_forget()
        self.progress.pack_forget()
        self.status_label.pack(pady=(8, 18))
        self.progress.pack()
        try:
            self.progress.stop()
            self.progress.configure(mode="indeterminate", value=0.0)
        except tk.TclError:
            pass
        self._animating = False
        self._progress_determinate = False
        self._start_anim()
        if on_cancel is not None:
            self._back_cb = on_cancel
            self.back_button.configure(text=cancel_text, command=self._on_back)
            self.back_button.pack(side="left")
            self.buttons.pack(pady=(18, 0))

    def show_error(
        self,
        message: str,
        on_retry: Optional[Callable[[], None]] = None,
        on_back: Optional[Callable[[], None]] = None,
        back_text: Optional[str] = None,
        title: Optional[str] = None,
    ) -> None:
        back_text = back_text or tr("loading.back", self.language)
        self._stop_anim()
        if title is not None:
            self.title_text.set_text(self.fit_title(title))
        self.error_label.set_text(message)
        self.status_label.set_text("")
        self.progress.pack_forget()
        self.error_frame.pack(fill="x", pady=(10, 16))
        self.buttons.pack_forget()
        self.retry_button.pack_forget()
        self.back_button.pack_forget()
        if on_retry is not None:
            self._retry_cb = on_retry
            self.retry_button.configure(command=self._on_retry)
            self.retry_button.pack(side="left", padx=(0, 8))
        else:
            self._retry_cb = None
        if on_back is not None:
            self._back_cb = on_back
            self.back_button.configure(text=back_text, command=self._on_back)
            self.back_button.pack(side="left")
        else:
            self._back_cb = None
        if on_retry is not None or on_back is not None:
            self.buttons.pack(pady=(14, 0))

    def _on_retry(self) -> None:
        if self._retry_cb is not None:
            callback = self._retry_cb
            callback()

    def _on_back(self) -> None:
        if self._back_cb is not None:
            callback = self._back_cb
            callback()

    def destroy(self) -> None:
        self._stop_anim()
        super().destroy()
