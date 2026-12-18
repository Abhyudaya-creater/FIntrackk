"""ui/components/chart_frame.py — embeds a matplotlib Figure into a CTkFrame."""
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from config import COLOUR


class ChartFrame(ctk.CTkFrame):
    """Embeds a matplotlib Figure into a CTkFrame via FigureCanvasTkAgg."""

    def __init__(self, parent, figsize: tuple[float, float] = (5, 3), dpi: int = 96, **kwargs):
        kwargs.setdefault("fg_color", COLOUR["card_bg"])
        kwargs.setdefault("corner_radius", 12)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", COLOUR["border"])
        super().__init__(parent, **kwargs)

        self._figure = Figure(figsize=figsize, dpi=dpi, facecolor=COLOUR["card_bg"])
        self._mpl_canvas = FigureCanvasTkAgg(self._figure, master=self)
        self._mpl_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

    def get_figure(self) -> Figure:
        """Return the underlying matplotlib Figure."""
        return self._figure

    def get_axes(self, nrows: int = 1, ncols: int = 1) -> list:
        """Clear the figure and create a fresh grid of Axes."""
        self._figure.clear()
        axes = self._figure.subplots(nrows, ncols)
        if nrows == 1 and ncols == 1:
            return [axes]
        return list(axes.flat)

    def draw(self) -> None:
        """Call after modifying the figure to refresh the canvas."""
        self._mpl_canvas.draw()

    def clear(self) -> None:
        """Clear all axes."""
        self._figure.clear()
        self._mpl_canvas.draw()

    def destroy(self) -> None:
        """Close the matplotlib figure before destroying the widget."""
        import matplotlib.pyplot as plt
        plt.close(self._figure)
        super().destroy()
