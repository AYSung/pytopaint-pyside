# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.


from functools import wraps

import pandas as pd
from PySide6.QtCore import Signal, Slot
from PySide6.QtWidgets import QGridLayout

from pytopaint.colors import Color
from pytopaint.config import get_resolution, get_zoom_resolution
from pytopaint.flowdata import FlowData
from pytopaint.layout import dict_to_yaml
from pytopaint.widgets.biplot import Biplot
from pytopaint.widgets.zoomplot import ZoomPlot


class BiplotGrid(QGridLayout):
    activeColorChanged = Signal(int)
    colorPaletteChanged = Signal()
    highlightsUpdated = Signal(list)
    highlightSizeChanged = Signal(int)
    updatePlot = Signal()
    updateData = Signal(object, object, object)
    resizeTriggered = Signal(int)
    menuActionTriggered = Signal(int, dict)

    def __init__(
        self,
        data: FlowData,
        state: pd.DataFrame,
        active_color: Color,
        highlighted_colors: list[Color],
        highlight_size: int,
    ) -> None:
        super().__init__()
        self.setSpacing(5)
        self.setSizeConstraint(QGridLayout.SizeConstraint.SetFixedSize)

        self.data = data
        self.state = state
        self.active_color = active_color
        self.highlighted_colors = highlighted_colors
        self.highlight_size = highlight_size

        self.zoom_plot = None
        self.zoom_dialog = None

        self.activeColorChanged.connect(self.update_active_color)
        self.highlightsUpdated.connect(self.update_highlighted_colors)

    @Slot(int)
    def update_highlight_size(self, highlight_size: int) -> None:
        self.highlight_size = highlight_size
        self.highlightSizeChanged.emit(self.highlight_size)

    @Slot(int)  # ty: ignore[invalid-argument-type]
    def update_active_color(self, color: Color) -> None:
        self.active_color = color

    @Slot(list)
    def update_highlighted_colors(self, highlighted_colors: list[Color]) -> None:
        self.highlighted_colors = highlighted_colors

    @staticmethod
    def batch_update(func):
        @wraps(func)
        def wrapper(self: BiplotGrid, *args, **kwargs):
            self.setEnabled(False)

            func(self, *args, **kwargs)

            self.setEnabled(True)
            self.update()

        return wrapper

    @Slot(object)  # ty: ignore[invalid-argument-type]
    def update_data(self, data: FlowData) -> None:
        self.data = data
        self.updateData.emit(data.binned_df, data.axis_ticks, None)

    @Slot(object)  # ty: ignore[invalid-argument-type]
    def update_state(self, state: pd.DataFrame) -> None:
        self.state = state
        self.updateData.emit(None, None, state)

    def new_biplot(
        self,
        channels: tuple[str | None, str | None] = (None, None),
    ) -> Biplot:
        x_channel, y_channel = channels

        biplot = Biplot(
            data=self.data.binned_df,
            axis_ticks=self.data.axis_ticks,
            state=self.state,
            active_color=self.active_color,
            x_channel=x_channel,
            y_channel=y_channel,
            resolution=get_resolution(),
            highlighted_colors=self.highlighted_colors,
            highlight_size=self.highlight_size,
            channel_fluor_map=self.data.channel_fluor_map,
        )
        self.connect_biplot_signals(biplot)
        return biplot

    def connect_biplot_signals(self, biplot: Biplot) -> None:
        biplot.menuActionTriggered.connect(self.menuActionTriggered)
        biplot.updateFinished.connect(self.on_update_finished)
        self.highlightsUpdated.connect(biplot.plot.update_highlighted_colors)
        self.updateData.connect(biplot.update_data)
        self.updatePlot.connect(biplot.plot.set_canvas)
        self.activeColorChanged.connect(biplot.activeColorChanged)
        biplot.removeTriggered.connect(self.remove_biplot)
        self.colorPaletteChanged.connect(biplot.plot.update_plot)
        self.highlightSizeChanged.connect(biplot.plot.update_highlight_size)
        self.resizeTriggered.connect(biplot.handle_resize)

    def add_biplot(
        self,
        biplot: Biplot,
        coords: tuple[int, int],
    ) -> None:
        self.addWidget(biplot, *coords)

    @batch_update
    def add_rows(self, n_rows: int) -> None:
        col_range = range(self.columns if self.columns > 0 else 1)
        row_range = range(n_rows)
        new_row_coords = [
            (row + self.rows, col) for row in row_range for col in col_range
        ]
        for coords in new_row_coords:
            self.add_biplot(self.new_biplot(), coords)

    @batch_update
    def add_columns(self, n_cols: int) -> None:
        row_range = range(self.rows if self.rows > 0 else 1)
        col_range = range(n_cols)
        new_col_coords = [
            (row, col + self.columns) for col in col_range for row in row_range
        ]

        for coords in new_col_coords:
            self.add_biplot(self.new_biplot(), coords)

    @batch_update
    def remove_empty(self) -> None:
        empty_biplots = [
            biplot for biplot in self.get_biplots() if None in biplot.channels
        ]

        for biplot in empty_biplots:
            self.remove_biplot(biplot)

    @batch_update
    def fill_empty(self) -> None:
        for coords in self.empty_coords:
            self.add_biplot(self.new_biplot(), coords)

    @Slot(object)
    @batch_update
    def remove_biplot(self, biplot: Biplot) -> None:
        self.removeWidget(biplot)
        biplot.deleteLater()

    @batch_update
    def update_layout(
        self,
        grid: dict[tuple[int, int], tuple[str, str]],
    ) -> None:
        current_biplot_coords = [
            self._get_biplot_coords(i) for i in range(self.count())
        ]

        for coords, channels in grid.items():
            layout_item = self.itemAtPosition(*coords)
            if layout_item is not None:
                x_channel, y_channel = channels
                x_channel = (
                    x_channel if x_channel in self.data.binned_df.columns else None
                )
                y_channel = (
                    y_channel if y_channel in self.data.binned_df.columns else None
                )

                biplot: Biplot = layout_item.widget()  # ty: ignore[invalid-assignment]
                biplot.set_axes(x_channel, y_channel)
            else:
                self.add_biplot(self.new_biplot(channels), coords)

        for coords in filter(lambda x: x not in grid, current_biplot_coords):
            self.remove_biplot(self.itemAtPosition(*coords).widget())

    @property
    def rows(self) -> int:
        if self.count() == 0:
            return 0
        return max(self.getItemPosition(i)[0] for i in range(self.count())) + 1  # ty: ignore[not-subscriptable]

    @property
    def columns(self) -> int:
        if self.count() == 0:
            return 0
        return max(self.getItemPosition(i)[1] for i in range(self.count())) + 1  # ty: ignore[not-subscriptable]

    def _to_dict(self) -> dict[tuple[int, int], tuple[str, str]]:
        return {
            self._get_biplot_coords(i): self._get_biplot_channels(i)
            for i in range(self.count())
        }

    def to_yaml(self) -> list[list[list[str]]]:
        return dict_to_yaml(self._to_dict())

    def _get_biplot(self, index: int) -> Biplot:
        return self.itemAt(index).widget()  # ty: ignore[invalid-explicit-return]

    def _get_biplot_channels(self, index: int) -> tuple[str, str]:
        return self._get_biplot(index).channels

    def _get_biplot_coords(self, index: int) -> tuple[int, int]:
        return self.getItemPosition(index)[:2]  # ty: ignore[not-subscriptable]

    def position_empty(self, coords: tuple[int, int]):
        return self.itemAtPosition(*coords) is None

    @property
    def empty_coords(self) -> list[tuple[int, int]]:
        return [
            (x, y)
            for x in range(self.rows)
            for y in range(self.columns)
            if self.position_empty((x, y))
        ]

    def get_biplots(self) -> list[Biplot]:
        return [self._get_biplot(i) for i in range(self.count())]

    @batch_update
    def update_plots(self) -> None:
        self.updatePlot.emit()

    @Slot(str, str)
    def open_zoom(self, x_channel: str, y_channel: str) -> None:
        biplot = Biplot(
            data=self.data.zoom_df,
            axis_ticks=self.data.zoom_axis_ticks,
            state=self.state,
            active_color=self.active_color,
            x_channel=x_channel,
            y_channel=y_channel,
            resolution=get_zoom_resolution(),
            highlighted_colors=self.highlighted_colors,
            highlight_size=self.highlight_size,
            channel_fluor_map=self.data.channel_fluor_map,
        )
        self.connect_biplot_signals(biplot)
        self.zoom_plot = ZoomPlot(biplot, parent=self.parent())
        self.zoom_plot.menuActionTriggered.connect(self.menuActionTriggered)
        self.zoom_plot.closeRequested.connect(self.close_zoom)
        self.zoom_plot.open()

    @Slot()
    def close_zoom(self) -> None:
        if self.zoom_plot is None:
            return

        self.zoom_plot.close()
        self.zoom_plot.deleteLater()
        self.zoom_plot = None

    @property
    def plot_count(self) -> int:
        return self.count() + (self.zoom_plot is not None)

    @property
    def finished_processing(self) -> bool:
        biplots_processing = not any(filter(lambda x: x.processing, self.get_biplots()))
        return (
            biplots_processing
            if self.zoom_plot is None
            else biplots_processing and not self.zoom_plot.processing
        )

    @Slot()
    def on_update_finished(self):
        if self.finished_processing:
            self.update_plots()
