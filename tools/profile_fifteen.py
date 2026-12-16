"""Profile 15: Synthesize dedicated native 11-frame parry/deflect (counter_01) clips
for all 4 Alien Force aliens (Cannonbolt/UCB, Chromastone, Goop, Jetray).

Replaces the temporary 44-50f block_01 placeholder at person +0x124 with a crisp,
grounded 11-frame (0..1760 ticks, ~0.37s, ev_i=0xFFFFFFFF) deflect animation built
purely from each alien's own native rig & clips:
  - Frame 0:      exact block_01(0) guard stance (zero pop on parry entry)
  - Frames 1..4:  fast snap into outward deflect sweep & readable impact silhouette
  - Frames 5..7:  crisp deflect follow-through / recoil
  - Frames 8..11: smooth settle back into ready guard stance for counter_atk_01

Idempotent, pure byte transforms for:
  1. g_cb.xbx, g_cs.xbx, g_gp.xbx, g_jr.xbx (sec[9] + sec[13], ascending outer sections)
  2. All 8 level animation streams data/game/l_*/a_*_s.xbx (inline streamed_clip)
  3. vilgax/*/xbx-records.bin and data/game/global/scripts/xbx.ddf (+0x124)
"""
from pathlib import Path
import hashlib
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records, animation_time_range, streamed_clip
from profile_thirteen import _decode_ch, _sample, _blend_val, _encode_samples, _build_sec9

PARRY_FRAMES = 11  # 12 samples: f = 0..11 -> 0..1760 ticks (~0.37s, matches retail 10-15f)
PARRY_END_TICKS = float(PARRY_FRAMES * 160)

# (code, clip_name, block_key, deflect_key, out_key)
PARRY_SPECS = {
    "cb": ("cosmic_counter_01_cb", 0xA0E00EFD, 0x5BDFFCD1, 0x302BC490),  # block_01, punch_03, punch_out_03
    "cs": ("cosmic_counter_01_cs", 0x8DF5FA7D, 0x76CA0851, 0x1DD513C6),  # block_01, punch_03, punch_out_03
    "gp": ("cosmic_counter_01_gp", 0x420B1E3F, 0xB934EC13, 0x03C7E81E),  # block_01, punch_03, punch_out_03
    "jr": ("cosmic_counter_01_jr", 0x82FAA421, 0xE7A1C3AE, 0x736F349B),  # block_01, punch_04, punch_out_04
}

PARRY_CLIP_KEYS = {
    code: zlib.crc32(spec[0].encode("ascii")) & 0xFFFFFFFF
    for code, spec in PARRY_SPECS.items()
}

# Mapping from alien folder name -> (code, allowed previous +0x124 keys)
ALIEN_PARRY_MAP = {
    "cannonbolt": ("cb", (0x4DD52188, 0xA0E00EFD)),
    "ultimatecannonbolt": ("cb", (0x4DD52188, 0xA0E00EFD)),
    "chromastone": ("cs", (0xA040B75C, 0x8DF5FA7D)),
    "goop": ("gp", (0x385D6904, 0x420B1E3F)),
    "jetray": ("jr", (0xC292A5DD, 0x82FAA421)),
}

# Cannonbolt & Ultimate Cannonbolt counter-attack rows [17, 19]:
# Replace ball-form cosmic_ucb_dodge_counter_aerial_hit (which scales body/hand bones to 0,0,0
# and collapses the melee hand hitboxes!) with grounded body-visible cosmic_cb_slam_travel (10f)
# -> punch_04 (12f) -> punch_out_04 (10f).
CB_COUNTER_CLIPS = (0x0, 0x28DEE178, 0xC5BB6972, 0xAE4F5133)
CB_COUNTER_ROWS = (17, 19)

