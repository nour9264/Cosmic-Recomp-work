"""Patch 13:
Convert Goop R2+X (splitkick_01, 0xCAF9C3C5) into a continuous hold-to-spin attack
with Omnitrix energy drain, seamless loop rotation, visible spinning legs + hitbox,
and pure helicopter-spin loop audio:
- g_gp.xbx:
  * Slice splitkick_01 (0x3C60CEF0, 60f) into 3 clean clips:
    - splitkick_in_01   (f 0..18, HEAD_START 0x1000 at f=17, offset 16!)
    - splitkick_01 loop (0x3C60CEF0, f 18..48 rebased to 0..30, cross-faded seamlessly
      so end pose == start pose with zero reset seam, HEAD_START 0x1000 at t=160.0)
    - splitkick_out_01  (f 48..60 rebased to 0..12, HEAD_STOP 0x200 at t=1.0)
  * Replace FSB4 sample 13 (goop_split_kick.wav, 9 XMA2 packets) in place with
    pkt[2..5] + pkt[2..5] + pkt[2] (pure helicopter-spin whoosh, exact 18432B size).
- atk_gp.ddf:
  * R2+X (0xCAF9C3C5): clips=(splitkick_in_01, 0, 0x3C60CEF0, splitkick_out_01),
    flags=0x000C1EBC (hold-to-loop + stick steer), turn=pi, travel=0.0,
    ev2=0 (audio driven by cs_laser_sync.h only during airborne loop),
    drain=(0.30, 0.25, 0.20) / 0.25s, rec+176 cleared to 0.
"""
from pathlib import Path
import bisect
import hashlib
import math
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records, animation_time_range

SPLITKICK_LOOP = 0x3C60CEF0
SPLITKICK_IN = zlib.crc32(b"splitkick_in_01") & 0xFFFFFFFF
SPLITKICK_OUT = zlib.crc32(b"splitkick_out_01") & 0xFFFFFFFF
R2_X_SLOT = 0xCAF9C3C5
HOLD_LOOP_FLAGS = 0x000C1EBC
PI = 3.1415927410125732
BUILD = Path(__file__).resolve().parents[1] / "build"


def _norm(q):
    h = math.hypot(*q)
    return tuple(x / h for x in q) if h > 1e-9 else (0.0, 0.0, 0.0, 1.0)


def _decode_ch(b: bytes):
    typ = b[0]
    if typ == 16:
        return typ, [
            (t * 160, _norm((-x / 32767.0, -y / 32767.0, -z / 32767.0, w / 127.0)))
            for x, y, z, w, t in struct.iter_unpack(">3hbB", b[8:])
        ]
    if typ in (1, 12):
        return typ, [(t, (x, y, z)) for t, x, y, z in struct.iter_unpack(">4f", b[8:])]
    raise ValueError(f"Unsupported channel type {typ}")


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


def _blend_val(a, b, alpha: float):
    if len(a) == 4:
        if sum(x * y for x, y in zip(a, b)) < 0.0:
            b = tuple(-y for y in b)
        return _norm(tuple(x + (y - x) * alpha for x, y in zip(a, b)))
    return tuple(x + (y - x) * alpha for x, y in zip(a, b))


def _encode_samples(orig_hdr: bytes, typ: int, samples: list) -> bytes:
    n = len(samples)
    hdr = orig_hdr[:4] + struct.pack(">2H", n, n)
    if typ == 16:
        body = bytearray()
        prev = None
        for i, q in enumerate(samples):
            q = _norm(q)
            if prev is not None and sum(a * b for a, b in zip(prev, q)) < 0.0:
                q = tuple(-x for x in q)
            prev = q
            qx, qy, qz, qw = q
            ix = max(-32767, min(32767, int(round(-qx * 32767.0))))
            iy = max(-32767, min(32767, int(round(-qy * 32767.0))))
            iz = max(-32767, min(32767, int(round(-qz * 32767.0))))
            iw = max(-127, min(127, int(round(qw * 127.0))))
            body += struct.pack(">3hbB", ix, iy, iz, iw, i)
        return hdr + bytes(body)
    body = bytearray()
    for i, (px, py, pz) in enumerate(samples):
        body += struct.pack(">4f", float(i * 160), px, py, pz)
    return hdr + bytes(body)


def _slice_channel(orig_bytes: bytes, f_start: int, f_end: int, seamless_blend: int = 0) -> bytes:
    typ, ks = _decode_ch(orig_bytes)
    n = f_end - f_start + 1
    samples = [_sample(ks, (f_start + i) * 160) for i in range(n)]
    if seamless_blend > 0 and n > seamless_blend + 1:
        # Cross-fade the final `seamless_blend` frames smoothly into frame 0 so frame[-1] == frame[0]
        target0 = samples[0]
        for k in range(1, seamless_blend + 1):
            idx = n - 1 - (seamless_blend - k)
            alpha = k / float(seamless_blend)
            # Smoothstep ease for fluid continuous spin
            u = alpha * alpha * (3.0 - 2.0 * alpha)
            samples[idx] = _blend_val(samples[idx], target0, u)
    return _encode_samples(orig_bytes, typ, samples)


