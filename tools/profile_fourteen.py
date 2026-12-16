"""Profile 14: Combat fine-tooth comb across AF aliens (CB, CS, GP, JR) + Ultimate Cannonbolt (UCB).

Idempotent, pure byte transforms for:
1. atk_*.ddf melee combo/counter/finisher/ground-hit reactions & R2 special hygiene:
   - Ordinary light punches ([8, 10, 15, 16, 18, 20]): clear premature knockdown on CB too so
     light combos chain cleanly and build the hit counter like retail WH/BC/AF.
   - Combo finishers ([1, 5, 7, 9, 25, 27]): restore retail knockback/finisher modifiers
     (FF285EB8=1.0, ACA8A0D1=4.0; ACA8A0D1=3.0 on [7]) wiped by fix_vilgax_punch_reactions.py
     on CS, GP, JR, UCB.
   - Counter-attacks ([17, 19]): restore retail counter impact & 2s stun
     (w23=0x1CFF903B, ACA8A0D1=5.0, DD99F1DD=2.0), set retail counter flag 0x00008134 on [19],
     and tune counter damage (0.60 normal, 0.84 UCB).
   - Ground attacks ([22, 28]): restore retail ground-hit reaction
     (w23=0xA7FF8368, EAA0C118=1.0) on CS, GP, JR, UCB.
   - R2 specials:
     * UCB: clear duplicate melee weapon slots (ws=8 -> 0) on R2+Sq and R2+Tri (native sec[14]
       hitboxes already handle all hits), lock diagonal-slide bits on R2+Sq (0x00041EB0) and
       R2+X (0x00041E30).
     * GP: clear melee weapon slots (ws=8 -> 0) on R2+Tri (now a native homing projectile).
     * JR: clear duplicate foot slots (ws=8 -> 4) on R2+Sq and R2+Tri, remove Four Arms
       ACA8A0D1=5.0 IK modifier on R2+Sq / R2+Cir / R2+Tri, lock diagonal-slide bit on
       R2+Tri (0x00041EB0).
2. xbx.ddf / vilgax/*/xbx-records.bin:
   - Replace +0x124 (counter_01 parry/deflect slot, erroneously set to gethit_01) with each
     alien's own already-streamed block_01 clip across CB, UCB, CS, GP, JR.
"""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from merge_alien_streams import entries
import prepare_vilgax_import as m

ATTACK_STRUCT = struct.Struct(">56I")

# Special hitbox nodes in g_jr.xbx / g_cs.xbx that had 0x961699B1 without 0x293C8E8B
# (so sub_82140398 left r27=0 on atk=0 effect hits and skipped sub_821311F8 hit counting).
MISSING_HIT_DMG_PROPS = {
    "jr": (0x06735368, 0x9F7A02D2),
    "cs": (0x2679FF3D, 0x31B9464E, 0x3F62CE7C, 0xB1AB26B5, 0xF49A74A1),
}

LIGHT_PUNCH_ROWS = (8, 10, 15, 16, 18, 20)
FINISHER_ROWS = (1, 5, 9, 25, 27)
FINISHER_LIGHT_ROW = 7
COUNTER_ROWS = (17, 19)
GROUND_ROWS = (22, 28)

R2_SQ = 0xBA93374A
R2_CIR = 0x549D5666
R2_TRI = 0x239A66F0
R2_X = 0xCAF9C3C5

DMG_BASE = 0x4C6B3FE3
DMG_ALT = 0xFF285EB8
KNOCKDOWN = 0xACA8A0D1
COUNTER_STUN = 0xDD99F1DD
GROUND_HIT = 0xEAA0C118

COUNTER_W23 = 0x1CFF903B
GROUND_W23 = 0xA7FF8368

# Validated clip keys from g_*.xbx (already streamed in all 8 level streams l_*/a_*_s.xbx)
PERSON_COUNTER_PARRY = {
    "cannonbolt": (0x4DD52188, 0xA0E00EFD),          # gethit_01 -> block_01
    "ultimatecannonbolt": (0x4DD52188, 0xA0E00EFD),  # gethit_01 -> block_01
    "chromastone": (0xA040B75C, 0x8DF5FA7D),         # gethit_01 -> block_01
    "goop": (0x385D6904, 0x420B1E3F),                # gethit_01 -> block_01
    "jetray": (0xC292A5DD, 0x82FAA421),              # gethit_01 -> block_01
}