# Choreography schedule for frames 0..11:
# Each entry is (src_a, frac_a, src_b, frac_b, blend_alpha)
# where src_* is one of 'blk', 'def', 'out'.
CHOREOGRAPHY = (
    ("blk", 0.00, "blk", 0.00, 0.00),  # f0:  exact block_01(0) entry
    ("blk", 0.00, "def", 0.30, 0.55),  # f1:  snap into deflect wind-up
    ("def", 0.60, "def", 0.60, 0.00),  # f2:  fast outward sweep
    ("def", 0.85, "def", 0.85, 0.00),  # f3:  peak deflect impact
    ("def", 1.00, "def", 1.00, 0.00),  # f4:  readable deflect peak hold
    ("def", 1.00, "out", 0.25, 0.60),  # f5:  deflect follow-through
    ("out", 0.45, "out", 0.45, 0.00),  # f6:  recoil follow-through
    ("out", 0.65, "out", 0.65, 0.00),  # f7:  settling
    ("out", 0.80, "blk", 0.00, 0.35),  # f8:  returning to guard
    ("out", 0.92, "blk", 0.00, 0.65),  # f9:  returning to guard
    ("out", 1.00, "blk", 0.00, 0.88),  # f10: near guard
    ("blk", 0.00, "blk", 0.00, 0.00),  # f11: exact block_01(0) ready stance
)


def _sample_pose(src_map: dict, src: str, frac: float):
    ks, s, e = src_map[src]
    return _sample(ks, s + frac * (e - s))


def synthesize_parry_xbx(code: str, raw: bytes) -> bytes:
    """Add or refresh the native 11-frame cosmic_counter_01_<code> clip in g_<code>.xbx (idempotent)."""
    if code not in PARRY_SPECS:
        raise ValueError(f"Unknown alien code: {code}")
    clip_name, blk_key, def_key, out_key = PARRY_SPECS[code]
    parry_key = PARRY_CLIP_KEYS[code]

    secs = entries(raw)
    sec9 = secs[9]
    sec13 = secs[13]
    ch_rows = list(m.vaps_rows(sec9))
    ch_bytes = [d for _, _, d in ch_rows]
    clip_rows = {k: (fl, data) for k, fl, data in m.vaps_rows(sec13)}

    blk_fl, blk_clip = clip_rows[blk_key]
    _, def_clip = clip_rows[def_key]
    _, out_clip = clip_rows[out_key]

    bone_count = struct.unpack_from(">I", blk_clip, 72)[0]
    if (
        struct.unpack_from(">I", def_clip, 72)[0] != bone_count
        or struct.unpack_from(">I", out_clip, 72)[0] != bone_count
    ):
        raise ValueError(f"Bone count mismatch across source clips for {code}")

    ranges = {
        "blk": animation_time_range(blk_clip, ch_bytes),
        "def": animation_time_range(def_clip, ch_bytes),
        "out": animation_time_range(out_clip, ch_bytes),
    }

    # Build the 12-sample channels for every (bone, sub) slot
    new_ch_data = []
    for bi in range(bone_count):
        base = 216 + 12 * bi
        for sub in range(3):
            ci_blk = struct.unpack_from(">I", blk_clip, base + 4 * sub)[0]
            ci_def = struct.unpack_from(">I", def_clip, base + 4 * sub)[0]
            ci_out = struct.unpack_from(">I", out_clip, base + 4 * sub)[0]
            if 0xFFFFFFFF in (ci_blk, ci_def, ci_out):
                raise ValueError(f"Missing channel slot at bone {bi} sub {sub} for {code}")

            t_blk, ks_blk = _decode_ch(ch_bytes[ci_blk])
            t_def, ks_def = _decode_ch(ch_bytes[ci_def])
            t_out, ks_out = _decode_ch(ch_bytes[ci_out])
            if not (t_blk == t_def == t_out):
                raise ValueError(f"Channel type mismatch at bone {bi} sub {sub} for {code}: {t_blk}/{t_def}/{t_out}")

            src_map = {
                "blk": (ks_blk, *ranges["blk"]),
                "def": (ks_def, *ranges["def"]),
                "out": (ks_out, *ranges["out"]),
            }
            blk0 = _sample_pose(src_map, "blk", 0.0)
            samples = []
            for sa, fa, sb, fb, alpha in CHOREOGRAPHY:
                va = _sample_pose(src_map, sa, fa)
                if alpha <= 0.0 or (sa == sb and fa == fb):
                    val = va
                else:
                    vb = _sample_pose(src_map, sb, fb)
                    val = _blend_val(va, vb, alpha)
                # Keep root bone (bone 0 pos) grounded in XZ so parry never slides off-spot
                if bi == 0 and sub == 0 and t_blk == 1:
                    val = (
                        blk0[0] + (val[0] - blk0[0]) * 0.35,
                        val[1],
                        blk0[2] + (val[2] - blk0[2]) * 0.35,
                    )
                samples.append(val)

            encoded = _encode_samples(ch_bytes[ci_blk], t_blk, samples)
            ch_key = zlib.crc32(f"{clip_name}_b{bi}_s{sub}".encode("ascii")) & 0xFFFFFFFF
            new_ch_data.append((bi, sub, ch_key, encoded))

    # Build or update clip record in place (preserving exact channel indices for idempotency)
    if parry_key in clip_rows:
        existing_fl, existing_clip = clip_rows[parry_key]
        clip = bytearray(existing_clip)
        clip[:64] = clip_name.encode("ascii")[:63].ljust(64, b"\0")
        struct.pack_into(">2f", clip, 64, 0.0, PARRY_END_TICKS)
        struct.pack_into(">I", clip, 80, 0xFFFFFFFF)
        changed = False
        for bi, sub, ch_key, encoded in new_ch_data:
            base = 216 + 12 * bi
            ci = struct.unpack_from(">I", clip, base + 4 * sub)[0]
            if ch_rows[ci][2] != encoded or ch_rows[ci][0] != ch_key:
                ch_rows[ci] = (ch_key, 0, encoded)
                changed = True
        if not changed and bytes(clip) == existing_clip:
            return raw
        clip_rows[parry_key] = (existing_fl, bytes(clip))
    else:
        clip = bytearray(blk_clip)
        clip[:64] = clip_name.encode("ascii")[:63].ljust(64, b"\0")
        struct.pack_into(">2f", clip, 64, 0.0, PARRY_END_TICKS)
        struct.pack_into(">I", clip, 80, 0xFFFFFFFF)  # ev_i = none (matching retail counter_01)
        for bi, sub, ch_key, encoded in new_ch_data:
            base = 216 + 12 * bi
            new_ci = len(ch_rows)
            ch_rows.append((ch_key, 0, encoded))
            struct.pack_into(">I", clip, base + 4 * sub, new_ci)
        clip_rows[parry_key] = (blk_fl, bytes(clip))

    secs[9] = _build_sec9(sec9, ch_rows)
    sec13_align = struct.unpack_from(">H", sec13, 12)[0]
    sec13_id = struct.unpack_from(">I", sec13, 20)[0]
    secs[13] = m.build_vaps(
        sec13_id,
        sec13_align,
        m.bucket_sorted([(k, fl, d) for k, (fl, d) in clip_rows.items()]),
    )
    return m.package(raw, secs, payload_order=sorted(secs))


