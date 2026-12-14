# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, copy_metadata


a = Analysis(
    ['pytopaint/main.py'],
    pathex=[],
    binaries=[],
    datas=[('./pytopaint/resources', './pytopaint/resources')] + copy_metadata('pynndescent'),
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest', 'pyinstaller', 'pandas-stubs', 'snakeviz'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PytoPaint',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PytoPaint',
)
app = BUNDLE(
    coll,
    name='PytoPaint.app',
    icon=None,
    bundle_identifier=None,
)
