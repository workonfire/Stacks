<div align="center">
  <img src="src/stacks/assets/icons/hicolor/scalable/apps/eu.wzium.Stacks.svg" alt="Stacks icon" width="128" height="128" />

  <h1>Stacks</h1>

  <p>
    <strong>An UNO-style card game client built for the GNOME desktop.</strong>
  </p>

  <p>
    <img src="https://img.shields.io/badge/status-alpha-orange?style=plastic" alt="Alpha status" />
    <img src="https://img.shields.io/badge/GTK-4-4a86cf?style=plastic" alt="GTK 4" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=plastic" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/license-MIT-2ecc71?style=plastic" alt="MIT License" />
  </p>
</div>

> [!NOTE]
> Stacks is currently in **alpha**.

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

### 1. Clone the repository

```bash
git clone https://github.com/workonfire/Stacks.git
cd Stacks
```

### 2. Create a virtual environment and install

```bash
python -m venv --system-site-packages venv
source venv/bin/activate
pip install -e .
```

### 3. Launch the game

```bash
stacks
```

Or via Python module execution:

```bash
python -m stacks
```

## Multiplayer Server

Stacks connects to any compatible `stackslib` WebSocket server (default address: `ws://127.0.0.1:8765`). To host a local server for testing:

```bash
stackslib-server --host 127.0.0.1 --port 8765
```

## License

This project is licensed under the **MIT License**. Powered by [`stackslib`](https://github.com/workonfire/stackslib).
