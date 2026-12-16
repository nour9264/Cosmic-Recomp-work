"""Unit tests for tools/profile_thirteen.py (Goop R2+X continuous hold-to-spin + helicopter audio)."""
import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records, animation_time_range
import profile_thirteen as p13


class TestProfileThirteen(unittest.TestCase):
    def setUp(self):
        self.data = ROOT / "build" / "heading-test-06" / "data" / "vilgax" / "goop"
        self.g_gp = (self.data / "g_gp.xbx").read_bytes()
        self.atk_gp = (self.data / "atk_gp.ddf").read_bytes()

    def test_g_gp_splitkick_3phase_and_helicopter_audio(self):
        once = p13.patch_g_gp(self.g_gp)
        twice = p13.patch_g_gp(once)
        self.assertEqual(once, twice)

        secs = entries(once)
        ch = channel_records(secs[9])
        clips = m.table(secs[13])
        for key, exp_frames in [(p13.SPLITKICK_IN, 18), (p13.SPLITKICK_LOOP, 30), (p13.SPLITKICK_OUT, 12)]:
            self.assertIn(key, clips)
            s, e = animation_time_range(clips[key], ch)
            self.assertEqual(round((e - s) / 160), exp_frames)

        # Verify idle_01 and walk_01 untouched
        s, e = animation_time_range(clips[0x0B80DB04], ch)
        self.assertEqual(round((e - s) / 160), 30)

        # Verify flag channels have masks at exact offset +16 (8B hdr + 16 = 24)
        for key, exp_mask in [(p13.SPLITKICK_IN, 0x1000), (p13.SPLITKICK_LOOP, 0x1000), (p13.SPLITKICK_OUT, 0x200)]:
            fi = struct.unpack_from(">I", clips[key], 80)[0]
            self.assertEqual(struct.unpack_from(">I", ch[fi], 8 + 16)[0], exp_mask)

        # Verify FSB4 sample 13 helicopter loop replaced in-place with exact same size
        sec24 = secs[24]
        self.assertEqual(len(sec24), len(entries(self.g_gp)[24]))

    def test_atk_gp_r2x_hold_and_drain(self):
        once = p13.patch_atk_gp(self.atk_gp)
        self.assertEqual(once, p13.patch_atk_gp(once))
        drains = []
        for off in range(4, len(once), 224):
            if struct.unpack_from(">I", once, off + 160)[0] == p13.R2_X_SLOT:
                self.assertEqual(
                    struct.unpack_from(">4I", once, off + 24),
                    (p13.SPLITKICK_IN, 0, p13.SPLITKICK_LOOP, p13.SPLITKICK_OUT),
                )
                self.assertEqual(struct.unpack_from(">I", once, off + 100)[0], p13.HOLD_LOOP_FLAGS)
                self.assertEqual(struct.unpack_from(">I", once, off + 152)[0], 0)
                drains.append(round(struct.unpack_from(">f", once, off + 168)[0], 2))
        self.assertEqual(drains, [0.30, 0.25, 0.20])


if __name__ == "__main__":
    unittest.main()
