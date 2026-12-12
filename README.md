# The Orion Conspiracy – patches

Small, byte-verified patches for the English `ENGLISH.EXE` of *The Orion Conspiracy*
(1995, Divide By Zero), a DOS point-and-click adventure with a few rough edges that
these patches try to smooth over:

- the game is capped at **10 frames per second**,
- there is no shortcut for leaving a screen: you always wait for the character to **walk to the exit**,
- every launch starts with **intro movies**.

This repository contains a patcher script and the reverse-engineering notes behind it.
**It contains no game code or data.** You patch your own copy of the game; the script only
knows a few offsets and replacement bytes.

> **Status: experimental.** The patch points were found by static analysis (disassembly)
> and have not been tested widely in-game. Keep a backup of your game folder and please
> report what works and what doesn't (see [Feedback](#feedback)).

## What it does

| Option | Effect | Status |
| --- | --- | --- |
| `--fps HZ` | Raises the engine's tick rate. The stock game ticks at 250 Hz and waits 25 ticks per frame (100 ms, i.e. 10 fps). `--fps 625` gives a 25 fps cap. Allowed range 250–1000. | Patch points verified byte-for-byte. See the caveats below. |
| `--skip-walk` | Attempt at a quick exit: never starts the pathfinder walk when you click an exit-type hotspot, going straight to the arrival handling. This is *not* a double-click feature (the game has none); it would make every click on such a hotspot instant. | Experimental and **may not work**: the click code was only read, never run. |
| `--skip-movies` | Skips the intro: never launches the Smacker movie player. Every movie, intro and mid-game, goes through one routine, which now returns as if the movie file were missing. If the intro consists only of movies, the game should start straight in the opening room. | Experimental; not yet confirmed in-game. In-engine (non-movie) cutscenes, if any, are not affected. |

Options can be combined. Each one changes between one and three bytes.

## Requirements

- Python 3.8 or newer (standard library only).
- The **original English `ENGLISH.EXE`**, exactly **114,768 bytes**
  (MD5 `bf04a4c426ecd31017fe40dd77a47417`,
  SHA-256 `eca906ca1b6523f1f62e9aad5180abb5d642780e57e1ae51b825b190aa6d7978`).

The script refuses anything else, including an exe that is already patched or a different
build (for example a 114,608-byte `ENGLISH.EXE` found in some installs, which has not been
analysed), and writes nothing in that case.

## Usage

```sh
# Copy ENGLISH.EXE somewhere safe first, then:
python3 patch_orion.py ENGLISH.EXE --fps 625 --skip-walk --skip-movies
```

This writes `ENGLISH_patched.EXE` next to the input and never modifies the input.
Use `-o PATH` to choose another output and `--force` to overwrite an existing one.
To use the result, put it in the game folder under the name your `ORION.BAT` launches
(normally `ENGLISH.EXE`), keeping the original as a backup.

Always patch the **original** exe, not a previously patched one.

## DOSBox notes

The frame-rate patch only removes the 10 fps *cap*. If the machine cannot draw a frame in
the time available, raising the cap does nothing. With DOSBox's `cycles=auto` the game ran
CPU-bound in testing; setting `cycles=max` (or a high fixed value) made it run much
smoother. Try that first, then the patch.

## Caveats

- **`--fps`**: the game logic is stepped once per frame, so walking, scrolling and
  animations speed up by the same factor as the frame rate. A few short frame-counted timers
  (input debounce and auto-repeat) also shrink in real time. Try different values (for example
  500, 625 or 750) and keep the one that feels right.
- **`--skip-walk`**: forces the click code down the branch that skips the pathfinder walk for the
  hotspot type used by exits, and possibly for other hotspots of that type. The character may jump
  instead of walk, or the exit may not trigger at all.
- **`--skip-movies`**: also skips mid-game movies, not just the intro.

## What is *not* done (yet)

- A real **double-click to leave**: single click walks as usual, a double-click leaves at once.
  The game has no double-click handling, so this needs new click-timing code. `--skip-walk` is only a
  crude stand-in that tries to make every click on an exit instant.
- Skipping in-engine (non-movie) cutscenes, should any play before the opening room. That needs the
  game's scripts, which have not been found; see [docs/NOTES.md](docs/NOTES.md#open-questions).
- A fast-travel map. No room table has been found yet.

## How it works

Short version: the engine registers a tick callback at 250 Hz and every frame loop waits for
`[0x75F4]` ticks (default 25). The patcher changes the 250. Clicking an exit normally starts a
pathfinder walk; the click code has a branch that skips the walk, and `--skip-walk` forces it.
All movies go through one routine that runs `SMACKPLY.EXE`; `--skip-movies` makes it bail out
early. Details, addresses and open questions are in [docs/NOTES.md](docs/NOTES.md).

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests use a synthetic stand-in file, so no game data is needed.

## Repository layout

```
patch_orion.py          the patcher (CLI + apply_patches() function)
LICENSE                 GNU GPL v3
tests/                  unit tests on a synthetic file
docs/NOTES.md           reverse-engineering notes, addresses, open questions
.gitignore              keeps game files out of the repository
```

## Feedback

Please open an issue with: which options you used, your DOSBox (or other) setup including
`cycles`, and what you saw. Notes on where the game's scripts live, or on the 114,608-byte
build, would be especially welcome.

## License

The patcher and tests are free software under the **GNU General Public License v3.0 or later**
(see [LICENSE](LICENSE)). This covers only the code in this repository, not the game.

## Legal

Unofficial fan patches, not affiliated with or endorsed by the game's developers or
publishers. No game files are distributed here; you need your own copy of the game.
