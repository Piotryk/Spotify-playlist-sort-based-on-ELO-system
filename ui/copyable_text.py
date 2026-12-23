"""Selectable text widgets and modal dialogs with copyable content."""

import tkinter as tk
from tkinter import ttk
from typing import Optional, Sequence, Tuple

from ui.translations import tr


class CopyableText(tk.Text):
    """Label-like Tk text that supports mouse selection and Ctrl+C only."""

    def __init__(
        self,
        parent,
        text: str = "",
        *,
        font=None,
        fg: str = "#f5f5f5",
        bg: str = "#121212",
        height: int = 1,
        wrap: str = "word",
        justify: str = "left",
        padx: int = 0,
        pady: int = 0,
        textvariable=None,
        **kwargs,
    ):
        super().__init__(
            parent,
            font=font,
            fg=fg,
            bg=bg,
            height=height,
            wrap=wrap,
            borderwidth=0,
            highlightthickness=0,
            padx=padx,
            pady=pady,
            insertwidth=0,
            selectborderwidth=0,
            undo=False,
            **kwargs,
        )
        self.tag_configure("copyable_content", justify=justify)
        self.bind("<KeyPress>", self._block_editing)
        self.bind("<Control-c>", self.copy_selection)
        self.bind("<Control-C>", self.copy_selection)
        self.bind("<<Copy>>", self.copy_selection)
        self.bind("<<Paste>>", lambda _event: "break")
        self.bind("<<Cut>>", lambda _event: "break")
        self.bind("<Button-2>", lambda _event: "break")
        self._textvariable = textvariable
        if textvariable is None:
            self.set_text(text)
        else:
            self.set_text(textvariable.get())
            self._trace_id = textvariable.trace_add(
                "write", lambda *_args: self.set_text(textvariable.get())
            )
            self.bind("<Destroy>", self._remove_variable_trace, add="+")

    def _block_editing(self, event) -> str:
        if event.state & 0x4 and event.keysym.lower() == "a":
            self.tag_add("sel", "1.0", "end-1c")
        return "break"

    def set_text(self, text: str, copy_text: Optional[str] = None) -> None:
        self.delete("1.0", "end")
        self.insert("1.0", str(text or ""), "copyable_content")
        self._copy_text = str(text or "") if copy_text is None else str(copy_text)

    def _remove_variable_trace(self, event) -> None:
        if event.widget is self and self._textvariable is not None:
            try:
                self._textvariable.trace_remove("write", self._trace_id)
            except tk.TclError:
                pass

    def copy_selection(self, _event=None) -> str:
        try:
            selected = self.get("sel.first", "sel.last")
        except tk.TclError:
            selected = ""
        if selected:
            visible_text = self.get("1.0", "end-1c")
            if selected == visible_text and self._copy_text != visible_text:
                selected = self._copy_text
            self.clipboard_clear()
            self.clipboard_append(selected)
        return "break"


class CopyableDialog(tk.Toplevel):
    """A modal dialog whose message can be selected and copied."""

    def __init__(
        self,
        parent,
        title: str,
        message: str,
        buttons: Sequence[Tuple[str, object]],
        *,
        default_result=None,
        language: str = "en",
    ):
        super().__init__(parent)
        self.result = default_result
        self.transient(parent.winfo_toplevel())
        self.title(title)
        self.configure(bg="#181818")
        self.resizable(True, False)
        self.protocol("WM_DELETE_WINDOW", self._close)

        content = tk.Frame(self, bg="#181818", padx=18, pady=16)
        content.pack(fill="both", expand=True)
        lines = max(3, min(12, str(message).count("\n") + 3))
        message_frame = tk.Frame(content, bg="#181818")
        message_frame.pack(fill="both", expand=True)
        self.message_scrollbar = ttk.Scrollbar(
            message_frame,
            orient="vertical",
            command=lambda *args: self.message_text.yview(*args),
        )
        self.message_text = CopyableText(
            message_frame,
            message,
            font=("Segoe UI", 10),
            fg="#f5f5f5",
            bg="#181818",
            height=lines,
            width=78,
            wrap="word",
            yscrollcommand=lambda first, last: self.message_scrollbar.set(first, last),
        )
        self.message_text.pack(side="left", fill="both", expand=True)
        self.message_scrollbar.pack(side="right", fill="y")

        buttons_frame = tk.Frame(content, bg="#181818")
        buttons_frame.pack(fill="x", pady=(14, 0))
        for label, result in buttons:
            ttk.Button(
                buttons_frame,
                text=label,
                command=lambda value=result: self._finish(value),
            ).pack(side="right", padx=(8, 0))

        self.bind("<Escape>", lambda _event: self._close())
        self.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_width()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_height()) // 2)
        self.geometry(f"+{x}+{y}")
        self.grab_set()
        self.message_text.focus_set()
        self.wait_window(self)

    def _finish(self, result) -> None:
        self.result = result
        self.destroy()

    def _close(self) -> None:
        self.destroy()


def ask_ok_cancel(parent, title: str, message: str, language: str = "en") -> bool:
    dialog = CopyableDialog(
        parent,
        title,
        message,
        ((tr("dialog.cancel", language), False), (tr("dialog.ok", language), True)),
        default_result=False,
        language=language,
    )
    return bool(dialog.result)


def showwarning(parent, title: str, message: str, language: str = "en") -> None:
    CopyableDialog(
        parent,
        title,
        message,
        ((tr("dialog.ok", language), None),),
        language=language,
    )


def showerror(parent, title: str, message: str, language: str = "en") -> None:
    showwarning(parent, title, message, language)