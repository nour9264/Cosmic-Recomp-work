"""Unit tests for tools/profile_fifteen.py."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import profile_fifteen as p15
from merge_alien_streams import entries, channel_records, animation_time_range

STAGE = ROOT / "build" / "heading-test-06" / "data"


class ProfileFifteenTests(unittest.TestCase):
    def test_synthesize_parry_xbx_idempotent_ordered_and_valid(self):
        expected_bones = {"cb": 45, "cs": 51, "gp": 55, "jr": 53}
        streamed_map = {}
        for alien, code in (
            ("cannonbolt", "cb"),
            ("chromastone", "cs"),
            ("goop", "gp"),
            ("jetray", "jr"),
        ):
            raw = (STAGE / "vilgax" / alien / f"g_{code}.xbx").read_bytes()
            once = p15.synthesize_parry_xbx(code, raw)
            twice = p15.synthesize_parry_xbx(code, once)
            self.assertEqual(once, twice, f"g_{code}.xbx not idempotent")

            # Verify ascending outer section physical order
            cnt = struct.unpack_from(">I", once, 8)[0]
            at = 32 + struct.unpack_from(">I", once, 44)[0]
            phys = [k for k, _, _ in sorted(struct.iter_unpack(">3I", once[at:at + 12 * cnt]), key=lambda r: r[2])]
            self.assertEqual(phys, sorted(phys), f"g_{code}.xbx outer sections not ascending")

            secs = entries(once)
            chans = channel_records(secs[9])
            clips = entries(secs[13], True)
            pk = p15.PARRY_CLIP_KEYS[code]
            self.assertIn(pk, clips)
            clip = clips[pk]
            self.assertEqual(clip[:64].split(b"\0", 1)[0].decode("ascii"), p15.PARRY_SPECS[code][0])
            self.assertEqual(struct.unpack_from(">I", clip, 72)[0], expected_bones[code])
            self.assertEqual(struct.unpack_from(">I", clip, 80)[0], 0xFFFFFFFF)
            self.assertEqual(animation_time_range(clip, chans), (0.0, p15.PARRY_END_TICKS))

            k_s, blob_s = p15.extract_streamed_parry(code, once)
            self.assertEqual(k_s, pk)
            self.assertEqual(struct.unpack_from(">2f", blob_s, 64), (0.0, p15.PARRY_END_TICKS))
            streamed_map[k_s] = blob_s

        # Verify level stream patching idempotency & preservation on one real stream
        sample_stream = sorted((STAGE / "game").glob("l_*/a_*_s.xbx"))[0].read_bytes()
        s_once = p15.patch_level_stream(sample_stream, streamed_map)
        s_twice = p15.patch_level_stream(s_once, streamed_map)
        self.assertEqual(s_once, s_twice, "level stream patch not idempotent")
        s_entries = entries(s_once)
        for pk, blob_s in streamed_map.items():
            self.assertEqual(s_entries[pk], blob_s)

    def test_patch_person_parry_idempotent(self):
        for alien, (code, _) in p15.ALIEN_PARRY_MAP.items():
            raw = (STAGE / "vilgax" / alien / "xbx-records.bin").read_bytes()
            once = p15.patch_person_parry(alien, raw)
            twice = p15.patch_person_parry(alien, once)
            self.assertEqual(once, twice, f"{alien} person record not idempotent")
            self.assertEqual(
                struct.unpack_from(">I", once, 24 + 0x124)[0],
                p15.PARRY_CLIP_KEYS[code],
            )

    def test_patch_cb_counter_attacks_idempotent(self):
        for alien, code in (("cannonbolt", "cb"), ("ultimatecannonbolt", "ucb")):
            raw = (STAGE / "vilgax" / alien / f"atk_{code}.ddf").read_bytes()
            once = p15.patch_cb_counter_attacks(raw)
            twice = p15.patch_cb_counter_attacks(once)
            self.assertEqual(once, twice, f"atk_{code}.ddf not idempotent")
            for idx in p15.CB_COUNTER_ROWS:
                self.assertEqual(
                    struct.unpack_from(">4I", once, 4 + idx * 224 + 24),
                    p15.CB_COUNTER_CLIPS,
                )


if __name__ == "__main__":
    unittest.main()
