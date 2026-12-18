"""ui/components/data_table.py — reusable scrollable Treeview wrapper."""
import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

import customtkinter as ctk

from config import COLOUR

_CHECK_COL = "__check__"
_UNCHECKED = "☐"  # ☐
_CHECKED = "☑"    # ☑

# Header-derived minimum column width, clamped to a 120-200px range so short
# headers don't get an oversized floor and long ones still fit without
# truncation. Coefficients are calibrated for the Heading font set below.
_MIN_HEADER_WIDTH = 120
_MAX_HEADER_WIDTH = 200
_CHAR_WIDTH_PX = 9
_HEADER_PADDING_PX = 32


class DataTable(ctk.CTkFrame):
    """A reusable scrollable data table wrapping ttk.Treeview, with a checkbox
    selection column as the first column of every row."""

    def __init__(self, parent, columns: list[str], col_widths: dict[str, int],
                 height: int = 15, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._columns = columns
        self._sort_state: dict[str, bool] = {}
        self._on_row_double_click: Optional[Callable] = None
        self._checked: set[str] = set()

        style = ttk.Style()
        style.configure(
            "DataTable.Treeview", background=COLOUR["card_bg"],
            fieldbackground=COLOUR["card_bg"], foreground=COLOUR["text_dark"],
            rowheight=26,
        )
        style.configure(
            "DataTable.Treeview.Heading", background=COLOUR["accent"],
            foreground="white", font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "DataTable.Treeview.Heading",
            background=[("active", COLOUR["accent_hover"])],
            foreground=[("active", "white")],
        )

        display_columns = [_CHECK_COL] + columns
        self.tree = ttk.Treeview(
            self, columns=display_columns, show="headings", height=height,
            style="DataTable.Treeview",
        )
        self.tree.heading(_CHECK_COL, text=_UNCHECKED, command=self._toggle_select_all)
        self.tree.column(_CHECK_COL, width=34, minwidth=34, anchor="center", stretch=False)
        for col in columns:
            self.tree.heading(col, text=col, command=lambda c=col: self._on_heading_click(c))
            header_floor = max(_MIN_HEADER_WIDTH, min(_MAX_HEADER_WIDTH, len(col) * _CHAR_WIDTH_PX + _HEADER_PADDING_PX))
            width = max(col_widths.get(col, 120), header_floor)
            # minwidth stops ttk from auto-shrinking columns below a readable
            # size when the table is narrower than its total content width;
            # stretch=False keeps widths fixed instead of being redistributed.
            # The horizontal scrollbar (below) takes over once content
            # genuinely exceeds the visible width, instead of squishing text.
            self.tree.column(col, width=width, minwidth=header_floor, anchor="w", stretch=False)

        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        self.tree.tag_configure("paid", background=COLOUR["row_paid"])
        self.tree.tag_configure("failed", background=COLOUR["row_failed"])
        self.tree.tag_configure("credit", background=COLOUR["row_credit"])
        self.tree.tag_configure("pending", background=COLOUR["card_bg"])
        self.tree.tag_configure("alt", background=COLOUR["row_alt"])

        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Button-1>", self._on_click)

    def clear(self) -> None:
        """Remove all rows."""
        for item in self.tree.get_children():
            self.tree.delete(item)
        self._checked.clear()
        self.tree.heading(_CHECK_COL, text=_UNCHECKED)

    def insert_row(self, values: list, tags: tuple = (), iid: Optional[str] = None) -> str:
        """Insert one row (unchecked by default), returning its iid."""
        return self.tree.insert("", "end", iid=iid, values=[_UNCHECKED] + list(values), tags=tags)

    def get_selected_ids(self) -> list[str]:
        """Return list of row iids whose checkbox is ticked."""
        return list(self._checked)

    def set_on_row_double_click(self, callback: Callable) -> None:
        """Register a callback fired on row double-click with the row iid."""
        self._on_row_double_click = callback

    def sort_by_column(self, col: str, ascending: bool) -> None:
        """Sort displayed rows by the given column."""
        items = [(self.tree.set(iid, col), iid) for iid in self.tree.get_children("")]

        def sort_key(item):
            value = item[0]
            try:
                return float(value.replace(",", "").replace("₹", ""))
            except (ValueError, AttributeError):
                return value

        items.sort(key=sort_key, reverse=not ascending)
        for index, (_, iid) in enumerate(items):
            self.tree.move(iid, "", index)

    def _on_heading_click(self, col: str) -> None:
        ascending = self._sort_state.get(col, False)
        self.sort_by_column(col, ascending)
        self._sort_state[col] = not ascending

    def _on_double_click(self, event: tk.Event) -> None:
        if self._on_row_double_click:
            item = self.tree.identify_row(event.y)
            if item:
                self._on_row_double_click(item)

    def _on_click(self, event: tk.Event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return None
        if self.tree.identify_column(event.x) != "#1":
            return None
        row = self.tree.identify_row(event.y)
        if not row:
            return None
        self._toggle_row(row)
        return "break"

    def _toggle_row(self, iid: str) -> None:
        if iid in self._checked:
            self._checked.discard(iid)
            self.tree.set(iid, _CHECK_COL, _UNCHECKED)
        else:
            self._checked.add(iid)
            self.tree.set(iid, _CHECK_COL, _CHECKED)

    def _toggle_select_all(self) -> None:
        all_iids = self.tree.get_children("")
        if self._checked and len(self._checked) == len(all_iids):
            self._checked.clear()
            for iid in all_iids:
                self.tree.set(iid, _CHECK_COL, _UNCHECKED)
            self.tree.heading(_CHECK_COL, text=_UNCHECKED)
        else:
            self._checked = set(all_iids)
            for iid in all_iids:
                self.tree.set(iid, _CHECK_COL, _CHECKED)
            self.tree.heading(_CHECK_COL, text=_CHECKED)
