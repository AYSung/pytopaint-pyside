# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

import re
import traceback
from collections.abc import Iterable
from io import BytesIO
from itertools import chain
from pathlib import Path

import anndata as ad
import flowio
import yaml
from PySide6.QtCore import QObject, QUrl, Signal, Slot
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QProgressDialog,
)

from pytopaint.config import get_painter_layout_directory
from pytopaint.flowdata import FlowData
from pytopaint.layout import LayoutConfig
from pytopaint.reporting import generate_pdf
from pytopaint.widgets.dialogs import TubeSelector
from pytopaint.widgets.painter import Painter


class IOPaths:
    _last_file: Path | None
    _last_file_parent: Path | None
    _last_case: Path | None
    _last_case_parent: Path | None
    _last_save: Path | None

    def __init__(self):
        self._last_file = None
        self._last_file_parent = None
        self._last_case = None
        self._last_case_parent = None
        self._last_save = None

    @property
    def home(self) -> Path:
        return Path.home()

    @property
    def last_file_dir(self) -> str:
        return str(
            self._last_file
            or self._last_file_parent
            or self._last_case
            or self._last_case_parent
            or self.home
        )

    @property
    def last_file_parent_dir(self) -> str:
        return str(self._last_file_parent or self._last_case_parent or self.home)

    @property
    def last_case_dir(self) -> str:
        return str(self._last_case or self.home)

    @property
    def last_case_parent_dir(self) -> str:
        return str(self._last_case_parent or self._last_file_parent or self.home)

    @property
    def last_save_dir(self) -> str:
        return str(self._last_save or self.home)

    def reset_case_dir(self) -> None:
        self._last_case = None

    def set_case_dir(self, path: Path) -> None:
        self._last_case = path

    def set_case_parent_dir(self, path: Path) -> None:
        self._last_case_parent = path

    def set_file_dir(self, path: Path) -> None:
        self._last_file = path

    def set_file_parent_dir(self, path: Path) -> None:
        self._last_file_parent = path

    def set_save_dir(self, path: Path) -> None:
        self._last_save = path


class IOManager(QObject):
    filesOpened = Signal(object)
    finished = Signal(bool)

    saved_paths: IOPaths

    def __init__(self, parent=None):
        super().__init__(parent)
        self.saved_paths = IOPaths()
        self.file_parsers = {'.fcs': open_fcs, '.h5ad': open_session}

    @Slot()
    def reset_case_dir(self):
        self.saved_paths.reset_case_dir()

    def open_files(self, files: list[Path]) -> None:
        progress = QProgressDialog(
            'Opening files...',
            'Cancel',
            0,
            len(files),
            self.parent(),  # ty: ignore[invalid-argument-type]
        )
        painters = []

        progress.open()
        self.finished.emit(False)
        for i, file in enumerate(files, start=1):
            if progress.wasCanceled():
                break

            try:
                painter = self.file_parsers[file.suffix.lower()](file)
                painters.append(painter)
            except Exception:
                print(f'Error opening {file}')
                traceback.print_exc()
            finally:
                progress.setValue(i)
                QApplication.processEvents()

        self.filesOpened.emit(sort_painters(painters))
        self.finished.emit(True)

    @Slot()
    def open_files_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            None,
            'Select File(s)',
            self.saved_paths.last_file_dir,
            'Flow Data (*.fcs *.h5ad)',
        )

        paths = filter_valid_files(map(Path, files))
        if not paths:
            return

        self.open_files(paths)
        last_file = paths[-1]
        self.saved_paths.set_file_dir(last_file.parent)
        self.saved_paths.set_file_parent_dir(last_file.parent.parent)

    @Slot()
    def open_dir_dialog(self) -> None:
        dir = QFileDialog.getExistingDirectory(
            None,
            'Select Directory',
            self.saved_paths.last_file_parent_dir,
            QFileDialog.Option.ShowDirsOnly,
        )
        if not dir:
            return

        dir = Path(dir)
        self.saved_paths.set_file_parent_dir(dir.parent)
        files = get_child_files(dir)

        if not files:
            return

        self.open_files(files)
        self.saved_paths.set_file_dir(dir)

    @Slot()
    def open_case_dialog(self) -> None:
        dir = QFileDialog.getExistingDirectory(
            None,
            'Select Case Directory',
            self.saved_paths.last_case_parent_dir,
            QFileDialog.Option.ShowDirsOnly,
        )

        if not dir:
            return

        dir = Path(dir)
        self.saved_paths.set_case_parent_dir(dir.parent)
        files = get_child_files(dir)

        if not files:
            return

        self.open_files(files)
        self.saved_paths.set_case_dir(dir)

    def open_files_from_urls(self, urls: list[QUrl]) -> None:
        paths = get_files_from_urls(urls)
        if paths:
            self.open_files(paths)
            last_file = paths[-1]
            self.saved_paths.set_file_dir(last_file.parent)
            self.saved_paths.set_file_parent_dir(last_file.parent.parent)

    @Slot()
    def export_fcs(self, painter: Painter) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            parent=None,
            caption='Export Deidentified FCS',
            dir=self.saved_paths.last_save_dir,
            filter='FCS (*.fcs)',
        )
        if not file_path:
            return

        if painter.fcs is None:
            raise NotImplementedError
            # TODO: allow h5ad to export to fcs

        sample: flowio.FlowData = painter.fcs
        event_mask = painter.state['visible']
        event_matrix = sample.as_array()[event_mask]

        stream = BytesIO()
        flowio.create_fcs(
            stream,
            event_matrix.flatten(),
            sample.pnn_labels,
            opt_channel_names=sample.pns_labels,
            metadata_dict=_scrub_metadata(sample.text),
        )
        stream.seek(0)

        with open(file_path, 'wb') as f:
            f.write(stream.getbuffer())

        self.saved_paths.set_save_dir(Path(file_path).parent)

    @Slot()
    def save_session(self, painter: Painter) -> None:
        painter.update_flowdata_state()

        file_path, _ = QFileDialog.getSaveFileName(
            parent=None,
            caption='Save Session',
            dir=self.saved_paths.last_save_dir,
            filter='H5AD (*.h5ad)',
        )
        if not file_path:
            return

        temp_data = painter.data.adata.copy()
        temp_data.layers.clear()
        temp_data.write(filename=file_path, compression='gzip')

        self.saved_paths.set_save_dir(Path(file_path).parent)

    @Slot()
    def load_layout(self) -> LayoutConfig | None:
        file_path, _ = QFileDialog.getOpenFileName(
            None, 'Load Layout', str(get_painter_layout_directory()), 'YAML (*.yml)'
        )
        if not file_path:
            return

        return LayoutConfig.from_yaml(Path(file_path))

    def save_layout(self, painter: Painter) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            parent=None,
            caption='Save Layout',
            dir=str(get_painter_layout_directory()),
            filter='YAML (*.yml)',
        )
        if not file_path:
            return

        with open(file_path, 'w') as f:
            yaml.safe_dump(
                painter.layout_to_yaml(),
                f,
                default_flow_style=None,
                sort_keys=False,
                explicit_start=True,
            )

    def export_to_pdf(self, tubes: list[Painter], parent=None) -> None:
        if len(tubes) > 1:
            dialog = TubeSelector(
                tubes,
                'Select Tubes',
                parent,
            )

            if dialog.exec() == QDialog.DialogCode.Accepted:
                tubes = dialog.selected_tubes
            else:
                return

        export_dir = self.saved_paths.last_case_dir
        case_number = extract_case_number(Path(export_dir).name)

        file_path, _ = QFileDialog.getSaveFileName(
            parent=None,
            caption='Export PDF Report',
            dir=export_dir + f'/{case_number}',
            filter='PDF (*.pdf)',
        )

        if not file_path:
            return

        generate_pdf(file_path, tubes)


