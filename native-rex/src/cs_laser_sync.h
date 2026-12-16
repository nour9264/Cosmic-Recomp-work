#pragma once
#include <chrono>
#include <cstdint>
#include <cstring>
#include <intrin.h>
#include "cb_runtime.h"

DECLARE_REX_FUNC(sub_820E13F8);
DECLARE_REX_FUNC(sub_821B20B0);
DECLARE_REX_FUNC(sub_823FAEA0);
DECLARE_REX_FUNC(sub_821E2680);

namespace ben10::cs_laser_sync {
constexpr uint32_t kSpecials = 0x36212CE1u;
constexpr uint32_t kLaserStart = 0x2ED690AAu;
constexpr uint32_t kLaserStop = 0x1D7A178Du;
constexpr uint32_t kLaserSound = 0x373EBDA0u;  // crc32("chrmstone_laserbeam")
constexpr double kLoopSeconds = 3.40;

constexpr uint32_t kGoopSpecials = 0xF9DFC8A3u;
constexpr uint32_t kGoopSplitStart = 0x2FFEABD8u;
constexpr uint32_t kGoopSplitStop = 0xEE3063CCu;
constexpr uint32_t kGoopSplitSound = 0xC8837F9Fu;  // crc32("goop_splitkick")
constexpr double kGoopLoopSeconds = 1.05;

inline void StopSound(const PPCContext& ctx, uint8_t* base, uint32_t actor) {
    const uint32_t handle = slot_freeze::Load(base, actor + 2008);
    if (handle != 0) {
        PPCContext s = ctx;
        s.r1.u64 = ctx.r1.u32 - 192;
        s.r3.u64 = handle;
        s.r4.u64 = 0;
        sub_823FAEA0(s, base);
        uint32_t zero = 0;
        std::memcpy(base + actor + 2008, &zero, 4);
    }
}

inline void StartSound(const PPCContext& ctx, uint8_t* base, uint32_t actor, uint32_t sound_crc) {
    StopSound(ctx, base, actor);
    PPCContext s = ctx;
    s.r1.u64 = ctx.r1.u32 - 192;
    sub_820E13F8(s, base);
    s.r4.u64 = sound_crc;
    s.r5.u64 = actor + 40;
    s.r6.u64 = actor + 2008;
    sub_821B20B0(s, base);
}

inline void StopEffect(const PPCContext& ctx, uint8_t* base, uint32_t specials, uint32_t stop_ev) {
    if (!slot_freeze::Ok(specials)) return;
    PPCContext e = ctx;
    e.r1.u64 = ctx.r1.u32 - 192;
    e.r3.u64 = specials;
    e.r4.u64 = stop_ev;
    e.r5.u64 = 1;
    sub_821E2680(e, base);
}

inline void Tick(const PPCContext& ctx, uint8_t* base, uint32_t actor) {
    using Clock = std::chrono::steady_clock;
    static thread_local bool was_firing = false;
    static thread_local uint32_t last_actor = 0;
    static thread_local uint32_t last_stop_ev = kLaserStop;
    static thread_local Clock::time_point last_start{};

    if (!slot_freeze::Ok(actor)) return;
    const uint32_t specials = slot_freeze::Load(base, actor + 792);
    const uint32_t sp_key = slot_freeze::Ok(specials) ? slot_freeze::Load(base, specials + 8) : 0u;
    const bool is_cs = (sp_key == kSpecials);
    const bool is_gp = (sp_key == kGoopSpecials);
    if (!is_cs && !is_gp) {
        if (was_firing && last_actor == actor) {
            StopSound(ctx, base, actor);
            was_firing = false;
        }
        return;
    }

    const uint32_t phase = slot_freeze::Load(base, actor + 1928);
    uint32_t ev = 0;
    const uint32_t state = slot_freeze::Load(base, actor + 1972);
    if (slot_freeze::Ok(state)) {
        const uint32_t rec = slot_freeze::Load(base, state + 20);
        if (slot_freeze::Ok(rec)) ev = slot_freeze::Load(base, rec + 120);
    }

    const float t = cb_drive::elapsed(base, actor);
    const bool cs_firing = is_cs && (ev == kLaserStart) && (phase == 5u || (phase == 3u && t >= 10.f / 24.f));
    const bool gp_firing = is_gp && (ev == kGoopSplitStart) && (phase == 5u);
    const bool firing = cs_firing || gp_firing;

    if (firing) {
        const uint32_t sound_crc = cs_firing ? kLaserSound : kGoopSplitSound;
        const double loop_sec = cs_firing ? kLoopSeconds : kGoopLoopSeconds;
        const auto now = Clock::now();
        const uint32_t handle = slot_freeze::Load(base, actor + 2008);
        const double secs = std::chrono::duration<double>(now - last_start).count();
        if (!was_firing || last_actor != actor || handle == 0 || secs >= loop_sec) {
            StartSound(ctx, base, actor, sound_crc);
            last_start = now;
        }
        was_firing = true;
        last_actor = actor;
        last_stop_ev = cs_firing ? kLaserStop : kGoopSplitStop;
    } else if (was_firing && last_actor == actor) {
        StopEffect(ctx, base, specials, last_stop_ev);
        StopSound(ctx, base, actor);
        was_firing = false;
    }
}
}
