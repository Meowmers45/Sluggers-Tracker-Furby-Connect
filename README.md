# Sluggers Stat Tracker + Furby Connect

https://github.com/Meowmers45/Sluggers-Tracker-Furby-Connect

An Automatic Stat Tracker for MSS on Dolphin, with optional Furby Connect reactions.

Special thanks to jackharrhy for setting up the original download site, and to
isThatC2 for the Sluggers Stat Tracker this project is built from.

## Disclaimers ⚠️
- Sluggers Stat Tracker supports Windows and Linux. This application utilizes the dolphin-memory-engine Python library. The original tracker did not support macOS; use macOS at your own risk.
- Sluggers Stat Tracker is designed for use with Dolphin Emulator only and does not work with other emulators or official hardware.
- Sluggers Stat Tracker does not support modes outside of Exhibition Matches. Playing Challenge Mode, Minigames, etc. will cause unintended behavior.
- There is a known bug that causes the stat tracker to either fail to detect the start of a match or falsely detect a match start before it happens. This appears to be caused by an issue in the dolphin-memory-engine Python library, and I am unfortunately unable to fix it at this time. More info is at the end of the README.
- The Furby Connect add-on is unofficial and is not affiliated with Hasbro. Use it at your own risk. Furby is a trademark of Hasbro.

## Description
This program is a command-line/windowed application that reads Dolphin memory addresses live during Exhibition Matches in Mario Super Sluggers in order to track game stats live and later output them into an Excel Workbook. Simply run it in the background while Sluggers is open in Dolphin, enter an Exhibition Match, and the tracker will begin tracking the game's events automatically.

This fork adds an optional Furby Connect mode. The Furby can root for either
team in the match and reacts to hits, runs, home runs, strikeouts, double plays,
errors, steals, star moves, and the final result with actions from the Bluefluff
action list. If the Furby has the `SWAPOFWA.DLC` personality file installed, it
can also switch personalities at the start of each game.

## Prerequisites
If you are using the portable .exe version found at the link above, no prerequisites are required other than Dolphin Emulator and a copy of Mario Super Sluggers (USA version). However, if you are using the source code version (.py files), please install the prerequisite Python modules specified in requirements.txt.

For Furby reactions you also need:
- A Furby Connect that is awake and not already connected to another device.
- Bluetooth LE support on the machine running the tracker.
- The optional `SWAPOFWA.DLC` file installed on the Furby for personality changes.

