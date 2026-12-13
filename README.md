<div align="center">
  <img src="src/stacks/assets/icons/hicolor/scalable/apps/eu.wzium.Stacks.svg" alt="Stacks icon" width="128" height="128" />

  <h1>Stacks</h1>

  <p>
    <strong>An UNO-style card game client built for the GNOME desktop.</strong>
  </p>

  <p>
    <img src="https://img.shields.io/badge/GTK-4-4a86cf?style=plastic" alt="GTK 4" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=plastic" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/license-GPLv3-2ecc71?style=plastic" alt="GNU GPL v3 License" />
  </p>
</div>

## Preview

<div align="center">
  <img src="screenshot.png" alt="Stacks gameplay screenshot" width="820" />
</div>

## Features

- **Native GNOME Experience** - Built with GTK 4 and Libadwaita.
- **Singleplayer Mode** - Play against a computer opponent.
- **Online Multiplayer** - Connect to a [`stackslib`](https://github.com/workonfire/stackslib) WebSocket server, create or join rooms, play and chat with other players in real time.

## Requirements

- **Python** 3.10 or newer
- **GTK 4** and **Libadwaita 1** system libraries with GObject Introspection bindings (`PyGObject >= 3.42.0`)
- **[`stackslib`](https://github.com/workonfire/stackslib)** (installed automatically from Git)
- **`websockets`** (for multiplayer client/server communication)

## Installation & Running

### Arch Linux (AUR)

On Arch Linux (and Arch-based distributions), Stacks can be installed directly from the AUR:

- Release version ([`stacks-game`](https://aur.archlinux.org/packages/stacks-game)):

  ```bash
  yay -S stacks-game
  ```

- Latest development version from Git ([`stacks-game-git`](https://aur.archlinux.org/packages/stacks-game-git)):

  ```bash
  yay -S stacks-game-git
  ```

### From Source

1. **Clone the repository:**

   ```bash
   git clone https://github.com/workonfire/Stacks.git
   cd Stacks
   ```

2. **Create a virtual environment and install:**

   ```bash
   python -m venv --system-site-packages venv
   source venv/bin/activate
   pip install -e .
   ```

3. **Launch the game:**

   ```bash
   stacks
   ```

   Or via Python module execution:

   ```bash
   python -m stacks
   ```

## Building

<details>
<summary><strong>Linux</strong></summary>

### Python wheel

Ensure `gettext` (optional, only if you edited `.po` files) and `build` (`pip install build`) are installed:

```bash
# Optional: recompile translations
for po in po/*/LC_MESSAGES/stacks.po; do
  msgfmt -o "${po%.po}.mo" "$po"
done

python -m build --wheel
```

The resulting wheel is written to `dist/stacks-*.whl` and can be installed with `pip install dist/stacks-*.whl`.

</details>

<details>
<summary><strong>Windows (without installer — standalone build)</strong></summary>

Run the following commands inside an **MSYS2 UCRT64** shell:

1. **Install required MSYS2 packages:**

   ```bash
   pacman -S --needed \
     mingw-w64-ucrt-x86_64-python \
     mingw-w64-ucrt-x86_64-python-pip \
     mingw-w64-ucrt-x86_64-python-gobject \
     mingw-w64-ucrt-x86_64-gtk4 \
     mingw-w64-ucrt-x86_64-libadwaita \
     mingw-w64-ucrt-x86_64-librsvg \
     git
   ```

2. **Create a virtual environment and install Stacks with PyInstaller:**

   ```bash
   python -m venv --system-site-packages venv
   source venv/bin/activate
   pip install -e . pyinstaller
   ```

3. **Build the standalone directory:**

   ```bash
   pyinstaller --clean packaging/windows/stacks.spec
   ```

The built application is placed in `dist/Stacks/Stacks.exe` together with its bundled GTK 4 / Libadwaita runtime. Set `STACKS_DEBUG_CONSOLE=1` before running `pyinstaller` if you want a debug console window attached.

</details>

<details>
<summary><strong>Windows (with installer — GTKwinInstaller)</strong></summary>

The Windows installer is built using [`GTKwinInstaller`](https://github.com/oliwierwk/GTKwinInstaller), included as a Git submodule at `packaging/windows/installer`. Run the following commands inside an **MSYS2 UCRT64** shell:

1. **Clone with submodules** (or initialize them in an existing clone):

   ```bash
   git clone --recurse-submodules https://github.com/workonfire/Stacks.git
   cd Stacks
   ```

   If you already cloned the repository without submodules:

   ```bash
   git submodule update --init --recursive
   ```

2. **Install required MSYS2 packages** (Python, GTK 4 / Libadwaita, Rust GNU toolchain, build tools):

   ```bash
   pacman -S --needed \
     mingw-w64-ucrt-x86_64-python \
     mingw-w64-ucrt-x86_64-python-pip \
     mingw-w64-ucrt-x86_64-python-gobject \
     mingw-w64-ucrt-x86_64-gtk4 \
     mingw-w64-ucrt-x86_64-libadwaita \
     mingw-w64-ucrt-x86_64-librsvg \
     mingw-w64-ucrt-x86_64-pkgconf \
     mingw-w64-ucrt-x86_64-gcc \
     mingw-w64-ucrt-x86_64-vulkan-loader \
     mingw-w64-ucrt-x86_64-gettext-tools \
     mingw-w64-ucrt-x86_64-rust \
     zip make git
   ```

3. **Create a virtual environment and install Stacks with PyInstaller:**

   ```bash
   python -m venv --system-site-packages venv
   source venv/bin/activate
   pip install -e . pyinstaller
   ```

4. **Build the app and package the installer:**

   ```bash
   make -C packaging/windows/installer package-windows INSTALLER_ENV=../installer.env
   ```

Outputs are generated in `packaging/windows/installer/dist/`:

- `gtkwininstaller-setup.exe` — self-extracting Windows installer
- `gtkwininstaller-windows.zip` — portable ZIP archive

</details>

## Multiplayer Server

Stacks connects to any compatible `stackslib` WebSocket server (default address: `ws://127.0.0.1:8765`). To host a local server for testing:

```bash
stackslib-server --host 127.0.0.1 --port 8765
```

## License

This project is licensed under the **GNU General Public License v3.0**. Powered by [`stackslib`](https://github.com/workonfire/stackslib).
