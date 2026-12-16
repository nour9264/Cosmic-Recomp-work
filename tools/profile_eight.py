"""Patch 08:
- atk_cs.ddf (239A66F0): clear one-shot rec+152 sound CRC (now driven seamlessly by cs_laser_sync.h).
- g_cs.xbx section 9 ch 1457 (CS exit): set HEAD_STOP (0x200) at t=1.0 (frame 0.006) so prev_t < 1.0 <= curr_t always fires on frame 1.
"""
from pathlib import Path
import hashlib, struct, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries, channel_records

TRIANGLE = 0x239A66F0
BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_atk_cs(raw: bytes) -> bytes:
    out = bytearray(raw)
    n = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] == TRIANGLE:
            struct.pack_into(">I", out, off + 152, 0)
            n += 1
    if n != 3:
        raise ValueError(f"Expected 3 Triangle rows, got {n}")
    return bytes(out)


def patch_g_cs(raw: bytes) -> bytes:
    sec9 = entries(raw)[9]
    sec_off = raw.index(sec9)
    ch = channel_records(sec9)
    old_rec = ch[1457]
    rec_off = sec9.index(old_rec)
    frames = m.flag_frames(old_rec)
    frames[0][0] = struct.unpack(">I", struct.pack(">f", 1.0))[0]
    frames[0][4] = 0x00000200
    new_rec = m.flag_channel(frames)
    if len(new_rec) != len(old_rec):
        raise ValueError("Channel 1457 size changed")
    out = bytearray(raw)
    out[sec_off + rec_off : sec_off + rec_off + len(new_rec)] = new_rec
    return bytes(out)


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
            f.write_bytes(out)
            if f.read_bytes() != out:
                raise IOError(f)
            print(f.relative_to(r), hashlib.sha256(out).hexdigest()[:12])
