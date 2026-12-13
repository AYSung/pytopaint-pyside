# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

import sys
from itertools import chain
from multiprocessing import freeze_support
from pathlib import Path

from PySide6.QtCore import QCoreApplication, Qt, Signal, Slot
from PySide6.QtGui import (
    QAction,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QGridLayout,
    QMainWindow,
    QMenu,
    QMessageBox,
    QWidget,
)

from pytopaint.actions import MenuAction
from pytopaint.channels import sort_channels
from pytopaint.colors import COLOR_RGB_MAPS
from pytopaint.config import (
    get_color_palette,
    get_painter_layout_directory,
    get_window_position,
    reset_painter_layout_directory,
    set_color_palette,
    set_default_highlight_size,
    set_painter_layout_directory,
    set_resolution,
    set_window_position,
    set_zoom_resolution,
)
from pytopaint.io import IOManager
from pytopaint.widgets.dialogs import (
    PlotScaleDialog,
    TubeSelector,
    about_dialog,
    add_column_dialog,
    add_row_dialog,
    default_highlight_size_dialog,
    file_info_dialog,
    resize_plot_dialog,
    shortcut_dialog,
    subsample_dialog,
    zoom_plot_dialog,
)
from pytopaint.widgets.immunophenotyper import copy_report_template
from pytopaint.widgets.painter import Painter
from pytopaint.widgets.paintertabs import PainterTabs


