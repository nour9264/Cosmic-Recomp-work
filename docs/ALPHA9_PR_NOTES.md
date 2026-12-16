# Cosmic Recomp Alpha 9 — local changes and upstream review notes

**Engineering snapshot, not release notes.** Local work based on `0be2d39864c21f1525b6525fe4def1cdebb9e537`, branch `fix/issue-14-uhm-rome-crash`. The base commit does **not** contain all the changes below. The working tree also contains untracked tools and headers. No installer, CI or upstream acceptance is implied.

**Update for reviewers:** The notes below describe the earlier investigation, not the final state of every test. Profiles 13-15 subsequently introduced hold-to-spin, combat reaction and deflect experiments. The launcher also changes HUD and combo XP eligibility. The current PR description supersedes the historical test results below; in particular the profile 11 and hit-audit inputs no longer match. These local profiles are not an automatic installation pipeline.

## Resumo para consulta (PT-BR)

- **Roma:** a transformação em Enormossauro Supremo passou no ponto que antes provocava dois crashes. O desvio evita usar um modelo nulo; não explica por que o recurso faltou.
- **Desempenho:** a contagem de ciclos da auditoria de memória virou opcional. No mesmo cenário, o jogador relatou 60 FPS. Não é uma garantia para outras fases ou máquinas.
- **Caminhada:** o motor lia o identificador de estado antes da chave do clipe. Faltava o estado 5 e havia dois estados 0. A correção funcionou em jogo no Bala de Canhão. Os registros do Cromático, Gosma e Arraia-a-Jato também estão corrigidos na cópia inspecionada; falta confirmar visualmente os três e as interações.
- **Anfíbio:** os quatro especiais voltaram numa cópia de teste. A recuperação não corrige o gravador do save e não deve rodar automaticamente.
- **Cromático:** o crash reportado foi no **R2 + Círculo** ao testar projéteis como entidades, não no Quadrado. O jogador informou que foi resolvido. Registrar a revisão exata e repetir esse cenário antes de publicar uma correção definitiva.
- **Antes da PR:** separar correções, ajustes de jogabilidade e experimentos. Não enviar a pasta de testes, arquivos do jogo, saves, logs brutos ou código gerado. Ver [validação](#validation-and-known-test-failures) e [proposta de PRs](#suggested-upstream-slices).

## Evidence and scope

This work used the Windows PC recompilation with the full upgrades profile, API 7, imported forms, Ultimate forms, Four Arms, Hero Time, Discord Presence and Ultimate Voices. These are **existing project features**, not additions claimed here. Tests with a minimal launcher are not equivalent. For upstream build instructions see [BUILD_ALPHA9](BUILD_ALPHA9.md) and [bundled assets](BUNDLED_ASSETS.md).

| Area | Strongest evidence | Not established |
| --- | --- | --- |
| Rome null model | Reproduced guest fault, guard tests, successful repeat at the same location | Reason the resource was absent; all transformation paths |
| Memory audit | Controlled cost measurement and player report | Matched post-change game capture across levels |
| Normal Cannonbolt walk | Player confirmation and before/after sampler traces | All interactions, Ultimate variants, clean installer |
| Other three imported walks | Installed role bytes and level-stream comparison | Visual confirmation for each form after integration |
| AmpFibian | Specials worked on a separate recovered profile | Save/reload durability or China puzzles |
| Effects, movement and projectiles | Local tools, file inspection and selected tests | Uniform gameplay approval and projectile lifetime safety |

## 1. Rome: Ultimate Humungousaur transformation

**Reproduce:** in Rome, transform into Ultimate Humungousaur at the previously failing location. Two local failures had a guest read at `0x00000008`, `r3 = 0`, `r4 = F6E0FED2` and return address `0x821DF6A0`. See [issue #14, sanitized report](https://github.com/nour9264/Cosmic-Recomp-work/issues/14#issuecomment-7673369738).

**Change:** `tools/apply_model_lookup_guard.py` handles a null result from `sub_821C8178` in `sub_821DF390`. Without the guard, setup can pass the null through `sub_821DC890` to `sub_82242CB8`, which reads at offset 8. Reuse the existing missing-entry branch `loc_821DF81C`. Do not create a dummy model, suppress unrelated faults or edit generated units as the source of truth. `tools/apply_game_integration.py` installs the guard after code generation.

**Checks:** `tools/test_model_lookup_guard.py` covers the intended branch, a second application and rejection of an unknown body without editing it. The player completed the same transformation on the patched build. Retest ordinary models, repeat transformations, leave/re-enter the level and test a clean prepared installation. Keep this separate from the projectile write fault below.

## 2. Performance: opt-in shared-memory cycle accounting

In the Rome camera test, facing a wall, turning toward a large scene and returning to the wall yielded about **59.5 / 29.9 / 58.7 FPS** and **518 / 1,098 / 536 draws per frame** before the change. These are samples from one Ryzen 7 2700 / Radeon RX 580 system. CPU/GPU timing categories can overlap; do not add them as independent costs.

`native-rex/src/shared_memory_audit.h` avoids repeated thread-cycle queries in the hot shared-memory request path by default. `BEN10_SHARED_MEMORY_CYCLES=1` opts back in; confirm the process actually receives the variable. The relevant GPU runtime must be rebuilt, not just the game executable. `tools/test_shared_audit_cost.cpp` measured median times of 744.078 ms and 25.7375 ms per 100,000 isolated requests in the local comparison. This is **not** a game speedup ratio. The player subsequently reported a steady 60 FPS at the problem location. Repeat the same camera path, resolution and diagnostic settings with matched frame-cadence captures before making a general claim.

## 3. Imported forms: why slow movement could freeze

**Reproduce:** use a controller on flat ground. Transform and wait, tilt the stick slightly, run, then reduce directly to walking speed. Repeat after fully releasing the stick. The first attempt could differ from later ones; the visible symptom ranged from moving arms with stationary legs to an entirely static body sliding over the floor.

### Findings, in order

1. `tools/measure_cb_motion.py` measured 19 normal/Ultimate clip segments. Normal `run_in_01` and `run_out_01` each span 5/30 s; `run_01` spans one second per nominal revolution. `burnout_run_01` spans 0.2 s per revolution. These are clip intervals, not controller lock times or world speeds.
2. `tools/cb_walk_check.py` reconstructed alternating foot motion in `walk_01`. Early experiments adjusted playback, removed a duplicate root binding, aligned the walk cycle with idle and changed the mapping signature at clip offset 84 to match the ordered 45-bone layout. The rolling cycle uses a different 28-bone layout. These changes **did not by themselves fix dispatch**. Do not assume they are all required upstream.
3. The reversible `tools/cb_walk_probe.py` substituted the walk key for the two idle references. Walking in place worked on transformation, demonstrating that the clip could animate the body. This probe is not a fix and was reverted.
4. `tools/cb_walk_reentry.py` supplied a bounded `CBREENTRY` sampler. Before the role fix, the observed track produced 213 `cosmic_i` samples of span 160 and **zero** walk samples. Both short interaction stubs had no changing transform channels. The eight-byte name prefix alone cannot distinguish entry from exit. After the role fix a separate session recorded **64** walk samples and **zero** `cosmic_i` samples. The player confirmed normal Cannonbolt walking. Sessions differ in length and activity; these counts establish clip presence, not relative performance. The sampler filters layouts, not controller input or final rendered poses.

### Actual record boundaries and fallback

The native loader `sub_821DCFC8` reads a count at payload offset 0, then rows of 28 bytes. With the 24-byte record header included, row `i` begins at `28 + 28*i`. The role is the **first byte** of that row, the variant the next byte, and the big-endian clip key starts four bytes later. Iterate only the declared count. Treating the byte after one clip's parameters as its role pairs it with the next row instead.

The forward walking branch of `sub_821367B0` requests role **5**. `sub_821DCBA8` tries the selected variant, then the default variant, then role 0. `sub_821DCAA8` can select among duplicate matches. Each affected form lacked role 5 and registered both idle and a static interaction entry as role 0. This explains why the fallback could look different on successive attempts.

**Correction:** change only four role bytes per normal form. Assign the misplaced walk from 73 to 5 and the interaction entry/main/exit from 0/74/72 to 72/73/74 respectively. Keep role 0 unique, preserve idle 1, other walk variants, run 9, special attacks, and the clip keys. This matches stock sets `0x46A97FDA` and `0xA28F444B`. The playtest did not isolate the role fix on a pristine original bank; test that separately.

| Form | Walk key | Interaction entry / main / exit | Changed offsets within its record |
| --- | --- | --- | --- |
| Cannonbolt | `58EA0DCD` | `C14E9481` / `ACCF3BF9` / `5FE012F0` | 84, 1372, 1400, 1428 |
| Chromastone | `4FF10032` | `ABFEB473` / `C67F1B0B` / `35503202` | 84, 1288, 1316, 1344 |
| Goop | `0B80DB04` | `569B20CD` / `3B1A8FB5` / `C835A6BC` | 84, 1344, 1372, 1400 |
| Jetray | `4056687B` | `0D3B3FAC` / `60BA90D4` / `9395B9DD` | 84, 1484, 1512, 1540 |

`tools/cb_walk_roles.py` and `tools/af_walk_roles.py` are reversible, revision-pinned byte transforms. The second takes the already corrected Cannonbolt table as input. Keep each form's `player-records.bin` consistent with its unique record in `game/global/scripts/player.ddf`. Never restore an older whole table over unrelated edits. Current inspection confirmed the combined table and three form records match the second transform's outputs. An independent read-only comparison matched all 12 walk/interaction clips against `streamed_clip` in each of eight level banks, despite later changes to two container hashes.

**Upstream work:** fix the record interpretation at the producer in `tools/prepare_vilgax_import.py` and `tools/interact/install_interact_clips.py`; review consumers, tests and [the older interaction notes](INTERACT_ANIMATIONS.md) for the same shifted interpretation. The staged scripts are not a permanent importer fix. Test stock forms and Ultimate forms before changing shared code. A clean import, a repeated preparation and launcher regeneration must all retain the corrected roles.

## 4. Movement, effects and audio experiments

These are separate tuning changes, not prerequisites for dispatch. Buttons refer to PlayStation controls with R2 held. Configured travel is neither a measured distance nor the speed of clip playback. `tools/heading_lock.py`, the numbered `tools/profile_*.py` experiments and `tools/finish_drive.py` evolved across revisions; **do not run the series as an installation procedure**.

| Form / input | Intended change and evidence to check |
| --- | --- |
| Jetray — Square, Triangle, Circle, X | Restore Triangle's original movement, suppress forced Square travel, align Circle with body heading and keep X travel straight. Check rapid stick changes and the eye origin. Heading alignment is not an independent projectile. |
| Chromastone — Square | Tune Energy Outburst travel and a phase-specific acceleration envelope rather than speeding up the whole clip. The early 3.2 setting and late envelope were superseded: inspected travel is 4.2, with `finish_drive.py` using frames 37–64. The native payload starts 24 bytes into the disk row: disk travel +52 corresponds to payload +28, not +52. |
| Chromastone — Triangle | Hold-to-fire beam experiments, hand-relative beam origin, start/stop timing and sustained sound. `native-rex/src/orb_hands.h` and `cs_laser_sync.h` are review targets. Verify release, cancellation, repeated activation, transformation and sound cleanup. Intermediate audio experiments are alternatives, not cumulative requirements. |
| Goop — Square and X | Square travel increased to 5.0 in the inspected table. Profile 11 targets the Split Kick pelvis orientation, compensating child transforms, and permits steering during X. Check the planted pose and drift with neutral stick. |
| Cannonbolt — normal movement and specials | A small run adjustment; Circle deceleration near frames 17–19 and a landing cue; Triangle and Square steering without compulsory travel; six ground rings and corresponding contact centers intended to remain at their impacts; straight X and separate X/Square recovery drive. Test sounds by ear and collision against targets, not just by callback logs. |

`tools/apply_form_effects.py` is invoked by the game integration script. Review `native-rex/src/circle_heading.h`, `slot_freeze.h`, `cb_drive.h` and `cb_runtime.h` together with the corresponding data. `COSMIC_CIRCLE_FACING=1` and `COSMIC_CB_DRIVE=1` are local opt-ins, not proof of default release behavior. Verify clean code generation reproduces all intended hooks before proposing native changes.

### Projectile incident — separate from walking

Profile 12 explored independent homing entities for **Chromastone R2 + Circle** (Crystal Gatling) and **Goop R2 + Triangle** (Goopershot), distinct from Goop Circle. The tester identified **Chromastone Circle, not Square**, as the input at the crash. Nearby hand-effect log lines did not identify the move. The process exited with `0xC0000005`; the guest attempted a write to `0x00000004`, with `r3 = 0`, `LR = 0x82208B50`. Inspection of `sub_82208B20` is consistent with a null result followed by a store at offset 4. This does not establish which entity property or lifetime transition caused the null.

The tester reports the incident resolved. The exact resolving change and a controlled same-input regression result were not independently verified for this document. A later normal exit alone is not that test. Ask the integrator for the final diff; verify repeated shots with and without targets, interruption, transformation and level exit. Do not present the experimental entity conversion as a proven crash fix.

## 5. AmpFibian, VM safety and upgrade persistence

`native-rex/src/vm_member_page.h`, `vm_guard.h` and `tools/apply_vm_guard.py` add a narrow Windows page check for the ambiguous `0x3F000000` operand. It can be a float bit pattern or a valid guest address. Check the member page rather than rejecting the value unconditionally. The VM guard alone **did not restore the four specials**.

The observed 2,048-byte upgrade payload ended at the opening of form 7's table. Sixteen complete 120-byte rows, ten 12-byte scalar entries, one more 120-byte row and a four-byte terminator require 2,164 bytes. `tools/upgrade_tail.py` handles only that exact truncated layout. It omits one verified default imported row, reconstructs a default form-7 row and checks round-trip parsing. It rejects unfamiliar layouts and does not establish the lost row's historical values. This was tested on an isolated profile; the player confirmed all four specials. **Do not run it automatically or ship it as a save migration.** The next save may overflow again.

Outstanding: validate a durable serializer change with populated upgrades, save/quit/reload, multiple slots, and the China puzzles when available. The separate Upgrade Forms report (Rath and Four Arms locked, imported portraits missing despite unlocks) is not resolved by an observed level-6 roster permission. Do not promise a menu fix. Treat the intermittent launcher `clr.dll` fault separately from a game-process crash: check process identity, runtime activity and exit codes.

## Validation and known test failures

Run from the repository root with the project's Python environment. Some tests require private, version-specific local inputs; this is not a clean-checkout CI suite.

```text
py -3.14 -B tools/test_model_lookup_guard.py -v
py -3.14 -B tools/test_upgrade_tail.py -v
py -3.14 -B tools/test_gameplay_tweaks.py
py -3.14 -B tools/test_cb_walk_only.py -v
py -3.14 -B tools/test_finish_drive.py -v
py -3.14 -B tools/test_profile_eleven.py -v
py -3.14 -B tools/test_profile_twelve.py -v
```

The commands above passed during this review. `test_cb_profile.py`, `test_heading_two.py` and `test_heading_three.py` also passed. Static wiring checks are not gameplay tests. Earlier local checks included `test_vm_member_page.cpp`, `test_circle_heading.cpp` and `test_cb_drive.cpp`; no native build was performed for this documentation review.

**The combined checkout is not green.** These targeted reruns exposed version coupling:

| Test under `tools/` | Result on the inspected local inputs | Required follow-up |
| --- | --- | --- |
| `test_af_walk_roles.py` | Four tests passed; `test_streams` rejected `g_cs.xbx`. Chromastone and Goop bank hashes differ from the handoff pins. | Review the later bank diffs and approve explicit compatible revisions. The separate 12-key comparison does not replace whole-bank checks. |
| `test_cb_walk_roles.py` | Setup rejects the combined player table. | Use a fixture for the pre-AF pair and add a composed-patch test. |
| `test_cb_walk_probe.py`, `test_cb_walk_reentry.py` | Old player inputs no longer match; re-entry also assumes unpatched bank and trace inputs. | Isolate original, probed and corrected fixtures. Never roll back a live profile to satisfy a test. |
| `test_profile_four.py` | `test_live_offset` expects the superseded 3.2 travel constant. | Test the current envelope separately from historical profile 04. |

Do not remove hash guards to turn these failures green. Replace stage-bound tests with small synthetic fixtures for public CI. Keep private installed-data comparisons as optional integration tests. Ensure clean imports preserve unrelated records byte-for-byte and reject mixed revisions.

### Manual regression checklist

- [ ] Repeat the Rome transformation with the full profile and a clean prepared installation.
- [ ] Compare matched wall / open vista / wall captures with cycle accounting off and on.
- [ ] For each normal imported form: idle → slight stick → full run → slight stick without releasing → idle. Repeat through neutral, after a transformation, and after using an accessible lever or button. Watch for frozen limbs, sliding, abrupt recovery and unintended walking at rest.
- [ ] Confirm a real interaction plays entry, action and exit, then returns control. Check that ordinary running and special attacks are unchanged by a role-only patch.
- [ ] Check beam, projectile and recovery cases above independently. Keep the pre-fix and post-fix test sessions distinct.
- [ ] Use a disposable, backed-up profile for save tests. Verify progression before and after reloading, not just file length.

## Suggested upstream slices

1. **`fix: skip model setup after a null resource lookup in Rome`** — guard, minimal integration wiring, its tests and a sanitized reproduction. Reference #14 without asserting every related issue is closed.
2. **`fix: restore walk and interaction roles for imported normal forms`** — producer-level fix, corrected format documentation and independent lookup tests. Exclude the forced-idle probe, generated sampler changes and unrelated tuning. This is the best-supported gameplay finding.
3. **`perf: make shared-memory thread-cycle sampling opt-in`** — include the benchmark method, diagnostic trade-off and matched captures when available.
4. Review VM safety, save capacity, special movement, audio and projectile experiments separately. Do not combine a save migration with cosmetic or movement changes.

**Publication boundary:** review tracked and untracked files explicitly. Do not stage the entire working directory. Exclude original game material, ISO/XEX files, extracted banks, audio, modified assets, saves and headers, crash dumps, raw logs, generated game code, local executables, SDK build trees and machine-specific handoffs. Keep the official asset manifest intact. Check project contribution and rights requirements before sharing any asset-derived material. No claim in this document supersedes the upstream maintainers' review.
