# freeze-guard

Turns Kasa outdoor plugs **on about 30 minutes before freezing precipitation** and keeps them on
**8 hours after it ends**, using the free National Weather Service hourly forecast.
It's one small Python program that a spare Mac runs every 10 minutes with cron.
There's no cloud service and no Alexa in the loop.

## How it decides

Every run it:

1. Downloads the hourly forecast for your house from `api.weather.gov`.
2. Looks at the forecast hours between **now and 30 minutes from now**.
3. If any of them is **≤ 33°F with ≥ 40% chance of precipitation**, it sets
   `on_until = end of that hour + 8 hours` and saves it in `state.json`.
4. Plugs are **on while now < on_until**, otherwise off.

While the storm continues, every run pushes `on_until` later. Once the storm drops out of the forecast,
the plugs stay on for 8 more hours and then turn off. Example:

```
19:30  freezing rain forecast at 20:00  -> ON   (on_until 05:00)
23:50  last stormy hour is 23:00-00:00  -> ON   (on_until 08:00)
08:00  nothing stormy since midnight    -> OFF
```

All the numbers (33°F, 40%, 30 min, 8 h) are settings in `config.toml`.

**If the forecast can't be downloaded** (internet down, NWS outage), it doesn't turn anything off.
If the plugs are in an on-window they stay on; otherwise they're left as they are. Errors go to the log.

## What you need

- A Mac that stays on and plugged in. An old one is fine, as long as it runs **macOS 10.15 (Catalina)
  or newer** (Apple menu → **About This Mac**). If it's a laptop, leave the lid open.
- Two free programs on that Mac, **Git** and **Python**. The section below walks you through
  installing them.
- The plugs already set up in the Kasa app, on the same Wi-Fi/network as that Mac.

## Before you start: prepare the Mac

Do all of this on the Mac that will stay on. You only have to do it once.

### 1. Open Terminal

Press Cmd+Space, type `Terminal`, and press Enter. This is a window where you type a command and
press Enter to run it. In this guide, commands are in gray boxes. Copy one line at a time, paste it
in, press Enter, and wait for it to finish before doing the next.

### 2. Install Git

Git downloads this project's code, and updates to it. You don't need a GitHub account.

Run this, then click **Install** in the window that pops up:

```bash
xcode-select --install
```

It can take a while on an old Mac. If it says the tools are already installed, you're set.
If it doesn't work, see [git-scm.com](https://git-scm.com/downloads/mac) for other ways to install Git.

### 3. Install Python

Python is the language the program is written in, so the Mac needs it to run the program. Do this
even if the Mac already has Python, because Apple's copy is too old.