def _make_flag_channel(template_flag_ch: bytes, events: list[tuple[float, int]]) -> bytes:
    # Type 10 flag channel: 8-byte header + 36-byte records (float time at +0, event mask at +16!)
    rec_size = 36
    hdr = template_flag_ch[:4] + struct.pack(">2H", len(events), len(events))
    body = bytearray()
    for t_ticks, mask in events:
        rec = bytearray(rec_size)
        struct.pack_into(">f", rec, 0, float(t_ticks))
        struct.pack_into(">I", rec, 16, mask)
        body += rec
    return hdr + bytes(body)


def _patch_goop_audio(sec24: bytes) -> bytes:
    fsb_off = sec24.find(b"FSB4")
    if fsb_off < 0:
        raise ValueError("FSB4 not found in g_gp.xbx sec[24]")
    n_samples, shdr_size, data_size, ver, mode = struct.unpack_from("<5I", sec24, fsb_off + 4)
    data_base = fsb_off + 48 + shdr_size
    off = fsb_off + 48
    cur = data_base
    out = bytearray(sec24)
    for i in range(n_samples):
        sz = struct.unpack_from("<H", sec24, off)[0]
        name = sec24[off + 2 : off + 32].split(b"\0", 1)[0].decode("latin1", "replace")
        length_samples, length_comp, loop_start, loop_end, smode, def_freq = struct.unpack_from("<6I", sec24, off + 32)
        if name == "goop_split_kick.wav":
            if length_comp != 18432:
                raise ValueError(f"Unexpected goop_split_kick.wav size {length_comp}")
            sdata = sec24[cur : cur + length_comp]
            if sdata[0 : 4 * 2048] == sdata[4 * 2048 : 8 * 2048]:
                return sec24
            heli = sdata[2 * 2048 : 6 * 2048]
            new_sdata = heli + heli + heli[:2048]
            out[cur : cur + length_comp] = new_sdata
            return bytes(out)
        cur += length_comp
        off += sz
    raise ValueError("goop_split_kick.wav not found in g_gp.xbx FSB4")


def _build_sec9(sec9_template: bytes, ch_rows: list) -> bytes:
    sec9_align = struct.unpack_from(">H", sec9_template, 12)[0]
    sec9_id = struct.unpack_from(">I", sec9_template, 20)[0]
    alignment = 1 << sec9_align
    count = len(ch_rows)
    buckets = 1
    directory = bytearray(struct.pack(">5I", buckets, count, 32, 32 + buckets * 4, 12) + bytes(12))
    directory += struct.pack(">I", 0)
    payload = bytearray()
    for key, flags, data in ch_rows:
        payload += bytes((-len(payload)) % alignment)
        directory += struct.pack(">3I", key, flags << 24 | len(data), len(payload))
        payload += data
    payload += bytes((-len(payload)) % alignment)
    base = (32 + len(directory) + alignment - 1) // alignment * alignment
    hdr9 = b"vaps" + struct.pack(">IIHHIIII", 0x10003, count, sec9_align, 0x1C00, len(payload), sec9_id, 0, base)
    return hdr9 + directory + bytes(base - 32 - len(directory)) + payload