## Installation
Download the [latest portable version](https://github.com/Meowmers45/Sluggers-Tracker-Furby-Connect/releases) of the Sluggers Stat Tracker, or download the source code from the repo (not recommended).

For a source install:

```bash
pip install -r requirements.txt
python stat_tracker.py
```

## Instructions
- Download the stat tracker.
- Run Dolphin and open Mario Super Sluggers.
- Run stat_tracker.py anytime before an exhibition match begins. This can be done anywhere from the title screen up until the end of the match start cutscene.
- On the first run, the tracker asks whether to enable Furby reactions and which team the Furby should root for. Answer the prompts once; the answers are saved to `furby_config.json`.
- Make sure the Furby is awake before the match starts. The tracker connects in the background, so it will not block stat tracking.
- The stat tracker will wait until it detects a match starting and will automatically begin tracking stats!
- That's it! You can view the play-by-play logs in the terminal or you can minimize it until the game is over.
- Once the match ends and the game reaches the MVP screen (or if the match is ended early), the stat tracker will output an Excel sheet (.xlsx) and a .log file containing its results.
- The tracker will automatically start tracking a new game if you click the rematch button, otherwise if you exit to the main menu, the tracker will ask you if you want to track another game.

## Furby Connect Integration

### Setting up the Furby
The first time the tracker runs without a `furby_config.json`, it opens an
interactive setup:

1. Enable or disable Furby reactions.
2. Choose the team the Furby will root for. The name must match a team in
   `MemoryHandling/team_branding.json` (the full name or short name both work).
3. Optionally enter the Furby Bluetooth address. Leave it blank to scan.
4. Choose a personality, or `auto` to rotate personalities each game.

The tracker saves the answers to `furby_config.json` next to `stat_tracker.py`
(or next to the executable). Use `--furby-setup` to change them later.

You can also edit `furby_config.json` directly. See
`furby_config.example.json` for a starting point:

```json
{
  "enabled": true,
  "team": "Mario Fireballs",
  "address": null,
  "personality": "auto",
  "dlc_filename": "SWAPOFWA.DLC",
  "scan_timeout_seconds": 8.0,
  "reconnect_delay_seconds": 5.0,
  "reaction_cooldown_seconds": 0.6,
  "dlc_settle_seconds": 10.0,
  "notify_connection": true
}
```

`address` can be a platform Bluetooth address; leave it as `null` to scan for a
device named "Furby". If more than one Furby is nearby, set the address to
avoid connecting to the wrong one.

`dlc_settle_seconds` is the pause between connecting and the first action. A
Furby is still busy reading its own DLC files right after it answers the slot
queries, so the tracker waits this long, re-checks the DLC slots, and only
then changes personality and starts reacting. The value is capped at 20
seconds; use `0` to send immediately.

### Command-line options

```text
--furby-setup             Run the interactive setup even if a config exists
--no-furby                Disable Furby reactions for this run
--furby-config PATH       Use a different Furby settings file
--furby-team NAME         Team for the Furby to root for
--furby-address ADDRESS   Connect to a specific Furby address
--furby-personality NAME  base, dj, princess, ninja, pirate, cat, popstar, or auto
```

For example:

```bash
python stat_tracker.py --furby-team "Luigi Knights" --furby-personality cat
```

If the configured team is not playing in the current match, reactions stay off
for that game and the tracker logs the teams that were found. This prevents the
Furby from celebrating the wrong team after a custom team-name change.

### Reactions
All actions are documented in the [Bluefluff action list](https://github.com/Jeija/bluefluff/blob/master/doc/actionlist.md).

| Game event | Root team does it | Other team does it |
|------------|-------------------|--------------------|
| Run scored | cheers / hugs | groans / sad whimper |
| Home run | big laugh / "oh kah furb!" | surprised / sad |
| Hit | "love it!" | "noo likey!" |
| Walk | "so in to this!" | "hmm, not so sure" |
| Strikeout | gefaw laugh | sad / whine |
| Double or triple play | gefaw laugh / big cheer | whine / sad |
| Error (bobble) | laugh | whine |
| Stolen base | cheer | groan |
| Caught stealing | laugh | sad |
| Star swing / star pitch | cheer / laugh | surprised |
| Game over | "yes! The day is ours" | sad whimper |

On top of the outcomes above, the Furby follows the play-by-play: every ball,
strike, contact (barrel hit and ball in play), fair/foul ball, catch, throw,
loose ball, fielder holding the ball, ground out, sacrifice fly, hit by pitch,
steal, pickoff, buddy jump, star move and star hit, every scoring play (with an
extra celebration for multi-run scoring plays), plus inning changes, new
batters, pitcher changes, replays, pauses and the final result.

Reactions have per-event cooldowns (0.5 seconds for the play-by-play events)
and a short global cooldown (`reaction_cooldown_seconds`) so a busy inning does
not flood the Bluetooth link. Home runs are treated as priority reactions.

### Personalities and SWAPOFWA.DLC
At connect time the tracker asks the Furby for its DLC slot allocation
(GeneralPlus command `0x72`) and then reads each filled slot (`0x73`). After the
settle window it repeats the check, because a Furby that has just connected may
still be finishing work on its DLC files and report stale slots. If a slot is
named `SWAPOFWA` (the eight-character name Furby reports for `SWAPOFWA.DLC`),
personality changes are enabled and the personality action is sent ahead of any
queued reactions.

The personality actions are the ones requested for this project:

| Action | Personality |
|--------|-------------|
| `(73,0,0,0)` | Base |
| `(73,0,0,1)` | DJ |
| `(73,0,0,2)` | Princess |
| `(73,0,0,3)` | Ninja |
| `(73,0,0,4)` | Pirate |
| `(73,0,0,5)` | Cat |
| `(73,0,0,6)` | Popstar |

With `"personality": "auto"`, the Furby changes personality at the start of
each game in that order. Set a specific personality in the config to keep it.
Input 73 is only sent after the DLC check succeeds. If the DLC is present but
not active, the tracker logs a warning; activate it in the Furby app if the
change does not take effect.

### Furby troubleshooting
- **No Furby found:** wake the Furby (touch its sensors), make sure it is not
  connected to a phone, and keep it close to the computer. You can also put its
  Bluetooth address in `furby_config.json`.
- **Furby connects but does not react:** make sure the rooting team matches a
  team in the current match and that the config has `"enabled": true`.
- **Personality never changes:** the tracker did not find `SWAPOFWA` in a DLC
  slot. Use the Furby app to check that the file is installed and active. The
  base action list marks input 73 as empty; these actions are enabled by the DLC.
  If the Furby was still loading its files at connect time, raise
  `dlc_settle_seconds` (up to 20).
- **`bleak` is missing:** install the requirements again with `pip install -r
  requirements.txt`. The rest of the stat tracker still runs without Furby
  support if the import fails.
- **Wrong Furby in a room with several:** set `address` in the config to the
  intended device.

## Custom Team Names
Want to change the team names in the stat tracker for your league? Sluggers Stat Tracker supports custom team names!
- Go to your extracted folder
- Open the MemoryHandling folder and open team_branding.json in a text editor
- Change the full and short team name to your name of choice. For example, to change the Mario Fireballs to the Delfino Sunburns, you would replace "Mario Fireballs" with Delfino Sunburns and "Fireballs" with Sunburns
- If Furby reactions are enabled, update the `team` value in `furby_config.json` to the new name as well.

## My Stat Tracker Isn't Detecting Match Start / Is Detecting a Match Start That Didn't Happen
If your stat tracker seems to be unresponsive or misbehaving, it is likely due to an issue with the dolphin-memory-engine Python module. Since it is not an issue caused by the stat tracker itself, I am unable to fix it directly. I have, however, found a workaround for this issue.

If at any point your stat tracker fails to detect a match properly:
1. **MAKE A SAVE STATE!** — Especially if a match has already been initiated. The stat tracker should instantly recognize a match has begun once you press the Start Button on the Match Rules Select Screen. If the intro cutscene has started playing and the tracker log has not printed "match is starting now!", it is reading incorrect data and will not function correctly. Making a save state will save time setting up teams again!
2. Close Mario Super Sluggers, but **DO NOT** close Dolphin.
3. Go to Config -> Advanced -> Enable MMU, then turn it on and back off a few times, leaving it off in the end.
4. Close Settings and reopen Mario Super Sluggers.
5. Load the save state you made previously.

In my experience developing the stat tracker, this has worked without fail. You can also do this process before attempting to use the stat tracker (opening and then immediately closing Sluggers, then following steps 2–4).

## Credits
- [Sluggers Stat Tracker](https://github.com/isThatC2/Sluggers-Stat-Tracker) by isThatC2 and contributors.
- [PyFluff](https://github.com/martinwoodward/PyFluff) by Martin Woodward (MIT), the Python Furby Connect controller this integration is based on.
- [Bluefluff](https://github.com/Jeija/bluefluff) by Jeija and the Furby reverse-engineering community (MIT), source of the action list and protocol documentation.
- [Furble](https://github.com/pdjstone/furby-web-bluetooth) by pdjstone, whose DLC slot queries informed the `0x72`/`0x73` parsing.

The `furby/` package keeps a trimmed, focused subset of the PyFluff connection and
protocol code (the CLI/API server, MCP server and DLC upload tooling are not
included). See `THIRD_PARTY_NOTICES.md` for the full license texts.

Furby is a trademark of Hasbro. This project is not affiliated with Hasbro.

Enjoy!