1. Go to the [Python 3.14.11 page](https://www.python.org/downloads/release/python-31411/), scroll to
   **Files** at the bottom, and download the **macOS installer**.
2. Open the downloaded file and click through the installer.
3. In Finder, open **Applications → Python 3.14** and double-click **Install Certificates.command**.
   **Don't skip this:** without it, Python can't make secure connections and the forecast download fails.

### 4. Check that both worked

**Quit Terminal (Cmd+Q) and open it again**, then run:

```bash
git --version
python3.14 --version
```

Each should print a version number.

### 5. Keep the Mac awake

The program can't run while the Mac is asleep. This turns off sleep while it's plugged in (the
screen can still turn off):

```bash
sudo pmset -c sleep 0
```

It asks for the Mac's password. Nothing shows up while you type it; that's normal.

## Setup

### 1. Get the code

```bash
cd ~
git clone https://github.com/Obi-Jacobi/kasa-freeze-guard.git
cd kasa-freeze-guard
python3.14 -m venv .venv
.venv/bin/pip install --only-binary :all: -e .
```

What this does: `git clone` downloads the code into a `kasa-freeze-guard` folder in your home folder.
The last two lines set up a private copy of Python inside that folder (named `.venv`) and
install the program into it. (`--only-binary :all:` gets ready-made versions of everything it needs.
Without it, the install can fail on older Intel Macs.)

**Run the rest of the commands from inside that folder.** If you close Terminal and come back
later, run `cd ~/kasa-freeze-guard` first.

### 2. Find the plugs

```bash
.venv/bin/kasa discover
```

This lists every Kasa device with its IP address. If it says authentication is required, run it with
your Kasa app login:

```bash
.venv/bin/kasa --username you@email.com --password 'your-password' discover
```

Then **reserve those IP addresses in your router** (often called "DHCP reservation" or "static lease")
so the plugs keep the same address.

Quick test that you can control one:

```bash
.venv/bin/kasa --host 192.168.1.50 --username you@email.com --password '...' on
.venv/bin/kasa --host 192.168.1.50 --username you@email.com --password '...' off
```

### 3. Configure

```bash
cp config.example.toml config.toml
chmod 600 config.toml
nano config.toml
```

`chmod` keeps other accounts on the Mac from reading the file, since it holds your password.
`nano` is a simple text editor. When you're done, press Ctrl+O then Enter to save, and Ctrl+X to exit.

Set your latitude/longitude, an email for `user_agent`, your Kasa login, and the plug IPs.
`config.toml` is in `.gitignore`, so it never gets committed.

### 4. Dry run

```bash
.venv/bin/freeze-guard --config config.toml --dry-run
```

This prints the next 12 forecast hours, marks the ones that count as stormy, and shows what it
*would* do, without touching the plugs. (`<-` marks hours inside the 30-minute look-ahead.)

### 5. Real run

```bash
.venv/bin/freeze-guard --config config.toml --verbose
```

### 6. Schedule it with cron

Cron is the Mac's built-in tool for running programs on a schedule. Open its list of jobs:

```bash
EDITOR=nano crontab -e
```

Add this line (adjust the path if you put the code somewhere else), then save and exit
`nano` like before. If the Mac asks whether Terminal may make changes, click **OK**.

```
*/10 * * * * cd $HOME/kasa-freeze-guard && .venv/bin/freeze-guard --config config.toml
```

This runs it every 10 minutes. Wait 10 minutes, then check that it's running (Ctrl+C to stop watching):

```bash
tail -f ~/kasa-freeze-guard/freeze-guard.log
```

Each run logs one line plus one line per plug, e.g.

```
2026-12-11 19:30 INFO  mode=auto forecast=ok on_until=Sat 12/12 05:00 -> ON
2026-12-11 19:30 INFO    front        ON
2026-12-11 19:30 INFO    back         ON
```

## Everyday use

- **Force on / force off:** set `mode = "on"` or `mode = "off"` in `config.toml`. Set it back to
  `"auto"` when done. The next run picks it up, no restart needed.
- **Using the Kasa app by hand:** works, but while in `auto` the next run (≤ 10 min later) puts the
  plugs back to what the forecast says. Use `mode` for anything longer than a few minutes.
- **Tuning:** if it turns on too often for light flurries, raise `min_precip_chance`. If you want
  it on for near-freezing rain too, raise `max_temp_f` to 34–35.
- **Getting updates:** when there's a new version of the code, run these (your `config.toml` is
  left alone):

  ```bash
  cd ~/kasa-freeze-guard
  git pull
  .venv/bin/pip install --only-binary :all: -e .
  ```

## Troubleshooting

| Problem or log message | Likely cause / fix |
|---|---|
| `command not found` | Git or Python isn't installed, or Terminal was open during the install. Quit and reopen Terminal, then recheck [Before you start](#before-you-start-prepare-the-mac). If it's `.venv/bin/...`, run `cd ~/kasa-freeze-guard` first. |
| `No matching distribution found` or a `Failed building` error during the install | Check that the Mac has macOS 10.15 or newer, and that you used the exact install command from step 1. |
| `CERTIFICATE_VERIFY_FAILED` | Run **Install Certificates.command** ([Install Python](#3-install-python), step 3). |
| `Forecast unavailable` | Internet or NWS hiccup. Occasional ones are fine; if constant, check `latitude`/`longitude` (must be in the US). |
| `FAILED to set ...: AuthenticationError` | Kasa login wrong or missing in `config.toml`. Test with the `kasa` command in step 2. |
| `FAILED to set ...: TimeoutError` / `no device answered` | Plug unplugged, off Wi-Fi, or its IP changed. Run `kasa discover`. |
| Nothing new in the log | Cron isn't running it. Check `crontab -l`, and that the Mac isn't asleep. |

**Firmware updates:** TP-Link has changed how local control works in past firmware updates. If it
works now, consider turning off automatic firmware updates for these plugs in the Kasa app.

## Development

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

Code map (`src/freeze_guard/`):

| File | What it does |
|---|---|
| `cli.py` | Entry point: load config → forecast → decide → switch plugs → save state |
| `logic.py` | The on/off decision. Pure functions, fully tested — start here |
| `forecast.py` | Fetches and parses the NWS hourly forecast |
| `plugs.py` | Switches the Kasa plugs via `python-kasa` |
| `config.py` / `state.py` | Read `config.toml` / read-write `state.json` |

## Ideas for later

- Refreeze: rain above freezing followed by a hard freeze.
- Notifications (ntfy.sh, email) when the plugs turn on, or when the forecast has failed for hours.
- Move the logic into Home Assistant (Pyscript) for a phone app and remote override.
