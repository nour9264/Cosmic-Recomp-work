"""Patch 11:
1. Goop splitkick_01 (R2+X, 0x3C60CEF0) in g_gp.xbx:
   - Fix pelvis bone (tag 31) orientation bug from Vilgax Attacks: in splitkick_01 alone,
     tag 31 was exported in Y-up space (~103 deg twisted from bind/idle X-up) and spun
     out of sync with the torso even while standing on the ground.
   - Re-orient tag 31 (ch 177) to align with spine1 (tag 32) using idle_01's natural
     pelvis->spine1 offset, and update its 4 direct children's unique channels
     (tag 32: ch 1564/1565, tag 75: ch 2893, tag 93: ch 3388, tag 193: ch 1450/1451)
     in place so all child world transforms remain identical while the pelvis/hips
     stay aligned with the rest of the body.
2. Goop R2+X (0xCAF9C3C5) in atk_gp.ddf:
   - Enable stick steering flag 0x80 (0x00041E3C -> 0x00041EBC) and gentle turn=pi
     so the player can steer and gently move Goop during the spin (paired with
     stick-scaled drift in tools/finish_drive.py).
"""
from pathlib import Path
import bisect
import hashlib
import math
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records, animation_time_range

SPLITKICK_CLIP = 0x3C60CEF0
IDLE_CLIP = 0x8C73DA17
R2_X_SLOT = 0xCAF9C3C5
STEER_FLAGS = 0x00041EBC
PI = 3.1415927410125732
BUILD = Path(__file__).resolve().parents[1] / "build"


def _norm(q):
    h = math.hypot(*q)
    return tuple(x / h for x in q) if h > 1e-9 else (0.0, 0.0, 0.0, 1.0)


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _qconj(q):
    return (-q[0], -q[1], -q[2], q[3])


def _qrot(q, v):
    qx, qy, qz, qw = q
    vx, vy, vz = v
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return (
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    )


def _decode_keys(b):
    if b[0] == 16:
        return [
            (t * 160, _norm((-x / 32767.0, -y / 32767.0, -z / 32767.0, w / 127.0)))
            for x, y, z, w, t in struct.iter_unpack(">3hbB", b[8:])
        ]
    if b[0] in (1, 12):
        return [(t, (x, y, z)) for t, x, y, z in struct.iter_unpack(">4f", b[8:])]
    raise ValueError(f"Unsupported channel type {b[0]}")


def _sample(ks, t):
    j = bisect.bisect_right(ks, t, key=lambda a: a[0])
    if j in (0, len(ks)):
        return ks[max(0, j - 1)][1]
    a, x = ks[j - 1]
    b, y = ks[j]
    f = (t - a) / (b - a) if b != a else 0.0
    if len(x) == 4 and sum(s * r for s, r in zip(x, y)) < 0.0:
        y = tuple(-z for z in y)
    q = tuple(s + (r - s) * f for s, r in zip(x, y))
    return _norm(q) if len(x) == 4 else q


def _encode_rot_channel(orig_bytes, new_quats_by_frame):
    out = bytearray(orig_bytes)
    n = (len(orig_bytes) - 8) // 8
    prev = None
    for i in range(n):
        off = 8 + i * 8
        t_frame = orig_bytes[off + 7]
        q = _norm(new_quats_by_frame[t_frame])
        if prev is not None and sum(a * b for a, b in zip(prev, q)) < 0.0:
            q = tuple(-x for x in q)
        prev = q
        qx, qy, qz, qw = q
        # Keep signed int8 w in [-127, 127] and int16 x,y,z in [-32767, 32767]
        ix = max(-32767, min(32767, int(round(-qx * 32767.0))))
        iy = max(-32767, min(32767, int(round(-qy * 32767.0))))
        iz = max(-32767, min(32767, int(round(-qz * 32767.0))))
        iw = max(-127, min(127, int(round(qw * 127.0))))
        struct.pack_into(">3hbB", out, off, ix, iy, iz, iw, t_frame)
    return bytes(out)


