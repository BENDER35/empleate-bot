# EmpleoBot Didactic Guide

## Introduction

This guide explains in detail how EmpleoBot works, from the code architecture
to the complete workflow. It is intended for users who want to understand every
step, customize the bot, or contribute improvements.

### Package Structure

```
empleobot/
├── __init__.py       ← Version 2.0.0, __all__, public imports
├── auth.py           ← Login and session management
├── config.py         ← Loading, validation and safe saving
├── selectors.json    ← Configurable CSS selectors
├── selectors.py      ← Selector search engine
├── portal.py         ← Navigation, search, offers, inscription
├── runner.py         ← Full session orchestrator
├── cli.py            ← Command-line interface
├── __main__.py       ← Entry point `python -m empleobot`
├── diagnostics.py    ← Read-only diagnostics mode
├── models.py         ← Data models (Offer, ApplicationResult)
├── storage.py        ← SQLite database + idempotency
├── logging_setup.py  ← Logger with secret redaction
├── paths.py          ← Data paths (data/, auth.json, DB)
└── web.py            ← Flask web server (local panel)
```

## Complete Workflow

### 1. Initialization and Configuration

On startup (`python -m empleobot run` or from the web panel):

1. **Configuration loading** (`config.py`):
   - Reads `config.json` (or creates a new one with factory defaults)
   - Applies defaults and environment variables (`EMPLEOBOT_USUARIO`, etc.)
   - Validates types and ranges; unknown keys are preserved for future versions
   - Password is internally masked but saved in the file

2. **Logging setup** (`logging_setup.py`):
   - Creates `empleobot` logger with console and rotating file output
   - Secret patterns registered to never appear in logs (password, NIF)
   - Log file: `data/bot.log`, rotation at 2 MB, max 3 copies

3. **Directories and persistence** (`paths.py`):
   - `data/` data directory (DB, session, logs, diagnostics)
   - `diagnostics/` portal snapshots when diagnostics are run
   - SQLite database `data/empleate.db` for idempotency
   - Session saved `data/auth.json` (cookies + sessionStorage)

4. **Login and session** (`auth.py`):
   - Authentication verified against the real endpoint `/empleate/open/pueweb/islogged`
   - No URL heuristic (the v1 bug that this fix addresses)
   - Playwright `storage_state` saved **plus** a `sessionStorage` snapshot
   - The critical key is `pue.isAuthenticated` (JSON `1`) in sessionStorage
   - `context.add_init_script` injects the snapshot on browser restart

### 2. Navigation Session

Once authenticated, the orchestrator (`runner.py`) takes over:

1. **Launch browser** (Playwright Chromium, headless by default):
   - viewport 1366×900, locale `es-ES`, zone `Europe/Madrid`
   - Restore sessionStorage if a saved session exists

2. **Go to homepage** (`https://empleate.gob.es/empleo/`):
   - Accept cookies/supervisors if they appear
   - If no session, the **ENTER** button is shown

3. **Login** (`auth.login()`):
   - Click ENTER button → modal opens with `#user-input` and `#password-input`
   - Fill `loginForm` (ng-submit) and press Enter
   - Wait for server response `/empleate/open/pueweb/islogged`
   - If fails, retry by clicking `#submit-form` (hidden)
   - On success: save `storage_state` + `sessionStorage` for future runs

4. **Search for offers** (`portal.go_to_search()`):
   - Build URL: `{base}/empleo/#/trabajo?search={keyword}&pag={index}&provincia={INEcode}`
   - Discard overlays (cookies, modals, surveys)
   - Wait for `a[href*='#/oferta/']` links to appear
   - Check for "no results" and stop gracefully

5. **Collect offers** (`portal.collect_offers()`):
   - Extract unique offers by numeric ID from URL final segment (`/oferta/1234567890`)
   - Deduplicate against offers already considered in current session

6. **Process each offer** (`runner._process_offer()`):
   - **Open offer** (`open_offer()`): navigate to `#/oferta/{id}`
   - Verify title, company, if already applied (`is_already_applied`)
   - If **Apply** button (`#btn_inscribe`) exists:
     - Click → `#modalDoInscribe` modal appears
     - **Questionnaire** (`_fill_questionnaire()`):
       - Questions `answer1`, `answer2`, `answer3` (select with chosen plugin)
       - Question `answer4` (free textarea)
       - Strategy: `omitir` (skip offers with unanswered questions) or `primer_opcion`
     - **Profile/CV** (`_select_profile()`): `#groupAccountFilter` (select of saved profiles)
     - **Cover letter** (`_fill_cover_letter()`): `#coverLetter` (optional textarea)
     - **Upload CV** (`_upload_cv()`): `#documentos` (optional file input)
     - Click **Next** (step 1) → **Accept** (step 2)
     - If `dry_run`: take screenshot and cancel
     - If real mode: click **Accept** → wait for confirmation
   - **Verify application** (`_verify_after_submit()`): reload offer and check
     - `is_already_applied` → success
     - Error modal → failure
     - If not confirmed → error screenshot

