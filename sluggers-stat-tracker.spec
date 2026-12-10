# -*- mode: python ; coding: utf-8 -*-

import sys

hiddenimports = []
if sys.platform == "win32":
    # bleak's Windows backend uses the winrt namespace packages, which
    # PyInstaller cannot always discover from the conditional import alone.
    try:
        from PyInstaller.utils.hooks import collect_submodules

        hiddenimports = collect_submodules("winrt")
    except Exception:
        hiddenimports = ["winrt"]


a = Analysis(
    ["stat_tracker.py"],
    pathex=[],
    binaries=[],
    datas=[
        ("Stat_Template_DO_NOT_REMOVE.xlsx", "."),
        ("MemoryHandling/team_branding.json", "MemoryHandling"),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="sluggers-stat-tracker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
