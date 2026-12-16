"""Patch 09: Enable native FMOD loop on chrom_laserbeam.wav (sample 12 in g_cs.xbx section 24).
- FSB4 sample 12 already carries Vilgax Attacks' authored loop points:
    loop_start = 21852 (0.991s, right after the opening voice/callout)
    loop_end   = 65243 (2.959s, right before the power-down tail)
  Setting FSOUND_LOOP_NORMAL (0x02) on sample 12's mode (0x01100020 -> 0x01100022)
  makes FMOD play the voice ONCE (0.00-0.99s) and seamlessly loop only the laser hum
  (0.991-2.959s) forever until StopSound() is called on button release.
- FEV1 event 'four_concussion_clap' (id=2 -> chrmstone_laserbeam): clear oneshot flag
  (0x08 -> 0x00) so the event stays alive while looping (matching NRG's beam loop event).
"""
from pathlib import Path
import hashlib, struct, sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_vilgax_import as m
from merge_alien_streams import entries

BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_g_cs_audio(raw: bytes) -> bytes:
    sec24 = entries(raw)[24]
    sec_off = raw.index(sec24)
    out = bytearray(raw)

    rows = m.vaps_rows(sec24)
    fev_row = next(r for _, _, r in rows if r[32:36] == b"FEV1")
    fsb_row = next(r for _, _, r in rows if r[32:36] == b"FSB4")

    # 1. FEV1: clear oneshot flag (0x08 -> 0x00) on four_concussion_clap event
    fev_off = sec_off + sec24.index(fev_row) + 32
    fev = fev_row[32:]
    ev_pos = fev.index(b"four_concussion_clap\0")
    oneshot_off = ev_pos + 0x4F  # 0x0C46 + 0x4F = 0x0C95
    oneshot_val, = struct.unpack_from("<I", fev, oneshot_off)
    if oneshot_val not in (0x08, 0x00):
        raise ValueError(f"Unexpected FEV1 oneshot field at 0x{oneshot_off:X}: 0x{oneshot_val:08X}")
    struct.pack_into("<I", out, fev_off + oneshot_off, 0x00)

    # 2. FSB4: enable FSOUND_LOOP_NORMAL (0x02) on sample 12 (chrom_laserbeam.wav)
    fsb_off = sec_off + sec24.index(fsb_row) + 32
    fsb = fsb_row[32:]
    count, _ = struct.unpack_from("<II", fsb, 4)
    cursor = 48
    found = False
    for idx in range(count):
        sz, = struct.unpack_from("<H", fsb, cursor)
        name = fsb[cursor + 2 : cursor + 32].split(b"\0")[0].decode("latin1")
        if idx == 12 and name == "chrom_laserbeam.wav":
            ls, le, mode = struct.unpack_from("<3I", fsb, cursor + 40)
            if (ls, le) != (21852, 65243):
                raise ValueError(f"Unexpected chrom_laserbeam loop points: {(ls, le)}")
            new_mode = mode | 0x00000002  # FSOUND_LOOP_NORMAL
            struct.pack_into("<I", out, fsb_off + cursor + 48, new_mode)
            found = True
            print(f"FSB4 sample 12 ({name}): loop=({ls},{le}) mode 0x{mode:08X} -> 0x{new_mode:08X}")
            break
        cursor += sz
    if not found:
        raise ValueError("chrom_laserbeam.wav not found at FSB4 sample 12")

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
    out = patch_g_cs_audio(raw)
    for f in (src, dst):
        f.write_bytes(out)
        if f.read_bytes() != out:
            raise IOError(f)
        print(f.relative_to(r), hashlib.sha256(out).hexdigest()[:12])