def open_fcs(file: Path) -> Painter:
    fcs = flowio.FlowData(file)
    return Painter.from_fcs(fcs)


def open_session(file: Path) -> Painter:
    adata = ad.io.read_h5ad(file)
    return Painter(FlowData(adata))


def get_child_files(dir: Path) -> list[Path]:
    return list(filter(_contains_filter_string, filter(_is_valid_file, dir.iterdir())))


def _contains_filter_string(path: Path) -> bool:
    return not any(s in path.stem.lower() for s in ['blank', 'viability', 'cell count'])


def _is_valid_filetype(path: Path) -> bool:
    return path.suffix.lower() in ['.fcs', '.h5ad']


def _is_valid_file(path: Path) -> bool:
    return path.is_file() and _is_valid_filetype(path) and not path.stem.startswith('.')


def filter_valid_files(files: Iterable[Path]) -> list[Path]:
    return list(filter(_is_valid_file, files))


def get_files_from_urls(urls: list[QUrl]) -> list[Path]:
    def _expand_url(url: QUrl) -> Iterable[Path]:
        path = Path(url.toLocalFile())
        if path.is_dir():
            return get_child_files(path)
        elif _is_valid_file(path):
            return [path]
        else:
            return []

    return list(chain(*map(_expand_url, urls)))


def _scrub_metadata(metadata: dict[str, str]) -> dict[str, str]:
    return {
        k: v.strip()
        for k, v in metadata.items()
        if k
        in flowio.fcs_keywords.FCS_STANDARD_REQUIRED_KEYWORDS + ['spill', 'spillover']
        or (re.search(r'p\d+r', k, re.IGNORECASE))
    }


def extract_case_number(dir: str) -> str:
    match = re.search(r'(\d{2})\D(\d{4}) ?.*', dir)
    if match is None:
        return ''
    else:
        return f'IP{match.group(1)}-{match.group(2)}'


def sort_painters(painters: list[Painter]) -> list[Painter]:
    return sorted(
        painters,
        key=lambda x: _painter_sort_key(x.data.tube),
    )


TUBE_SORT_KEYS = {
    k: i
    for i, k in enumerate(
        [
            'B CELL',
            'T CELL',
            'BMS',
            'AML-MDS',
            'MMIC',
            'VS38C',
            'BLL-REFLEX MRD TUBE',
            'CART-19 TUBE 3',
            'CART-19 TUBE 4',
            'T-ALL REFLEX TUBE',
            'BM T-LL REFLEX TUBE',
            'MPO TUBE',
            'MPO ISO',
            'TDT TUBE',
            'TDT ISO',
            'CLL REFLEX TUBE',
            'HC REFLEX TUBE',
            'MYCOSIS TUBE',
            'HES TUBE',
        ]
    )
}


def _painter_sort_key(tube: str) -> tuple[int | float, str]:
    return (TUBE_SORT_KEYS.get(tube.upper(), float('inf')), tube.upper())
