<div align="center">
  <img src="src/stacks/assets/icons/hicolor/scalable/apps/eu.wzium.Stacks.svg" alt="Stacks icon" width="128" height="128" />

  <h1>Stacks</h1>

  <p>
    <strong>Color-and-number-matching card game for GNOME.</strong>
  </p>

  <p>
    <img src="https://img.shields.io/badge/GTK-4-4a86cf?style=plastic" alt="GTK 4" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=plastic" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/license-GPLv3-2ecc71?style=plastic" alt="GNU GPL v3 License" />
    <a href="https://aur.archlinux.org/packages/stacks-game"><img src="https://img.shields.io/aur/version/stacks-game?style=plastic" alt="AUR version" /></a>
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
- **[`stackslib`](https://github.com/workonfire/stackslib)** (`>= 1.2.2`)
- **`websockets`** (for multiplayer client/server communication)
- **Meson** (`>= 1.1.0`), **Ninja**, and **gettext** (for building/installing from source)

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

2. **Build and install with Meson:**

   ```bash
   meson setup build --prefix="$HOME/.local"
   meson compile -C build
   meson install -C build
   ```

   Make sure `~/.local/bin` is in your `PATH` (for a system-wide installation, use `--prefix=/usr/local` and run `sudo meson install -C build`).

3. **Launch the game:**

   ```bash
   stacks
   ```

   Or run directly from the repository without installing (assuming `stackslib` and `websockets` are available):

   ```bash
   PYTHONPATH=src python -m stacks
   ```

## Building

<details>
<summary><strong>Linux (Meson)</strong></summary>

Ensure `meson`, `ninja`, and `gettext` are installed:

```bash
meson setup build --prefix=/usr
meson compile -C build
meson test -C build
meson install -C build --destdir=./dist
```

</details>

<details>
<summary><strong>Linux (AppImage)</strong></summary>

The AppImage is built using [`quick-sharun`](https://github.com/pkgforge-dev/Anylinux-AppImages) inside an Arch Linux environment so it bundles Python, GTK 4, Libadwaita, and `glibc` cleanly across Linux distributions (with host GPU driver forwarding via `cross-libc-dlopen`).

- **Recommended (clean Arch Linux container via Podman or Docker — matches GitHub Actions):**

  ```bash
  mkdir -p dist
  podman run --rm \
    --cap-add=SYS_PTRACE \
    --security-opt seccomp=unconfined \
    -v "$PWD:/workspace" \
    -w /workspace \
    -e OUTPATH=/workspace/dist \
    -e HOST_UID="$(id -u)" \
    -e HOST_GID="$(id -g)" \
    docker.io/library/archlinux:latest \
    /bin/sh -eu -c 'sh packaging/appimage/get-dependencies.sh && sh packaging/appimage/make-appimage.sh'
  ```

- **Directly on an Arch Linux host** (requires `patchelf` and Stacks already installed to `/usr`):

  ```bash
  sh packaging/appimage/make-appimage.sh
  ```

Outputs are placed in `dist/`:

- `Stacks-<version>-x86_64.AppImage` — portable AppImage executable
- `Stacks-<version>-x86_64.AppImage.zsync` — zsync delta update metadata
- `Stacks-<version>-x86_64.AppImage.sha256` — SHA-256 checksum

To test a pre-release AppImage from CI without pushing a tag, run the **Release AppImage** workflow manually via **Actions -> Release AppImage -> Run workflow** (`workflow_dispatch`) and download the uploaded artifact.

</details>

<details>
<summary><strong>Linux (Flatpak)</strong></summary>

Ensure `flatpak` and `flatpak-builder` are installed.

1. **Add Flathub and install the GNOME Platform and SDK runtimes:**

   ```bash
   flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
   flatpak install --user flathub org.gnome.Platform//51 org.gnome.Sdk//51
   ```

2. **Build and install locally:**

   ```bash
   flatpak-builder --user --install --force-clean flatpak-build packaging/flatpak/eu.wzium.Stacks.yml
   ```

   Launch the installed Flatpak:

   ```bash
   flatpak run eu.wzium.Stacks
   ```

   By default, the manifest builds the tagged release from GitHub. To build from your local working tree instead, change the `stacks` module source in `packaging/flatpak/eu.wzium.Stacks.yml` to:

   ```yaml
   sources:
     - type: dir
       path: ../..
   ```

3. **Create a standalone `.flatpak` bundle (optional):**

   ```bash
   flatpak-builder --force-clean --repo=flatpak-repo flatpak-build packaging/flatpak/eu.wzium.Stacks.yml
   mkdir -p dist
   flatpak build-bundle flatpak-repo dist/eu.wzium.Stacks.flatpak eu.wzium.Stacks
   ```

   The bundle is saved to `dist/eu.wzium.Stacks.flatpak` and can be installed with `flatpak install --user dist/eu.wzium.Stacks.flatpak`.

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
     mingw-w64-ucrt-x86_64-gettext-tools \
     mingw-w64-ucrt-x86_64-meson \
     mingw-w64-ucrt-x86_64-ninja \
     git
   ```

2. **Create a virtual environment and install dependencies (`websockets`, `stackslib`, `pyinstaller`):**

   ```bash
   python -m venv --system-site-packages venv
   source venv/bin/activate
   pip install websockets pyinstaller
   git clone --depth 1 --branch 1.2.2 https://github.com/workonfire/stackslib.git /tmp/stackslib
   meson setup /tmp/stackslib/build /tmp/stackslib --prefix="$(python -c 'import sys; print(sys.prefix)')"
   meson install -C /tmp/stackslib/build
   ```

3. **Compile translations and build the standalone directory:**

   ```bash
   for po in po/*/LC_MESSAGES/stacks.po; do
     msgfmt -o "${po%.po}.mo" "$po"
   done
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

2. **Install required MSYS2 packages** (Python, GTK 4 / Libadwaita, Meson, Rust GNU toolchain, build tools):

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
     mingw-w64-ucrt-x86_64-meson \
     mingw-w64-ucrt-x86_64-ninja \
     mingw-w64-ucrt-x86_64-rust \
     zip make git
   ```

3. **Create a virtual environment and install dependencies:**

   ```bash
   python -m venv --system-site-packages venv
   source venv/bin/activate
   pip install websockets pyinstaller
   git clone --depth 1 --branch 1.2.2 https://github.com/workonfire/stackslib.git /tmp/stackslib
   meson setup /tmp/stackslib/build /tmp/stackslib --prefix="$(python -c 'import sys; print(sys.prefix)')"
   meson install -C /tmp/stackslib/build
   ```

4. **Compile translations, build the app, and package the installer:**

   ```bash
   for po in po/*/LC_MESSAGES/stacks.po; do
     msgfmt -o "${po%.po}.mo" "$po"
   done
   make -C packaging/windows/installer package-windows INSTALLER_ENV=../installer.env
   ```

Outputs are generated in `packaging/windows/installer/dist/`:

- `stacks-setup.exe` — self-extracting Windows installer
- `stacks-windows.zip` — portable ZIP archive

</details>

## Multiplayer Server

Stacks connects to any compatible `stackslib` WebSocket server (default address: `ws://127.0.0.1:8765`). To host a local server for testing:

```bash
stackslib-server --host 127.0.0.1 --port 8765
```

## License

This project is licensed under the **GNU General Public License v3.0**. Powered by [`stackslib`](https://github.com/workonfire/stackslib).
