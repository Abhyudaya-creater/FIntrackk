"""ui/components/wrap_frame.py — a left-to-right layout that wraps children
to a new row when it runs out of horizontal space (the Tk equivalent of
CSS flex-wrap), instead of letting them overflow or get clipped."""
import customtkinter as ctk


class WrapFrame(ctk.CTkFrame):
    """
    Lays out child widgets left-to-right, wrapping to a new row whenever the
    next child would not fit within the frame's current width.

    Usage:
        wrap = WrapFrame(parent)
        wrap.grid(row=0, column=0, sticky="ew")
        chip = ctk.CTkFrame(wrap, fg_color="transparent")
        ctk.CTkLabel(chip, text="Month:").pack(side="left")
        ctk.CTkOptionMenu(chip, ...).pack(side="left")
        wrap.add(chip)   # the label+dropdown pair wraps together as one unit
    """

    def __init__(self, parent, item_padx: int = 6, item_pady: int = 8, **kwargs):
        super().__init__(parent, fg_color=kwargs.pop("fg_color", "transparent"), **kwargs)
        self._items: list[ctk.CTkBaseClass] = []
        self._item_padx = item_padx
        self._item_pady = item_pady
        self._relayout_pending = False
        self._last_height: int = -1
        # The frame's own size must come from its parent (via sticky="ew"),
        # never from its children — otherwise re-gridding children to wrap
        # them changes this frame's size, which fires another <Configure>,
        # which re-triggers a relayout, forever. We set height explicitly
        # below, once per actual row-count change.
        self.grid_propagate(False)
        self.bind("<Configure>", self._on_configure)

    def add(self, widget: ctk.CTkBaseClass) -> None:
        """Register a child widget (already created with this frame as its
        parent) as one wrap-unit and trigger a relayout."""
        self._items.append(widget)
        self._schedule_relayout()

    def clear(self) -> None:
        """Remove and destroy all registered children."""
        for widget in self._items:
            widget.destroy()
        self._items = []

    def _on_configure(self, event) -> None:
        self._schedule_relayout()

    def _schedule_relayout(self) -> None:
        if self._relayout_pending:
            return
        self._relayout_pending = True
        self.after_idle(self._relayout)

    def _relayout(self) -> None:
        self._relayout_pending = False
        available_width = self.winfo_width()
        if available_width <= 1:
            # Not yet realized by the window manager — try again shortly.
            self.after(20, self._schedule_relayout)
            return

        for widget in self._items:
            widget.grid_forget()

        row = col = 0
        x = 0
        max_row_height = 0
        for widget in self._items:
            widget.update_idletasks()
            req_width = widget.winfo_reqwidth() + self._item_padx * 2
            req_height = widget.winfo_reqheight() + self._item_pady * 2
            if col > 0 and x + req_width > available_width:
                row += 1
                col = 0
                x = 0
            widget.grid(row=row, column=col, padx=self._item_padx, pady=self._item_pady, sticky="w")
            x += req_width
            col += 1
            max_row_height = max(max_row_height, req_height)

        total_height = (row + 1) * max_row_height
        # Only touch height when the row count actually changes, so we don't
        # generate a <Configure> event (and a no-op relayout) on every pass.
        if total_height != self._last_height:
            self._last_height = total_height
            self.configure(height=total_height)
