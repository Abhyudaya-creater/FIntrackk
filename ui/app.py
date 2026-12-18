"""ui/app.py — InvoiceApp: the root CTk window with sidebar navigation."""
import logging
import os
from tkinter import ttk

import customtkinter as ctk

from config import APP_NAME, APP_VERSION, BASE_DIR, COLOUR
from core.database import Database

logger = logging.getLogger(__name__)

_NAV_ITEMS = [
    ("📊", "Dashboard", "Dashboard"),
    ("🧾", "Invoices", "Invoices"),
    ("👥", "Clients", "Clients"),
    ("⬆", "Import PDFs", "Import"),
    ("⬇", "Export", "Export"),
    ("⚙", "Settings", "Settings"),
]


class InvoiceApp(ctk.CTk):
    """Root window. Manages the sidebar, content area, and screen switching."""

    def __init__(self) -> None:
        super().__init__()

        from config import DATA_DIR, EXPORTS_DIR
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(EXPORTS_DIR, exist_ok=True)

        self.db = Database()

        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")

        # Windows' default ttk theme ("vista") ignores custom background/
        # foreground colours on Treeview headings, which made table headers
        # render as invisible white-on-white text. "clam" respects them.
        ttk.Style().theme_use("clam")

        self.title(APP_NAME)
        self.minsize(1100, 660)
        self._fit_to_screen()

        icon_path = os.path.join(BASE_DIR, "assets", "icon.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:  # noqa: BLE001 (icon is cosmetic, never fatal)
                pass

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._screens: dict[str, ctk.CTkFrame] = {}
        self._active_screen: str | None = None
        self._nav_buttons: dict[str, ctk.CTkButton] = {}

        self._build_sidebar()
        self._build_content_area()
        self.show_screen("Dashboard")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _fit_to_screen(self) -> None:
        """
        Size and centre the window to fit the available screen. The previous
        fixed 1440x860 geometry was larger than common laptop screens (e.g.
        1366x768), so the window opened partly off-screen with no way to
        reach the cut-off content. Maximizing on Windows guarantees the
        window always fits, whatever the screen resolution.
        """
        try:
            self.state("zoomed")
        except Exception:  # noqa: BLE001 (not supported on this platform)
            screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
            width = min(1440, screen_w - 80)
            height = min(860, screen_h - 80)
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2)
            self.geometry(f"{width}x{height}+{x}+{y}")

    def _build_sidebar(self) -> None:
        # Outer wrapper holds the white sidebar plus a 1px right-edge
        # separator line (CTkFrame has no per-side border, so the separator
        # is its own slim frame instead).
        wrapper = ctk.CTkFrame(self, fg_color=COLOUR["border"], corner_radius=0)
        wrapper.grid(row=0, column=0, sticky="ns")
        wrapper.grid_propagate(False)
        wrapper.configure(width=221)

        sidebar = ctk.CTkFrame(wrapper, width=220, fg_color=COLOUR["sidebar_bg"], corner_radius=0)
        sidebar.place(x=0, y=0, relheight=1)
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(len(_NAV_ITEMS) + 1, weight=1)

        logo = ctk.CTkFrame(sidebar, fg_color="transparent", height=64)
        logo.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 12))
        logo.grid_propagate(False)

        badge = ctk.CTkFrame(logo, width=36, height=36, corner_radius=10, fg_color=COLOUR["accent"])
        badge.place(x=0, rely=0.5, anchor="w")
        ctk.CTkLabel(badge, text="📊", font=ctk.CTkFont(size=16), text_color="white").place(relx=0.5, rely=0.5, anchor="center")

        text_stack = ctk.CTkFrame(logo, fg_color="transparent")
        text_stack.place(x=48, rely=0.5, anchor="w")
        ctk.CTkLabel(text_stack, text="Meta Ads", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=COLOUR["text_dark"], anchor="w").pack(anchor="w")
        ctk.CTkLabel(text_stack, text="Invoice Dashboard", font=ctk.CTkFont(size=11),
                     text_color=COLOUR["text_mid"], anchor="w").pack(anchor="w")

        for index, (icon, label, screen_name) in enumerate(_NAV_ITEMS, start=1):
            button = ctk.CTkButton(
                sidebar, text=f"  {icon}   {label}", anchor="w", height=40, corner_radius=8,
                font=ctk.CTkFont(size=13),
                fg_color="transparent", text_color=COLOUR["text_mid"],
                hover_color=COLOUR["page_bg"],
                command=lambda s=screen_name: self.show_screen(s),
            )
            button.grid(row=index, column=0, sticky="ew", padx=12, pady=(6 if index == 1 else 2, 2))
            self._nav_buttons[screen_name] = button

        version_label = ctk.CTkLabel(
            sidebar, text=f"v{APP_VERSION}", text_color=COLOUR["text_light"],
            font=ctk.CTkFont(size=10), fg_color=COLOUR["page_bg"], corner_radius=10,
            width=56, height=22,
        )
        version_label.grid(row=len(_NAV_ITEMS) + 2, column=0, pady=16)

    def _build_content_area(self) -> None:
        self._content_area = ctk.CTkFrame(self, fg_color=COLOUR["page_bg"], corner_radius=0)
        self._content_area.grid(row=0, column=1, sticky="nsew")
        self._content_area.grid_columnconfigure(0, weight=1)
        self._content_area.grid_rowconfigure(0, weight=1)

    def _create_screen(self, screen_name: str) -> ctk.CTkFrame:
        if screen_name == "Dashboard":
            from ui.screens.dashboard import DashboardScreen
            return DashboardScreen(self._content_area, self)
        if screen_name == "Invoices":
            from ui.screens.invoices import InvoicesScreen
            return InvoicesScreen(self._content_area, self)
        if screen_name == "Clients":
            from ui.screens.clients import ClientsScreen
            return ClientsScreen(self._content_area, self)
        if screen_name == "Import":
            from ui.screens.import_screen import ImportScreen
            return ImportScreen(self._content_area, self)
        if screen_name == "Export":
            from ui.screens.export_screen import ExportScreen
            return ExportScreen(self._content_area, self)
        if screen_name == "Settings":
            from ui.screens.settings_screen import SettingsScreen
            return SettingsScreen(self._content_area, self)
        raise ValueError(f"Unknown screen: {screen_name}")

    def show_screen(self, screen_name: str) -> None:
        """Hide current screen, show requested screen, lazy-instantiating it."""
        if screen_name not in self._screens:
            self._screens[screen_name] = self._create_screen(screen_name)
            self._screens[screen_name].grid(row=0, column=0, sticky="nsew")

        for name, screen in self._screens.items():
            if name == screen_name:
                screen.grid()
            else:
                screen.grid_remove()

        self._active_screen = screen_name
        for name, button in self._nav_buttons.items():
            if name == screen_name:
                button.configure(text_color=COLOUR["accent"], fg_color=COLOUR["accent_soft"])
            else:
                button.configure(text_color=COLOUR["text_mid"], fg_color="transparent")

        screen = self._screens[screen_name]
        if hasattr(screen, "refresh"):
            screen.refresh()

    def notify_data_changed(self) -> None:
        """Refresh every already-created screen so all views reflect new data."""
        for screen in self._screens.values():
            if hasattr(screen, "refresh"):
                screen.refresh()

    def _on_close(self) -> None:
        self.db.close()
        self.destroy()