# Upgraded native parry clips introduced by profile_fifteen.py (preserved if already applied)
PERSON_COUNTER_PARRY_UPGRADED = {
    "cannonbolt": 0x5ACDFA54,          # cosmic_counter_01_cb
    "ultimatecannonbolt": 0x5ACDFA54,  # cosmic_counter_01_cb
    "chromastone": 0x307DDAA6,         # cosmic_counter_01_cs
    "goop": 0xCD184E18,                # cosmic_counter_01_gp
    "jetray": 0x96B85179,              # cosmic_counter_01_jr
}


def _fword(val: float) -> int:
    return struct.unpack(">I", struct.pack(">f", val))[0]


def _set_mods(row: list[int], mods: list[tuple[int, float]]) -> None:
    if len(mods) > 5:
        raise ValueError("Too many modifiers")
    row[45] = len(mods)
    for i in range(5):
        if i < len(mods):
            row[46 + i * 2] = mods[i][0]
            row[47 + i * 2] = _fword(mods[i][1])
        else:
            row[46 + i * 2] = 0
            row[47 + i * 2] = 0


def tune_attacks(code: str, blob: bytes) -> bytes:
    """Apply combat fine-tooth comb to atk_<code>.ddf (idempotent)."""
    if (len(blob) - 4) % 224 != 0:
        raise ValueError(f"Invalid attack table size for {code}: {len(blob)}")
    cnt = (len(blob) - 4) // 224
    if cnt != 29:
        raise ValueError(f"Expected 29 rows for {code}, got {cnt}")
    out = bytearray(blob)
    is_ucb = code == "ucb"
    counter_dmg = _fword(0.84 if is_ucb else 0.60)

    for i in range(cnt):
        off = 4 + i * 224
        row = list(ATTACK_STRUCT.unpack_from(blob, off))
        slot = row[40]

        if i in LIGHT_PUNCH_ROWS:
            # Ordinary light punches: clean stagger so combo hits chain without premature knockdown.
            row[23] = 0
            _set_mods(row, [])
        elif i in FINISHER_ROWS:
            # Combo finishers: retail knockback & hit-alt modifier.
            _set_mods(row, [(DMG_ALT, 1.0), (KNOCKDOWN, 4.0)])
        elif i == FINISHER_LIGHT_ROW:
            _set_mods(row, [(KNOCKDOWN, 3.0)])
        elif i in COUNTER_ROWS:
            # Counter-attacks: retail heavy knockback + 2.0s stun + impact + counter flag.
            row[15] = counter_dmg
            row[23] = COUNTER_W23
            if i == 19:
                row[25] = 0x00008134
            _set_mods(row, [(KNOCKDOWN, 5.0), (COUNTER_STUN, 2.0)])
        elif i in GROUND_ROWS:
            # Ground attacks: retail downed-enemy hit reaction.
            row[23] = GROUND_W23
            _set_mods(row, [(GROUND_HIT, 1.0)])

        # R2 special hygiene per alien
        if code == "ucb":
            if slot == R2_SQ:
                # Native 3-pulse bounce collider (0xA8D502DF) handles all hits; drop melee slots & diagonal bit.
                for k in range(26, 35):
                    row[k] = 0
                row[25] = 0x00041EB0
            elif slot == R2_TRI:
                # Native rock corridor collider (0x8D119873) handles all hits; drop melee slots.
                for k in range(26, 35):
                    row[k] = 0
            elif slot == R2_X:
                # Lock diagonal-slide bits on spin cycle (matches normal CB burnout_run_01).
                row[25] = 0x00041E30
        elif code == "gp":
            if slot == R2_TRI:
                # Goopershot is a native homing projectile entity; drop leftover melee slots.
                for k in range(26, 35):
                    row[k] = 0
        elif code == "jr":
            if slot == R2_SQ:
                # Drop duplicate foot slots (+120..+136 = w30..w33) and Four Arms IK modifier.
                for k in range(30, 35):
                    row[k] = 0
                _set_mods(row, [(DMG_BASE, 1.0), (DMG_ALT, 1.0)])
            elif slot == R2_CIR:
                _set_mods(row, [(DMG_BASE, 1.0), (DMG_ALT, 1.0)])
            elif slot == R2_TRI:
                for k in range(30, 35):
                    row[k] = 0
                row[25] = 0x00041EB0
                _set_mods(row, [(DMG_BASE, 1.0), (DMG_ALT, 1.0)])

        ATTACK_STRUCT.pack_into(out, off, *row)
    return bytes(out)


