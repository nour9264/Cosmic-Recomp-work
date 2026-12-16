"""Patch 12:
Convert Chromastone R2+Circle (Crystal Gatling) and Goop R2+Triangle (Goopershot)
into clean native homing projectile entities using arch=0xAFF78517 (mirror of
Ultimate Spidermonkey's g_usm.xbx 0x7DF5B943 — ZERO foreign particle emitters!):
- Prototype is a single self-contained entity (bl=['0x0', '0xe']) carrying:
  * [0x00] character's real mesh (0x458E037E Chromastone crystal / 0x866DF60C Goop blob)
  * 0x961699B1 hit sphere (r=0.8 m)
  * 0x835D8AF3 native homing flight controller (speed=18 m/s, turn=720 deg/s, life=2.0 s)
  * 0x293C8E8B real damage table
- Goop R2+Circle (Acid Hose) reverted to original (0x732530FD restored, rng=7.0, turn=0.0).
- Chromastone R2+Circle & Goop R2+Triangle: rng=15.0, turn=18.85, flags=0x00041E3C.
"""
from pathlib import Path
import hashlib
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries

CIRCLE_SLOT = 0x549D5666
TRIANGLE_SLOT = 0x239A66F0
TARGET_LOCK_FLAGS = 0x00041E3C
SNAP_TURN = 18.84955596923828  # 6*pi, exact match to AmpFibian target-lock snap
INIT_EVENT = 0x9F79558F  # matches arch=0xAFF78517 0x961699B1 start event in archetyp.at
BUILD = Path(__file__).resolve().parents[1] / "build"


def _crc(name: str) -> int:
    return zlib.crc32(name.encode("ascii")) & 0xFFFFFFFF


def _fbits(val: float) -> int:
    return struct.unpack(">I", struct.pack(">f", val))[0]


def _make_header(node_id: int, arch: int, flags: int, pos=(0.0, 0.0, 0.0), radius=1.0):
    hdr = [0] * 26
    hdr[0] = node_id
    hdr[1] = 0x0B
    hdr[4] = flags
    hdr[6] = arch
    hdr[7] = _fbits(pos[0])
    hdr[8] = _fbits(pos[1])
    hdr[9] = _fbits(pos[2])
    hdr[13] = 0x3F800000  # identity quat (0,0,0,1)
    hdr[14] = 0xFFFFFFFF
    hdr[15] = 0xFFFFFFFF
    hdr[16] = 0xFFFFFFFF
    hdr[17] = 0xFFFFFFFF
    hdr[18] = 0xFFFFFFFF
    hdr[19] = _fbits(radius)
    hdr[20] = _fbits(-radius)
    hdr[21] = _fbits(-radius)
    hdr[22] = _fbits(-radius)
    hdr[23] = _fbits(radius)
    hdr[24] = _fbits(radius)
    hdr[25] = _fbits(radius)
    return hdr


