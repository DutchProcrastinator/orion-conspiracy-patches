# Reverse-engineering notes

Notes on `ENGLISH.EXE` (original English build, 114,768 bytes, MD5
`bf04a4c426ecd31017fe40dd77a47417`). Everything here comes from static analysis of the
executable and a few of the data files; nothing was traced in a running game. Statements
marked *(hypothesis)* are readings of the code that have not been confirmed.

## Conventions

- 16-bit real-mode DOS MZ executable, not packed (no LZEXE/PKLITE). Header is `0x200` bytes.
- **Image offset** = file offset − `0x200`. All addresses below are image offsets.
  Disassemble with:

  ```sh
  tail -c +513 ENGLISH.EXE > img.bin
  ndisasm -b 16 img.bin > all.asm              # whole image, addresses = image offsets
  ndisasm -b 16 -o 0x2d1e -e $((0x2d1e)) img.bin | head -20   # from one address
  ```

- Startup code begins at `0x4F2`. It stores the data-segment paragraph `0x0F1D` in `[cs:0x4A]`,
  so a DS-relative offset `X` is at image offset `0xF1D0 + X`. Variables like `[0x75F4]` are
  DS-relative.
- A second code segment (the timer library) lives at paragraph `0x0E3C` (image offset `0xE3C0`),
  called with far calls such as `call 0xE3C:0x7F4`.
- The engine identifies itself as "Interspective Logic Language" (ILL). Error strings:
  *Incorrect graphics / music / fx / voices for current logic*.

## Timing and the 10 fps cap

| Address | What |
| --- | --- |
| `0x2D1E`–`0x2D26` | Registers a tick callback with the timer library with `mov word [bp+2],0x00FA`. The immediate (image `0x2D25`) is the rate: **250 Hz**. This is what `--fps` changes. |
| `0x2DE8` | The tick callback: `inc word [0x767F]`. |
| `0x2E4E` | Resets the tick counter (`[0x767F] = 0`). |
| `0x2E55` | Frame wait: spins until `[0x767F] >= [0x75F4]`, calling `0x7DD1` while waiting. |
| `0x0653` | Default frame delay: `mov word [0x75F4],0x19` (**25 ticks** = 100 ms at 250 Hz = 10 fps). |
| `0x5BB9` | Script-callable setter *(hypothesis)*: `[0x75F4] = max(1, 25 - arg)`. Scripts can therefore change the frame delay; because the patch scales the tick *rate*, such changes scale too. |

Every frame loop has the same shape (reset at the start, wait at the end). Reset/wait pairs:

`0x0864/0x0A1E` (main game loop), `0x4271/0x439A`, `0x9A76/0x9B01`, `0x9DA3/0x9E20`,
`0xA846/0xA93F`, `0xAB05/0xABBF`, `0xD1F1/0xD2E3`.

The main loop at `0x0859`–`0x0A1E` handles input, logic and drawing once per frame.

### Startup speed test

`0x2C82`–`0x2CDC` runs `2 × 65536` iterations of `dec dx / jnz` and compares the tick counter
with `0x19` (image `0x2CB6` holds the limit). Slower than the limit keeps defaults; faster takes
the "fast machine" path: `[0x76AD] = 1`, `[cs:0x6C] = 2`, `[cs:0x6E] = 4` (instead of 4 and 8), and
`[cs:0xC9DD] = 0x0BB8`. `[cs:0x6C]` / `[cs:0x6E]` are clamps used around `0x9678`–`0x9701`, which
looks like per-frame scroll step limits for the camera *(hypothesis)*. The patcher scales the limit
by `fps / 250` so the machine is still classified the same way after the rate change.

### Caveats of changing the rate

Game logic is stepped per frame, so everything speeds up. Some counters are measured in frames
and shrink in real time, e.g. `[0x7636]` is set to 4 when the action menu opens (`0x4248`) and to
8 for click auto-repeat in the main loop (`0x09E5`).

## Clicking and exits

Hotspot "kind" is kept in `[0x7528]` (values seen: `0xC9`, `0xCB`, `0xCC`, `0xCD`). The main loop
handles the mouse around `0x09C7`–`0x09FD`; `0x41C7` is the click handler; `0x4248` is an
icon/action menu loop *(hypothesis)*.

For kind `0xCB`, `0x4DA8` runs:

```
4DB9  cmp word [0x7522],0        ; hotspot lookup result non-zero? (see below)
4DBE  jnz 0x4DDF                 ; non-zero -> skip walking
...   (pathfinder setup via 0x93E9 / 0x9140, then)
4DD5  mov bx,[0x7522]
4DD9  mov bp,0x4DED              ; completion callback
4DDC  jmp 0x94C2                 ; start the walk
4DDF  mov byte [0x761A],1        ; shortcut: treat as already arrived
4DE4  mov bx,[0x7522] / jmp short 0x4DED
```

