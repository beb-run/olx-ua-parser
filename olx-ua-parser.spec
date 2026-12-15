# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building standalone olx-ua-parser.exe (CLI + Web UI)."""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.loops.asyncio",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "anyio._backends._asyncio",
    "httpx",
    "httpcore",
    "h2",
    "socksio",
    "certifi",
    "pydantic",
    "pydantic_core",
    "starlette",
    "fastapi",
    "rich._unicode_data",
]
hiddenimports += collect_submodules("rich._unicode_data")

datas = [
    ("olx_parser/web/static", "olx_parser/web/static"),
    ("olx_parser/fixtures/sample_offers.json", "olx_parser/fixtures"),
]
datas += collect_data_files("certifi")

a = Analysis(
    ["build_entry.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "_pytest"],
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
    name="olx-ua-parser",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