def extract_streamed_parry(code: str, g_xbx_raw: bytes) -> tuple[int, bytes]:
    """Build the inline streamed_clip payload for cosmic_counter_01_<code> from g_<code>.xbx."""
    parry_key = PARRY_CLIP_KEYS[code]
    secs = entries(g_xbx_raw)
    chans = channel_records(secs[9])
    clips = entries(secs[13], True)
    if parry_key not in clips:
        raise ValueError(f"Parry clip 0x{parry_key:08X} missing in g_{code}.xbx")
    return parry_key, streamed_clip(clips[parry_key], chans, reconstruct_timing=True)


def patch_level_stream(raw_stream: bytes, updates: dict[int, bytes]) -> bytes:
    """Insert or update streamed_clip entries in a_*_s.xbx (idempotent, preserves all other clips)."""
    if struct.unpack_from(">I", raw_stream, 20)[0] != 13:
        raise ValueError("Unexpected stream section ID (expected 13)")
    records = entries(raw_stream, True)
    if all(records.get(k) == v for k, v in updates.items()):
        return raw_stream
    old_other = {k: v for k, v in records.items() if k not in updates}
    records.update(updates)

    n = len(records)
    buckets = (n + 3) // 4 * 4
    alignment = 1 << struct.unpack_from(">H", raw_stream, 12)[0]
    if not (16 <= alignment <= 65536):
        raise ValueError(f"Unexpected stream alignment: {alignment}")
    ordered = sorted(records, key=lambda key: (key % buckets, key))
    dictionary = bytearray(raw_stream[32:64])
    struct.pack_into(">5I", dictionary, 0, buckets, n, 32, 32 + buckets * 4, 12)
    cursor = 0
    for bucket in range(buckets):
        while cursor < n and ordered[cursor] % buckets < bucket:
            cursor += 1
        dictionary.extend(struct.pack(">I", cursor))
    payload = bytearray()
    for key in ordered:
        payload.extend(b"\0" * ((-len(payload)) % alignment))
        dictionary.extend(struct.pack(">3I", key, len(records[key]), len(payload)))
        payload.extend(records[key])
    base = (32 + len(dictionary) + alignment - 1) // alignment * alignment
    header = bytearray(raw_stream[:32])
    struct.pack_into(">I", header, 8, n)
    struct.pack_into(">I", header, 16, len(payload))
    struct.pack_into(">I", header, 28, base)
    result = bytes(header + dictionary) + b"\0" * (base - 32 - len(dictionary)) + bytes(payload)
    decoded = entries(result)
    if decoded != records or not all(decoded[k] == v for k, v in old_other.items()):
        raise ValueError("Stream verification failed after repack")
    return result


