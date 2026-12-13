# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.


# ty: ignore[no-matching-overload, invalid-attribute-access]
# TODO: typing

from typing import Protocol

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import (
    QKeySequence,
    QShortcut,
)

from pytopaint.actions import MenuAction
from pytopaint.colors import Color


class PaintWidget(Protocol):
    menuActionTriggered: Signal = Signal(int, dict)
    active_color: Color


def configure_paint_shortcuts(widget: PaintWidget) -> None:

    def _color_shortcut(key: str, color: Color) -> None:
        shortcut = QShortcut(QKeySequence(key), widget)
        shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.SET_ACTIVE, {'color': color}
            )
        )

    def _toggle_highlight_shortcut(key: str, color: Color) -> None:
        shortcut = QShortcut(QKeySequence(f'Shift+{key}'), widget)
        shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.HIGHLIGHT, {'color': color}
            )
        )

    def _exact_zap_shortcut(key: str, color: Color) -> None:
        shortcut = QShortcut(QKeySequence(f'Ctrl+{key}'), widget)
        shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.EXACT_ZAP, {'color': color}
            )
        )

    def _zap_all_but_shortcut(key: str, color: Color) -> None:
        shortcut = QShortcut(QKeySequence(f'Ctrl+Shift+{key}'), widget)
        shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.ZAP_ALL_BUT, {'color': color}
            )
        )

    COLOR_SHORTCUTS = [
        ('F', Color.RED),
        ('D', Color.GREEN),
        ('S', Color.BLUE),
        ('V', Color.MAGENTA),
        ('C', Color.CYAN),
        ('X', Color.YELLOW),
        ('A', Color.WHITE),
    ]
    for key, color in COLOR_SHORTCUTS:
        _color_shortcut(key, color)
        _toggle_highlight_shortcut(key, color)
        _exact_zap_shortcut(key, color)
        _zap_all_but_shortcut(key, color)

    zap_all = QShortcut(QKeySequence('E'), widget)
    zap_all.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.ZAP_ALL, {})
    )

    toggle_all_highlights = QShortcut(QKeySequence('Shift+E'), widget)
    toggle_all_highlights.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.TOGGLE_ALL_HIGHLIGHTS, {})
    )

    increase_highlight_size = QShortcut(QKeySequence(Qt.Key.Key_Up), widget)
    increase_highlight_size.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.INCREASE_HIGHLIGHT_SIZE, {})
    )

    decrease_highlight_size = QShortcut(QKeySequence(Qt.Key.Key_Down), widget)
    decrease_highlight_size.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.DECREASE_HIGHLIGHT_SIZE, {})
    )

    undo_shortcut = QShortcut(QKeySequence.StandardKey.Undo, widget)
    undo_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.UNDO, {})
    )
    redo_shortcut = QShortcut(QKeySequence('Ctrl+Shift+Z'), widget)
    redo_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.REDO, {})
    )

    reset_shortcut = QShortcut(QKeySequence('Ctrl+Shift+R'), widget)
    reset_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.RESET, {})
    )
    unhide_all_shortcut = QShortcut(QKeySequence('Ctrl+R'), widget)
    unhide_all_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.UNHIDE_ALL, {})
    )

    hide_events_shortcut = QShortcut(QKeySequence('Backspace'), widget)
    hide_events_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(
            MenuAction.HIDE, {'color': widget.active_color}
        )
    )

    isolate_events_shortcut = QShortcut(QKeySequence('Return'), widget)
    isolate_events_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(
            MenuAction.ISOLATE, {'color': widget.active_color}
        )
    )

    hide_grey_shortcut = QShortcut(QKeySequence('Shift + Return'), widget)
    hide_grey_shortcut.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.HIDE, {'color': Color.GREY})
    )

    merge_all_states = QShortcut(QKeySequence('`'), widget)
    merge_all_states.activated.connect(
        lambda: widget.menuActionTriggered.emit(MenuAction.MERGE_ALL_STATES, {})
    )

    def _recall_state_shortcut(slot: int) -> None:
        recall_state_shortcut = QShortcut(QKeySequence(f'{slot + 1}'), widget)
        recall_state_shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.RECALL_STATE, {'slot': slot}
            )
        )

    def _store_state_shortcut(slot: int) -> None:
        store_state_shortcut = QShortcut(
            QKeySequence(f'Ctrl + Shift + {slot + 1}'), widget
        )
        store_state_shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.STORE_STATE, {'slot': slot, 'clear': True}
            )
        )

    def _append_color_to_state(slot: int) -> None:
        append_color_to_state_shortcut = QShortcut(
            QKeySequence(f'Ctrl + {slot + 1}'), widget
        )
        append_color_to_state_shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.APPEND_STATE,
                {'slot': slot, 'color': widget.active_color, 'clear': True},
            )
        )

    def _append_state_shortcut(slot: int) -> None:
        append_state_shortcut = QShortcut(QKeySequence(f'Shift + {slot + 1}'), widget)
        append_state_shortcut.activated.connect(
            lambda: widget.menuActionTriggered.emit(
                MenuAction.APPEND_STATE, {'slot': slot, 'clear': True}
            )
        )

    for slot in range(5):
        _recall_state_shortcut(slot)
        _append_state_shortcut(slot)
        _append_color_to_state(slot)
        _store_state_shortcut(slot)
