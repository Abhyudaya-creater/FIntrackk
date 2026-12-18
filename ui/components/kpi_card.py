"""ui/components/kpi_card.py — reusable KPI summary card widget."""
import customtkinter as ctk

from config import COLOUR


def _value_font_size(value: str) -> int:
    """
    Scale the KPI value's font size down as its text gets longer, so a short
    value (e.g. "970") gets the full prominent size while a large rupee
    total (e.g. "₹15,442,565.28") shrinks to fit instead of being clipped —
    the card's width is finite (4 cards must fit one screen row), but the
    range of real invoice totals is not.
    """
    length = len(value)
    if length <= 8:
        return 32
    if length <= 11:
        return 26
    if length <= 15:
        return 21
    return 18


class KpiCard(ctk.CTkFrame):
    """
    A single, spacious KPI summary card: a label/value/subtitle stack with a
    colour-accented left edge. No icon — kept clean so the value has the
    full card width to itself.
    """

    def __init__(self, parent, label: str, value: str, subtitle: str = "",
                 accent_colour: str = COLOUR["accent"], **kwargs):
        super().__init__(
            parent, fg_color=COLOUR["card_bg"], corner_radius=16,
            border_width=2, border_color=COLOUR["border_dark"], **kwargs,
        )
        self.grid_columnconfigure(1, weight=1)
        # Give every row equal weight so the text stack (spanning rows 0-2)
        # centres vertically within whatever height the parent's row ends
        # up being, instead of bunching at the top.
        for row in range(3):
            self.grid_rowconfigure(row, weight=1)

        # height=1 (not CTkFrame's 200px default) — sticky="ns" stretches it
        # to fill whatever height the row actually ends up being, but an
        # unset height would otherwise silently force the whole card (and
        # the shared kpi_row) to at least 200px tall.
        accent_strip = ctk.CTkFrame(self, width=5, height=1, fg_color=accent_colour, corner_radius=0)
        accent_strip.grid(row=0, column=0, rowspan=3, sticky="ns")

        text_col = ctk.CTkFrame(self, fg_color="transparent")
        text_col.grid(row=0, column=1, rowspan=3, sticky="w", padx=(24, 16), pady=13)

        self._label_widget = ctk.CTkLabel(
            text_col, text=label, font=ctk.CTkFont(size=15),
            text_color=COLOUR["text_mid"], anchor="w",
        )
        self._label_widget.pack(anchor="w")

        self._value_widget = ctk.CTkLabel(
            text_col, text=value, font=ctk.CTkFont(size=_value_font_size(value), weight="bold"),
            text_color=COLOUR["text_dark"], anchor="w",
        )
        self._value_widget.pack(anchor="w", pady=(4, 0))

        self._subtitle_widget = ctk.CTkLabel(
            text_col, text=subtitle, font=ctk.CTkFont(size=14),
            text_color=COLOUR["text_light"], anchor="w",
        )
        if subtitle:
            self._subtitle_widget.pack(anchor="w", pady=(3, 0))

    def update(self, value: str, subtitle: str = None) -> None:
        """Update displayed values."""
        self._value_widget.configure(text=value, font=ctk.CTkFont(size=_value_font_size(value), weight="bold"))
        if subtitle is not None:
            if subtitle and not self._subtitle_widget.winfo_ismapped():
                self._subtitle_widget.pack(anchor="w", pady=(3, 0))
            self._subtitle_widget.configure(text=subtitle)