def tune_person_record(alien: str, record: bytes) -> bytes:
    """Fix person record combat fields (idempotent):
    - All 5 aliens: replace +0x124 (counter_01 parry slot) from gethit_01 to block_01.
    - Jetray: clear +0x120 (Big Chill intangible phase-block flag) so Triangle uses standard
      block while preserving double-jump (+0x44) and glide (+0x7C, +0x10C, +0x110, +0x118).
    """
    if alien not in PERSON_COUNTER_PARRY:
        raise ValueError(f"Unknown alien: {alien}")
    if len(record) != 1708:
        raise ValueError(f"Unexpected person record size for {alien}: {len(record)}")
    old_clip, new_clip = PERSON_COUNTER_PARRY[alien]
    out = bytearray(record)
    pos = 24 + 0x124
    cur = struct.unpack_from(">I", out, pos)[0]
    if cur == old_clip:
        struct.pack_into(">I", out, pos, new_clip)
    elif cur not in (new_clip, PERSON_COUNTER_PARRY_UPGRADED[alien]):
        raise ValueError(f"Unexpected +0x124 clip for {alien}: 0x{cur:08X}")
    if alien == "jetray":
        # Clear all four Big Chill defense/dodge-freeze fields copied by GLIDE_FIELDS:
        #   +0x10C: dodge-freeze duration (2.0 -> 0.0)
        #   +0x110: dodge-freeze energy cost (0.3 -> 0.0)
        #   +0x118: ghost-block transparency alpha (0.5 -> 1.0)
        #   +0x120: intangible phase-block flag (1 -> 0)
        # Double-jump (+0x44=5.8) and glide speed (+0x7C=7.0, matched by glide_abilities.h) stay intact.
        for off, allowed, target in (
            (0x10C, (0x40000000, 0x00000000), 0x00000000),
            (0x110, (0x3E99999A, 0x00000000), 0x00000000),
            (0x118, (0x3F000000, 0x3F800000), 0x3F800000),
            (0x120, (0x00000001, 0x00000000), 0x00000000),
        ):
            cur_v = struct.unpack_from(">I", out, 24 + off)[0]
            if cur_v not in allowed:
                raise ValueError(f"Unexpected +0x{off:03X} for jetray: 0x{cur_v:08X}")
            struct.pack_into(">I", out, 24 + off, target)
    return bytes(out)


def tune_hit_counter_xbx(code: str, raw: bytes) -> bytes:
    """Ensure every special 0x961699B1 hitbox node carries 0x293C8E8B (0x4C6B3FE3=1.0)
    so sub_82140398 sets r27=1 and counts non-melee hits on the HUD combo counter (idempotent).
    """
    target_nodes = MISSING_HIT_DMG_PROPS.get(code)
    if not target_nodes:
        return raw
    secs = entries(raw)
    nodes = m.table(secs[14])
    # Clone exact native 0x293C8E8B property group from the character's own hand hitbox (0x533D1ABF).
    _, hand_blocks = m.node_parts(nodes[0x533D1ABF])
    hand_props_block = next(b for b in hand_blocks if b[0] == 14)
    groups = []
    for a, t, v in m.property_entries(hand_props_block):
        if t == 0x1000C:
            groups.append([])
        groups[-1].append((a, t, v))
    dmg_group = next(g for g in groups if g[0][2] == [0x293C8E8B])

    revised = {}
    for nk in target_nodes:
        if nk not in nodes:
            raise ValueError(f"Missing expected node 0x{nk:08X} in g_{code}.xbx")
        h, blocks = m.node_parts(nodes[nk])
        already = False
        for b in blocks:
            if b[0] == 14:
                for a, t, v in m.property_entries(b):
                    if t == 0x1000C and v == [0x293C8E8B]:
                        already = True
                        break
        if already:
            continue
        new_blocks = []
        appended = False
        for b in blocks:
            if b[0] == 14 and not appended:
                new_blocks.append(m.node_properties(m.property_entries(b) + dmg_group))
                appended = True
            else:
                new_blocks.append(b)
        if not appended:
            new_blocks.append(m.node_properties(dmg_group))
        revised[nk] = m.node_record(h, new_blocks)

    if not revised:
        return raw
    secs[14] = m.build_vaps(
        14,
        struct.unpack_from(">H", secs[14], 12)[0],
        [(k, flg, revised.get(k, v)) for k, flg, v in m.vaps_rows(secs[14])],
    )
    return m.package(raw, secs, payload_order=sorted(secs))


