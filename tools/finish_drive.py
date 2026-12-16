"""Patch 05: apply an earlier normalized movement envelope for Chromastone + Goop diagnostic."""

START_FRAME = 37
END_FRAME = 64

def gain(frame):
    u=max(0.,min(1.,(frame-START_FRAME)/5,(END_FRAME-frame)/6))
    return 1.+1.4*u*u*(3.-2.*u)


def inject(text):
    marker='DEFINE_REX_FUNC(sub_82149268) {'
    if text.count(marker)!=1:raise ValueError('Unexpected velocity unit')
    start=text.index(marker);end=text.index('\n}',start)
    body=text[start:end]
    if body.count('loc_82149308:')!=1 or 'ctx.r10.u64 = REX_LOAD_U32(ctx.r11.u32 + 20);' not in body:
        raise ValueError('Unexpected velocity path')
    # Strip any prior Cosmic finish drive block so re-running stays idempotent across curve updates.
    anchor='\t// lfs f13,1944(r31)'
    if '\t// Cosmic finish drive:' in body:
        b0=body.index('\t// Cosmic finish drive:')
        b1=body.index(anchor,b0)
        body=body[:b0]+body[b1:]
    # The forward branch retains r10 = payload (DDF row +24). Scale the
    # temporary, not the saved speed. Linear interpolation at fractional keys.
    span=END_FRAME-START_FRAME
    curve=', '.join(f'{gain(i):.9f}f' for i in range(START_FRAME,END_FRAME+1))
    code=f'''\t// Cosmic finish drive: main phase, matching event and profile travel only.
\tif (REX_LOAD_U32(ctx.r31.u32 + 1928) == 5u &&
\t    REX_LOAD_U32(ctx.r10.u32 + 120) == 0x232A7457u &&
\t    REX_LOAD_U32(ctx.r10.u32 + 28) == 0x40866666u && ctx.f0.f64 > 0.0) {{
\t    // Lock travel heading to the actor's visual body forward vector (176, 184)
\t    // so fast stick input at startup cannot cause diagonal sliding.
\t    const float fx = ben10::slot_freeze::F(base, ctx.r31.u32 + 176);
\t    const float fz = ben10::slot_freeze::F(base, ctx.r31.u32 + 184);
\t    const float flen = std::sqrt(fx * fx + fz * fz);
\t    if (flen > 0.001f && std::isfinite(flen)) {{
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1944, fx / flen);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1948, 0.0f);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1952, fz / flen);
\t    }}
\t    temp.u32 = REX_LOAD_U32(ctx.r31.u32 + 1896);
\t    const float total = temp.f32;
\t    temp.u32 = REX_LOAD_U32(ctx.r31.u32 + 1892);
\t    const float left = temp.f32;
\t    if (total > 0.f && left > 0.f && left < total) {{
\t        const double pos = 85.0 * (1.0 - double(left)/total) - {START_FRAME}.0;
\t        if (pos >= 0.0 && pos < {span}.0) {{
\t            static constexpr float curve[] = {{{curve}}};
\t            static std::atomic<bool> logged{{false}};
\t            if (pos >= 6.0 && !logged.exchange(true)) REXLOG_INFO("Drive05 cs burst: frame={{}} base_speed={{}}", pos+{START_FRAME}., ctx.f0.f64);
\t            const int i = int(pos);
\t            ctx.f0.f64 *= curve[i] + (pos-i)*(curve[i+1]-curve[i]);
\t        }}
\t    }}
\t}}
\tif (REX_LOAD_U32(ctx.r31.u32 + 1928) == 5u &&
\t    (REX_LOAD_U32(ctx.r10.u32 + 120) == 0x72303768u ||
\t     REX_LOAD_U32(ctx.r10.u32 + 120) == 0xCBE4AEB0u ||
\t     REX_LOAD_U32(ctx.r10.u32 + 120) == 0x855115A2u ||
\t     REX_LOAD_U32(ctx.r10.u32 + 120) == 0x3383F0C4u)) {{
\t    const float fx = ben10::slot_freeze::F(base, ctx.r31.u32 + 176);
\t    const float fz = ben10::slot_freeze::F(base, ctx.r31.u32 + 184);
\t    const float flen = std::sqrt(fx * fx + fz * fz);
\t    if (flen > 0.001f && std::isfinite(flen)) {{
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1944, fx / flen);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1948, 0.0f);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1952, fz / flen);
\t    }}
\t    if (REX_LOAD_U32(ctx.r10.u32 + 120) == 0x72303768u) {{
\t        static std::atomic<bool> gp_logged{{false}};
\t        if (!gp_logged.exchange(true)) REXLOG_INFO("Drive05 gp square: travel={{:08X}} base_speed={{}}", REX_LOAD_U32(ctx.r10.u32 + 28), ctx.f0.f64);
\t    }}
\t}}
\tif (REX_LOAD_U32(ctx.r31.u32 + 1928) == 5u &&
\t    REX_LOAD_U32(ctx.r10.u32 + 120) == 0x2FFEABD8u) {{
\t    const float sx = ben10::slot_freeze::F(base, ctx.r31.u32 + 80);
\t    const float sz = ben10::slot_freeze::F(base, ctx.r31.u32 + 88);
\t    const float slen = std::sqrt(sx * sx + sz * sz);
\t    if (slen > 0.05f && std::isfinite(slen)) {{
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1944, sx / slen);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1948, 0.0f);
\t        ben10::orb_hands::StoreF(base, ctx.r31.u32 + 1952, sz / slen);
\t        const float mag = slen < 1.0f ? slen : 1.0f;
\t        ctx.f0.f64 = double(mag * 2.8f);
\t    }} else {{
\t        ctx.f0.f64 = 0.0;
\t    }}
\t}}
'''
    if body.count(anchor)!=1 or not body[body.index('loc_82149308:'):body.index(anchor)].endswith('ctx.f0.f64 = double(temp.f32);\n'):
        raise ValueError('Unexpected forward velocity load')
    return text[:start]+body.replace(anchor,code+anchor)+text[end:]
