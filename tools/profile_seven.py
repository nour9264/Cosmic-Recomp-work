"""Patch 07:
1. Chromastone R2+Triangle (239A66F0) Laser Beam:
   - atk_cs.ddf: restore sound CRC rec+152 = 0x373EBDA0 (chrmstone_laserbeam).
   - g_cs.xbx section 9 flag channels (in-place exact-size):
     - ch 1691 (CS intro): fire HEAD_START (0x1000) at f=10 (0.33s) -> removes startup delay.
     - ch 2202 (CS loop): keep HEAD_START at f=0, remove HEAD_STOP (0x200) at f=55 -> never disappears while held.
     - ch 1457 (CS exit): fire HEAD_STOP (0x200) at f=0 -> turns off cleanly on release.
2. Chromastone R2+Circle (549D5666) Crystal Gatling:
   - atk_cs.ddf: flags=0x00041E3C, turn=18.85 (same target-snap setup as AmpFibian R2+Circle;
     paired with slot_freeze.h so launched crystals fly straight without rotating with the character).
"""
from pathlib import Path
import hashlib, struct, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records

CIRCLE = 0x549D5666
TRIANGLE = 0x239A66F0
LASER_SOUND = 0x373EBDA0  # crc32("chrmstone_laserbeam")
AF_CIRCLE_FLAGS = 0x00041E3C
AF_CIRCLE_TURN = 18.84955596923828
BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_atk_cs(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_cs.ddf format")
    out = bytearray(raw)
    tri_n = cir_n = 0
    for off in range(4, len(raw), 224):
        slot = struct.unpack_from(">I", raw, off + 160)[0]
        if slot == TRIANGLE:
            struct.pack_into(">I", out, off + 152, LASER_SOUND)
            tri_n += 1
        elif slot == CIRCLE:
            struct.pack_into(">f", out, off + 64, AF_CIRCLE_TURN)
            struct.pack_into(">I", out, off + 100, AF_CIRCLE_FLAGS)
            cir_n += 1
    if tri_n != 3 or cir_n != 3:
        raise ValueError(f"Expected 3 Tri and 3 Circle rows, got {tri_n}, {cir_n}")
    return bytes(out)


def _f32_u32(val: float) -> int:
    return struct.unpack(">I", struct.pack(">f", val))[0]


def patch_g_cs_flags(raw: bytes) -> bytes:
    sec9 = entries(raw)[9]
    sec_off = raw.index(sec9)
    ch = channel_records(sec9)
    out = bytearray(raw)

    updates = {
        # CS intro (1 frame): start laser at frame 10 (1600.0 = 0.33s)
        1691: [(1600.0, 0x00001000)],
        # CS loop (2 frames): keep laser ON at start, NEVER send HEAD_STOP (0x200) while looping
        2202: [(0.0, 0x00001000), (8800.0, 0x00000000)],
        # CS exit (1 frame): stop laser immediately at frame 0 on button release
        1457: [(0.0, 0x00000200)],
    }

    for idx, spec in updates.items():
        old_rec = ch[idx]
        rec_off = sec9.index(old_rec)
        frames = m.flag_frames(old_rec)
        if len(frames) != len(spec):
            raise ValueError(f"Channel {idx}: expected {len(spec)} frames, got {len(frames)}")
        for fr, (t_val, mask_val) in zip(frames, spec):
            fr[0] = _f32_u32(t_val)
            fr[4] = mask_val
        new_rec = m.flag_channel(frames)
        if len(new_rec) != len(old_rec):
            raise ValueError(f"Channel {idx} size changed: {len(old_rec)} -> {len(new_rec)}")
        out[sec_off + rec_off : sec_off + rec_off + len(new_rec)] = new_rec
    return bytes(out)


if __name__ == "__main__":
    r = BUILD / "heading-test-05/data"
    if (r / "running.lock").exists():
        raise ValueError("Game is running; close it before patching.")
    for src, dst, fn in [
        (r / "vilgax/chromastone/atk_cs.ddf", r / "game/global/scripts/atk_cs.ddf", patch_atk_cs),
        (r / "vilgax/chromastone/g_cs.xbx", r / "game/global/g_cs.xbx", patch_g_cs_flags),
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
