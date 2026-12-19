# -*- mode: python ; coding: utf-8 -*-
import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent
MSYS_PREFIX = Path(sys.base_prefix)

datas = [
    (str(ROOT / "src" / "stacks" / "assets"), "stacks/assets"),
]
binaries = []

# License files
app_license = ROOT / "LICENSE"
if app_license.is_file():
    datas.append((str(app_license), "."))

installer_license = ROOT / "packaging" / "windows" / "installer" / "LICENSE"
if installer_license.is_file():
    datas.append((str(installer_license), "licenses/GTKwinInstaller"))

# Compiled gettext translations
for mo_file in sorted((ROOT / "po").glob("*/LC_MESSAGES/stacks.mo")):
    lang = mo_file.parent.parent.name
    datas.append((str(mo_file), f"stacks/locale/{lang}/LC_MESSAGES"))

# Ensure Libadwaita typelib and DLL are bundled even if PyInstaller lacks a hook for Adw
typelib_dir = MSYS_PREFIX / "lib" / "girepository-1.0"
adw_typelib = typelib_dir / "Adw-1.typelib"
if adw_typelib.is_file():
    datas.append((str(adw_typelib), "gi_typelibs"))

bin_dir = MSYS_PREFIX / "bin"
for adw_dll in sorted(bin_dir.glob("libadwaita-1-*.dll")):
    binaries.append((str(adw_dll), "."))

a = Analysis(
    [str(ROOT / "src" / "stacks" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "gi.repository.Adw",
        "gi.repository.Gdk",
        "gi.repository.GdkPixbuf",
        "gi.repository.Gio",
        "gi.repository.GLib",
        "gi.repository.Gsk",
        "gi.repository.Gtk",
        "gi.repository.Pango",
        "websockets",
    ],
    hookspath=[],
    hooksconfig={
        "gi": {
            "icons": ["Adwaita", "hicolor"],
            "themes": ["Default"],
            "languages": ["cs", "de", "en", "es", "fr", "it", "ja", "pl", "ru", "zh_CN"],
            "module-versions": {
                "Gtk": "4.0",
                "Gdk": "4.0",
                "Gsk": "4.0",
                "Adw": "1",
            },
        },
    },
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Stacks",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=os.environ.get("STACKS_DEBUG_CONSOLE") == "1",
    contents_directory=".",
    icon=str(ROOT / "src" / "stacks" / "assets" / "icons" / "eu.wzium.Stacks.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Stacks",
)