def patch_g_gp(raw: bytes) -> bytes:
    secs = entries(raw)
    sec9 = secs[9]
    sec13 = secs[13]
    ch_rows = list(m.vaps_rows(sec9))
    clip_rows = {k: (fl, data) for k, fl, data in m.vaps_rows(sec13)}

    secs[24] = _patch_goop_audio(secs[24])
    ch_bytes = [d for _, _, d in ch_rows]

    if SPLITKICK_IN in clip_rows and SPLITKICK_OUT in clip_rows:
        # Already sliced: ensure flag channels use correct offset +16 and loop channels are seamless!
        in_clip = clip_rows[SPLITKICK_IN][1]
        lp_clip = clip_rows[SPLITKICK_LOOP][1]
        out_clip = clip_rows[SPLITKICK_OUT][1]
        in_f = struct.unpack_from(">I", in_clip, 80)[0]
        lp_f = struct.unpack_from(">I", lp_clip, 80)[0]
        out_f = struct.unpack_from(">I", out_clip, 80)[0]
        if struct.unpack_from(">I", ch_rows[lp_f][2], 8 + 16)[0] == 0x1000:
            return m.package(raw, secs, payload_order=sorted(secs))
        ch_rows[in_f] = (ch_rows[in_f][0], ch_rows[in_f][1], _make_flag_channel(ch_rows[in_f][2], [(2720.0, 0x1000)]))
        ch_rows[lp_f] = (ch_rows[lp_f][0], ch_rows[lp_f][1], _make_flag_channel(ch_rows[lp_f][2], [(160.0, 0x1000)]))
        ch_rows[out_f] = (ch_rows[out_f][0], ch_rows[out_f][1], _make_flag_channel(ch_rows[out_f][2], [(1.0, 0x200)]))
        # Ensure loop clip's unique bone channels are seamlessly blended at the loop boundary
        bone_count = struct.unpack_from(">I", lp_clip, 72)[0]
        s_lp, e_lp = animation_time_range(lp_clip, [d for _, _, d in ch_rows])
        n_lp = round((e_lp - s_lp) / 160)
        seen = set()
        for bi in range(bone_count):
            base = 216 + 12 * bi
            for sub in range(3):
                ci = struct.unpack_from(">I", lp_clip, base + 4 * sub)[0]
                if ci not in seen:
                    seen.add(ci)
                    k_c, fl_c, d_c = ch_rows[ci]
                    ch_rows[ci] = (k_c, fl_c, _slice_channel(d_c, 0, n_lp, seamless_blend=5))
        secs[9] = _build_sec9(sec9, ch_rows)
        return m.package(raw, secs, payload_order=sorted(secs))

    orig_fl, orig_clip = clip_rows[SPLITKICK_LOOP]
    s, e = animation_time_range(orig_clip, ch_bytes)
    if round((e - s) / 160) != 60:
        raise ValueError(f"Expected 60f splitkick_01, got {round((e - s) / 160)}f")

    flag_idx = struct.unpack_from(">I", orig_clip, 80)[0]
    flag_tmpl = ch_bytes[flag_idx]
    bone_count = struct.unpack_from(">I", orig_clip, 72)[0]

    def build_slice(name: str, key: int, f0: int, f1: int, flag_events, seamless_blend: int = 0):
        clip = bytearray(orig_clip)
        clip[:64] = name.encode("ascii")[:63].ljust(64, b"\0")
        new_flag_idx = len(ch_rows)
        ch_rows.append((zlib.crc32(f"{name}_flags".encode()) & 0xFFFFFFFF, 0, _make_flag_channel(flag_tmpl, flag_events)))
        struct.pack_into(">I", clip, 80, new_flag_idx)
        cache = {}
        for bi in range(bone_count):
            base = 216 + 12 * bi
            for sub in range(3):
                ci = struct.unpack_from(">I", orig_clip, base + 4 * sub)[0]
                if ci not in cache:
                    sliced = _slice_channel(ch_bytes[ci], f0, f1, seamless_blend=seamless_blend)
                    new_ci = len(ch_rows)
                    ch_rows.append((zlib.crc32(f"{name}_ch_{ci}".encode()) & 0xFFFFFFFF, 0, sliced))
                    cache[ci] = new_ci
                struct.pack_into(">I", clip, base + 4 * sub, cache[ci])
        return key, (orig_fl, bytes(clip))

    k_in, v_in = build_slice("splitkick_in_01", SPLITKICK_IN, 0, 18, [(2720.0, 0x1000)])
    k_lp, v_lp = build_slice("splitkick_01", SPLITKICK_LOOP, 18, 48, [(160.0, 0x1000)], seamless_blend=5)
    k_out, v_out = build_slice("splitkick_out_01", SPLITKICK_OUT, 48, 60, [(1.0, 0x200)])

    clip_rows[k_in] = v_in
    clip_rows[k_lp] = v_lp
    clip_rows[k_out] = v_out

    secs[9] = _build_sec9(sec9, ch_rows)
    sec13_align = struct.unpack_from(">H", sec13, 12)[0]
    sec13_id = struct.unpack_from(">I", sec13, 20)[0]
    secs[13] = m.build_vaps(sec13_id, sec13_align, m.bucket_sorted([(k, f, d) for k, (f, d) in clip_rows.items()]))
    return m.package(raw, secs, payload_order=sorted(secs))


def patch_atk_gp(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_gp.ddf format")
    out = bytearray(raw)
    drains = [0.30, 0.25, 0.20]
    count = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] != R2_X_SLOT:
            continue
        struct.pack_into(">4I", out, off + 24, SPLITKICK_IN, 0, SPLITKICK_LOOP, SPLITKICK_OUT)
        struct.pack_into(">f", out, off + 52, 0.0)
        struct.pack_into(">f", out, off + 64, PI)
        struct.pack_into(">I", out, off + 100, HOLD_LOOP_FLAGS)
        struct.pack_into(">I", out, off + 152, 0)
        struct.pack_into(">2f", out, off + 168, drains[count], 0.25)
        struct.pack_into(">I", out, off + 176, 0)  # clear trailing garbage matching atk_cs R2+Tri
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
