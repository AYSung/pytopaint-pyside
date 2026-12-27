# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

import re
from collections.abc import Iterable

PHYSICAL_PARAMETERS = ['FSC-A', 'FSC-H', 'SSC-A', 'SSC-H', 'SSC-B-A', 'SSC-B-H']


def sort_channels(channels: Iterable[str]) -> list[str]:
    light_scatter_channels = list(filter(lambda x: x in channels, PHYSICAL_PARAMETERS))
    marker_channels = sorted(
        [
            channel
            for channel in channels
            if channel not in PHYSICAL_PARAMETERS + ['Time']
        ],
        key=_cd_sort_key,
    )
    time_channel = ['Time'] if 'Time' in channels else []

    return light_scatter_channels + marker_channels + time_channel


def _cd_sort_key(marker: str) -> tuple[int | float, str]:
    if (match := re.match(r'CD(\d+) ?', marker)) is not None:
        return (int(match.group(1)), marker)
    else:
        return (float('inf'), marker)


def clean_marker_name(marker: str) -> str:
    if marker.startswith('CD'):
        if marker == 'CD45 RA' or marker == 'CD45 RO':
            return marker
        elif cd_markers := re.findall(r'CD\D*(\d+\w*)', marker):
            return '/'.join([f'CD{cd_marker}' for cd_marker in cd_markers])
        else:
            return marker
    else:
        if 'lambda' in marker.lower():
            return 'Lambda'
        elif 'kappa' in marker.lower():
            return 'Kappa'
        elif marker.lower() == 'tdt':
            return 'TdT'
        elif marker.lower() == 'mpo':
            return 'MPO'
        else:
            return marker
