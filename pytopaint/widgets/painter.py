# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

from collections import deque
from functools import wraps
from typing import override

import anndata as ad
import flowio
import pandas as pd
from PySide6.QtCore import QSize, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import (
    QCursor,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pytopaint.actions import MenuAction
from pytopaint.analysis import AnalysisProgressDialog, pca_worker, umap_worker
from pytopaint.colors import (
    COLOR_INFO,
    Color,
    add_color_to_series,
    merge_colors,
    subtract_color_from_series,
    swap_colors,
)
from pytopaint.config import (
    get_default_highlight_size,
    get_resolution,
    get_zoom_resolution,
)
from pytopaint.flowdata import FlowData
from pytopaint.shortcuts import configure_paint_shortcuts
from pytopaint.widgets.biplot import Biplot, DotPlot
from pytopaint.widgets.biplotgrid import BiplotGrid
from pytopaint.widgets.immunophenotyper import Immunophenotyper
from pytopaint.widgets.palette import Palette


class Painter(QWidget):
    activeColorChanged = Signal(int)
    colorPaletteChanged = Signal()
    dataChanged = Signal(object)
    highlightsUpdated = Signal(list)
    highlightSizeChanged = Signal(int)
    stateChanged = Signal(object)
    resizeTriggered = Signal(int)
    zoomTriggered = Signal(str, str)
    menuActionTriggered = Signal(int, dict)
    memorySlotUpdated = Signal(int, object)

    def __init__(self, data: FlowData):
        super().__init__()
        self.configure_shortcuts()

        self.paint_actions = {
            MenuAction.SET_ACTIVE: self.change_color,
            MenuAction.ADD_COLOR: self.add_color,
            MenuAction.OVERRIDE_COLOR: self.override_color,
            MenuAction.ZAP: self.zap_color,
            MenuAction.EXACT_ZAP: self.exact_zap_color,
            MenuAction.ZAP_ALL: self.zap_all,
            MenuAction.ZAP_ALL_BUT: self.zap_all_but,
            MenuAction.MERGE_COLOR: self.merge_color,
            MenuAction.SWAP_COLOR: self.swap_color,
            MenuAction.UNHIDE_ALL: self.unhide_all,
            MenuAction.HIDE: self.hide_color,
            MenuAction.ISOLATE: self.isolate_color,
            MenuAction.UNDO: self.undo_paint,
            MenuAction.REDO: self.redo_paint,
            MenuAction.RESET: self.reset_df,
            MenuAction.SUBSAMPLE: self.subsample_df,
            MenuAction.HIGHLIGHT: self.toggle_highlights,
            MenuAction.TOGGLE_ALL_HIGHLIGHTS: self.toggle_all_highlights,
            MenuAction.INCREASE_HIGHLIGHT_SIZE: self.increase_highlight_size,
            MenuAction.DECREASE_HIGHLIGHT_SIZE: self.decrease_highlight_size,
            MenuAction.RECALL_STATE: self.recall_state,
            MenuAction.MERGE_STATE: self.merge_state,
            MenuAction.MERGE_ALL_STATES: self.merge_all_states,
            MenuAction.STORE_STATE: self.overwrite_state,
            MenuAction.FORGET_STATE: self.forget_state,
            MenuAction.FORGET_ALL_STATES: self.forget_all_states,
            MenuAction.APPEND_STATE: self.append_state,
            MenuAction.CLEAR_COLOR_FROM_STATE: self.clear_color_from_state,
            MenuAction.POP_COLOR_FROM_STATE: self.pop_color_from_state,
            MenuAction.IMMUNOPHENOTYPE: self.open_immunophenotyper_dialog,
        }

        self.data = data
        self.state = self.data.state_df
        self.axis_ticks = self.data.axis_ticks

        self.undo_history = deque()
        self.undo_history.append(self.state.copy())
        self.redo_history = deque()
        self.active_color = Color.BLUE
        self.highlighted_colors = self.data.highlighted_colors
        self.highlight_size = get_default_highlight_size()
        self.menuActionTriggered.connect(self.handle_menu_action)

        self.memory_states = self.data.memory_states

        self.palette_bar = Palette(state=self.state, memory_states=self.memory_states)
        self.palette_bar.menuActionTriggered.connect(self.menuActionTriggered)
        self.activeColorChanged.connect(self.palette_bar.activeColorChanged)
        self.stateChanged.connect(self.palette_bar.update_labels)
        self.highlightsUpdated.connect(self.palette_bar.highlightsUpdated)
        self.colorPaletteChanged.connect(self.palette_bar.colorPaletteChanged)
        self.memorySlotUpdated.connect(self.palette_bar.update_memory_slot)

        self.biplot_grid = BiplotGrid(
            data=self.data,
            state=self.state,
            active_color=self.active_color,
            highlighted_colors=self.highlighted_colors,
            highlight_size=self.highlight_size,
        )
        self.biplot_grid.menuActionTriggered.connect(self.menuActionTriggered)
        self.highlightsUpdated.connect(self.biplot_grid.highlightsUpdated)
        self.stateChanged.connect(self.biplot_grid.update_state)
        self.dataChanged.connect(self.biplot_grid.update_data)
        self.resizeTriggered.connect(self.biplot_grid.resizeTriggered)
        self.activeColorChanged.connect(self.biplot_grid.activeColorChanged)
        self.colorPaletteChanged.connect(self.biplot_grid.colorPaletteChanged)
        self.highlightSizeChanged.connect(self.biplot_grid.update_highlight_size)
        self.zoomTriggered.connect(self.biplot_grid.open_zoom)

        biplot_scroll_area = QScrollArea(self)
        biplot_scroll_area.setWidgetResizable(True)
        biplot_scroll_area.setStyleSheet(
            """
            QScrollArea {
                background-color: transparent;
            }
            """
        )
        biplot_scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        biplot_scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

        self.biplot_grid_container = QWidget()
        self.biplot_grid_container.setLayout(self.biplot_grid)
        self.biplot_grid.update_layout(self.data.layout)
        biplot_scroll_area.setWidget(self.biplot_grid_container)

        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.palette_bar)
        layout.addWidget(biplot_scroll_area)

        self.activeColorChanged.emit(self.active_color)
        self.highlightsUpdated.emit(self.highlighted_colors)

    @property
    def fcs(self) -> flowio.FlowData | None:
        return self.data.fcs

    @override
    def sizeHint(self) -> QSize:
        return QSize(
            max(self.palette_bar.width(), self.biplot_grid_container.width()),
            self.biplot_grid_container.height() + self.palette_bar.height() + 10,
        )

    @classmethod
    def from_fcs(cls, fcs: flowio.FlowData):
        data = FlowData.from_fcs(fcs)
        return cls(data)

    @classmethod
    def from_adata(cls, adata: ad.AnnData):
        data = FlowData(adata)
        return cls(data)

    def configure_shortcuts(self) -> None:
        configure_paint_shortcuts(self)  # ty:ignore[invalid-argument-type]

        zoom_biplot_shortcut = QShortcut(QKeySequence('Space'), self)
        zoom_biplot_shortcut.activated.connect(self.zoom_plot)

    @staticmethod
    def record_action(func):
        @wraps(func)
        def wrapper(self: Painter, *args, **kwargs):
            func(self, *args, **kwargs)
            self.record_current_state()

        return wrapper

    @Slot(int, dict)
    def handle_menu_action(self, action: MenuAction, kwargs: dict):
        self.paint_actions[action](**kwargs)

    def change_color(self, color: Color):
        self.active_color = color
        self.activeColorChanged.emit(self.active_color)

    @record_action
    def add_color(self, color: Color, selection: pd.Index):
        self.state.loc[selection, 'color'] = add_color_to_series(
            self.state.loc[selection, 'color'], color
        )

    @record_action
    def override_color(self, color: Color, selection: pd.Index):
        self.state.loc[selection, 'color'] = color

    @record_action
    def zap_color(self, color: Color, selection: pd.Index | None = None):
        zappable_colors = self.state.loc[
            lambda x: x['color'].isin(COLOR_INFO[color].related_colors)
        ]

        selection = (
            zappable_colors.index
            if selection is None
            else selection.intersection(zappable_colors.index)
        )

        self.state.loc[selection, 'color'] = subtract_color_from_series(
            self.state.loc[selection, 'color'], color
        )

    @record_action
    def exact_zap_color(self, color: Color, selection: pd.Index | None = None):
        if selection is None:
            self.state.loc[self.state['color'] == color, 'color'] = Color.GREY
        else:
            self.state.loc[selection, 'color'] = Color.GREY

    @record_action
    def zap_all(self):
        self.state['color'] = Color.GREY

    @record_action
    def zap_all_but(self, color: Color):
        self.state.loc[self.state['color'] != color, 'color'] = Color.GREY

    @record_action
    def recall_state(self, slot: int, color: Color | None = None):
        if (memory_state := self.memory_states[slot]) is None:
            return

        if color is None:
            self.state.update(memory_state)
        else:
            self.state.update(memory_state.loc[lambda x: x['color'] == color])

    def _merge_state(self, slot: int):
        if (state := self.memory_states[slot]) is not None:
            self.state.update(
                state.loc[lambda x: self.state['visible'] & (x['color'] != Color.GREY)]
            )

    @record_action
    def merge_state(self, slot: int):
        self._merge_state(slot)

    @record_action
    def merge_all_states(self):
        for slot in self.memory_states:
            if self.memory_states[slot] is not None:
                self._merge_state(slot)

    def overwrite_state(self, slot: int, clear: bool = False):
        self.memory_states[slot] = self.state.copy()
        self.memorySlotUpdated.emit(slot, self.memory_states[slot])
        if clear:
            self.zap_all()

    def append_state(self, slot: int, color: Color | None = None, clear: bool = False):
        if color is None:
            state = self.state.loc[lambda x: x['visible'] & (x['color'] != Color.GREY)]
        else:
            state = self.state.loc[lambda x: x['visible'] & (x['color'] == color)]

        if self.memory_states[slot] is None:
            self.memory_states[slot] = self.state.assign(color=Color.GREY)

        self.memory_states[slot].update(state)  # ty: ignore[missing-union-attribute]
        self.memorySlotUpdated.emit(slot, self.memory_states[slot])

        if clear:
            if color is None:
                self.zap_all()
            else:
                self.exact_zap_color(color)

    def forget_state(self, slot: int):
        self.memory_states[slot] = None
        self.memorySlotUpdated.emit(slot, self.memory_states[slot])

    def forget_all_states(self):
        for slot in self.memory_states:
            self.forget_state(slot)

    def clear_color_from_state(self, slot: int, color: Color):
        if (memory_state := self.memory_states[slot]) is None:
            return

        memory_state.loc[lambda x: x['color'] == color, 'color'] = Color.GREY
        self.memorySlotUpdated.emit(slot, self.memory_states[slot])

    def pop_color_from_state(self, slot: int, color: Color):
        self.recall_state(slot, color)
        self.clear_color_from_state(slot, color)

    @record_action
    def recall_color(self, color_state: pd.Series):
        self.state['color'].update(color_state)

    @record_action
    def merge_color(self, source_color: Color, target_color: Color):
        self.state.loc[self.state['visible'], 'color'] = merge_colors(
            self.state.loc[self.state['visible'], 'color'], [source_color], target_color
        )

    @record_action
    def swap_color(self, source_color: Color, target_color: Color):
        self.state.loc[self.state['visible'], 'color'] = swap_colors(
            self.state.loc[self.state['visible'], 'color'], source_color, target_color
        )

    @record_action
    def unhide_all(self) -> None:
        self.state.loc[lambda x: ~x['visible'], 'color'] = Color.GREY
        self.state['visible'] = True

    @record_action
    def hide_color(self, color: Color):
        self.state.loc[lambda x: x['color'] == color, 'visible'] = False

    @record_action
    def isolate_color(self, color: Color):
        if not self.state.loc[
            lambda x: (x['color'] == color) & self.state['visible']
        ].empty:
            self.state.loc[lambda x: x['color'] != color, 'visible'] = False
            self.state.loc[lambda x: x['visible'], 'color'] = Color.GREY

    @record_action
    def subsample_df(self, n: int):
        subsample_indices = (
            self.state.loc[lambda x: x['visible']].sample(n, random_state=42).index
        )
        self.state.loc[lambda x: ~x.index.isin(subsample_indices), 'visible'] = False

    def start_umap(self):
        arr = self.data.adata[
            :, self.data.adata.var['channel_type'] == 'fluoro'
        ].layers['xform']
        worker = umap_worker(arr)
        worker.signals.analysisFinished.connect(self.umap_finished)

        dialog = AnalysisProgressDialog('Running UMAP analysis...', '', 0, 0, self)
        worker.signals.analysisFinished.connect(dialog.accept)

        QThreadPool.globalInstance().start(worker)
        dialog.open()

    @Slot(object)
    def umap_finished(self, result):
        self.data.adata.obsm['umap'], _ = result
        self.data.load_umap()
        self.data_changed()

    def start_pca(self):
        arr = self.data.adata[
            :, self.data.adata.var['channel_type'] == 'fluoro'
        ].layers['xform']
        worker = pca_worker(arr)

        worker.signals.analysisFinished.connect(self.pca_finished)

        dialog = AnalysisProgressDialog('Running PCA decomposition...', '', 0, 0, self)
        worker.signals.analysisFinished.connect(dialog.accept)

        QThreadPool.globalInstance().start(worker)
        dialog.open()

    @Slot(object)
    def pca_finished(self, result):
        # todo: pca explained variance dialog when finished
        self.data.adata.obsm['pca'], _ = result
        self.data.load_pca()
        self.data_changed()

    @record_action
    def reset_df(self):
        self.state['color'] = Color.GREY
        self.state['visible'] = True

    def record_current_state(self):
        if self.state.equals(self.undo_history[-1]):
            return

        self.undo_history.append(self.state.copy())
        self.redo_history.clear()
        self.state_changed()

    @Slot()
    def undo_paint(self):
        if len(self.undo_history) <= 1:
            return

        current_state: pd.DataFrame = self.undo_history.pop()
        previous_state: pd.DataFrame = self.undo_history[-1]
        self.redo_history.append(current_state)
        self.state.update(previous_state)

        self.state_changed()

    @Slot()
    def redo_paint(self):
        if not self.redo_history:
            return

        previous_state: pd.DataFrame = self.redo_history.pop()
        self.undo_history.append(previous_state)
        self.state.update(previous_state)

        self.state_changed()

    def data_changed(self):
        self.dataChanged.emit(self.data)

    def state_changed(self):
        self.stateChanged.emit(self.state)

    def toggle_highlights(self, color: Color):
        if color not in self.highlighted_colors:
            self.highlighted_colors.append(color)
        else:
            self.highlighted_colors.remove(color)

        self.highlightsUpdated.emit(self.highlighted_colors)

    def toggle_all_highlights(self):
        if self.highlighted_colors:
            self.highlighted_colors.clear()
        else:
            self.highlighted_colors = [c for c in COLOR_INFO if c != Color.GREY]
        self.highlightsUpdated.emit(self.highlighted_colors)

    def increase_highlight_size(self):
        if self.highlight_size >= 4:
            return

        self.highlight_size += 1
        self.highlightSizeChanged.emit(self.highlight_size)

    def decrease_highlight_size(self):
        if self.highlight_size <= 2:
            return

        self.highlight_size -= 1
        self.highlightSizeChanged.emit(self.highlight_size)

    @Slot()
    def handle_resize(self) -> None:
        resolution = get_resolution()
        self.data.set_size(bins=resolution)

        self.resizeTriggered.emit(resolution)
        self.data_changed()

    @Slot(object)
    def handle_rescale(self, scale_config: dict[str, float]) -> None:
        self.data.set_scale(**scale_config)
        self.data.unload_analyses()
        self.handle_resize()

    @Slot(object)
    def change_zoom(self) -> None:
        zoom = get_zoom_resolution()
        self.data.set_zoom(bins=zoom)

    def layout_to_yaml(self) -> list[list[list[str | None] | None]]:
        return self.biplot_grid.to_yaml()

    def add_biplot_row(self, n_rows: int) -> None:
        self.biplot_grid.add_rows(n_rows)

    def add_biplot_column(self, n_cols: int) -> None:
        self.biplot_grid.add_columns(n_cols)

    def fill_empty_cells(self) -> None:
        self.biplot_grid.fill_empty()

    def remove_empty_biplots(self) -> None:
        self.biplot_grid.remove_empty()

    def open_immunophenotyper_dialog(self, color: Color):
        dialog = Immunophenotyper(
            data=self.data,
            state=self.state,
            color=color,
            parent=self,
        )
        dialog.exec()

    def update_flowdata_state(self) -> None:
        self.data.update_session_state(
            self.state,
            self.memory_states,
            self.biplot_grid._to_dict(),
            self.highlighted_colors,
        )

    def zoom_plot(self) -> None:
        cursor_position = QCursor().pos()
        widget = QApplication.widgetAt(cursor_position)
        if isinstance(widget, DotPlot):
            parent_widget: Biplot = widget.parentWidget()  # ty: ignore[invalid-assignment]
            self.zoomTriggered.emit(
                parent_widget.x_axis.channel, parent_widget.y_axis.channel
            )