def apply_stage(stage_data: Path) -> None:
    if (stage_data / "running.lock").exists():
        raise ValueError("Game appears to be running (running.lock present)")

    # 1. Patch atk_*.ddf (both vilgax/<alien>/ and game/global/scripts/)
    alien_codes = (
        ("cannonbolt", "cb"),
        ("ultimatecannonbolt", "ucb"),
        ("chromastone", "cs"),
        ("goop", "gp"),
        ("jetray", "jr"),
    )
    for alien, code in alien_codes:
        v_path = stage_data / "vilgax" / alien / f"atk_{code}.ddf"
        g_path = stage_data / "game" / "global" / "scripts" / f"atk_{code}.ddf"
        raw = v_path.read_bytes()
        if g_path.read_bytes() != raw:
            raise ValueError(f"Live atk_{code}.ddf differs from vilgax/{alien} copy")
        new = tune_attacks(code, raw)
        for p in (v_path, g_path):
            if p.stat().st_nlink != 1:
                raise ValueError(f"Hardlinked file refused: {p}")
            p.write_bytes(new)
            if p.read_bytes() != new:
                raise IOError(f"Verify failed: {p}")
        print(f"atk_{code}.ddf  {hashlib.sha256(raw).hexdigest()[:12]} -> {hashlib.sha256(new).hexdigest()[:12]}")

    # 2. Patch xbx-records.bin and xbx.ddf (+0x124 counter_01 parry stance)
    xbx_path = stage_data / "game" / "global" / "scripts" / "xbx.ddf"
    if xbx_path.stat().st_nlink != 1:
        raise ValueError(f"Hardlinked file refused: {xbx_path}")
    xbx_blob = xbx_path.read_bytes()
    xbx_orig_hash = hashlib.sha256(xbx_blob).hexdigest()[:12]
    for alien, _ in alien_codes:
        pr_path = stage_data / "vilgax" / alien / "xbx-records.bin"
        if pr_path.stat().st_nlink != 1:
            raise ValueError(f"Hardlinked file refused: {pr_path}")
        old_rec = pr_path.read_bytes()
        if xbx_blob.count(old_rec) != 1:
            raise ValueError(f"xbx.ddf record count != 1 for {alien}")
        new_rec = tune_person_record(alien, old_rec)
        if new_rec != old_rec:
            xbx_blob = xbx_blob.replace(old_rec, new_rec, 1)
            pr_path.write_bytes(new_rec)
            if pr_path.read_bytes() != new_rec:
                raise IOError(f"Verify failed: {pr_path}")
        print(f"xbx-rec/{alien:18s} {hashlib.sha256(old_rec).hexdigest()[:12]} -> {hashlib.sha256(new_rec).hexdigest()[:12]}")
    xbx_path.write_bytes(xbx_blob)
    if xbx_path.read_bytes() != xbx_blob:
        raise IOError(f"Verify failed: {xbx_path}")
    print(f"xbx.ddf         {xbx_orig_hash} -> {hashlib.sha256(xbx_blob).hexdigest()[:12]}")

    # 3. Patch g_jr.xbx and g_cs.xbx sec[14] special hitboxes to carry 0x293C8E8B (0x4C6B3FE3=1.0)
    for alien, code in (("jetray", "jr"), ("chromastone", "cs")):
        v_path = stage_data / "vilgax" / alien / f"g_{code}.xbx"
        g_path = stage_data / "game" / "global" / f"g_{code}.xbx"
        raw = v_path.read_bytes()
        if g_path.read_bytes() != raw:
            raise ValueError(f"Live g_{code}.xbx differs from vilgax/{alien} copy")
        new = tune_hit_counter_xbx(code, raw)
        for p in (v_path, g_path):
            if p.stat().st_nlink != 1:
                raise ValueError(f"Hardlinked file refused: {p}")
            if new != raw:
                p.write_bytes(new)
                if p.read_bytes() != new:
                    raise IOError(f"Verify failed: {p}")
        print(f"g_{code}.xbx      {hashlib.sha256(raw).hexdigest()[:12]} -> {hashlib.sha256(new).hexdigest()[:12]}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: py -3.14 -B tools/profile_fourteen.py <stage/data>")
    apply_stage(Path(sys.argv[1]))
