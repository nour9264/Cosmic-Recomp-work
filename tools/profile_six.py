"""Patch 06:
1. Chromastone R2+Triangle (239A66F0) -> continuous hold-to-fire laser like NRG:
   - atk_cs.ddf: move intro clip rec+28 -> rec+24, flags=0x000C1EBC, turn=pi, rng=15.0,
     drain=(0.30, 0.25, 0.20), interval=0.20, clear melee hit_refs & ev2.
   - g_cs.xbx: disable 0.667s auto-stop timer on 0x1474749E; disable fake 7m 360-deg
     shockwave 0x5F640D1A so only the real 15m directional laser ray (0x8D7D2524) hits.
2. Chromastone R2+Square (BA93374A) hitbox & orb timing:
   - g_cs.xbx: extend 0xED76B19F orb lifetime 1.5s -> 2.35s (through jump/slam frames 37-64);
     extend 0x433B6910 shockwave radius 4.0m -> 5.5m (expands through ~2.20s slam impact).
"""
from pathlib import Path
import hashlib, struct, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries

TRIANGLE = 0x239A66F0
HOLD_BEAM_FLAGS = 0x000C1EBC
PI = 3.1415927410125732  # 0x40490FDB, exact match to NRG
BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_atk_cs(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_cs.ddf format")
    out = bytearray(raw)
    drains = [0.30, 0.25, 0.20]
    count = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] != TRIANGLE:
            continue
        c0, c1, c2, c3 = struct.unpack_from(">4I", out, off + 24)
        intro = c0 or c1
        if intro != 0x347B6EB8 or c2 != 0x7889F54C or c3 != 0xAA987F8A:
            raise ValueError(f"Unexpected Chromastone Triangle clips: {c0:08X},{c1:08X},{c2:08X},{c3:08X}")
        struct.pack_into(">4I", out, off + 24, intro, 0, c2, c3)
        struct.pack_into(">f", out, off + 64, PI)
        struct.pack_into(">f", out, off + 68, 15.0)
        struct.pack_into(">I", out, off + 100, HOLD_BEAM_FLAGS)
        out[off + 104 : off + 136] = bytes(32)  # clear melee hit_refs like NRG
        struct.pack_into(">I", out, off + 152, 0)  # clear ev2 like NRG
        struct.pack_into(">2f", out, off + 168, drains[count], 0.20)
        count += 1
    if count != 3:
        raise ValueError(f"Expected 3 Chromastone Triangle rows, found {count}")
    return bytes(out)


def _replace_node_props(raw_xbx: bytes, patches: dict[int, dict[int, int]]) -> bytes:
    sec14 = entries(raw_xbx)[14]
    sec_off = raw_xbx.index(sec14)
    tbl = m.table(sec14)
    out = bytearray(raw_xbx)
    for nid, prop_map in patches.items():
        old_node = tbl[nid]
        node_off = sec14.index(old_node)
        hdr, blocks = m.node_parts(old_node)
        hits = {k: 0 for k in prop_map}
        new_blocks = []
        for b in blocks:
            if b[0] == 0x0e:
                props = []
                for k, code, vals in m.property_entries(b):
                    if k in prop_map:
                        vals = [prop_map[k]] * len(vals)
                        hits[k] += 1
                    props.append((k, code, vals))
                new_blocks.append(m.node_properties(props))
            else:
                new_blocks.append(b)
        for k, cnt in hits.items():
            if cnt == 0:
                raise ValueError(f"Property 0x{k:08X} not found on node 0x{nid:08X}")
        new_node = m.node_record(hdr, new_blocks)
        if len(new_node) != len(old_node):
            raise ValueError(f"Node 0x{nid:08X} size changed: {len(old_node)} -> {len(new_node)}")
        out[sec_off + node_off : sec_off + node_off + len(new_node)] = new_node
    return bytes(out)


def patch_g_cs(raw: bytes) -> bytes:
    f_bits = lambda x: struct.unpack(">I", struct.pack(">f", x))[0]
    return _replace_node_props(
        raw,
        {
            # Laser container: disable 0.667s auto-stop timer so hold-to-fire controls lifetime
            0x1474749E: {0x8541406C: 0, 0xD058515C: 0},
            # Tri fake 7m 360-deg shockwave: disable so only directional 15m laser ray deals damage
            0x5F640D1A: {0x8541406C: 0},
            # Square Energy Outburst orbs: 1.5s -> 2.35s (stays lit through jump & slam)
            0xED76B19F: {0x865F80C0: f_bits(2.35)},
            # Square shockwave hitbox: 4.0m -> 5.5m (expands through ~2.20s slam impact)
            0x433B6910: {0x700F6884: f_bits(5.5)},
        },
    )


if __name__ == "__main__":
    r = BUILD / "heading-test-05/data"
    if (r / "running.lock").exists():
        raise ValueError("Game is running; close it before patching.")
    for src, dst, fn in [
        (r / "vilgax/chromastone/atk_cs.ddf", r / "game/global/scripts/atk_cs.ddf", patch_atk_cs),
        (r / "vilgax/chromastone/g_cs.xbx", r / "game/global/g_cs.xbx", patch_g_cs),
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
