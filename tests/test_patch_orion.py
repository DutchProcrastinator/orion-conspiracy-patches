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
"""Tests for patch_orion.py using a synthetic stand-in file (no game data needed).

Run from the repository root:  python3 -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import patch_orion as po  # noqa: E402


def fake_exe():
    """A file of the right size with the expected original bytes at every patch point."""
    d = bytearray(po.EXPECTED_SIZE)
    d[:2] = b"MZ"
    for off, expected in po.CHECKS.values():
        d[po.HDR + off:po.HDR + off + len(expected)] = expected
    return bytes(d)


def diff(a, b):
    return {i: (a[i], b[i]) for i in range(len(a)) if a[i] != b[i]}


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


class ApplyPatches(unittest.TestCase):
    def test_fps_changes_exactly_three_bytes(self):
        src = fake_exe()
        out, _ = po.apply_patches(src, fps=625)
        self.assertEqual(diff(src, out), {
            po.HDR + 0x2CB6: (0x19, 0x3E),   # 25 * 625 / 250 = 62.5 -> 62
            po.HDR + 0x2D25: (0xFA, 0x71),   # 625 = 0x0271 little endian
            po.HDR + 0x2D26: (0x00, 0x02),
        })

    def test_fps_250_is_identity(self):
        src = fake_exe()
        out, _ = po.apply_patches(src, fps=250)
        self.assertEqual(out, src)

    def test_calibration_limit_fits_signed_byte_for_whole_range(self):
        for hz in range(po.FPS_MIN, po.FPS_MAX + 1):
            out, _ = po.apply_patches(fake_exe(), fps=hz)
            self.assertLessEqual(out[po.HDR + 0x2CB6], 0x7F, hz)
            self.assertEqual(int.from_bytes(out[po.HDR + 0x2D25:po.HDR + 0x2D27], "little"), hz)

    def test_skip_walk_changes_one_byte(self):
        src = fake_exe()
        out, _ = po.apply_patches(src, skip_walk=True)
        self.assertEqual(diff(src, out), {po.HDR + 0x4DBE: (0x75, 0xEB)})

    def test_skip_movies_changes_one_byte(self):
        src = fake_exe()
        out, _ = po.apply_patches(src, skip_movies=True)
        self.assertEqual(diff(src, out), {po.HDR + 0xCF29: (0x72, 0xEB)})

    def test_options_combine(self):
        src = fake_exe()
        out, log = po.apply_patches(src, fps=500, skip_walk=True, skip_movies=True)
        self.assertEqual(len(diff(src, out)), 5)
        self.assertEqual(len(log), 3)

    def test_input_is_not_modified(self):
        src = fake_exe()
        copy = bytes(src)
        po.apply_patches(src, fps=625, skip_walk=True, skip_movies=True)
        self.assertEqual(src, copy)


class Refusals(unittest.TestCase):
    def test_nothing_selected(self):
        with self.assertRaises(po.PatchError):
            po.apply_patches(fake_exe())

    def test_fps_out_of_range(self):
        for hz in (0, 249, 1001, 100000):
            with self.assertRaises(po.PatchError):
                po.apply_patches(fake_exe(), fps=hz)

    def test_wrong_size(self):
        with self.assertRaises(po.PatchError):
            po.apply_patches(fake_exe() + b"\0", fps=625)
        with self.assertRaises(po.PatchError):
            po.apply_patches(fake_exe()[:-1], fps=625)

    def test_not_an_exe(self):
        bad = b"ZM" + fake_exe()[2:]
        with self.assertRaises(po.PatchError):
            po.apply_patches(bad, fps=625)

    def test_already_patched_is_refused_for_every_option(self):
        patched, _ = po.apply_patches(fake_exe(), fps=625, skip_walk=True, skip_movies=True)
        for kwargs in ({"fps": 625}, {"skip_walk": True}, {"skip_movies": True}):
            with self.assertRaises(po.PatchError):
                po.apply_patches(patched, **kwargs)

    def test_any_mismatching_patch_point_blocks_all_patches(self):
        for name, (off, expected) in po.CHECKS.items():
            d = bytearray(fake_exe())
            d[po.HDR + off] ^= 0xFF
            with self.assertRaises(po.PatchError, msg=name):
                po.apply_patches(bytes(d), skip_movies=True)


class CommandLine(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", os.path.join(ROOT, "patch_orion.py"), *args],
                              capture_output=True, text=True)

    def test_writes_next_to_input_and_never_touches_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "ENGLISH.EXE")
            with open(src, "wb") as f:
                f.write(fake_exe())
            r = self.run_cli(src, "--fps", "625")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(read_bytes(src), fake_exe())
            out = os.path.join(tmp, "ENGLISH_patched.EXE")
            self.assertTrue(os.path.exists(out))
            self.assertNotEqual(read_bytes(out), fake_exe())

    def test_refuses_to_overwrite_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "ENGLISH.EXE")
            with open(src, "wb") as f:
                f.write(fake_exe())
            self.assertEqual(self.run_cli(src, "--skip-walk").returncode, 0)
            self.assertNotEqual(self.run_cli(src, "--skip-walk").returncode, 0)
            self.assertEqual(self.run_cli(src, "--skip-walk", "--force").returncode, 0)

    def test_refuses_output_equal_to_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "ENGLISH.EXE")
            with open(src, "wb") as f:
                f.write(fake_exe())
            r = self.run_cli(src, "--fps", "625", "-o", src, "--force")
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(read_bytes(src), fake_exe())

    def test_bad_input_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "ENGLISH.EXE")
            with open(src, "wb") as f:
                f.write(b"MZ" + b"\0" * 100)
            r = self.run_cli(src, "--fps", "625")
            self.assertEqual(r.returncode, 1)
            self.assertEqual(os.listdir(tmp), ["ENGLISH.EXE"])


if __name__ == "__main__":
    unittest.main()
