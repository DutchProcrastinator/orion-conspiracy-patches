#!/usr/bin/env python3
# Copyright (C) 2026 the orion-conspiracy-patches contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""
Patcher for The Orion Conspiracy (1995, DOS) - original English ENGLISH.EXE.

Applies small, byte-verified patches to a COPY of the executable. The input
file is never modified; the result is written to ENGLISH_patched.EXE next to it
(or to --output).

Options (combine freely, at least one is required):

  --fps HZ        Raise the engine tick rate. The stock game ticks at 250 Hz and
                  waits 25 ticks per frame (100 ms = 10 fps). 625 gives a 25 fps
                  cap. Range 250..1000. Walking and animation speed scale with it.

  --skip-walk     EXPERIMENTAL, may not work. Never start the pathfinder walk when an
                  exit-type hotspot is clicked; go straight to the arrival handling.
                  This is not a double-click feature (the game has none).

  --skip-movies   EXPERIMENTAL. Never launch the Smacker movie player. Every
                  movie (intro and mid-game) goes through one routine, which
                  now always reports "movie not found" and returns.

Requires the original 114,768-byte ENGLISH.EXE. Anything else (different size,
already patched, other build) is refused and nothing is written.

Usage:
  python3 patch_orion.py ENGLISH.EXE --fps 625 --skip-walk --skip-movies
"""
import argparse
import hashlib
import os
import sys

HDR = 0x200                 # MZ header size: file offset = image offset + HDR
EXPECTED_SIZE = 114768
KNOWN_ORIGINAL_MD5 = "bf04a4c426ecd31017fe40dd77a47417"

# (image offset of context, expected original bytes). All are checked before
# anything is written, whichever options are selected.
CHECKS = {
    "tick rate":         (0x2D22, bytes.fromhex("c7 46 02 fa 00")),            # mov word [bp+2],0x00FA
    "calibration limit": (0x2CB2, bytes.fromhex("83 3e 7f 76 19")),            # cmp word [0x767F],0x19
    "exit walk":         (0x4DB9, bytes.fromhex("83 3e 22 75 00 75 1f")),      # cmp [0x7522],0 / jnz 0x4DDF
    "movie player":      (0xCF26, bytes.fromhex("e8 18 00 72 06")),            # call 0xCF41 / jc 0xCF31
}

FPS_MIN, FPS_MAX = 250, 1000


class PatchError(Exception):
    """The input is not the expected original executable, or options are invalid."""


def apply_patches(data, fps=None, skip_walk=False, skip_movies=False):
    """Return (patched_bytes, [descriptions]). `data` is not modified."""
    if fps is None and not skip_walk and not skip_movies:
        raise PatchError("nothing to do: choose at least one patch")
    if fps is not None and not FPS_MIN <= fps <= FPS_MAX:
        raise PatchError(f"fps must be between {FPS_MIN} and {FPS_MAX}")
    if len(data) != EXPECTED_SIZE or data[:2] != b"MZ":
        raise PatchError(
            f"unexpected file: expected the original {EXPECTED_SIZE}-byte ENGLISH.EXE "
            f"(got {len(data)} bytes)")
    for name, (off, expected) in CHECKS.items():
        if data[HDR + off:HDR + off + len(expected)] != expected:
            raise PatchError(
                f"bytes at patch point '{name}' do not match - already patched, or a different build?")

    d = bytearray(data)
    log = []
    if fps is not None:
        d[HDR + 0x2D25:HDR + 0x2D27] = fps.to_bytes(2, "little")   # timer rate, imm16
        d[HDR + 0x2CB6] = round(0x19 * fps / 250)                  # startup speed-test limit, imm8, scaled
        log.append(f"tick rate {fps} Hz -> {fps / 25:.0f} fps cap")
    if skip_walk:
        d[HDR + 0x4DBE] = 0xEB      # jnz 0x4DDF -> jmp short 0x4DDF
        log.append("clicking an exit skips the walk to it (experimental, may not work)")
    if skip_movies:
        d[HDR + 0xCF29] = 0xEB      # jc 0xCF31 -> jmp short 0xCF31
        log.append("movie player is never launched (experimental)")
    return bytes(d), log


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Patch a copy of the original ENGLISH.EXE of The Orion Conspiracy.",
        epilog="See README.md for details and caveats.")
    ap.add_argument("exe", help="path to the ORIGINAL ENGLISH.EXE (never modified)")
    ap.add_argument("--fps", type=int, metavar="HZ",
                    help=f"engine tick rate, {FPS_MIN}..{FPS_MAX} (stock 250 = 10 fps cap; 625 = 25 fps)")
    ap.add_argument("--skip-walk", action="store_true", help="experimental, may not work: clicking an exit skips the walk to it")
    ap.add_argument("--skip-movies", action="store_true", help="experimental: never launch the movie player")
    ap.add_argument("-o", "--output", help="output path (default: ENGLISH_patched.EXE next to the input)")
    ap.add_argument("--force", action="store_true", help="overwrite the output file if it exists")
    a = ap.parse_args(argv)

    try:
        data = open(a.exe, "rb").read()
    except OSError as e:
        ap.error(str(e))

    out = a.output or os.path.join(os.path.dirname(os.path.abspath(a.exe)), "ENGLISH_patched.EXE")
    if os.path.abspath(out) == os.path.abspath(a.exe):
        ap.error("output would overwrite the input file; choose a different --output")
    if os.path.exists(out) and not a.force:
        ap.error(f"{out} already exists (use --force to overwrite)")

    try:
        patched, log = apply_patches(data, a.fps, a.skip_walk, a.skip_movies)
    except PatchError as e:
        print(f"error: {e}. Nothing written.", file=sys.stderr)
        return 1

    md5 = hashlib.md5(data).hexdigest()
    print(f"Input MD5 {md5}" + ("  (matches the known original)" if md5 == KNOWN_ORIGINAL_MD5 else "  (not the known original, but patch points match)"))
    with open(out, "wb") as f:
        f.write(patched)
    print("Wrote", out)
    for line in log:
        print(" -", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