7. **Human pauses** (`human_pause()`):
   - Random interval between `pausa_min_s` and `pausa_max_s` (default 1.5-4.0 s)
   - Between applications: `pausa_candidatura_min_s` to `pausa_candidatura_max_s` (3-7 s)
   - Between pages: `pausa_min_s` to `pausa_max_s` (1.5-4.0 s)

8. **Pagination** (`go_to_search` with page index):
   - Iterate `max_pages` times (default 5)
   - Stop early if application limit reached or user stops it

9. **Completion**:
   - Save session (`auth.save_session()`) with cookies + sessionStorage
   - Record each application in database (`storage.record()`)
   - Update `status.json` and `bot.log`
   - Create entry in SQLite `runs` table with summary

### 3. Diagnostic Dialog (read-only mode)

Run with `python -m empleobot diagnose`:

1. Headless browser, load portal, restore session if it exists
2. Check authentication against `/empleate/open/pueweb/islogged`
3. Report which CSS selectors match and which don't (`diagnostics.py._selector_report`)
4. Take screenshots and HTML of key pages
5. Inspect random offers (up to the configured limit)
6. Save a JSON report in `diagnostics/ultimo.json` and
   `diagnostics/diagnostico-YYYYMMDD-HHMMSS.json`
7. Print a human-readable summary in the terminal

### 4. State and Persistence Management

- **SQLite (`data/empleate.db`)**:
  - `applications` table: `offer_id PK, title, company, url, status, note, applied_at`
  - `runs` table: `id PK, started_at, finished_at, status, considered, applied, skipped, simulated, errors, message`
  - Idempotency: `has_applied(offer_id)` prevents re-processing
  - Automatic migration from `candidaturas.json` (v1) on first run

- **Session (`data/auth.json`)**:
  - `version: 1`
  - `saved_at: ISO timestamp`
  - `user_hint`: masked username (first and last characters)
  - `storage_state`: complete Playwright object (cookies, localStorage, etc.)
  - `session_storage`: map of `pue.isAuthenticated` and other sessionStorage keys

- **State (`data/status.json`)**:
  - `estado`: `idle`, `running`, `done`, `error`
  - `mensaje`: human-readable description
  - `timestamp`: when it was written
  - `aplicadas/total`: counter from first installation

- **Log (`data/bot.log`)**:
  - Rotating (2 MB, 3 copies), automatic secret redaction
  - Configurable level (`log_level` in config.json)

## Important Technical Details

### Portal Endpoints

| Endpoint | Description |
|----------|-------------|
| `https://empleate.gob.es/empleo/` | Main page, ENTER button |
| `https://empleate.gob.es/empleo/#/trabajo?search=&pag=&provincia=` | Search results |
| `https://empleate.gob.es/empleo/#/oferta/{id}` | Offer detail page |
| `https://empleate.gob.es/empleate/open/pueweb/islogged` | **Authority**: `{"status":"200","response":false}` = anonymous, `true` = logged |
| `https://empleate.gob.es/empleate/open/pueweb/appConfig` | SPA configuration |

### Key Selectors (from `selectors.json`)

| Group | Selector | Purpose |
|-------|----------|---------|
| `login.entry` | `button.btn-enter:visible` | ENTER button on homepage |
| `login.user` | `#user-input` | Username field in modal |
| `login.password` | `#password-input` | Password field in modal |
| `search.input` | `#searchbar` | Search text field |
| `search.offer_links` | `a[href*='#/oferta/']` | Offer links in results |
| `offer.inscribe` | `#btn_inscribe` | Apply button on offer |
| `offer.modal` | `#modalDoInscribe` | Inscription modal |
| `offer.step1` | `#paso1inscripcion` | Step 1 of questionnaire |
| `offer.step2` | `#paso2inscripcion` | Step 2 of questionnaire |
| `offer.accept` | `#paso2inscripcion button[data-ng-click='doInscribe();']` | Accept button step 2 |
| `offer.cancel` | `#modalDoInscribe button[data-dismiss='modal']` | Cancel button |
| `offer.unsubscribe` | `#btn_uninscribe` | Already applied (hidden if not) |
| `offer.profile` | `#groupAccountFilter` | Profile/CV to apply with |
| `offer.answer1..4` | `#answer1` … `#answer4` | Questionnaire answers |

