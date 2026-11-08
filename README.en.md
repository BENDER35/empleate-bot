# 🤖 EmpleoBot — Automation tool for Empleate (SEPE) job applications

> Personal automation tool that automatically registers you for employment offers
> from the [empleate.gob.es](https://empleate.gob.es) portal, with an included web control panel.

---

## 📋 Table of Contents

1. [What this bot does](#what-does-this-bot-do)
2. [Prerequisites](#prerequisites)
3. [Installation](#installation)
4. [How to use it](#how-to-use-it)
5. [Graphical config.json configurator](#graphical-configjson-configurator)
6. [Uninstallation](#uninstallation)
7. [Project structure](#project-structure)
8. [Configuration reference](#configuration-reference)
9. [Web control panel](#web-control-panel)
10. [Selector tuning (first time)](#selector-tuning-first-time)
11. [FAQs](#faqs)
12. [Limitations and warnings](#limitations-and-warnings)

---

## 🎯 What does this bot do?

EmpleoBot automates the process of searching and applying for employment offers from
the **Empleate SEPE portal**:

- ✅ **Automatic login** with your username and password
- ✅ **Filtered job search** by keyword, province, shift type and contract type
- ✅ **Automatic application** to all offers matching the filters
- ✅ **Local application history** (does not re-apply to the same offer)
- ✅ **Human-like behavior** (random pauses between actions to avoid detection)
- ✅ **Web control panel** for configuring, launching, monitoring and reviewing
- ✅ **Real-time log** accessible from the panel itself

---

## 💻 Prerequisites

| Requirement | Minimum version | Notes |
|-------------|-----------------|-------|
| Python      | 3.9+            | Check with `python3 --version` |
| pip         | Any             | Comes with Python |
| Internet connection | — | To access the portal and download Chromium |
| Empleate account | — | With **username + password** (not Cl@ve PIN) |

> **Note:** This bot requires access to Empleate via **username and password form**.
> It is not compatible with Cl@ve PIN (SMS) authentication or DNIe.

---

## 🚀 Installation

### Step 1 — Clone or download the project

```bash
# If you have Git:
git clone <repo-url> empleobot
cd empleobot

# Or simply unzip the ZIP into a folder
cd scr_empl_cand_dir
```

### Step 2 — Run the automatic installer

```bash
python3 setup.py
```

This script:
1. Verifies you have Python 3.9+
2. Installs `playwright` and `flask`
3. Downloads the **Chromium** browser (~130 MB, one-time only)

> ⏳ Chromium download may take 1-3 minutes depending on your connection.

### Step 3 — You're ready!

```bash
python3 server.py
```

Open **http://localhost:5000** in your browser.

---

## 🎮 How to use it

### 1. Configure credentials and filters

1. Go to the **⚙️ Configuration** section in the web panel
2. Enter your **username** (NIF or email) and **password** for Empleate
3. Fill in the **search filters**:
   - *Keywords*: the job you're looking for (e.g. `administrative`, `electrician`, `nurse`)
   - *Province*: geographically limits the search
   - *Shift type*: full-time, part-time or indifferent
   - *Contract type*: permanent, temporary, internships
4. Set the **maximum applications per session** (default: 20)
5. Click **💾 Save changes**

> Want to start over? Click **↺ Restore to factory** to reset config.json, filters
> and options to defaults (application history is not erased). You can also do this
> from the terminal:
> ```bash
> python3 bot.py --reset-config
> # Keeping username and password:
> python3 bot.py --reset-config --keep-credentials
> ```

### 2. Launch the bot

1. Go to the **📊 Dashboard** section
2. Click **▶ Start bot**
3. The bot runs in the background. You'll see the state update in real time.

### 3. Monitor progress

- **Bot status**: animated indicator on the Dashboard
- **Statistics**: total applications, today's applications, current session
- **Console 🖥️**: detailed log of every bot action

### 4. Stop the bot

- Click **⏹ Stop** on the Dashboard
- The bot finishes processing the current offer and stops cleanly

### 5. Review history

- Go to **📋 History** to see all submitted applications
- You can clear the history with the 🗑 button (the bot will still re-apply to those offers if they appear again)

---

## 🖱️ Graphical config.json configurator

If you only want to edit the configuration without opening the full panel, use
the standalone configurator. It opens in your regular browser and **does not
require Flask or Playwright**, just Python:

```bash
python3 configurador.py
```

It will automatically open `http://127.0.0.1:5010` in your browser. From there
you can change credentials, filters, maximum applications and headless mode,
see a JSON preview and save directly to `config.json`.

```bash
# Change the local port
python3 configurador.py --port 5020

# Don't open the browser automatically
python3 configurador.py --no-browser
```

> 🔒 The configurator listens **only on 127.0.0.1** (your own machine), checks
> request origin and does not expose configuration to the local network.

You can also open `configurador.html` directly with a double-click. In that case
the browser cannot write the project file without permission, so the configurator
will ask you to **open `config.json`** and will save over that same file (or download
a copy if the browser does not support direct writing). To edit the project file
without extra steps, use `python3 configurador.py`.

---

## 🧹 Uninstallation

The `uninstall.py` script removes the environment installed by `setup.py`:

```bash
python3 uninstall.py
```

Interactively it lets you decide what to do. It also accepts options:

| Option | Effect |
|--------|--------|
| `-y`, `--yes` | No questions. Preserves `config.json` and history. |
| `--purge` | Also removes `config.json` (credentials) and `candidaturas.json` (history). |
| `--keep-deps` | Does not uninstall Python packages `playwright` and `flask`. |
| `--keep-browser` | Does not delete Playwright-downloaded browsers. |

The uninstaller:
1. Stops the bot or server if running.
2. Removes Playwright browsers (`~/.cache/ms-playwright`).
3. Uninstalls `playwright` and `flask` from Python.
4. Removes `__pycache__`, `bot.log` and `status.json`.
5. Optionally removes `config.json` and `candidaturas.json`.

Examples:

```bash
# Clean uninstall preserving configuration and history
python3 uninstall.py -y

# Complete erasure, including credentials and history
python3 uninstall.py -y --purge

# Only clean browsers and temporary files
python3 uninstall.py -y --keep-deps
```

> ℹ️ Source files (`bot.py`, `server.py`, `index.html`, etc.) are **not deleted**.
> If you no longer need the project, delete the folder manually.

---

## 📁 Project structure

```
scr_empl_cand_dir/
│
├── bot.py              ← Main automation script (Playwright)
├── server.py           ← Flask server (API + frontend)
├── index.html          ← Web interface (control panel)
│
├── configurador.py     ← Standalone configurator launcher
├── configurador.html   ← Graphical config.json configurator
│
├── setup.py            ← Dependency installer
├── uninstall.py        ← Environment uninstaller
│
├── config.json         ← Configuration (credentials + filters) [AUTO]
├── candidaturas.json   ← History of submitted applications [AUTO]
├── bot.log             ← Detailed bot log [AUTO]
│
└── README.md           ← This file
```

> Files marked with **[AUTO]** are created automatically when the bot is run for the first time.

---

## 🔧 Configuration reference

The `config.json` file can be edited manually or from the web panel:

```json
{
  "credenciales": {
    "usuario": "12345678A",
    "contrasena": "your_password"
  },
  "filtros": {
    "palabra_clave": "administrative",
    "provincia": "Madrid",
    "jornada": "completa",
    "tipo_contrato": "indefinido"
  },
  "max_candidaturas_por_sesion": 20,
  "headless": true
}
```

| Field | Type | Description |
|-------|------|-------------|
| `credenciales.usuario` | string | NIF, NIE or your Empleate email |
| `credenciales.contrasena` | string | Your Empleate password |
| `filtros.palabra_clave` | string | Search term (empty = all offers) |
| `filtros.provincia` | string | Province name (empty = all Spain) |
| `filtros.jornada` | string | `completa`, `parcial`, `indiferente` or empty |
| `filtros.tipo_contrato` | string | `indefinido`, `temporal`, `practicas` or empty |
| `max_candidaturas_por_sesion` | int | Maximum applications per session (recommended: ≤ 30) |
| `headless` | bool | `true` = invisible browser (recommended); `false` = visible browser |

---

## 🖥️ Web control panel

Access from **http://localhost:5000**

### Sections

| Section | Description |
|---------|-------------|
| 📊 **Dashboard** | Bot status, statistics and latest applications |
| ⚙️ **Configuration** | Credentials, filters and bot behavior |
| 📋 **History** | Complete table of all submitted applications |
| 🖥️ **Console** | Real-time bot log |

### REST API (advanced use)

The Flask server exposes the following endpoints:

| Method | Route | Description |
|--------|-------|-------------|
| `GET`  | `/api/status` | Current bot status |
| `GET`  | `/api/config` | Configuration (password hidden) |
| `POST` | `/api/config` | Save configuration |
| `POST` | `/api/config/reset` | Restore factory configuration |
| `GET`  | `/api/candidaturas` | Complete history in JSON |
| `DELETE` | `/api/candidaturas` | Clear history |
| `POST` | `/api/bot/start` | Start the bot |
| `POST` | `/api/bot/stop` | Stop the bot |
| `GET`  | `/api/log` | Last 100 log lines |

---

## 🔍 Selector tuning (first time)

The bot uses generic CSS/HTML selectors to locate portal elements. **On first run**, if
the portal has a different HTML structure than expected, the bot may fail at some step.
This is normal and easy to fix.

### How to diagnose

1. Run the bot with **`"headless": false`** in `config.json` (you'll see the browser)
2. Observe at which step it fails (login, search, application)
3. Check the error in the **Console** panel or in `bot.log`

### How to use Playwright Inspector to get selectors

```bash
python3 -m playwright codegen https://empleate.gob.es
```

This opens the browser in recording mode: every click you make generates the exact
selector for that element. Copy the selector to the appropriate line in `bot.py`.

### `bot.py` functions that may need adjustment

| Function | What it does | What to adjust |
|----------|--------------|----------------|
| `run_bot()` LOGIN block | Performs login | Username field, password field and button selectors |
| `_aplicar_filtros()` | Applies search filters | Selector for search fields and button |
| `_get_oferta_cards()` | Gets list of offers | Selector for offer cards |
| `_procesar_oferta()` | Applies to an offer | Inscribe button and confirmation selectors |
| `_siguiente_pagina()` | Pagination | "Next page" button selector |

---

## ❓ FAQs

**Is it safe to save my password in `config.json`?**
> The file is stored **only on your computer**, never sent to any external server.
> For greater security, make sure the project folder is not in a location shared
> or synced with the cloud without encryption.

**Can the bot be detected by Empleate?**
> The bot uses random pauses and pretends to be a real user (normal User-Agent,
> no automation flags). Still, very intensive use (more than 50 applications in a
> row) may attract attention. It is recommended not to exceed **20-30 applications
> per session**.

**Can I program it to run automatically?**
> Yes. You can use `cron` (Linux/Mac) or the Task Scheduler (Windows) to run
> `python3 server.py` at startup, and then call the API with a simple script:
> ```bash
> # Example: start the bot automatically at 9:00 every weekday
> 0 9 * * 1-5 curl -s -X POST http://localhost:5000/api/bot/start
> ```

**The bot says "No se encontró el formulario de login". What do I do?**
> The portal may have updated its HTML. Use `playwright codegen https://empleate.gob.es`
> to inspect current selectors and update the relevant lines in `bot.py`.

**How can I see which offers I've applied to?**
> In the **📋 History** section of the web panel, or by opening directly `candidaturas.json`.

**Can I run the bot without the web panel?**
> Yes, directly from the terminal:
> ```bash
> python3 bot.py
> ```
> Make sure `config.json` is correctly filled in first.

**Does it work on Windows/Mac?**
> Yes, Playwright and Flask are cross-platform. The installation process is identical.

---

## ⚠️ Limitations and warnings

> **WARNING:** This bot is a **personal use** tool. Use it responsibly:
> - Do not apply to offers you are not genuinely interested in.
> - Do not set excessively high application limits.
> - The portal may update its HTML at any time, requiring selector adjustments in `bot.py`.

> **SECURITY:**
> - **Do not share your `config.json`**: it contains your password in plain text.
> - Mass automatic application may result in your account being **blocked** if the portal
>   detects anomalous activity.
> - The author is not responsible for how this tool is used.

---

## 📄 License

Personal use. Do not redistribute without permission.

---

*Developed with ❤️ using [Playwright](https://playwright.dev/python/) and [Flask](https://flask.palletsprojects.com/).*