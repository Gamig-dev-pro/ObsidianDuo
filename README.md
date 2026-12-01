# Obsidian Duo

<div align="center">

<img src="assets/01-banniere.png" width="100%" alt="Obsidian Duo Banner">

**A modern animated cursor pack for Windows 10 & 11.**

Custom-designed black cursors with refined outlines, smooth animations and four color variants.

[Features](#features) · [Preview](#preview) · [Installation](#installation) · [Customization](#customization)

</div>

---

## Preview

### Available variants

<div align="center">

| Rouge | Cyan |
|:---:|:---:|
| <img src="assets/02-pack-rouge.png" width="100%" alt="Red variant"> | <img src="assets/03-pack-cyan.png" width="100%" alt="Cyan variant"> |
| **Red** | **Cyan** |

| Violet | Blanc |
|:---:|:---:|
| <img src="assets/04-pack-violet.png" width="100%" alt="Purple variant"> | <img src="assets/05-pack-blanc.png" width="100%" alt="White variant"> |
| **Purple** | **White** |

</div>

### Desktop preview

<img src="assets/06-apercu-fonds.png" width="100%" alt="Obsidian Duo desktop preview">

Explore the interactive preview: [`docs/preview.html`](docs/preview.html).

---

## Features

- **17 cursor roles** — 15 classic Windows roles plus Location Select and Person Select.
- **4 color variants** — Red, Cyan, Purple and White.
- **3 installation modes** — Complete, Subtle and Eco.
- **Animated cursors** — Smooth animations for a more dynamic desktop.
- **Multiple resolutions** — Static cursors available in 32, 48, 64, 96 and 128 px.
- **No administrator rights required** — PowerShell installation works within your user account.
- **Automatic backup** — Your previous cursor scheme is saved before installation.
- **Easy restoration** — Uninstall and restore your previous configuration.

## Installation

Download the latest version from [Releases](../../releases).

Choose one of the following installation methods.

### 1. Quick installation

Double-click `install.bat` and follow the instructions to select your preferred color and mode.

### 2. PowerShell installation

No administrator privileges required.

```powershell
# Default: Red + Complete
powershell -ExecutionPolicy Bypass -File .\install.ps1

# Subtle mode
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode sobre

# Eco mode
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode eco

# Custom color and mode
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Couleur violet -Mode sobre
```

**Available colors:** `rouge`, `cyan`, `violet`, `blanc`

**Available modes:** `complet`, `sobre`, `eco`

### 3. INF installation

You can also install a cursor scheme directly through Windows:

1. Open `cursors/<color>/`.
2. Right-click the desired `.inf` file.
3. Select **Install**.
4. Open Windows Mouse Settings.
5. Select the Obsidian Duo scheme and click Apply.

This method requires administrator privileges.

---

## Installation modes

| Mode | Description |
|---|---|
| **Complete** | All 17 cursors animated |
| **Subtle** | Only loading cursors remain animated |
| **Eco** | All 17 cursors static |

## Customization

Want your own color?

The project includes a Python generator.

```bash
pip install -r requirements.txt

# Generate the default variants
python generate.py

# Create a custom orange variant
python generate.py --accent "#FF8800" --name orange

# Change outline thickness
python generate.py --stroke 2.0

# Verify generated files
python generate.py --verify
```

Requirements: Python, Pillow and NumPy.

---

## Uninstallation

Run:

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Your previous cursor scheme will be restored from the automatic backup.

---

## Project structure

```text
ObsidianDuo/
├── assets/
│   └── screenshots/
├── cursors/
│   ├── rouge/
│   ├── cyan/
│   ├── violet/
│   └── blanc/
├── docs/
│   └── preview.html
├── install.bat
├── install.ps1
├── uninstall.ps1
├── generate.py
├── requirements.txt
├── LICENSE
└── README.md
```

---

## License

This project is distributed under the [MIT License](LICENSE).

---

<div align="center">

**Obsidian Duo** · Designed for a cleaner Windows desktop.

</div>