### Error and Edge Case Handling

| Situation | What the bot does |
|-----------|-------------------|
| Wrong credentials | `AuthError` with portal message |
| Session expires during run | Automatic re-login once, then retry |
| Offer with no Apply button (external/closed) | Status `external`, move to next |
| Questionnaire unresanswered (no config) | Status `skipped`, recorded, move to next |
| No more offers | Current session ends |
| User hits "Stop" | `stop_event` triggers, current offer finishes cleanly |
| Unexpected exception | Captured, error screenshot, status `failed`, continues with next |

### Security and Best Practices

1. **Never** share `config.json` or `auth.json` in public repos or clouds
2. Bot writes `config.json` with permissions `600` (owner only)
3. Passwords masked in logs via `logging_setup.RedactFilter`
4. Web server listens on `127.0.0.1` by default
5. Recommended not to exceed 20-30 applications per session
6. Random pauses mimic human behavior and reduce blocking risk

### Possible Future Enhancements

- Headless mode without graphical browser (using pure `playwright API`)
- Integration with external job portals (Indeed, LinkedIn, etc.)
- Advanced statistics by keyword/province
- Public API with access token for remote control
- Filter by publication date of the offer
- Support for multiple concurrent sessions (on demand)

## Quick Reference for Developers

```
python -m empleobot run
   │
   ▼
config.py loads config.json + validation
   │
   ▼
logging_setup.py configures logger
   │
   ▼
paths.py ensures data/ and diagnostics/ exist
   │
   ▼
auth.py checks/islogged, restores session if exists
   │
   ▼
If no session → login (manual or with saved credentials)
   │
   ▼
Chromium browser, goto /empleo/, accept cookies
   │
   ▼
If not authenticated → fill login form, press Enter, wait islogged
   │
   ▼
Save session (storage_state + sessionStorage snapshot)
   │
   ▼
Loop over pages (max_pages):
   │   │
   ├──▶ go_to_search(url) → wait results
   │   │
   ├──▶ collect_offers() → list of unique Offer objects
   │   │
   ├──▶ for each offer:
   │   │   │
   │   ├──▶ open_offer() → verify detail loaded
   │   │   │
   │   ├──▶ is_already_applied() → if yes → already_applied
   │   │   │
   │   ├──▶ click Apply → click #btn_inscribe
   │   │   │
   │   ├──▶ modal visible? → yes → fill questionnaire
   │   │   │       ├──▶ answers 1-3 (select)
   │   │   │       ├──▶ answer 4 (textarea)
   │   │   │       ├──▶ profile select
   │   │   │       ├──▶ cover letter fill
   │   │   │       └──▶ CV upload (optional)
   │   │   │
   │   ├──▶ click Accept (step 2)
   │   │   │
   │   ├──▶ wait verification → reload offer
   │   │   │
   │   ├──▶ is_already_applied() → Applied / Failed / Skipped
   │   │   │
   │   └──▶ human_pause()
   │   │
   └──▶ human_pause() between pages
   │
▼
Save session, close browser, update status.json and log
```

---

## Quick Reference for Users

| Action | Command | Note |
|--------|---------|------|
| First installation | `python3 setup.py` | Installs deps + downloads Chromium |
| Configure and launch | `python3 server.py` → open http://localhost:5000 | Web panel |
| Quick login (saved session) | `python3 bot.py login` | Saves auth.json |
| Run session | `python3 empleobot run` or ▶ button on panel | Processes offers |
| Dry-run mode (no send) | `python3 empleobot run --dry-run` | Fills forms without submitting |
| Visual diagnosis | `python3 empleobot diagnose` | Captures and reports |
| View history | Web panel → 📋 History or `candidaturas.json` | |
| Stop bot | Panel → ⏹ or `Ctrl+C` | Clean exit |
| Uninstall | `python3 uninstall.py` | Removes environment |
| Export CSV | `python3 empleobot export --output myhistory.csv` | |
| Reset config | `python3 bot.py --reset-config` | Factory defaults |
| Reset with credentials | `python3 bot.py --reset-config --keep-credentials` | Keeps user/pass |

---

*Developed with ❤️ using [Playwright](https://playwright.dev/python/) and [Flask](https://flask.palletsprojects.com/).*