def _build_projectile_nodes(prefix: str, parent_id: int, trigger_events: list[int], mesh_id: int, spawn_pos, add_splash: bool = False):
    spawner_id = _crc(f"{prefix}_proj_spawner")
    proto_id = _crc(f"{prefix}_proj_proto")
    hit_id = _crc(f"{prefix}_proj_hit")

    # 1. Spawner node (0x721AEDA8) under parent_id
    sp_props = []
    for idx, ev in enumerate(trigger_events):
        sp_props.extend([
            (_crc(f"{prefix}_sp_{idx}"), 0x0001000C, [0x721AEDA8]),
            (0x939B68A0, 0x0201000C, [ev]),
            (0x8541406C, 0x0201000C, [INIT_EVENT]),
            (0x557C4B4D, 0x0201000C, [proto_id]),
        ])
    spawner = m.node_record(
        _make_header(spawner_id, 0x16F4F95B, 0x40000, pos=spawn_pos, radius=0.5),
        [[0x08, 3, parent_id], m.node_properties(sp_props)],
    )

    # Normal retail alien damage table (matching AmpFibian/Swampfire/Water Hazard)
    dmg_table = [
        0x2,
        0x4C6B3FE3, 0x3F800000,  # hit reaction = 1.0
        0xFF285EB8, 0x3F800000,  # damage active = 1.0
    ]

    # 2. Single self-contained homing projectile entity (arch=0xAFF78517)
    # 0x11C8546C = 1.0s hit cooldown so each projectile hits ONCE (no multi-tick IK!)
    proto_props = [
        (0x961699B1, 0x0001000C, [0x961699B1]),
        (0x8DDAF3EE, 0x0201000C, [1]),
        (0x8541406C, 0x0201000C, [INIT_EVENT]),
        (0x11C8546C, 0x0101000C, [_fbits(1.0)]),
        (0x3B7C6E5A, 0x0101000C, [_fbits(0.8)]),
        (0x835D8AF3, 0x0001000C, [0x835D8AF3]),
        (0x43F1C1AA, 0x0201000C, [1]),              # enable homing (sets 0x80000000 flag)
        (0x79835D16, 0x0201000C, [1]),              # seek targets
        (0x0435FA43, 0x06010014, [2, 0xADF3F363, 0x78024A3E]),  # target enemies + scenery objects
        (0x5C6BB259, 0x0101000C, [_fbits(18.0)]),   # speed (m/s)
        (0xAF1E33B4, 0x0101000C, [_fbits(720.0)]),  # homing turn rate (deg/s)
        (0x3DE73088, 0x0101000C, [_fbits(2.0)]),    # lifetime (s)
        (0x29BB6F44, 0x0101000C, [_fbits(360.0)]),  # homing cone (deg)
        (0xED2E4E40, 0x0101000C, [_fbits(0.05)]),   # homing delay (s)
        (0x2E05B6D2, 0x03010014, [0, 0, 0]),        # launch offset
        (0x651CD85E, 0x0101000C, [_fbits(0.0)]),    # gravity
        (0x293C8E8B, 0x0001000C, [0x293C8E8B]),
        (0x293C8E8B, 0x0901001C, dmg_table),
    ]
    nodes = {spawner_id: spawner}
    if add_splash:
        proto_props.extend([
            (_crc(f"{prefix}_hit_sp"), 0x0001000C, [0x721AEDA8]),
            (0x939B68A0, 0x0201000C, [0xB95616B6]),
            (0x8541406C, 0x0201000C, [0x678F5C9E]),
            (0x557C4B4D, 0x0201000C, [hit_id]),
        ])
        hit_props = [
            (0x961699B1, 0x0001000C, [0x961699B1]),
            (0x8DDAF3EE, 0x0201000C, [0]),
            (0x33066074, 0x0201000C, [0]),
            (0x8541406C, 0x0201000C, [0x678F5C9E]),
            (0xF7BE9018, 0x0201000C, [0x15708CEA]),
            (0xE293906B, 0x0201000C, [0]),
            (0x11C8546C, 0x0101000C, [_fbits(1.0)]),
            (0x3B7C6E5A, 0x0101000C, [_fbits(1.4)]),
            (0x017D9EB2, 0x0101000C, [0]),
            (0xB823FE47, 0x0201000C, [0x4DCBDF4D]),
            (0x39931633, 0x0201000C, [0x00A88FEE]),
            (0xDC627C7B, 0x0201000C, [0]),
            (0xBA776817, 0x0101000C, [_fbits(0.5)]),
            (0xDD7930BC, 0x0101000C, [_fbits(0.5)]),
            (0xCCCE3151, 0x0101000C, [_fbits(0.5)]),
            (0x6AD0DE1A, 0x0001000C, [0x6AD0DE1A]),
            (0x8DDAF3EE, 0x0201000C, [0]),
            (0x8541406C, 0x0201000C, [0x678F5C9E]),
            (0x865F80C0, 0x0101000C, [_fbits(0.4)]),
            (0xD058515C, 0x0201000C, [0x15708CEA]),
            (0x293C8E8B, 0x0001000C, [0x293C8E8B]),
            (0xA47A1E3B, 0x0201000C, [0]),
            (0x293C8E8B, 0x0901001C, dmg_table),
        ]
        nodes[hit_id] = m.node_record(
            _make_header(hit_id, 0x16F4F95B, 0x10000, pos=(0.0, 0.0, 0.0), radius=1.4),
            [m.node_properties(hit_props)],
        )
    nodes[proto_id] = m.node_record(
        _make_header(proto_id, 0xAFF78517, 0x10000, pos=(0.0, 0.0, 0.0), radius=1.0),
        [[0x00, 4, mesh_id, mesh_id], m.node_properties(proto_props)],
    )
    return spawner_id, nodes


def _set_prop(node_bytes: bytes, prop_key: int, val: int) -> bytes:
    hdr, blocks = m.node_parts(node_bytes)
    new_blocks = []
    for b in blocks:
        if b[0] == 0x0E:
            props = [
                (k, code, [val] * len(vals) if k == prop_key else vals)
                for k, code, vals in m.property_entries(b)
            ]
            new_blocks.append(m.node_properties(props))
        else:
            new_blocks.append(b)
    return m.node_record(hdr, new_blocks)


