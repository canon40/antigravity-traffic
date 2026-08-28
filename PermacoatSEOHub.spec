# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['flask', 'dotenv', 'bs4', 'httpx', 'requests']
hiddenimports += collect_submodules('flask')


a = Analysis(
    ['D:/@code/anty traffic/hub_desktop.py'],
    pathex=['D:/@code/anty traffic'],
    binaries=[],
    datas=[('templates', 'templates'), ('static', 'static'), ('data', 'data'), ('vercel_traffic', 'vercel_traffic'), ('config.defaults.json', '.'), ('products.json', '.'), ('.env.example', '.'), ('D:/@code/anty traffic/build/javis_pack', 'javis')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['playwright', 'gunicorn'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PermacoatSEOHub',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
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
    name='PermacoatSEOHub',
)