def _encode_pos_channel(orig_bytes, new_pos_by_frame):
    out = bytearray(orig_bytes)
    n = (len(orig_bytes) - 8) // 16
    for i in range(n):
        off = 8 + i * 16
        t_val = struct.unpack_from(">f", orig_bytes, off)[0]
        t_frame = int(round(t_val / 160.0))
        px, py, pz = new_pos_by_frame[t_frame]
        struct.pack_into(">4f", out, off, t_val, px, py, pz)
    return bytes(out)


def patch_g_gp(raw: bytes) -> bytes:
    p = entries(raw)
    sec9 = p[9]
    sec9_off = raw.index(sec9)
    clips = m.table(p[13])
    ch = channel_records(sec9)
    skel = next(iter(m.table(p[12]).values()))

    n_bones = struct.unpack_from(">H", skel, 0)[0]
    bones = []
    for i in range(n_bones):
        base = 52 + i * 44
        bones.append((i, struct.unpack_from(">b", skel, base)[0], struct.unpack_from(">H", skel, base + 2)[0]))

    # Natural pelvis->spine1 local rotation from idle_01 frame 0
    idle = clips[IDLE_CLIP]
    idle_ids = m.bone_ids(idle)
    idle_s, _ = animation_time_range(idle, ch)
    _, idle_r32, _ = struct.unpack_from(">3I", idle, 216 + 12 * idle_ids.index(32))
    lq_idle_32 = _sample(_decode_keys(ch[idle_r32]), idle_s)

    sk = clips[SPLITKICK_CLIP]
    ids = m.bone_ids(sk)
    s, e = animation_time_range(sk, ch)
    frames = round((e - s) / 160)
    if frames != 60:
        raise ValueError(f"Expected 60 frames in splitkick_01, got {frames}")

    def ch_tuple(tag):
        return struct.unpack_from(">3I", sk, 216 + 12 * ids.index(tag))

    # Verify the 7 target channels are unique to splitkick_01
    usage = {}
    for ck, c in clips.items():
        c_ids = m.bone_ids(c)
        for ci in range(len(c_ids)):
            for idx in struct.unpack_from(">3I", c, 216 + 12 * ci):
                usage[idx] = usage.get(idx, 0) + 1

    pc31, rc31, _ = ch_tuple(31)
    pc32, rc32, _ = ch_tuple(32)
    _, rc75, _ = ch_tuple(75)
    _, rc93, _ = ch_tuple(93)
    pc193, rc193, _ = ch_tuple(193)
    target_chs = (rc31, pc32, rc32, rc75, rc93, pc193, rc193)
    for idx in target_chs:
        if usage.get(idx, 0) != 1:
            raise ValueError(f"Channel {idx} is shared by {usage.get(idx, 0)} clips")

    # Decode all needed bone channels for splitkick_01
    dec = {}
    for _, _, tag in bones:
        pc, rc, sc = ch_tuple(tag)
        for ci in (pc, rc, sc):
            if ci not in dec:
                dec[ci] = _decode_keys(ch[ci])

    new_r31, new_p32, new_r32, new_r75, new_r93, new_p193, new_r193 = {}, {}, {}, {}, {}, {}, {}
    max_pelvis_err = 0.0
    for f in range(frames + 1):
        t = s + 160 * f
        wp = [None] * n_bones
        wq = [None] * n_bones
        ws = [None] * n_bones
        for i, par, tag in bones:
            pc, rc, sc = ch_tuple(tag)
            lp = _sample(dec[pc], t)
            lq = _sample(dec[rc], t)
            ls = _sample(dec[sc], t)
            if par < 0:
                wp[i], wq[i], ws[i] = lp, lq, ls
            else:
                pp, pq, ps = wp[par], wq[par], ws[par]
                rp = _qrot(pq, (lp[0] * ps[0], lp[1] * ps[1], lp[2] * ps[2]))
                wp[i] = (pp[0] + rp[0], pp[1] + rp[1], pp[2] + rp[2])
                wq[i] = _qmul(pq, lq)
                ws[i] = (ps[0] * ls[0], ps[1] * ls[1], ps[2] * ls[2])

        # Align pelvis (bone 1, tag 31) with spine1 (bone 2, tag 32) using idle_01 offset
        wq_new_1 = _norm(_qmul(wq[2], _qconj(lq_idle_32)))
        dot = abs(sum(a * b for a, b in zip(wq[1], wq_new_1)))
        max_pelvis_err = max(max_pelvis_err, math.degrees(2.0 * math.acos(min(1.0, dot))))
        wq_new_1_inv = _qconj(wq_new_1)
        new_r31[f] = _norm(_qmul(_qconj(wq[0]), wq_new_1))

        # Re-express direct children in the aligned pelvis frame to preserve exact world pose
        new_r32[f] = _norm(_qmul(wq_new_1_inv, wq[2]))
        new_p32[f] = _qrot(wq_new_1_inv, (wp[2][0] - wp[1][0], wp[2][1] - wp[1][1], wp[2][2] - wp[1][2]))
        new_r75[f] = _norm(_qmul(wq_new_1_inv, wq[42]))
        new_r93[f] = _norm(_qmul(wq_new_1_inv, wq[48]))
        new_r193[f] = _norm(_qmul(wq_new_1_inv, wq[54]))
        new_p193[f] = _qrot(wq_new_1_inv, (wp[54][0] - wp[1][0], wp[54][1] - wp[1][1], wp[54][2] - wp[1][2]))

    if max_pelvis_err < 2.0:
        return raw

    # Compute exact offsets of each channel inside sec9 from its directory table
    _, n_ch, _, record_at, stride = struct.unpack_from(">5I", sec9, 32)
    base_off = struct.unpack_from(">I", sec9, 28)[0]
    offsets = [
        base_off + struct.unpack_from(">3I", sec9, 32 + record_at + i * stride)[2]
        for i in range(n_ch)
    ]

    replacements = {
        rc31: _encode_rot_channel(ch[rc31], new_r31),
        pc32: _encode_pos_channel(ch[pc32], new_p32),
        rc32: _encode_rot_channel(ch[rc32], new_r32),
        rc75: _encode_rot_channel(ch[rc75], new_r75),
        rc93: _encode_rot_channel(ch[rc93], new_r93),
        pc193: _encode_pos_channel(ch[pc193], new_p193),
        rc193: _encode_rot_channel(ch[rc193], new_r193),
    }

    out = bytearray(raw)
    for ci, new_bytes in replacements.items():
        if len(new_bytes) != len(ch[ci]):
            raise ValueError(f"Channel {ci} length changed: {len(ch[ci])} -> {len(new_bytes)}")
        abs_off = sec9_off + offsets[ci]
        if out[abs_off : abs_off + len(ch[ci])] != ch[ci]:
            raise ValueError(f"Channel {ci} offset mismatch in sec9")
        out[abs_off : abs_off + len(new_bytes)] = new_bytes
    return bytes(out)