def _set_children(node_bytes: bytes, new_children: list[int]) -> bytes:
    hdr, blocks = m.node_parts(node_bytes)
    new_blocks = []
    replaced = False
    for b in blocks:
        if b[0] == 0x14:
            new_blocks.append([0x14, 3 + len(new_children), len(new_children), *new_children])
            replaced = True
        else:
            new_blocks.append(b)
    if not replaced:
        new_blocks.insert(0, [0x14, 3 + len(new_children), len(new_children), *new_children])
    return m.node_record(hdr, new_blocks)


def _replace_dodge_clip(secs: dict, dodge_key: int, src_key: int):
    """Replace bizarre synthetic dodge clip payload with a clean native clip, keeping key & name."""
    sec13 = secs[13]
    align_log2 = struct.unpack_from(">H", sec13, 12)[0]
    sec_id = struct.unpack_from(">I", sec13, 20)[0]
    rows = {k: (fl, data) for k, fl, data in m.vaps_rows(sec13)}
    fl, old_dodge = rows[dodge_key]
    _, src_clip = rows[src_key]
    # Preserve the 64-byte clip name of cosmic_block_dodge_forward, copy clean motion tracks
    new_dodge = old_dodge[:64] + src_clip[64:]
    rows[dodge_key] = (fl, new_dodge)
    secs[13] = m.build_vaps(sec_id, align_log2, m.bucket_sorted([(k, f, d) for k, (f, d) in rows.items()]))


def _repack_sec14(raw_xbx: bytes, row_map: dict[int, tuple[int, bytes]], dodge_swap=None) -> bytes:
    secs = entries(raw_xbx)
    sec14 = secs[14]
    align_log2 = struct.unpack_from(">H", sec14, 12)[0]
    sec_id = struct.unpack_from(">I", sec14, 20)[0]
    rows = [(k, fl, data) for k, (fl, data) in row_map.items()]
    secs[14] = m.build_vaps(sec_id, align_log2, m.bucket_sorted(rows))
    if dodge_swap is not None:
        _replace_dodge_clip(secs, dodge_swap[0], dodge_swap[1])
    return m.package(raw_xbx, secs, payload_order=sorted(secs))


def patch_g_cs(raw: bytes) -> bytes:
    secs = entries(raw)
    row_map = {k: (fl, data) for k, fl, data in m.vaps_rows(secs[14])}
    spawner_id, new_nodes = _build_projectile_nodes(
        prefix="cs",
        parent_id=0xE3DADE88,
        trigger_events=[0x9AFEED8F, 0x010A2054, 0x980371EE, 0xE8698561],
        mesh_id=0x458E037E,
        spawn_pos=(0.0, 1.35, 0.70),
        add_splash=False,
    )
    fl, e3_data = row_map[0xE3DADE88]
    row_map[0xE3DADE88] = (fl, _set_children(e3_data, [spawner_id]))
    fl, shock_data = row_map[0x05F0702A]
    row_map[0x05F0702A] = (fl, _set_prop(shock_data, 0x8541406C, 0))
    row_map.pop(_crc("cs_proj_home"), None)
    row_map.pop(_crc("cs_proj_mesh"), None)
    row_map.pop(_crc("cs_proj_hit"), None)
    for k, data in new_nodes.items():
        row_map[k] = (0, data)
    # Replace bizarre face-plant dodge 0x7EA88D13 with clean athletic jump_01 (0x6BC7449F)
    return _repack_sec14(raw, row_map, dodge_swap=(0x7EA88D13, 0x6BC7449F))