class MainWindow(QMainWindow):
    colorPaletteChanged = Signal()
    resizeTriggered = Signal()
    rescaleTriggered = Signal(object)
    zoomUpdated = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle('PytoPaint')

        self.setStyleSheet('QMainWindow { background-color: #202020; }')

        self.painter_tabs = PainterTabs()
        self.resizeTriggered.connect(self.painter_tabs.resizeTriggered)
        self.rescaleTriggered.connect(self.painter_tabs.handle_rescale)
        self.zoomUpdated.connect(self.painter_tabs.zoomUpdated)
        self.colorPaletteChanged.connect(self.painter_tabs.colorPaletteChanged)

        self.io_manager = IOManager(self)
        self.io_manager.filesOpened.connect(self.painter_tabs.add_painters)
        self.io_manager.filesOpened.connect(self.unlock_window_size)
        self.io_manager.finished.connect(self.painter_tabs.setUpdatesEnabled)
        self.painter_tabs.allTabsClosed.connect(self.io_manager.reset_case_dir)
        self.painter_tabs.allTabsClosed.connect(self.lock_window_size)

        self.configure_menu_bar()

        central_widget = QWidget()
        central_layout = QGridLayout()
        central_layout.setSpacing(0)
        central_layout.addWidget(self.painter_tabs, 0, 0)
        central_widget.setLayout(central_layout)
        self.setCentralWidget(central_widget)

        self.lock_window_size()
        self.load_position()

        self.setAcceptDrops(True)

    @Slot()
    def lock_window_size(self) -> None:
        self.setFixedSize(600, 400)

    @Slot()
    def unlock_window_size(self) -> None:
        self.setMaximumSize(self.screen().availableSize())
        self.setMinimumSize(
            min(self.screen().availableSize().width(), 1260),
            min(self.screen().availableSize().height(), 675),
        )

        self.resize(self.centralWidget().sizeHint())  # ty: ignore[missing-union-attribute]

    @Slot()
    def load_layout(self) -> None:
        layout = self.io_manager.load_layout()
        if layout is not None:
            self.get_active_painter().biplot_grid.update_layout(layout.grid)

    @Slot()
    def change_layout_directory(self) -> None:
        dir = QFileDialog.getExistingDirectory(
            None,
            'Select Default Layout Directory',
            str(get_painter_layout_directory()),
            QFileDialog.Option.ShowDirsOnly,
        )
        if not dir:
            return

        try:
            set_painter_layout_directory(Path(dir))
        except PermissionError:
            QMessageBox.warning(
                self, 'Error', 'Error accessing directory, please try another directory'
            )

    @Slot()
    def reset_layout_directory(self) -> None:
        reset_painter_layout_directory()

    def get_active_painter(self) -> Painter:
        return self.painter_tabs.currentWidget()  # ty: ignore[invalid-explicit-return]

    @Slot()
    def subsample(self) -> None:
        n, ok = subsample_dialog(
            self, total_events=self.get_active_painter().state['visible'].sum()
        )
        if ok:
            self.get_active_painter().handle_menu_action(MenuAction.SUBSAMPLE, {'n': n})

    @Slot()
    def resize_plots(self) -> None:
        resolution, ok = resize_plot_dialog(self)
        if ok:
            set_resolution(resolution)
            self.resizeTriggered.emit()

    @Slot()
    def change_default_highlight_size(self) -> None:
        size, ok = default_highlight_size_dialog(self)
        if ok:
            set_default_highlight_size(size)

    @Slot()
    def change_zoom(self) -> None:
        resolution, ok = zoom_plot_dialog(self)
        if ok:
            set_zoom_resolution(resolution)
            self.zoomUpdated.emit()

    @Slot()
    def rescale_plots(self) -> None:
        dialog = PlotScaleDialog(
            data=self.get_active_painter().data,
            parent=self,
        )

        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.rescaleTriggered.emit(dialog.scale_config)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        self.io_manager.open_files_from_urls(urls)

    @Slot()
    def copy_ip_template(self):
        if self.painter_tabs.count() == 1:
            channels = self.get_active_painter().data.fluoro_channels
        elif self.painter_tabs.count() > 1:
            dialog = TubeSelector(self.painter_tabs.painters_, 'Copy IP Template', self)

            if dialog.exec() == QDialog.DialogCode.Accepted:
                selected_channels = (
                    tube.data.fluoro_channels for tube in dialog.selected_tubes
                )
                channels = sort_channels(set(chain(*(selected_channels))))
            else:
                return

        copy_report_template(channels)

    @Slot()
    def add_row(self) -> None:
        n_rows, ok = add_row_dialog(self)

        if ok:
            self.get_active_painter().biplot_grid.add_rows(n_rows)

    @Slot()
    def add_column(self) -> None:
        n_cols, ok = add_column_dialog(self)

        if ok:
            self.get_active_painter().biplot_grid.add_columns(n_cols)

    def configure_menu_bar(self):
        def _palette_option(palette: str) -> QAction:
            action = QAction(
                palette,
                self,
                checkable=True,
                checked=(palette == get_color_palette()),
            )
            action.triggered.connect(lambda: self.set_color_palette(action.text()))
            self.colorPaletteChanged.connect(
                lambda: action.setChecked(get_color_palette() == action.text())
            )
            return action

        menu_bar = self.menuBar()

        # File Menu
        file_menu = menu_bar.addMenu('&File')

        new_case_action = QAction('&New Case', self)
        new_case_action.setShortcut(QKeySequence('Ctrl+N'))
        new_case_action.triggered.connect(self.open_new_case)
        file_menu.addAction(new_case_action)

        file_menu.addSeparator()

        open_file_action = QAction('&Open File(s)', self)
        open_file_action.setShortcut(QKeySequence.StandardKey.Open)
        open_file_action.triggered.connect(self.io_manager.open_files_dialog)
        file_menu.addAction(open_file_action)

        open_dir_action = QAction('Open Directory', self)
        open_dir_action.setShortcut(QKeySequence('Ctrl+Shift+O'))
        open_dir_action.triggered.connect(self.io_manager.open_dir_dialog)
        file_menu.addAction(open_dir_action)

        file_menu.addSeparator()

        save_session_action = QAction('&Save Session As', self, enabled=False)
        save_session_action.triggered.connect(
            lambda: self.io_manager.save_session(self.get_active_painter())
        )
        self.painter_tabs.currentChanged.connect(
            lambda: save_session_action.setEnabled(self.painter_tabs.count() > 0)
        )
        file_menu.addAction(save_session_action)

        export_fcs_action = QAction(
            '&Export Deidentified FCS File', self, enabled=False
        )
        export_fcs_action.triggered.connect(
            lambda: self.io_manager.export_fcs(self.get_active_painter())
        )
        self.painter_tabs.currentChanged.connect(
            lambda: export_fcs_action.setEnabled(
                (self.painter_tabs.count() > 0)
                and (self.get_active_painter().fcs is not None)
            )
        )
        file_menu.addAction(export_fcs_action)

        file_menu.addSeparator()
        file_info_action = QAction('File Info', self, enabled=False)
        file_info_action.triggered.connect(
            lambda: file_info_dialog(self, self.get_active_painter().data).exec()
        )
        self.painter_tabs.currentChanged.connect(
            lambda: file_info_action.setEnabled(self.painter_tabs.count() > 0)
        )
        file_menu.addAction(file_info_action)

        close_current_tab = QAction('Close Current Tab', self, enabled=False)
        close_current_tab.setShortcut(QKeySequence('Ctrl+W'))
        close_current_tab.triggered.connect(
            lambda: self.painter_tabs.tabCloseRequested.emit(
                self.painter_tabs.currentIndex()
            )
        )
        self.painter_tabs.currentChanged.connect(
            lambda: close_current_tab.setEnabled(self.painter_tabs.count() > 0)
        )
        file_menu.addAction(close_current_tab)

        close_all_tabs = QAction('Close All Tabs', self, enabled=False)
        close_all_tabs.setShortcut(QKeySequence('Ctrl+Shift+W'))
        close_all_tabs.triggered.connect(self.painter_tabs.close_all_tabs)
        self.painter_tabs.currentChanged.connect(
            lambda: close_all_tabs.setEnabled(self.painter_tabs.count() > 0)
        )
        file_menu.addAction(close_all_tabs)

        file_menu.addSeparator()

        exit_action = QAction('E&xit', self)
        exit_action.setShortcut('Ctrl+Q')
        exit_action.setMenuRole(QAction.MenuRole.NoRole)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # Paint Menu
        paint_menu = menu_bar.addMenu('&Paint')
        paint_menu.setEnabled(False)
        self.painter_tabs.currentChanged.connect(
            lambda: paint_menu.setEnabled(self.painter_tabs.count() > 0)
        )
        subsample_action = QAction('Subsample Data...', self)
        subsample_action.triggered.connect(self.subsample)
        paint_menu.addAction(subsample_action)

        # Plot Menu
        plot_menu = menu_bar.addMenu('Plot')
        color_palette_menu = QMenu('Color Palette')
        palette_options = [_palette_option(palette) for palette in COLOR_RGB_MAPS]
        color_palette_menu.addActions(palette_options)

        plot_menu.addMenu(color_palette_menu)

        change_default_highlight_size = QAction('Adjust Default Highlight Size', self)
        change_default_highlight_size.triggered.connect(
            self.change_default_highlight_size
        )
        plot_menu.addAction(change_default_highlight_size)

        plot_menu.addSeparator()
        resize_action = QAction('Adjust Plot Size', self)
        resize_action.triggered.connect(self.resize_plots)
        plot_menu.addAction(resize_action)
        rescale_action = QAction('Adjust Plot Scaling', self)
        rescale_action.triggered.connect(self.rescale_plots)
        plot_menu.addAction(rescale_action)
        change_zoom_action = QAction('Adjust Plot Zoom', self)
        change_zoom_action.triggered.connect(self.change_zoom)
        plot_menu.addAction(change_zoom_action)

        # Layout Menu
        layout_menu = menu_bar.addMenu('&Layout')
        layout_menu.setEnabled(False)
        self.painter_tabs.currentChanged.connect(
            lambda: layout_menu.setEnabled(self.painter_tabs.count() > 0)
        )
        save_layout_action = QAction('Save Layout...', self)
        save_layout_action.triggered.connect(
            lambda: self.io_manager.save_layout(self.get_active_painter())
        )
        layout_menu.addAction(save_layout_action)

        load_layout_action = QAction('Load Layout', self)
        load_layout_action.triggered.connect(self.load_layout)
        layout_menu.addAction(load_layout_action)

        layout_menu.addSeparator()
        add_biplot_row_action = QAction('Add Row(s)', self)
        add_biplot_row_action.triggered.connect(self.add_row)
        layout_menu.addAction(add_biplot_row_action)
        add_biplot_column_action = QAction('Add Column(s)', self)
        add_biplot_column_action.triggered.connect(self.add_column)
        layout_menu.addAction(add_biplot_column_action)
        fill_empty_cell_action = QAction('Fill Empty Grid Cells', self)
        fill_empty_cell_action.triggered.connect(
            lambda: self.get_active_painter().fill_empty_cells()
        )
        layout_menu.addAction(fill_empty_cell_action)
        remove_empty_cells_action = QAction('Remove Empty Biplots', self)
        remove_empty_cells_action.triggered.connect(
            lambda: self.get_active_painter().remove_empty_biplots()
        )
        layout_menu.addAction(remove_empty_cells_action)

        layout_menu.addSeparator()

        change_layout_directory = QAction('Change Default Layout Directory', self)
        change_layout_directory.triggered.connect(self.change_layout_directory)
        layout_menu.addAction(change_layout_directory)

        reset_layout_directory = QAction('Reset Layout Directory', self)
        reset_layout_directory.triggered.connect(self.reset_layout_directory)
        layout_menu.addAction(reset_layout_directory)

        # Analyze Menu
        analyze_menu = menu_bar.addMenu('&Analyze')
        analyze_menu.setEnabled(False)
        self.painter_tabs.currentChanged.connect(
            lambda: analyze_menu.setEnabled(self.painter_tabs.count() > 0)
        )
        pca_action = QAction('PCA', self)
        pca_action.triggered.connect(lambda: self.get_active_painter().start_pca())
        analyze_menu.addAction(pca_action)
        umap_action = QAction('UMAP', self)
        umap_action.triggered.connect(lambda: self.get_active_painter().start_umap())
        analyze_menu.addAction(umap_action)

        # Reporting Menu
        reporting_menu = menu_bar.addMenu('&Reporting')
        reporting_menu.setEnabled(False)
        self.painter_tabs.currentChanged.connect(
            lambda: reporting_menu.setEnabled(self.painter_tabs.count() > 0)
        )
        generate_ip_template = QAction('Copy IP Template', self)
        generate_ip_template.triggered.connect(self.copy_ip_template)
        reporting_menu.addAction(generate_ip_template)
        export_pdf = QAction('Export Report PDF', self)
        export_pdf.setShortcut(QKeySequence('Ctrl+P'))
        export_pdf.triggered.connect(
            lambda: self.io_manager.export_to_pdf(
                self.painter_tabs.painters_, parent=self
            )
        )
        reporting_menu.addAction(export_pdf)

        # Help Menu
        help_menu = menu_bar.addMenu('&Help')

        shortcut_help_action = QAction('Shortcuts', self)
        shortcut_help_action.setShortcut(QKeySequence('?'))
        shortcut_help_action.triggered.connect(lambda: shortcut_dialog(self).exec())
        help_menu.addAction(shortcut_help_action)

        about_action = QAction('About PytoPaint', self)
        about_action.setMenuRole(QAction.MenuRole.NoRole)
        about_action.triggered.connect(lambda: about_dialog(self))
        help_menu.addAction(about_action)

    @Slot()
    def open_new_case(self):
        self.painter_tabs.close_all_tabs()
        self.io_manager.open_case_dialog()

    def closeEvent(self, event):
        set_window_position(self.pos())
        return super().closeEvent(event)

    def set_color_palette(self, palette: str) -> None:
        if palette != get_color_palette():
            set_color_palette(palette)
            self.colorPaletteChanged.emit()

    def load_position(self) -> None:
        position = get_window_position()
        self.move(position.x(), position.y())


def main(args: list[str]):
    DEV_ARG = '--dev'
    freeze_support()

    QCoreApplication.setOrganizationName('AYSung')
    QCoreApplication.setApplicationName('PytoPaint')

    app = QApplication(sys.argv)
    QGuiApplication.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    window = MainWindow()
    window.show()

    if DEV_ARG in args:
        import cProfile
        import pstats

        profiler = cProfile.Profile()
        profiler.enable()

    exit_code = app.exec()
    app.clipboard().clear()

    if DEV_ARG in args:
        profiler.disable()
        stats = pstats.Stats(profiler).sort_stats('cumulative')
        stats.print_stats(30)
        profiler.dump_stats('app.prof')

    sys.exit(exit_code)


if __name__ == '__main__':
    main(sys.argv[1:])
