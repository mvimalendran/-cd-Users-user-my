# Scheduling scanner.py

flip-scanner does not schedule itself - it's a single script meant to be
triggered once a day by your OS. Below are working examples for
**8:00 AM Eastern Time** on Linux/macOS (cron), macOS (launchd), and
Windows (Task Scheduler). Pick whichever matches your machine.

Replace `/path/to/flip-scanner` and the Python path below with your actual
paths (`which python3` on macOS/Linux, `where python` on Windows).

---

## Linux / macOS - cron

Cron doesn't know about Eastern Time by default - it uses your system's
local timezone (or UTC on many servers). The cleanest fix is to set the
timezone directly on the crontab line with `CRON_TZ` (supported by cronie /
Vixie cron, the default on most Linux distros and macOS):

```cron
CRON_TZ=America/New_York
0 8 * * * cd /path/to/flip-scanner && /usr/bin/python3 scanner.py >> scanner.log 2>&1
```

Edit your crontab with `crontab -e` and paste the two lines above.
`America/New_York` automatically accounts for EST/EDT daylight saving
shifts, so you don't need to touch this twice a year.

**If your cron doesn't support `CRON_TZ`** (some minimal/BusyBox cron
implementations), fall back to a plain UTC time and remember to adjust it
by hand for daylight saving:

```cron
# 8:00 AM EST (UTC-5), roughly Nov-Mar
0 13 * * * cd /path/to/flip-scanner && /usr/bin/python3 scanner.py >> scanner.log 2>&1

# 8:00 AM EDT (UTC-4), roughly Mar-Nov
0 12 * * * cd /path/to/flip-scanner && /usr/bin/python3 scanner.py >> scanner.log 2>&1
```

---

## macOS - launchd (recommended over cron on modern macOS)

Create `~/Library/LaunchAgents/com.flipscanner.daily.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.flipscanner.daily</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/path/to/flip-scanner/scanner.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/path/to/flip-scanner</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>8</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>/path/to/flip-scanner/scanner.log</string>
    <key>StandardErrorPath</key>
    <string>/path/to/flip-scanner/scanner.log</string>
</dict>
</plist>
```

launchd uses your Mac's local system timezone, so as long as your Mac is
set to Eastern Time this runs at 8:00 AM local time automatically
(including DST). Load it with:

```bash
launchctl load ~/Library/LaunchAgents/com.flipscanner.daily.plist
```

To stop/unload it later: `launchctl unload ~/Library/LaunchAgents/com.flipscanner.daily.plist`

---

## Windows - Task Scheduler

From an elevated Command Prompt or PowerShell:

```powershell
schtasks /create /tn "flip-scanner daily" ^
  /tr "python C:\path\to\flip-scanner\scanner.py" ^
  /sc daily /st 08:00 /sd 01/01/2026
```

This uses whatever timezone Windows itself is set to, so make sure your
system timezone is set to Eastern Time (or adjust `/st` accordingly).

You can also set it up via the GUI: open **Task Scheduler** ->
**Create Basic Task** -> Trigger: Daily, 8:00 AM -> Action: **Start a
program** -> Program: `python`, Arguments:
`C:\path\to\flip-scanner\scanner.py`.

---

## Checking it worked

However you schedule it, `scanner.py` prints a summary to stdout and
appends new hits to `hits_log.json`. Check `scanner.log` (or the
Task Scheduler run history) the next morning, or just open the dashboard
with `python view_hits.py`.