def patch_g_gp(raw: bytes) -> bytes:
    secs = entries(raw)
    row_map = {k: (fl, data) for k, fl, data in m.vaps_rows(secs[14])}
    spawner_id, new_nodes = _build_projectile_nodes(
        prefix="gp",
        parent_id=0xF9DFC8A3,
        trigger_events=[0x7FCCD395],
        mesh_id=0x866DF60C,
        spawn_pos=(0.0, 1.25, 0.70),
        add_splash=False,
    )
    # 1. Restore R2+Circle (Acid Hose) shockwave 0x732530FD
    fl, circle_shock = row_map[0x732530FD]
    row_map[0x732530FD] = (fl, _set_prop(circle_shock, 0x8541406C, 0xCBE4AEB0))

    # 2. Attach gp_proj_spawner directly under 0xF9DFC8A3 (idempotently)
    fl, root_data = row_map[0xF9DFC8A3]
    _, r_blocks = m.node_parts(root_data)
    ch = list(next((b[3:] for b in r_blocks if b[0] == 0x14), []))
    if spawner_id not in ch:
        ch.append(spawner_id)
    row_map[0xF9DFC8A3] = (fl, _set_children(root_data, ch))

    # 3. Disable old Goopershot fake fixed-curve blob & radial shockwave
    fl, tri_root = row_map[0x911C74A4]
    row_map[0x911C74A4] = (fl, _set_children(tri_root, []))
    fl, tri_shock = row_map[0x29B14DCD]
    row_map[0x29B14DCD] = (fl, _set_prop(tri_shock, 0x8541406C, 0))
    if 0x8A6459D3 in row_map:
        fl, old_blob = row_map[0x8A6459D3]
        row_map[0x8A6459D3] = (fl, _set_prop(old_blob, 0x8541406C, 0))
    row_map.pop(_crc("gp_proj_home"), None)
    row_map.pop(_crc("gp_proj_mesh"), None)
    row_map.pop(_crc("gp_proj_hit"), None)
    for k, data in new_nodes.items():
        row_map[k] = (0, data)
    # Replace bizarre floor-flatten dodge 0x087DCDC4 with clean agile jumpdouble_01 (0xBBD7C3B8)
    return _repack_sec14(raw, row_map, dodge_swap=(0x087DCDC4, 0xBBD7C3B8))


def _set_normal_ddf_dmg(out: bytearray, off: int):
    # Match AmpFibian / Water Hazard / Swampfire / Big Chill (remove inherited Four Arms 5.0 IK!)
    struct.pack_into(">I", out, off + 180, 2)
    struct.pack_into(">IfIf", out, off + 184, 0x4C6B3FE3, 1.0, 0xFF285EB8, 1.0)
    out[off + 200 : off + 224] = bytes(24)


def patch_atk_cs(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_cs.ddf format")
    out = bytearray(raw)
    c_cnt = s_cnt = 0
    for off in range(4, len(raw), 224):
        slot = struct.unpack_from(">I", raw, off + 160)[0]
        if slot == CIRCLE_SLOT:
            struct.pack_into(">f", out, off + 64, SNAP_TURN)
            struct.pack_into(">f", out, off + 68, 15.0)
            struct.pack_into(">I", out, off + 100, TARGET_LOCK_FLAGS)
            _set_normal_ddf_dmg(out, off)
            c_cnt += 1
        elif slot == 0xBA93374A:  # R2+Square: clear duplicate foot slots (+120..+136) like AmpFibian
            out[off + 120 : off + 136] = bytes(16)
            _set_normal_ddf_dmg(out, off)
            s_cnt += 1
    if c_cnt != 3 or s_cnt != 3:
        raise ValueError(f"Expected 3 Circle and 3 Square rows in atk_cs.ddf, got {c_cnt}/{s_cnt}")
    return bytes(out)


def patch_atk_gp(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_gp.ddf format")
    out = bytearray(raw)
    c_cnt = t_cnt = s_cnt = 0
    for off in range(4, len(raw), 224):
        slot = struct.unpack_from(">I", raw, off + 160)[0]
        if slot == CIRCLE_SLOT:
            struct.pack_into(">f", out, off + 64, 0.0)
            struct.pack_into(">f", out, off + 68, 7.0)
            struct.pack_into(">I", out, off + 100, 0x00041E30)  # lock heading like R2+Square (no diagonal twist)
            c_cnt += 1
        elif slot == TRIANGLE_SLOT:
            struct.pack_into(">f", out, off + 64, SNAP_TURN)
            struct.pack_into(">f", out, off + 68, 15.0)
            struct.pack_into(">I", out, off + 100, TARGET_LOCK_FLAGS)
            _set_normal_ddf_dmg(out, off)
            t_cnt += 1
        elif slot == 0xBA93374A:  # R2+Square: clear duplicate foot slots (+120..+136) like AmpFibian
            out[off + 120 : off + 136] = bytes(16)
            _set_normal_ddf_dmg(out, off)
            s_cnt += 1
    if c_cnt != 3 or t_cnt != 3 or s_cnt != 3:
        raise ValueError(f"Expected 3 Circle/Triangle/Square rows in atk_gp.ddf, got {c_cnt}/{t_cnt}/{s_cnt}")
    return bytes(out)


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "heading-test-06"
    r = BUILD / stage / "data"
    if (r / "running.lock").exists():
        raise ValueError("Game is running")

    for src, dst, fn in [
        (r / "vilgax/chromastone/g_cs.xbx", r / "game/global/g_cs.xbx", patch_g_cs),
        (r / "vilgax/chromastone/atk_cs.ddf", r / "game/global/scripts/atk_cs.ddf", patch_atk_cs),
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
