# Copyright (C) 2026 Andrew Y. Sung
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

# This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

# You should have received a copy of the GNU General Public License along with this program. If not, see <https://www.gnu.org/licenses/>.

import re
from collections.abc import Iterable

PHYSICAL_PARAMETERS = ['FSC-A', 'FSC-H', 'SSC-A', 'SSC-H', 'SSC-B-A', 'SSC-B-H']


def sort_channels(channels: Iterable[str]) -> list[str]:
    light_scatter_channels = list(filter(lambda x: x in channels, PHYSICAL_PARAMETERS))
    cd_channels = sorted(
        [channel for channel in channels if channel.startswith('CD')], key=_cd_sort_key
    )

    non_cd_channels = sorted(
        [
            channel
            for channel in channels
            if not channel.startswith('CD')
            and channel not in PHYSICAL_PARAMETERS + ['Time']
        ]
    )
    time_channel = ['Time'] if 'Time' in channels else []

    return light_scatter_channels + cd_channels + non_cd_channels + time_channel


def _cd_sort_key(marker: str) -> int | float:
    if (match := re.match(r'CD\D*(\d+) ?', marker)) is not None:
        return int(match.group(1))
    else:
        return float('inf')


def clean_marker_name(marker: str) -> str:
    if marker.startswith('CD'):
        if marker == 'CD45 RA' or marker == 'CD45 RO':
            return marker
        elif (
            cd_marker := re.match(r'(CD\D*\d+\w*(\/CD\D*\d+\w*)?) ?', marker)
        ) is not None:
            return cd_marker.group(1)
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
