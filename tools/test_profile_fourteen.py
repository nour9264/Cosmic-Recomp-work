"""Unit tests for tools/profile_fourteen.py."""
import struct
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import profile_fourteen as p14

STAGE = ROOT / "build" / "heading-test-06" / "data"


class ProfileFourteenTests(unittest.TestCase):
    def test_tune_attacks_idempotent_and_exact(self):
        for alien, code in (
            ("cannonbolt", "cb"),
            ("ultimatecannonbolt", "ucb"),
            ("chromastone", "cs"),
            ("goop", "gp"),
            ("jetray", "jr"),
        ):
            raw = (STAGE / "vilgax" / alien / f"atk_{code}.ddf").read_bytes()
            once = p14.tune_attacks(code, raw)
            twice = p14.tune_attacks(code, once)
            self.assertEqual(once, twice, f"{code} not idempotent")

            rows = [p14.ATTACK_STRUCT.unpack_from(once, 4 + i * 224) for i in range(29)]
            # Light punches have zero knockdown/override
            for i in p14.LIGHT_PUNCH_ROWS:
                self.assertEqual(rows[i][23], 0, f"{code} row {i} w23")
                self.assertEqual(rows[i][45], 0, f"{code} row {i} mods")
            # Finishers have knockback
            for i in p14.FINISHER_ROWS:
                self.assertEqual(rows[i][45], 2, f"{code} finisher {i}")
                self.assertEqual(rows[i][48], p14.KNOCKDOWN)
            # Counter rows have impact, stun, and flag
            for i in p14.COUNTER_ROWS:
                self.assertEqual(rows[i][23], p14.COUNTER_W23)
                self.assertEqual(rows[i][45], 2)
                self.assertEqual(rows[i][46], p14.KNOCKDOWN)
                self.assertEqual(rows[i][48], p14.COUNTER_STUN)
            self.assertEqual(rows[19][25], 0x00008134)
            # Ground rows have ground hit reaction
            for i in p14.GROUND_ROWS:
                self.assertEqual(rows[i][23], p14.GROUND_W23)
                self.assertEqual(rows[i][45], 1)
                self.assertEqual(rows[i][46], p14.GROUND_HIT)

            if code == "ucb":
                self.assertEqual(sum(1 for k in range(26, 35) if rows[0][k]), 0)
                self.assertEqual(sum(1 for k in range(26, 35) if rows[3][k]), 0)
                self.assertEqual(rows[0][25], 0x00041EB0)
                self.assertEqual(rows[6][25], 0x00041E30)
            elif code == "gp":
                self.assertEqual(sum(1 for k in range(26, 35) if rows[3][k]), 0)
            elif code == "jr":
                self.assertEqual(sum(1 for k in range(26, 35) if rows[0][k]), 4)
                self.assertEqual(sum(1 for k in range(26, 35) if rows[3][k]), 4)
                self.assertEqual(rows[3][25], 0x00041EB0)
                self.assertEqual(rows[0][45], 2)
                self.assertEqual(rows[2][45], 2)
                self.assertEqual(rows[3][45], 2)

    def test_tune_person_record_idempotent(self):
        for alien, (_, block_clip) in p14.PERSON_COUNTER_PARRY.items():
            raw = (STAGE / "vilgax" / alien / "xbx-records.bin").read_bytes()
            once = p14.tune_person_record(alien, raw)
            twice = p14.tune_person_record(alien, once)
            self.assertEqual(once, twice, f"{alien} person record not idempotent")
            self.assertIn(
                struct.unpack_from(">I", once, 24 + 0x124)[0],
                (block_clip, p14.PERSON_COUNTER_PARRY_UPGRADED[alien]),
            )
            if alien == "jetray":
                self.assertEqual(struct.unpack_from(">I", once, 24 + 0x10C)[0], 0)
                self.assertEqual(struct.unpack_from(">I", once, 24 + 0x110)[0], 0)
                self.assertAlmostEqual(struct.unpack_from(">f", once, 24 + 0x118)[0], 1.0, places=3)
                self.assertEqual(struct.unpack_from(">I", once, 24 + 0x120)[0], 0)
                # Double-jump (+0x44=5.8) and glide speed (+0x7C=7.0) must remain intact
                self.assertAlmostEqual(struct.unpack_from(">f", once, 24 + 0x44)[0], 5.8, places=2)
                self.assertAlmostEqual(struct.unpack_from(">f", once, 24 + 0x7C)[0], 7.0, places=2)

    def test_tune_hit_counter_xbx_idempotent_and_ordered(self):
        from merge_alien_streams import entries
        import prepare_vilgax_import as m
        for alien, code in (("jetray", "jr"), ("chromastone", "cs")):
            raw = (STAGE / "vilgax" / alien / f"g_{code}.xbx").read_bytes()
            once = p14.tune_hit_counter_xbx(code, raw)
            twice = p14.tune_hit_counter_xbx(code, once)
            self.assertEqual(once, twice, f"g_{code}.xbx not idempotent")
            # Verify ascending outer section order (prevents 821AD1D0 transform crash)
            cnt = struct.unpack_from(">I", once, 8)[0]
            at = 32 + struct.unpack_from(">I", once, 44)[0]
            phys = [k for k, _, _ in sorted(struct.iter_unpack(">3I", once[at:at + 12 * cnt]), key=lambda r: r[2])]
            self.assertEqual(phys, sorted(phys), f"g_{code}.xbx section order not ascending")
            nodes = m.table(entries(once)[14])
            for nk in p14.MISSING_HIT_DMG_PROPS[code]:
                _, blocks = m.node_parts(nodes[nk])
                has_4c6b = any(
                    a == 0x293C8E8B and 0x4C6B3FE3 in v
                    for b in blocks if b[0] == 14
                    for a, t, v in m.property_entries(b)
                )
                self.assertTrue(has_4c6b, f"g_{code}.xbx node 0x{nk:08X} missing 0x4C6B3FE3")


if __name__ == "__main__":
    unittest.main()
