"""Unit tests for tools/profile_twelve.py (arch=0xAFF78517 homing projectiles with real meshes & damage)."""
import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import prepare_vilgax_import as m
from merge_alien_streams import entries
import profile_twelve as p12


class TestProfileTwelve(unittest.TestCase):
    def setUp(self):
        self.data = ROOT / "build" / "heading-test-06" / "data" / "vilgax"
        self.g_cs = (self.data / "chromastone" / "g_cs.xbx").read_bytes()
        self.atk_cs = (self.data / "chromastone" / "atk_cs.ddf").read_bytes()
        self.g_gp = (self.data / "goop" / "g_gp.xbx").read_bytes()
        self.atk_gp = (self.data / "goop" / "atk_gp.ddf").read_bytes()

    def _verify_proj(self, patched_xbx, prefix, parent_id, shock_id, expected_mesh, expected_triggers):
        secs = entries(patched_xbx)
        tbl = {k: data for k, _, data in m.vaps_rows(secs[14])}
        sp_id = p12._crc(f"{prefix}_proj_spawner")
        pr_id = p12._crc(f"{prefix}_proj_proto")

        self.assertIn(sp_id, tbl)
        self.assertIn(pr_id, tbl)
        self.assertNotIn(p12._crc(f"{prefix}_proj_home"), tbl)
        self.assertNotIn(p12._crc(f"{prefix}_proj_mesh"), tbl)
        self.assertNotIn(p12._crc(f"{prefix}_proj_hit"), tbl)

        _, p_blocks = m.node_parts(tbl[parent_id])
        self.assertIn(sp_id, next(b[3:] for b in p_blocks if b[0] == 0x14))

        _, sp_blocks = m.node_parts(tbl[sp_id])
        sp_props = next(b for b in sp_blocks if b[0] == 0x0E)
        triggers = [vals[0] for k, _, vals in m.property_entries(sp_props) if k == 0x939B68A0]
        protos = [vals[0] for k, _, vals in m.property_entries(sp_props) if k == 0x557C4B4D]
        self.assertEqual(triggers, expected_triggers)
        self.assertEqual(protos, [pr_id] * len(expected_triggers))

        # Single self-contained homing projectile entity (arch=0xAFF78517)
        pr_hdr, pr_blocks = m.node_parts(tbl[pr_id])
        self.assertEqual(pr_hdr[6], 0xAFF78517)
        self.assertIn(expected_mesh, m.table(secs[4]))
        self.assertEqual(next(b[2:] for b in pr_blocks if b[0] == 0x00), [expected_mesh, expected_mesh])
        pr_props = next(b for b in pr_blocks if b[0] == 0x0E)
        pr_keys = [k for k, _, _ in m.property_entries(pr_props)]
        self.assertIn(0x961699B1, pr_keys)
        self.assertIn(0x835D8AF3, pr_keys)
        self.assertIn(0x43F1C1AA, pr_keys)
        self.assertIn(0x79835D16, pr_keys)
        self.assertIn(0x0435FA43, pr_keys)
        self.assertIn(0x293C8E8B, pr_keys)
        self.assertNotIn(0xBFDF3DDE, pr_keys)

        # Old radial shockwave disabled
        _, sh_blocks = m.node_parts(tbl[shock_id])
        sh_props = next(b for b in sh_blocks if b[0] == 0x0E)
        for k, _, vals in m.property_entries(sh_props):
            if k == 0x8541406C:
                self.assertEqual(vals, [0])

    def test_chromastone_crystals(self):
        once = p12.patch_g_cs(self.g_cs)
        self.assertEqual(once, p12.patch_g_cs(once))
        self._verify_proj(
            once, "cs", 0xE3DADE88, 0x05F0702A, 0x458E037E,
            [0x9AFEED8F, 0x010A2054, 0x980371EE, 0xE8698561],
        )

    def test_goop_triangle_and_circle_reverted(self):
        once = p12.patch_g_gp(self.g_gp)
        self.assertEqual(once, p12.patch_g_gp(once))
        self._verify_proj(
            once, "gp", 0xF9DFC8A3, 0x29B14DCD, 0x866DF60C,
            [0x7FCCD395],
        )
        tbl = {k: data for k, _, data in m.vaps_rows(entries(once)[14])}
        _, c_blocks = m.node_parts(tbl[0x732530FD])
        c_props = next(b for b in c_blocks if b[0] == 0x0E)
        for k, _, vals in m.property_entries(c_props):
            if k == 0x8541406C:
                self.assertEqual(vals, [0xCBE4AEB0])

    def test_ddf_updates(self):
        self.assertEqual(p12.patch_atk_cs(self.atk_cs), p12.patch_atk_cs(p12.patch_atk_cs(self.atk_cs)))
        self.assertEqual(p12.patch_atk_gp(self.atk_gp), p12.patch_atk_gp(p12.patch_atk_gp(self.atk_gp)))


if __name__ == "__main__":
    unittest.main()