def patch_person_parry(alien: str, record: bytes) -> bytes:
    """Point person +0x124 (counter_01) to the alien's native cosmic_counter_01_<code> clip (idempotent)."""
    if alien not in ALIEN_PARRY_MAP:
        raise ValueError(f"Unknown alien: {alien}")
    if len(record) != 1708:
        raise ValueError(f"Unexpected person record size for {alien}: {len(record)}")
    code, allowed_prev = ALIEN_PARRY_MAP[alien]
    target = PARRY_CLIP_KEYS[code]
    out = bytearray(record)
    pos = 24 + 0x124
    cur = struct.unpack_from(">I", out, pos)[0]
    if cur == target:
        return record
    if cur not in allowed_prev:
        raise ValueError(f"Unexpected +0x124 clip for {alien}: 0x{cur:08X}")
    struct.pack_into(">I", out, pos, target)
    return bytes(out)


def patch_cb_counter_attacks(raw: bytes) -> bytes:
    """Fix CB/UCB counter-attack rows [17, 19] to use body-visible punch_04 (idempotent)."""
    if (len(raw) - 4) % 224 != 0 or (len(raw) - 4) // 224 != 29:
        raise ValueError(f"Unexpected atk_*.ddf size: {len(raw)}")
    out = bytearray(raw)
    changed = False
    for idx in CB_COUNTER_ROWS:
        off = 4 + idx * 224
        cur = struct.unpack_from(">4I", out, off + 24)
        if cur != CB_COUNTER_CLIPS:
            struct.pack_into(">4I", out, off + 24, *CB_COUNTER_CLIPS)
            changed = True
    return bytes(out) if changed else raw


