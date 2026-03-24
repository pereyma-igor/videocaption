# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path.cwd()
styles_dir = project_root / "styles"

datas = []
if styles_dir.exists():
    datas.append((str(styles_dir), "styles"))

hiddenimports = [
    "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets",
    "faster_whisper",
    "ctranslate2",
]

block_cipher = None

a = Analysis(
    ["app.py"],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VideoCaption",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="VideoCaption",
)
