from pathlib import Path

from pytopaint.io import (
    IOPaths,
    _contains_filter_string,
    _is_valid_filetype,
    _painter_sort_key,
    _scrub_metadata,
    extract_case_number,
    filter_valid_files,
    get_child_files,
)


def test_io_paths():
    io_paths = IOPaths()
    home_dir = str(Path.home())
    assert io_paths.home == Path.home()

    assert io_paths.last_case_dir == home_dir
    assert io_paths.last_case_parent_dir == home_dir
    assert io_paths.last_file_dir == home_dir
    assert io_paths.last_file_parent_dir == home_dir
    assert io_paths.last_save_dir == home_dir

    io_paths.set_file_dir(Path('test/path/to/first/file/'))
    io_paths.set_file_parent_dir(Path('test/path/to/first/'))
    assert io_paths.last_case_dir == home_dir
    assert io_paths.last_case_parent_dir == 'test/path/to/first'
    assert io_paths.last_file_dir == 'test/path/to/first/file'
    assert io_paths.last_file_parent_dir == 'test/path/to/first'

    io_paths = IOPaths()
    io_paths.set_case_dir(Path('test/path/to/case/'))
    io_paths.set_case_parent_dir(Path('test/path/to/'))
    assert io_paths.last_case_dir == 'test/path/to/case'
    assert io_paths.last_case_parent_dir == 'test/path/to'
    assert io_paths.last_file_dir == 'test/path/to/case'
    assert io_paths.last_file_parent_dir == 'test/path/to'

    io_paths.set_file_dir(Path('test/path/to/different/file/'))
    io_paths.set_file_parent_dir(Path('test/path/to/different/'))
    assert io_paths.last_case_dir == 'test/path/to/case'
    assert io_paths.last_case_parent_dir == 'test/path/to'
    assert io_paths.last_file_dir == 'test/path/to/different/file'
    assert io_paths.last_file_parent_dir == 'test/path/to/different'

    io_paths.reset_case_dir()
    assert io_paths.last_case_dir == home_dir
    assert io_paths.last_case_parent_dir == 'test/path/to'
    assert io_paths.last_file_dir == 'test/path/to/different/file'
    assert io_paths.last_file_parent_dir == 'test/path/to/different'

    io_paths.set_save_dir('test/path/to/save/file/')
    assert io_paths.last_case_dir == home_dir
    assert io_paths.last_case_parent_dir == 'test/path/to'
    assert io_paths.last_file_dir == 'test/path/to/different/file'
    assert io_paths.last_file_parent_dir == 'test/path/to/different'
    assert io_paths.last_save_dir == 'test/path/to/save/file/'


def test_is_valid_filetype():
    assert _is_valid_filetype(Path('test.fcs'))
    assert _is_valid_filetype(Path('test.FCS'))
    assert _is_valid_filetype(Path('test.h5ad'))
    assert _is_valid_filetype(Path('test.H5AD'))
    assert not _is_valid_filetype(Path('test'))
    assert not _is_valid_filetype(Path('test.docx'))
    assert not _is_valid_filetype(Path('test/'))


def test_contains_filter_string():
    assert _contains_filter_string(Path('test.fcs'))
    assert _contains_filter_string(Path('test.h5ad'))
    assert not _contains_filter_string(Path('test_BLANK.fcs'))
    assert not _contains_filter_string(Path('test_viability.fcs'))
    assert not _contains_filter_string(Path('test_CELL COUNT.fcs'))


def test_get_child_files():
    assert get_child_files(Path('tests/resources/')) == [
        Path('tests/resources/cytek_22_bit.fcs'),
        Path('tests/resources/normal_01_B.fcs'),
    ]
    assert get_child_files(Path('tests/resources/layouts')) == []


def test_filter_valid_files():
    assert filter_valid_files(
        [
            Path('tests/resources/layouts/test.yml'),
            Path('tests/resources/normal_01_B.fcs'),
        ]
    ) == [Path('tests/resources/normal_01_B.fcs')]
    assert (
        filter_valid_files(
            [
                Path('tests/resources/layouts/test.yml'),
                Path('tests/resources/non-existent-file.fcs'),
            ]
        )
        == []
    )


def test_scrub_metadata():
    assert _scrub_metadata(
        {
            'beginanalysis': 'test',
            'spill': 'test',
            'mode': 'test',
            'test': 'test',
        }
    ) == {'beginanalysis': 'test', 'spill': 'test', 'mode': 'test'}
    assert _scrub_metadata(
        {
            'beginanalysis': 'test',
            'spill': 'test',
            'mode': 'test',
            'test': 'test',
            'p1r': 'test',
            'p1n': 'test',
            'P13R': 'test',
            'p13s': 'test',
        }
    ) == {
        'beginanalysis': 'test',
        'spill': 'test',
        'mode': 'test',
        'p1r': 'test',
        'P13R': 'test',
    }


def test_painter_sort_key():
    assert _painter_sort_key('B CELL') == (0, 'B CELL')
    assert _painter_sort_key('CUSTOM1') == (float('inf'), 'CUSTOM1')
    assert _painter_sort_key('VS38c') == (5, 'VS38C')

    assert sorted(
        ['CUSTOM2', 'CUSTOM1', 'AML-MDS', 'B CELL', 'BMS', 'T CELL'],
        key=_painter_sort_key,
    ) == [
        'B CELL',
        'T CELL',
        'BMS',
        'AML-MDS',
        'CUSTOM1',
        'CUSTOM2',
    ]


def test_extract_case_number():
    assert extract_case_number('24 1234') == 'IP24-1234'
    assert extract_case_number('26-1234') == 'IP26-1234'
    assert extract_case_number('22-1234 abcd') == 'IP22-1234'
    assert extract_case_number('test directory') == ''
