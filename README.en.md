# Rewind

[Lire en français](README.md)

A personal timeline built **entirely on your own computer** from the data exports you can request from services such as Spotify, Netflix, YouTube, TikTok, Uber, Amazon (Prime Video and orders), and Bankin’.

Each service makes its own Wrapped or Rewind, but none of them talks to the others. Rewind brings them together on a single timeline: what you listened to, watched, where you went, and how those moments overlap, day by day.

![Home: coverage of each export and days to revisit](docs/captures/accueil.png)

> All screenshots in this repository use **100% fictional data** (see [Try without your own data](#try-without-your-own-data)). Screenshots may show the French interface.

**To install without a terminal: [Download Rewind](https://github.com/mbvt/rewind/releases/latest/download/Rewind.zip), then follow [Install Rewind](#install-rewind).**

## Install Rewind

You do not need to be a developer or open a terminal: download and extract a folder, double-click a launcher, and Rewind opens in your browser.

**Requirements:** a Windows, macOS or Linux computer, and **Python** 3.9 or later, a free programming language. It is often already present on Mac and Linux. If it is missing, Rewind explains how to install it. On Windows, install Python first (step 1 below).

### [Download Rewind (ZIP)](https://github.com/mbvt/rewind/releases/latest/download/Rewind.zip)

This is the latest published version. See [Releases](https://github.com/mbvt/rewind/releases) for changes. Choose `Rewind.zip`; the “Source code” files are intended for developers.

**Where should I keep it?** Your data will be stored inside the Rewind folder. Choose a permanent location, such as Documents. Avoid cloud-synchronised folders (OneDrive, iCloud Drive, Dropbox) if you want everything to remain on your computer.

### Windows

1. **Install Python** if necessary: go to [python.org/downloads](https://www.python.org/downloads/), download the Windows installer, open it and follow the instructions (“Install Now”, if available).
2. **Extract the ZIP:** right-click `Rewind.zip` in Downloads, select “Extract All…”, then choose where to keep Rewind. Do not run a launcher directly from inside the ZIP.
3. **Double-click `Rewind-Windows.py`** in the extracted folder. If file extensions are hidden, it appears as “Rewind-Windows”, type “Python File”. If Windows asks whether to open it, choose “Open”. If Windows asks which application to use and Python is missing, return to step 1.
4. **If `tzdata` is missing**, the launcher explains what to do. This package provides Python's time-zone data on Windows. Press Enter to install it once (internet connection required).
5. **Leave the console window open.** Rewind opens in your browser.

`Rewind.bat` is a fallback launcher. It can explain how to install Python even if Python is missing. Windows 11 may block downloaded batch files; see [Troubleshooting](#troubleshooting).

### macOS

1. **Extract the ZIP:** Safari may do this automatically; otherwise double-click `Rewind.zip`. Move the resulting Rewind folder to the location where you want to keep it.
2. **Double-click `Rewind.command`.**
3. **On first launch**, macOS may block a file downloaded from the internet:
   - **macOS 15 (Sequoia) or later:** if Apple says it cannot verify the app, click Done. Open System Settings › Privacy & Security, locate the blocked `Rewind.command`, choose Open Anyway and confirm.
   - **macOS 14 or earlier:** right-click (or Ctrl-click) `Rewind.command`, then choose Open and confirm.
4. **If Python is missing**, follow the launcher's instructions: install it from [python.org/downloads](https://www.python.org/downloads/), then double-click `Rewind.command` again.
5. **Leave the Terminal window open.** Rewind opens in your browser.

### Linux

1. **Extract the ZIP** where you intend to keep Rewind.
2. **Double-click `rewind.sh`.** If it opens in an editor, right-click and choose “Run as a program”, or run `sh rewind.sh` in a terminal in that folder.
3. **If Python is missing**, the launcher provides the installation command for your system (for example, `sudo apt install python3`).
4. **Optional:** `sh rewind.sh --raccourci` adds a launcher to the application menu.

### After installation

- **The console window runs Rewind.** Keep it open while using the app. If the browser does not open automatically, visit the address printed by Rewind (usually http://127.0.0.1:8765).
- **The first page** explains which exports to request and how. Once received, drop the original files into the app without renaming or extracting them.
- **No exports yet?** Choose the fictional-data demo on the home screen. It has a separate database and never mixes with yours.
- **To start Rewind again**, double-click the launcher. If it is already running, the browser page reopens.
- **Where are my data?** In the Rewind folder: `exports/` (the archived original files), `data/` (the local database), and any settings (`config.json`, `abonnements.json`, `personnes.json`, `top10_alias.json`). Rewind sends none of this to the internet. Only user-initiated actions, such as downloading the public Netflix Top 10 chart and installing `tzdata` on Windows, require internet access.
- **Back up:** copy those folders and files to an external drive.
- **Update:** download the new ZIP, extract it alongside the old folder, close Rewind, copy the data folders and setting files listed above into the new one, then launch it. Remove the old folder only after checking everything is present.
- **Uninstall:** remove the Rewind folder after backing up any data you want to keep.

### Troubleshooting

| What you see | What to do |
|---|---|
| Python is missing or too old | Install it from [python.org/downloads](https://www.python.org/downloads/) and relaunch. |
| The Rewind folder is incomplete | Extract the whole ZIP and run the launcher from inside the extracted folder. |
| Mac: permission denied or nothing happens | Use the official `Rewind.zip` and extract it in Finder to preserve permissions. |
| Windows: double-clicking `Rewind-Windows.py` opens a text editor or asks which app to use, even though Python is installed | Python's `.py` file association may be missing. Try the fallback `Rewind.bat`. |
| Windows: Smart App Control blocks `Rewind.bat` | Use `Rewind-Windows.py` instead. Do not disable Smart App Control. |
| The Windows console closes immediately | Extract a fresh copy from the official ZIP and try again. If it still happens, report it in [Issues](https://github.com/mbvt/rewind/issues). |
| The browser does not open | Manually open the local address displayed in the console, usually http://127.0.0.1:8765. |
| Rewind is already running | Another Rewind window is open. The browser page opens without starting another instance. |
| An export is not recognised | You may have requested the wrong format. The Add data screen explains which files Rewind expects. |
| Something else | Ask an assistant to read [AGENTS.md](AGENTS.md) for setup instructions and known issues. |

## Interface language

Starting with Rewind 0.14.0, choose **FR / EN** in the header. Rewind remembers the choice in the browser; it translates interface text and generated explanations locally, without changing your exports, database, time zone, titles, artists, transaction descriptions or personal labels. Versions before 0.14.0 do not include the selector.

## Principles

- **Local first:** standard-library Python (≥ 3.9) and dependency-free JavaScript. The server listens only on `127.0.0.1`. See [self-hosting notes](docs/HEBERGEMENT_1.1.0.md) for running it on your own server. No LLM, banking credentials or external service is needed.
- **No financial amounts by default:** bank amounts are only used for local calculations. They are never exposed in the timeline or the API, except for an explicitly enabled option in the Subscriptions view (`abonnements.afficher_montants`). The command `python3 -m rewind check` checks this.
- **Exports are data, not instructions:** originals are never modified, and only the fields needed are read (not addresses, GPS coordinates or IP addresses).
- **Overlapping exports:** adding a newer full export is designed to avoid duplicates. The latest export takes precedence for its covered period; banking transactions are reconciled line by line.

## Why percentages instead of monetary amounts?

Rewind deliberately avoids displaying the amounts you spend in the timeline. Its reference is not your current bank balance or gross income, but the **monthly margin available after fixed expenses**.

- **100%** represents the month's income minus fixed expenses (rent, subscriptions and other configured fixed costs), and minus an optional savings buffer if one is configured.
- Each variable expense is expressed as a **share of this available margin**. If 18% has been used, 82% remains in theory. This is not a bank balance. The Day view explicitly shows the remaining share of the margin at that date, or the percentage by which variable spending has exceeded it.
- Cumulative spending can be compared with the median at the same point in other comparable months, even when income and fixed expenses vary.

If the margin is unknown or not positive, Rewind does not invent a percentage. Monetary amounts are used for local calculations only; their display is limited to the explicit Subscriptions option.

## Install from a terminal

If you are comfortable with the command line, you only need Python 3.9 or newer.

```bash
git clone https://github.com/mbvt/rewind && cd rewind
```

On Windows, use `py -3` (or `python`) instead of `python3`, and install the time-zone data once with `py -3 -m pip install tzdata`.

```bash
python3 -m rewind serve      # opens http://127.0.0.1:8765 in the browser
```

On a desktop, the browser opens automatically (`--sans-navigateur` disables this). If port 8765 is already in use, Rewind tries the next port. Without any exports, the Add data screen explains how to request them and accepts the original files, including ZIPs.

Other commands:

```bash
python3 -m rewind ajouter [files…]    # identify, organize and import exports
python3 -m rewind import              # import new files from tracked folders
python3 -m rewind check               # check that no amounts are exposed
python3 -m rewind top10 --telecharger --pays FR,ES  # download public charts and match locally
python3 -m unittest discover -s tests # run tests
```

Command names and configuration keys remain unchanged in both languages.

To update: `git pull`, then `python3 -m rewind import` and restart the server. Your data are excluded from Git.

Optional settings live in `config.json` (see `config.exemple.json`). The default export folder is `./exports`, with the database at `data/rewind.db`. Declared subscriptions live in `abonnements.json` (see `abonnements.exemple.json`).

## Install with an assistant (LLM)

[AGENTS.md](AGENTS.md) provides step-by-step installation and import guidance for assistants. It explicitly instructs them not to open your private exports: only Rewind reads those files.

- **Assistant with terminal access** (Codex, Claude Code, Cursor, OpenCode, etc.): open it in the repository directory. If necessary, give it this prompt:

  ```text
  Retrieve https://github.com/mbvt/rewind, read AGENTS.md at the root and follow it
  to install Rewind on this machine, show me the demo, then help me request and add my exports.
  Never open my exports or personal files. Respond to me in English.
  ```

- **Chat assistant without a terminal:** paste the contents of AGENTS.md and ask: “Guide me step by step in English; I will run the commands myself. I use Windows / macOS / Linux.”

On Windows, `tzdata` is the only package to install before the first command. AGENTS.md explains why.

## Try without your own data

Use the fictional-data demo button on the app's initial screen, while no exports have been added. Alternatively:

```bash
python3 demo/generer.py
python3 -m rewind import --config demo/config.json
python3 -m rewind top10 demo/exports/top10/all-weeks-countries.tsv --pays FR,ES --config demo/config.json
python3 -m rewind serve --config demo/config.json --port 8766
```

The demo has its own database (`demo/rewind-demo.db`) and fictional subscriptions (`demo/abonnements.json`, regenerated). It never touches your data.

Screenshots can be regenerated from the demo using `uv run --no-project --with playwright python demo/captures.py` (Playwright is only used for this script).

## Views

**Browse:** explore a calendar or timeline, with several display styles (unusual days, shading and dots) and a summary on hover.

![Calendar with unusual days highlighted](docs/captures/parcourir.png)

**Usage:** a curve for each service, showing starts, peaks, breaks, increases, decreases and stops. A synchronised hover marker lets you compare services for the same week.

![Usage curves with synchronised hover](docs/captures/usages.png)

**Day:** time spent by service, then the hourly timeline. Spending is shown as a share of the monthly margin, never as monetary amounts.

![Daily timeline, time by service and monthly position](docs/captures/jour.png)

**Search:** search for a series, film, artist, track, podcast, YouTube video or ordered item (shortcut `/`). Search ignores case and accents. Each result opens a detail page with activity counts, recorded duration where available, monthly activity, dates, and individual events. TV episodes can be grouped by season, and artists by tracks. Bank transactions, Uber rides and TikTok videos without export titles are not searchable.

![Grouped search results](docs/captures/recherche.png)
![Series detail page](docs/captures/fiche.png)

**Netflix Top 10:** compare each Netflix viewing with the public chart for that week and country. Find ranked viewings and titles watched before their observed chart entry. Ambiguous matches are not silently accepted; missing weeks are never counted as “outside the Top 10”. The chart download is a public GET request, with no viewing data sent.

![Netflix Top 10 comparison](docs/captures/top10.png)
![Netflix weekly ranking badge](docs/captures/top10-jour.png)

**Subscriptions:** explore how much a streaming subscription is used and how its cost per viewing changes over time.
- **Without a bank export:** choose the service, billing country, plan and start date. Rewind generates billing periods using dated indicative public prices (France, 12 December 2026), including price increases.
- **Corrections:** declare a correction, pause, plan change or cancellation.
- **With Bankin’:** Rewind suggests matching payments, including via PayPal, for the user to confirm; ambiguous matches are not automatically accepted.
- **Cost:** when monetary amounts are explicitly enabled, each period's cost is allocated across viewed content, plays and hours.
- **Trend:** monthly curves, price changes, year-on-year usage versus pricing effects, and paid months without viewing. Unknown costs are not treated as zero.

![Subscriptions trends](docs/captures/abonnements.png)
![Subscription form and preview](docs/captures/abonnements-formulaire.png)

**Who’s watching?** A shared Netflix, Spotify or Prime Video account can include multiple people. Assign a profile, device, series or individual viewing to the appropriate person, with a preview and an undo option. Choose a personal or household view. Nothing is assigned automatically: settings stay in `personnes.json`, on your machine.

![Profiles, devices and people](docs/captures/personnes.png)
![Assign a viewing to someone else](docs/captures/personnes-jour.png)

**Discover:** selected days where several sources overlap, personal records and favourite titles. **Assumptions & coverage:** what each export covers and the status of each month.

## Documentation

The following technical guides are maintained in French:

- [Export formats and data model](docs/FORMATS_1.3.0.md): formats, coverage, overlapping exports, subscriptions, privacy and adding a provider.
- [AGENTS.md](AGENTS.md): installation and usage instructions for an assistant.
- [Self-hosting notes](docs/HEBERGEMENT_1.1.0.md): local computer or personal server, current limitations and next steps.
- [Roadmap](docs/FEUILLE-DE-ROUTE_1.2.1.md): possible future integrations and criteria for adding a provider.

## Licence

The code and documentation are under the [MIT licence](LICENSE). Anyone can use, modify and redistribute them while retaining the copyright notice. Service logos are not included in that licence.

## Trademarks

Netflix, Spotify, YouTube, TikTok and Uber logos belong to their respective owners. They identify the service from which data originates. Rewind is not affiliated with or endorsed by those services.

## What is never included in this repository

Personal exports, the database (`data/`), `config.json`, `abonnements.json`, `personnes.json`, `top10_alias.json`, private screenshots and anything placed in `A-importer/`. Fictional demo exports are regenerated, not committed. See `.gitignore`.