def patch_atk_gp(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_gp.ddf format")
    out = bytearray(raw)
    count = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] != R2_X_SLOT:
            continue
        struct.pack_into(">f", out, off + 52, 0.0)
        struct.pack_into(">f", out, off + 64, PI)
        struct.pack_into(">I", out, off + 100, STEER_FLAGS)
        count += 1
    if count != 3:
        raise ValueError(f"Expected 3 Goop R2+X rows, found {count}")
    return bytes(out)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "heading-test-06"
    r = BUILD / stage / "data"
    if (r / "running.lock").exists():
        raise ValueError("Game is running")

    for src, dst, fn in [
        (r / "vilgax/goop/g_gp.xbx", r / "game/global/g_gp.xbx", patch_g_gp),
        (r / "vilgax/goop/atk_gp.ddf", r / "game/global/scripts/atk_gp.ddf", patch_atk_gp),
    ]:
        raw = src.read_bytes()
        if raw != dst.read_bytes():
            raise ValueError(f"Mismatch between {src} and {dst}")
        out = fn(raw)
        for f in (src, dst):
            if not f.resolve().is_relative_to(r) or f.stat().st_nlink != 1:
                raise ValueError(f"Shared target: {f}")
            f.write_bytes(out)
            if f.read_bytes() != out:
                raise IOError(f)
            print(f.relative_to(r), hashlib.sha256(out).hexdigest()[:12])