`[0x7522]` is recomputed every frame in the main loop (`0x095F`–`0x09A2`): cleared, then set from a
lookup call (`call 0xE38D` with `si = [cs:0xF2]`) that appears to return the hotspot under the cursor,
`0xFFFF` meaning none *(hypothesis)*. It is **not** a stored walk target. An earlier reading of `0x4DB9`
as "a second click skips the walk" (i.e. a built-in double-click) was wrong, and the game has no
double-click feature. The branch at `0x4DB9` skips the pathfinder walk when the lookup returned
non-zero; which clicks produce zero or non-zero here has not been established.

`--skip-walk` turns `jnz` into `jmp` at image `0x4DBE` (`75 1F` → `EB 1F`), so the walk-less branch is
always taken. The effect is unverified: the walk-less path with `[0x7522] = 0` has not been observed in a
running game and may misbehave. A real double-click would need click timing (for example remembering the
last exit and the tick count of the previous click) in a small code cave; it is not implemented.

`0x4EB1` and `0x4EB2` are bare `ret` stubs, so the `cmp di,[0x752E]` checks near `0x44DB` and
`0x4535` do not do anything on their own.

## Movies

All movies go through one routine and one DOS EXEC.

| Address | What |
| --- | --- |
| `0x6B6C`–`0x6B85` | Script opcode handler: pops a file name (`0x4A49`), sets DS to the script segment `[0x75FA]`, calls the player. The **only** call site of `0xCF1D`. |
| `0xCF1D` | Movie wrapper: `call 0xCF41` (find the file; carry set = not found), `jc` to the exit, else `0xCFAD` (build the command tail) and `0xD02D` (run). |
| `0xCF41` | Tries the name as given, then with the CD prefixes stored at DS `0xA0` / `0xB0`. |
| `0xD02D`–`0xD054` | `INT 21h, AH=4Bh` EXEC of `SMACKPLY.EXE` with tail ` /n /q /k1 /k2 /s300000`. The only EXEC in the program. |

`--skip-movies` changes the `jc 0xCF31` at image `0xCF29` into `jmp short 0xCF31`
(`72 06` → `EB 06`), so the wrapper always takes the "not found" exit. The code that follows the
call (palette and screen restore, setting redraw flags at `0x6B88`–`0x6BA5`) still runs.

## Data files

From a Windows hard-disk install folder (`ORION`):

| File | Contents |
| --- | --- |
| `CER_000.DAT` (1.1 MB) | Graphics. Starts with the dwords `0x488`, `4`, then pixel data; contains named sprite sets (cursor, font, icons, controls, objects, walk/talk/wait animations). |
| `CER_000A.DAT` (5.9 MB) | More graphics: character walk and talk animation sets. |
| `CER_S01.DAT`–`CER_S15.DAT` | Creative Voice Files (speech / sound effects). |
| `CER_SDFX.DAT` (208 bytes) | A table of 32-bit offsets into the sound data. |
| `CER_GAME.nnn` | Savegames, 76,216 bytes each. |
| `CER_MIDI.ADV`, `CER_DIGI.ADV`, `*.ADV` | Sound drivers. |
| `ORION.INI` / `ORION.BAT` | Command-line switches / launcher. |

## Open questions

- **Where are the game scripts?** The exe contains a file-name table (DS offset 0, image
  `0xF1D0`): `ORION.INI`, `ORION.CD`, `xxx_main.dat`, `xxx_prog.dat`, `xxx_vocs.dat`,
  `xxx_graf.dat`, `xxx_tune.dat`, `xxx_sdfx.dat`, `xxx_midi.adv`, `xxx_digi.adv`,
  `pcspkr.adv`, `xxx_TIMB.ad`, `xxx_game.`, plus CD paths `D:\xxxxxxxx.xxx` and
  `D:\ENGLISH\xxxxxxxx.xxx`. `xxx` is replaced at startup (`0x23BC`) by the 3-byte prefix at DS
  `0xD7E`, which is `CER`. The shipped hard-disk folder has `CER_SDFX.DAT`, `CER_MIDI.ADV`,
  `CER_DIGI.ADV` and `CER_GAME.nnn` but **no** `CER_main.dat`, `CER_prog.dat`, `CER_graf.dat`,
  `CER_tune.dat` or `CER_vocs.dat`. How `CER_000.DAT` / `CER_S*.DAT` relate to those names, and where
  the ILL bytecode lives, is unresolved. Possibly the missing files are read from a CD image.
- **A second build.** Some installs ship a 114,608-byte `ENGLISH.EXE`. It has not been analysed and
  may be the build that matches the numbered data files.
- **Skipping in-engine cutscenes / booting into the first room.** Needs the scripts. An alternative
  is to auto-load a save at startup; the load path is around `0xA2A7`–`0xA3C4` (reads
  `0x6936` bytes of fixed state plus a variable-length block from `xxx_game.nnn`).
- **Real fast travel.** No room table has been identified.
- **CD check.** `0x3375` appears to read blocks from `ORION.CD` and compare them *(hypothesis)*.
  Not analysed further.
