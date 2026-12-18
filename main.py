"""main.py — Run this file to launch the application."""
import logging


def main() -> None:
    """Ensure data directories exist, then launch the CustomTkinter UI."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import os
    from config import DATA_DIR, EXPORTS_DIR
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(EXPORTS_DIR, exist_ok=True)

    from ui.app import InvoiceApp
    app = InvoiceApp()
    app.mainloop()


if __name__ == "__main__":
    # Required for ProcessPoolExecutor (used for parallel PDF parsing) to
    # work correctly in a PyInstaller-frozen .exe on Windows — without this,
    # every spawned worker process would re-launch the entire GUI app.
    import multiprocessing
    multiprocessing.freeze_support()
    main()
