"""ui/screens/settings_screen.py — Screen 6: app configuration."""
import logging
import os
import shutil
from tkinter import filedialog, messagebox

import customtkinter as ctk

from config import APP_NAME, APP_VERSION, COLOUR, DB_PATH, EXPORTS_DIR

logger = logging.getLogger(__name__)


class SettingsScreen(ctk.CTkFrame):
    """CA firm details, database maintenance, export defaults, and about info."""

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=COLOUR["page_bg"])
        self.app = app
        self.db = app.db

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._body = ctk.CTkScrollableFrame(self, fg_color=COLOUR["page_bg"])
        self._body.grid(row=0, column=0, sticky="nsew")
        self._body.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self._body, text="Settings", font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=COLOUR["text_dark"]).grid(row=0, column=0, sticky="w", padx=20, pady=(20, 10))

        self._build_firm_section()
        self._build_database_section()
        self._build_export_defaults_section()
        self._build_about_section()

    def _section(self, row: int, title: str) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(self._body, fg_color=COLOUR["card_bg"], corner_radius=8)
        frame.grid(row=row, column=0, sticky="ew", padx=20, pady=(0, 14))
        frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(frame, text=title, font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=COLOUR["text_dark"]).grid(row=0, column=0, columnspan=2, sticky="w",
                                                            padx=14, pady=(12, 8))
        return frame

    def _build_firm_section(self) -> None:
        frame = self._section(1, "CA Firm Details")
        ctk.CTkLabel(frame, text="Firm name:").grid(row=1, column=0, sticky="w", padx=14, pady=8)
        self._firm_var = ctk.StringVar(value=self.db.get_setting("ca_firm_name", ""))
        ctk.CTkEntry(frame, textvariable=self._firm_var, width=300).grid(row=1, column=1, sticky="w", padx=14)
        ctk.CTkButton(frame, text="Save", width=80, command=self._save_firm_name,
                       fg_color=COLOUR["accent"]).grid(row=2, column=0, sticky="w", padx=14, pady=(0, 12))

    def _build_database_section(self) -> None:
        frame = self._section(2, "Database")
        ctk.CTkLabel(frame, text=f"Path: {DB_PATH}").grid(row=1, column=0, columnspan=2,
                                                             sticky="w", padx=14, pady=4)
        self._db_info_label = ctk.CTkLabel(frame, text="")
        self._db_info_label.grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=4)
        self._refresh_db_info()

        button_row = ctk.CTkFrame(frame, fg_color="transparent")
        button_row.grid(row=3, column=0, columnspan=2, sticky="w", padx=14, pady=(4, 12))
        ctk.CTkButton(button_row, text="Backup DB", command=self._backup_db,
                       fg_color=COLOUR["accent"]).pack(side="left", padx=(0, 8))
        ctk.CTkButton(button_row, text="Restore DB", command=self._restore_db,
                       fg_color=COLOUR["warning"]).pack(side="left", padx=(0, 8))
        ctk.CTkButton(button_row, text="Clear all data", command=self._clear_all_data,
                       fg_color=COLOUR["danger"]).pack(side="left")

    def _refresh_db_info(self) -> None:
        try:
            size_bytes = os.path.getsize(DB_PATH)
            size_mb = size_bytes / (1024 * 1024)
        except OSError:
            size_mb = 0.0
        invoice_count = self.db.fetch_dashboard_kpis()["total_invoices"]
        self._db_info_label.configure(text=f"{size_mb:.1f} MB, {invoice_count} invoices")

    def _build_export_defaults_section(self) -> None:
        frame = self._section(3, "Export Defaults")
        ctk.CTkLabel(frame, text="Default export folder:").grid(row=1, column=0, sticky="w", padx=14, pady=8)
        self._export_folder_var = ctk.StringVar(value=self.db.get_setting("export_folder", EXPORTS_DIR))
        ctk.CTkEntry(frame, textvariable=self._export_folder_var, width=300).grid(row=1, column=1, sticky="w", padx=14)
        ctk.CTkButton(frame, text="Browse", width=80, command=self._browse_export_folder,
                       fg_color=COLOUR["accent"]).grid(row=1, column=2, sticky="w", padx=(0, 14))

        self._default_by_month_var = ctk.BooleanVar(
            value=self.db.get_setting("default_by_month", "1") == "1")
        self._default_igst_var = ctk.BooleanVar(
            value=self.db.get_setting("default_igst_summary", "1") == "1")
        ctk.CTkCheckBox(frame, text="Default: separate monthly sheets",
                         variable=self._default_by_month_var).grid(row=2, column=0, columnspan=2,
                                                                      sticky="w", padx=14, pady=4)
        ctk.CTkCheckBox(frame, text="Default: include IGST summary",
                         variable=self._default_igst_var).grid(row=3, column=0, columnspan=2,
                                                                  sticky="w", padx=14, pady=(4, 4))
        ctk.CTkButton(frame, text="Save defaults", width=120, command=self._save_export_defaults,
                       fg_color=COLOUR["accent"]).grid(row=4, column=0, sticky="w", padx=14, pady=(4, 12))

    def _build_about_section(self) -> None:
        frame = self._section(4, "About")
        ctk.CTkLabel(frame, text=f"{APP_NAME}  v{APP_VERSION}").grid(row=1, column=0, columnspan=2,
                                                                        sticky="w", padx=14, pady=4)
        ctk.CTkLabel(frame, text="Built for offline CA use. No internet required.",
                     text_color=COLOUR["text_mid"]).grid(row=2, column=0, columnspan=2,
                                                            sticky="w", padx=14, pady=(0, 12))

    def refresh(self) -> None:
        """Reload DB size info each time the screen is shown."""
        self._refresh_db_info()

    def _save_firm_name(self) -> None:
        self.db.set_setting("ca_firm_name", self._firm_var.get())
        messagebox.showinfo("Saved", "Firm name saved.")

    def _backup_db(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".db", initialfile="invoices_backup.db",
                                             filetypes=[("SQLite DB", "*.db")])
        if not path:
            return
        try:
            shutil.copy2(DB_PATH, path)
            messagebox.showinfo("Backup complete", f"Database backed up to {path}")
        except OSError as e:
            logger.error("Backup failed: %s", e)
            messagebox.showerror("Backup failed", f"Cannot write to {path}. Choose a different location.")

    def _restore_db(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("SQLite DB", "*.db")])
        if not path:
            return
        if not messagebox.askyesno("Confirm restore",
                                    "This will replace your current database with the backup. Continue?"):
            return
        try:
            self.db.close()
            shutil.copy2(path, DB_PATH)
            from core.database import Database
            self.app.db = Database()
            self.db = self.app.db
            messagebox.showinfo("Restore complete", "Database restored. Refreshing app data...")
            self.app.notify_data_changed()
            self._refresh_db_info()
        except OSError as e:
            logger.error("Restore failed: %s", e)
            messagebox.showerror("Restore failed", str(e))

    def _clear_all_data(self) -> None:
        if not messagebox.askyesno("Confirm clear", "This will delete ALL invoices, clients, and import history. Continue?"):
            return
        if not messagebox.askyesno("Are you sure?", "This action cannot be undone. Delete everything?"):
            return
        try:
            self.db.clear_all_data()
            messagebox.showinfo("Cleared", "All data has been deleted.")
            self.app.notify_data_changed()
            self._refresh_db_info()
        except Exception as e:  # noqa: BLE001 (surfaced to user, not silenced)
            logger.error("Clear all data failed: %s", e)
            messagebox.showerror("Error", "Could not clear data. See logs for details.")

    def _browse_export_folder(self) -> None:
        folder = filedialog.askdirectory()
        if folder:
            self._export_folder_var.set(folder)

    def _save_export_defaults(self) -> None:
        self.db.set_setting("export_folder", self._export_folder_var.get())
        self.db.set_setting("default_by_month", "1" if self._default_by_month_var.get() else "0")
        self.db.set_setting("default_igst_summary", "1" if self._default_igst_var.get() else "0")
        messagebox.showinfo("Saved", "Export defaults saved.")
