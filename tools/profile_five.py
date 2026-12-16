"""Isolated profile 05:
- Goop R2+Square (atk_gp.ddf): travel 3.0 -> 5.0 (keeps flags 0x41E30, turn 0.0)
- Chromastone R2+Square (atk_cs.ddf): travel 3.2 -> 4.2, turn 3.0 -> 0.0, flags 0x41EB4 -> 0x41E30
  (blocks player stick/target movement during animation, preserving only forward advance)
"""
from pathlib import Path
import struct, hashlib

SQUARE = 0xBA93374A
LOCKED_FLAGS = 0x00041E30
BUILD = Path(__file__).resolve().parents[1] / "build"


def patch_goop(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_gp.ddf format")
    out = bytearray(raw)
    count = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] == SQUARE:
            struct.pack_into(">f", out, off + 52, 5.0)
            struct.pack_into(">f", out, off + 64, 0.0)
            struct.pack_into(">I", out, off + 100, LOCKED_FLAGS)
            count += 1
    if count != 3:
        raise ValueError(f"Expected 3 Goop square rows, found {count}")
    return bytes(out)


def patch_chromastone(raw: bytes) -> bytes:
    if len(raw) != 6500 or raw[:4] != bytes.fromhex("1badbabe"):
        raise ValueError("Unexpected atk_cs.ddf format")
    out = bytearray(raw)
    count = 0
    for off in range(4, len(raw), 224):
        if struct.unpack_from(">I", raw, off + 160)[0] == SQUARE:
            struct.pack_into(">f", out, off + 52, 4.2)
            struct.pack_into(">f", out, off + 64, 0.0)
            struct.pack_into(">I", out, off + 100, LOCKED_FLAGS)
            count += 1
    if count != 3:
        raise ValueError(f"Expected 3 Chromastone square rows, found {count}")
    return bytes(out)


if __name__ == "__main__":
    r = BUILD / "heading-test-05/data"
    g = r / "game/global/scripts"
    if (r / "running.lock").exists():
        raise ValueError("Already launched")
    for name, fname, fn in [
        ("goop", "atk_gp.ddf", patch_goop),
        ("chromastone", "atk_cs.ddf", patch_chromastone),
    ]:
        src = r / "vilgax" / name / fname
        dst = g / fname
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