def apply_stage(stage_data: Path) -> None:
    if (stage_data / "running.lock").exists():
        raise ValueError("Game appears to be running (running.lock present)")

    # 1. Synthesize native parry clips in g_cb, g_cs, g_gp, g_jr (both vilgax/ and game/global/)
    streamed_updates: dict[int, bytes] = {}
    for alien, code in (
        ("cannonbolt", "cb"),
        ("chromastone", "cs"),
        ("goop", "gp"),
        ("jetray", "jr"),
    ):
        v_path = stage_data / "vilgax" / alien / f"g_{code}.xbx"
        g_path = stage_data / "game" / "global" / f"g_{code}.xbx"
        raw = v_path.read_bytes()
        if g_path.read_bytes() != raw:
            raise ValueError(f"Live g_{code}.xbx differs from vilgax/{alien} copy")
        new = synthesize_parry_xbx(code, raw)
        for p in (v_path, g_path):
            if p.stat().st_nlink != 1:
                raise ValueError(f"Hardlinked file refused: {p}")
            p.write_bytes(new)
            if p.read_bytes() != new:
                raise IOError(f"Verify failed: {p}")
        pk, sdata = extract_streamed_parry(code, new)
        streamed_updates[pk] = sdata
        print(
            f"g_{code}.xbx  {hashlib.sha256(raw).hexdigest()[:12]} -> "
            f"{hashlib.sha256(new).hexdigest()[:12]}  (+0x{pk:08X} {PARRY_SPECS[code][0]})"
        )

    # 2. Stream all 4 new parry clips into every l_*/a_*_s.xbx level stream
    streams = sorted((stage_data / "game").glob("l_*/a_*_s.xbx"))
    if len(streams) != 8:
        raise ValueError(f"Expected 8 level animation streams, found {len(streams)}")
    for sp in streams:
        if sp.stat().st_nlink != 1:
            raise ValueError(f"Hardlinked stream refused: {sp}")
        raw_s = sp.read_bytes()
        new_s = patch_level_stream(raw_s, streamed_updates)
        if new_s != raw_s:
            sp.write_bytes(new_s)
            if sp.read_bytes() != new_s:
                raise IOError(f"Verify failed: {sp}")
        print(f"{sp.parent.name}/{sp.name}  {hashlib.sha256(raw_s).hexdigest()[:12]} -> {hashlib.sha256(new_s).hexdigest()[:12]}")

    # 3. Wire +0x124 in vilgax/*/xbx-records.bin and data/game/global/scripts/xbx.ddf
    xbx_path = stage_data / "game" / "global" / "scripts" / "xbx.ddf"
    if xbx_path.stat().st_nlink != 1:
        raise ValueError(f"Hardlinked file refused: {xbx_path}")
    xbx_blob = xbx_path.read_bytes()
    xbx_orig_hash = hashlib.sha256(xbx_blob).hexdigest()[:12]
    for alien in ALIEN_PARRY_MAP:
        pr_path = stage_data / "vilgax" / alien / "xbx-records.bin"
        if pr_path.stat().st_nlink != 1:
            raise ValueError(f"Hardlinked file refused: {pr_path}")
        old_rec = pr_path.read_bytes()
        if xbx_blob.count(old_rec) != 1:
            raise ValueError(f"xbx.ddf record count != 1 for {alien}")
        new_rec = patch_person_parry(alien, old_rec)
        if new_rec != old_rec:
            pr_path.write_bytes(new_rec)
            if pr_path.read_bytes() != new_rec:
                raise IOError(f"Verify failed: {pr_path}")
            xbx_blob = xbx_blob.replace(old_rec, new_rec, 1)
        print(
            f"person/{alien:18s}  +0x124=0x{struct.unpack_from('>I', new_rec, 24 + 0x124)[0]:08X}  "
            f"({hashlib.sha256(old_rec).hexdigest()[:12]} -> {hashlib.sha256(new_rec).hexdigest()[:12]})"
        )
    xbx_path.write_bytes(xbx_blob)
    if xbx_path.read_bytes() != xbx_blob:
        raise IOError(f"Verify failed: {xbx_path}")
    print(f"xbx.ddf  {xbx_orig_hash} -> {hashlib.sha256(xbx_blob).hexdigest()[:12]}")

    # 4. Fix CB/UCB counter-attack rows [17, 19] (body-visible punch_04 so hand hitboxes land!)
    for alien, code in (("cannonbolt", "cb"), ("ultimatecannonbolt", "ucb")):
        v_path = stage_data / "vilgax" / alien / f"atk_{code}.ddf"
        g_path = stage_data / "game" / "global" / "scripts" / f"atk_{code}.ddf"
        raw_a = v_path.read_bytes()
        if g_path.read_bytes() != raw_a:
            raise ValueError(f"Live atk_{code}.ddf differs from vilgax/{alien} copy")
        new_a = patch_cb_counter_attacks(raw_a)
        for p in (v_path, g_path):
            if p.stat().st_nlink != 1:
                raise ValueError(f"Hardlinked file refused: {p}")
            if new_a != raw_a:
                p.write_bytes(new_a)
                if p.read_bytes() != new_a:
                    raise IOError(f"Verify failed: {p}")
        print(f"atk_{code}.ddf  {hashlib.sha256(raw_a).hexdigest()[:12]} -> {hashlib.sha256(new_a).hexdigest()[:12]}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "heading-test-06"
    root = Path(__file__).resolve().parents[1] / "build" / stage / "data"
    apply_stage(root)
