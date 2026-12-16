"""Patch 10:
- Revert FSB4 sample 12 mode back to 0x01100020 (valid XMA2) and FEV1 oneshot back to 0x08.
- Point FEV1 'four_concussion_clap.wav' (chrmstone_laserbeam) to FSB4 sample 10
  (chrom_block_shield_loop.wav, 3727 ms pure Chromastone energy hum with NO opening voice).
"""
from pathlib import Path
import hashlib, struct, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries

BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_g_cs_audio_v10(raw: bytes) -> bytes:
    sec24 = entries(raw)[24]
    sec_off = raw.index(sec24)
    out = bytearray(raw)

    rows = m.vaps_rows(sec24)
    fev_row = next(r for _, _, r in rows if r[32:36] == b"FEV1")
    fsb_row = next(r for _, _, r in rows if r[32:36] == b"FSB4")

    # 1. FEV1: restore oneshot = 0x08 and point four_concussion_clap.wav -> sample 10 (3727 ms)
    fev_off = sec_off + sec24.index(fev_row) + 32
    fev = fev_row[32:]
    ev_pos = fev.index(b"four_concussion_clap\0")
    struct.pack_into("<I", out, fev_off + ev_pos + 0x4F, 0x08)

    wav_needle = b"wavs/fourarms/four_concussion_clap.wav\0" + struct.pack("<I", 8) + b"chrmstn\0"
    wpos = fev.index(wav_needle) + len(wav_needle)
    old_s, old_ms = struct.unpack_from("<II", fev, wpos)
    struct.pack_into("<II", out, fev_off + wpos, 10, 3727)
    print(f"FEV1 chrmstone_laserbeam: sample {old_s} ({old_ms}ms) -> sample 10 (3727ms, chrom_block_shield_loop.wav)")

    # 2. FSB4: restore sample 12 mode to 0x01100020
    fsb_off = sec_off + sec24.index(fsb_row) + 32
    fsb = fsb_row[32:]
    count, _ = struct.unpack_from("<II", fsb, 4)
    cursor = 48
    for idx in range(count):
        sz, = struct.unpack_from("<H", fsb, cursor)
        if idx == 12:
            old_mode, = struct.unpack_from("<I", fsb, cursor + 48)
            new_mode = old_mode & ~0x00000002
            struct.pack_into("<I", out, fsb_off + cursor + 48, new_mode)
            print(f"FSB4 sample 12 mode: 0x{old_mode:08X} -> 0x{new_mode:08X}")
            break
        cursor += sz

    return bytes(out)


if __name__ == "__main__":
    r = BUILD / "heading-test-05/data"
    if (r / "running.lock").exists():
        raise ValueError("Game is running; close it before patching.")
    src = r / "vilgax/chromastone/g_cs.xbx"
    dst = r / "game/global/g_cs.xbx"
    raw = src.read_bytes()
    if raw != dst.read_bytes():
        raise ValueError("Mismatch between vilgax and global g_cs.xbx")
    out = patch_g_cs_audio_v10(raw)
    for f in (src, dst):
        f.write_bytes(out)
        if f.read_bytes() != out:
            raise IOError(f)
        print(f.relative_to(r), hashlib.sha256(out).hexdigest()[:12])
