"""Unit tests for tools/profile_eleven.py (Goop splitkick_01 pelvis alignment + R2+X steering)."""
import math
import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records, animation_time_range
import profile_eleven as p11


def _eval_world(raw_xbx, clip_key, frame):
    p = entries(raw_xbx)
    clips = m.table(p[13])
    ch = channel_records(p[9])
    skel = next(iter(m.table(p[12]).values()))
    n_bones = struct.unpack_from(">H", skel, 0)[0]
    bones = [
        (i, struct.unpack_from(">b", skel, 52 + i * 44)[0], struct.unpack_from(">H", skel, 52 + i * 44 + 2)[0])
        for i in range(n_bones)
    ]
    c = clips[clip_key]
    ids = m.bone_ids(c)
    s, _ = animation_time_range(c, ch)
    t = s + 160 * frame
    wp, wq, ws = [None] * n_bones, [None] * n_bones, [None] * n_bones
    for i, par, tag in bones:
        pc, rc, sc = struct.unpack_from(">3I", c, 216 + 12 * ids.index(tag))
        lp = p11._sample(p11._decode_keys(ch[pc]), t)
        lq = p11._sample(p11._decode_keys(ch[rc]), t)
        ls = p11._sample(p11._decode_keys(ch[sc]), t)
        if par < 0:
            wp[i], wq[i], ws[i] = lp, lq, ls
        else:
            pp, pq, ps = wp[par], wq[par], ws[par]
            rp = p11._qrot(pq, (lp[0] * ps[0], lp[1] * ps[1], lp[2] * ps[2]))
            wp[i] = (pp[0] + rp[0], pp[1] + rp[1], pp[2] + rp[2])
            wq[i] = p11._qmul(pq, lq)
            ws[i] = (ps[0] * ls[0], ps[1] * ls[1], ps[2] * ls[2])
    return wp, wq, ws


def _ang_deg(q1, q2):
    dot = abs(sum(a * b for a, b in zip(q1, q2)))
    return math.degrees(2.0 * math.acos(min(1.0, dot)))


class TestProfileEleven(unittest.TestCase):
    def setUp(self):
        self.data_dir = ROOT / "build" / "heading-test-06" / "data" / "vilgax" / "goop"
        self.g_gp = (self.data_dir / "g_gp.xbx").read_bytes()
        self.atk_gp = (self.data_dir / "atk_gp.ddf").read_bytes()

    def test_pelvis_aligned_and_children_preserved(self):
        patched = p11.patch_g_gp(self.g_gp)
        self.assertEqual(len(patched), len(self.g_gp))

        # Pelvis (bone 1) at frame 0 must now match idle_01 (< 2 deg instead of 103 deg)
        _, wq_idle, _ = _eval_world(patched, p11.IDLE_CLIP, 0)
        wp_new0, wq_new0, _ = _eval_world(patched, p11.SPLITKICK_CLIP, 0)
        self.assertLess(_ang_deg(wq_new0[1], wq_idle[1]), 2.0)

        # Across representative frames, torso (bone 2), head (bone 4), and UFO (bone 54)
        # must keep their exact world positions and orientations (< 1 cm / < 1.5 deg)
        for f in (0, 6, 12, 18, 30, 45, 54, 60):
            wp_old, wq_old, _ = _eval_world(self.g_gp, p11.SPLITKICK_CLIP, f)
            wp_new, wq_new, _ = _eval_world(patched, p11.SPLITKICK_CLIP, f)
            for bi in (2, 3, 4, 54):
                self.assertLess(math.dist(wp_old[bi], wp_new[bi]), 0.01, f"frame {f} bone {bi} pos drift")
                self.assertLess(_ang_deg(wq_old[bi], wq_new[bi]), 1.5, f"frame {f} bone {bi} rot drift")

    def test_g_gp_idempotent(self):
        once = p11.patch_g_gp(self.g_gp)
        twice = p11.patch_g_gp(once)
        self.assertEqual(once, twice)

    def test_atk_gp_r2x_steer(self):
        patched = p11.patch_atk_gp(self.atk_gp)
        self.assertEqual(patched, p11.patch_atk_gp(patched))
        rows = 0
        for off in range(4, len(patched), 224):
            if struct.unpack_from(">I", patched, off + 160)[0] == p11.R2_X_SLOT:
                self.assertEqual(struct.unpack_from(">I", patched, off + 100)[0], p11.STEER_FLAGS)
                self.assertAlmostEqual(struct.unpack_from(">f", patched, off + 64)[0], p11.PI, places=4)
                self.assertAlmostEqual(struct.unpack_from(">f", patched, off + 52)[0], 0.0, places=4)
                rows += 1
        self.assertEqual(rows, 3)


if __name__ == "__main__":
    unittest.main()
