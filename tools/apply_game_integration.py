"""Apply authored PC integration to locally generated game code, idempotently.

Contains patch locations and authored changes, never original function bodies.
Run after rexglue codegen and before compiling the consumer.
"""
import argparse
import subprocess
import sys
import re
from pathlib import Path
from generated_functions import locate_functions

parser=argparse.ArgumentParser();parser.add_argument('--generated',type=Path,required=True);args=parser.parse_args()
changes=0
for name in ['sub_821ADC40','sub_82473060']:
 matches=[]
 for p in args.generated.glob('*.cpp'):
  text=p.read_text()
  marker='DEFINE_REX_FUNC('+name+') {'
  if marker in text:matches.append((p,text,text.index(marker)))
 if len(matches)!=1:raise RuntimeError('Expected exactly one generated '+name)
 p,text,start=matches[0];end=text.find('\nDEFINE_REX_FUNC(',start+1)
 if end<0:end=len(text)
 body=text[start:end]
 if name=='sub_821ADC40':
  old='ctx.r3.s64 = 41943040;';new='ctx.r3.s64 = 100663296;'
  if new in body:continue
  if 'ctx.r3.s64 = 67108864;' in body:old='ctx.r3.s64 = 67108864;'
 else:
  old='__imp__XamInputGetState(ctx, base);'
  new='const uint32_t cosmic_state=ctx.r5.u32;\n\t'+old+'\n\tBen10FilterGameInput(ctx.r3.u32,cosmic_state,base);'
  if 'Ben10FilterGameInput(' in body:continue
 if body.count(old)!=1:raise RuntimeError('Unexpected generated body for '+name)
 body=body.replace(old,new);p.write_text(text[:start]+body+text[end:]);changes+=1

# The frame hook registers native menus and applies the selected frame cap.
# Fresh codegen does not contain this authored integration automatically.
for p in args.generated.glob('*.cpp'):
    text=p.read_text()
    if 'DEFINE_REX_FUNC(sub_8248B2F0) {' not in text:continue
    start=text.index('DEFINE_REX_FUNC(sub_8248B2F0) {')
    end=text.find('\nDEFINE_REX_FUNC(',start+1)
    if end<0:end=len(text)
    body=text[start:end]
    if 'Ben10FrameSubmitted();' not in body:
        needle='__imp__VdSwap(ctx, base);'
        if body.count(needle)!=1:raise RuntimeError('Unexpected frame submission hook location')
        body=body.replace(needle,needle+'\n\tBen10FrameSubmitted();')
        p.write_text(text[:start]+body+text[end:]);changes+=1
    break
else:raise RuntimeError('Frame submission function missing from generated input')

from apply_callback_capacity import apply as expand_callbacks
from apply_resource_diagnostics import apply as add_diagnostics
from apply_photo_mode import apply as add_photo_mode
from apply_ben_upgrade_arc import apply as add_ben_upgrade_arc
from apply_vm_guard import apply as add_vm_guard
from apply_effect_guard import apply as add_effect_guard
from apply_model_lookup_guard import apply as add_model_lookup_guard
changes+=expand_callbacks(args.generated)
changes+=add_diagnostics(args.generated)
changes+=add_photo_mode(args.generated)
changes+=add_ben_upgrade_arc(args.generated)
changes+=add_vm_guard(args.generated)
changes+=add_effect_guard(args.generated)
changes+=add_model_lookup_guard(args.generated)
p=locate_functions(args.generated,['sub_824868B8'])['sub_824868B8'];text=p.read_text()
start=text.index('DEFINE_REX_FUNC(sub_824868B8) {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'ben10_adaptive_spin::Poll' not in body:
    label='loc_824868D8:'
    assert body.count(label)==1
    if '__builtin_ia32_pause' not in body:
        body=body.replace(label,label+'\n\t__builtin_ia32_pause(); // Original loop and checks retained.')
    needle='ctx.r8.u64 = REX_LOAD_U32(ctx.r11.u32 + 0);'
    assert body.count(needle)==1
    body=body.replace(needle,needle+'\n\tben10_adaptive_spin::Poll(ctx.r31.u32,ctx.r8.u32);')
    text=text[:start]+body+text[end:]
    text='#include "../../src/adaptive_guest_spin.h"\n'+text
    p.write_text(text);changes+=1
p=locate_functions(args.generated,['sub_82156AF0'])['sub_82156AF0']
text=p.read_text()
start=text.index('DEFINE_REX_FUNC(sub_82156AF0) {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'BEN10_SKIP_INTRO' not in body:
    # This call belongs to the five-logo boot sequence. A null movie follows
    # the game's existing advance path and keeps the subsequent init state.
    needle='ctx.lr = 0x82156B94;\n\tsub_821A86B8(ctx, base);'
    if body.count(needle)!=1:raise RuntimeError('Unexpected startup logo playback call')
    replacement=('static const bool skip_intro = std::getenv("BEN10_SKIP_INTRO") != nullptr;\n'
                 '\tif (skip_intro) ctx.r3.u64 = 0;\n'
                 '\telse {\n\t\tctx.lr = 0x82156B94;\n\t\tsub_821A86B8(ctx, base);\n\t}')
    p.write_text('#include <cstdlib>\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1
hud_hooks={
    'sub_82227C58': (
        'ctx.lr = 0x82227D24;\n\tsub_824388E8(ctx, base);',
        '{\n\t\tben10::ultimate_hud::ForegroundBind foreground(ctx.r4.u32);\n'
        '\t\tctx.lr = 0x82227D24;\n\t\tsub_824388E8(ctx, base);\n\t}'),
    'sub_824846E0': (
        'REX_STORE_U32(ctx.r11.u32 + 12, ctx.r23.u32);',
        'REX_STORE_U32(ctx.r11.u32 + 12, ben10::ultimate_hud::FetchWord(ctx.r23.u32));'),
}
for name,p in locate_functions(args.generated,hud_hooks).items():
    text=p.read_text()
    start=text.index('DEFINE_REX_FUNC('+name+') {')
    end=text.find('\nDEFINE_REX_FUNC(',start+1)
    if end<0:end=len(text)
    body=text[start:end]
    if 'ben10::ultimate_hud::' in body:continue
    needle,replacement=hud_hooks[name]
    if body.count(needle)!=1:raise RuntimeError('Unexpected Ultimate HUD bind in '+name)
    p.write_text('#include "../../src/ultimate_hud_palette.h"\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1
albedo_hooks={
    'sub_824388E8': (
        'ctx.lr = 0x8243897C;\n\tsub_82441F48(ctx, base);',
        '{\n\t\tben10::albedo_hud::TextureBind texture(REX_LOAD_U32(ctx.r1.u32 + 140));\n'
        '\t\tctx.lr = 0x8243897C;\n\t\tsub_82441F48(ctx, base);\n\t}'),
    'sub_824846E0': (
        'ben10::ultimate_hud::FetchWord(ctx.r23.u32)',
        'ben10::albedo_hud::FetchWord(ben10::ultimate_hud::FetchWord(ctx.r23.u32))'),
}
for name,p in locate_functions(args.generated,albedo_hooks).items():
    text=p.read_text()
    start=text.index('DEFINE_REX_FUNC('+name+') {')
    end=text.find('\nDEFINE_REX_FUNC(',start+1)
    if end<0:end=len(text)
    body=text[start:end]
    if 'ben10::albedo_hud::' in body:continue
    needle,replacement=albedo_hooks[name]
    if body.count(needle)!=1:raise RuntimeError('Unexpected Albedo HUD bind in '+name)
    p.write_text('#include "../../src/albedo_hud.h"\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1
p=locate_functions(args.generated,['sub_824846E0'])['sub_824846E0']
text=p.read_text()
start=text.index('DEFINE_REX_FUNC(sub_824846E0) {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'ben10::albedo_textures::Apply' not in body:
    needle='REX_STORE_U32(ctx.r11.u32 + 20, ctx.r7.u32);'
    if body.count(needle)!=1:raise RuntimeError('Unexpected texture fetch address write')
    replacement=('{\n\t\tuint32_t texture_base = ctx.r3.u32, texture_mips = ctx.r7.u32;\n'
                 '\t\tben10::albedo_textures::Apply(ctx.r25.u32, ctx.r24.u32, texture_base, texture_mips);\n'
                 '\t\tREX_STORE_U32(ctx.r11.u32 + 4, texture_base);\n'
                 '\t\tREX_STORE_U32(ctx.r11.u32 + 20, texture_mips);\n\t}')
    p.write_text('#include "../../src/albedo_textures.h"\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1
# Trace the game method invoked by the original circdisp text helper.
# Use the game's own computed symbol IDs, without reading guest strings.
name='sub_82237E78'
p=locate_functions(args.generated,[name])[name]
text=p.read_text()
start=text.index('DEFINE_REX_FUNC('+name+') {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'TracePromptRenderer' not in body:
    needle='ctx.r28.u64 = REX_LOAD_U32(ctx.r3.u32 + 0);'
    if body.count(needle)!=1:raise RuntimeError('Unexpected script method registration')
    replacement=needle+'\n\tben10::albedo_textures::TracePromptRenderer(ctx.r23.u32, ctx.r28.u32, ctx.r25.u32);'
    p.write_text('#include "../../src/albedo_textures.h"\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1

# Remove the old preview's text-copy hooks from already generated code.
# The display mode is evaluated at draw time so existing text objects update.
for name, marker, call, next_branch in (
    ('sub_821FA3F0', 'KeyboardPrompt', '8245F9C8', '821fa4dc'),
    ('sub_8221F020', 'RewriteKeyboardPrompt', '8245E6F8', '8221f1bc'),
):
    p=locate_functions(args.generated,[name])[name]
    text=p.read_text()
    start=text.index('DEFINE_REX_FUNC('+name+') {')
    end=text.find('\nDEFINE_REX_FUNC(',start+1)
    if end<0:end=len(text)
    body=text[start:end]
    if marker not in body:continue
    anchor='// bl 0x'+call.lower()+'\n\t'
    left=body.rfind(anchor,0,body.index(marker))+len(anchor)
    right=body.index('\n\t// b 0x'+next_branch,left)
    if left<len(anchor) or not body[left:right].startswith('{'):raise RuntimeError('Unexpected preview text hook')
    resume='821FA45C' if name=='sub_821FA3F0' else '8221F1B4'
    restored='ctx.lr = 0x'+resume+';\n\tsub_'+call+'(ctx, base);'
    p.write_text(text[:start]+body[:left]+restored+body[right:]+text[end:])
    changes+=1

name='sub_8221F328'
p=locate_functions(args.generated,[name])[name]
text=p.read_text()
start=text.index('DEFINE_REX_FUNC('+name+') {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'PromptDraw' not in body:
    needle='REX_FUNC_PROLOGUE();'
    if body.count(needle)!=1:raise RuntimeError('Unexpected original text drawing function')
    replacement=needle+'\n\tben10::albedo_textures::PromptDraw prompt(base + ctx.r3.u32 + 124);'
    p.write_text('#include "../../src/albedo_textures.h"\n'+text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1

name='sub_82229968'
p=locate_functions(args.generated,[name])[name]
text=p.read_text()
start=text.index('DEFINE_REX_FUNC('+name+') {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'PromptSpriteBind' not in body:
    bind='ctx.lr = 0x82229C90;\n\tsub_824388E8(ctx, base);'
    coordinates='ctx.lr = 0x82229CC8;\n\tsub_8243DE58(ctx, base);'
    if body.count(bind)!=1 or body.count(coordinates)!=1:raise RuntimeError('Unexpected prompt sprite draw')
    body=body.replace(bind,'{\n\tben10::albedo_textures::PromptSpriteBind sprite(ctx.r30.u8);\n\t'+bind)
    body=body.replace(coordinates,'ctx.r6.u64 = sprite.Coordinates(ctx.r6.u32);\n\t'+coordinates+'\n\t}')
    p.write_text('#include "../../src/albedo_textures.h"\n'+text[:start]+body+text[end:])
    changes+=1

name='sub_824846E0'
p=locate_functions(args.generated,[name])[name]
text=p.read_text()
start=text.index('DEFINE_REX_FUNC('+name+') {')
end=text.find('\nDEFINE_REX_FUNC(',start+1)
if end<0:end=len(text)
body=text[start:end]
if 'BindPromptSprite' not in body:
    needle='ben10::albedo_textures::Apply(ctx.r25.u32, ctx.r24.u32, texture_base, texture_mips);'
    if body.count(needle)!=1:raise RuntimeError('Unexpected texture override hook')
    replacement=('uint32_t texture_flags = ctx.r25.u32, texture_size = ctx.r24.u32;\n'
                 '\t\tif (ben10::albedo_textures::BindPromptSprite(texture_flags, texture_size, texture_base, texture_mips)) {\n'
                 '\t\t  REX_STORE_U32(ctx.r11.u32, texture_flags);\n'
                 '\t\t  REX_STORE_U32(ctx.r11.u32 + 8, texture_size);\n'
                 '\t\t} else {\n\t\t  '+needle+'\n\t\t}')
    p.write_text(text[:start]+body.replace(needle,replacement)+text[end:])
    changes+=1
# Opt-in lifecycle trace for the PC cinematic player. Observe the stock
# results without changing guest state or substituting a movie.
cinematic_hooks = {
    'sub_821A86B8': {
        'REX_FUNC_PROLOGUE();': 'const uint32_t cinematic_caller = ctx.lr;',
        'sub_821A8268(ctx, base);': 'ben10::cinematic_trace::Open(cinematic_caller, ctx.r3.u32);',
    },
    # The New Game traces resolve to this frontend caller, not the
    # in-mission movie loop below.
    'sub_82156CD0': {
        'ctx.lr = 0x82157018;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'static thread_local uint32_t intro_state_site = 0, intro_state_value = 0;\n'
            '\tben10::cinematic_trace::State("intro state", 0x82157018, ctx.r3.u32, intro_state_site, intro_state_value);',
        'ctx.lr = 0x82157098;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'static thread_local uint32_t intro_done_site = 0, intro_done_value = 0;\n'
            '\tben10::cinematic_trace::State("intro completion", 0x82157098, ctx.r3.u32, intro_done_site, intro_done_value);',
        'ctx.lr = 0x821570DC;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'ben10::cinematic_trace::Closing(ctx.ctr.u32);',
    },
    'sub_821C2510': {
        'ctx.lr = 0x821C263C;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'static thread_local uint32_t movie_state_target = 0, movie_state_value = 0;\n'
            '\tben10::cinematic_trace::State("story state", 0x821C263C, ctx.r3.u32, movie_state_target, movie_state_value);',
        'ctx.lr = 0x821C26D8;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'static thread_local uint32_t movie_done_target = 0, movie_done_value = 0;\n'
            '\tben10::cinematic_trace::State("story completion", 0x821C26D8, ctx.r3.u32, movie_done_target, movie_done_value);',
        'ctx.lr = 0x821C2710;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'ben10::cinematic_trace::Closing(ctx.ctr.u32);',
    },
}
for name, hooks in cinematic_hooks.items():
    p = locate_functions(args.generated, [name])[name]
    text = p.read_text()
    start = text.index(f'DEFINE_REX_FUNC({name}) {{')
    end = text.find('\nDEFINE_REX_FUNC(', start + 1)
    if end < 0:
        end = len(text)
    body = text[start:end]
    if 'ben10::cinematic_trace::' in body:
        continue
    for target, trace in hooks.items():
        if body.count(target) != 1:
            raise RuntimeError(f'Unexpected cinematic trace site in {name}: {target}')
        if trace.startswith('ben10::cinematic_trace::Closing'):
            body = body.replace(target, trace + '\n\t' + target)
        else:
            body = body.replace(target, target + '\n\t' + trace)
    p.write_text('#include "../../src/cinematic_trace.h"\n' + text[:start] + body + text[end:])
    changes += 1

# The frontend keeps the original movie object for the stock destructor.
# Match the original path and keep each supported playback loop paired with its destructor.
intro_player_hooks = {
    'sub_821A9490': {
        'ctx.lr = 0x821A959C;\n\tsub_821AA990(ctx, base);':
            'char source[260]{};\n'
            '\tfor (uint32_t i = 0; i < sizeof(source) - 1; ++i) {\n'
            '\t\tsource[i] = static_cast<char>(REX_LOAD_U8(ctx.r3.u32 + i));\n'
            '\t\tif (!source[i]) break;\n'
            '\t}\n'
            '\tben10::cinematic_player::CaptureSource(source);\n'
            '\tctx.lr = 0x821A959C;\n\tsub_821AA990(ctx, base);',
    },
    'sub_821A86B8': {
        'const uint32_t cinematic_caller = ctx.lr;':
            'const uint32_t cinematic_caller = ctx.lr;\n'
            '\tben10::cinematic_player::ResetSource();',
        'ben10::cinematic_trace::Open(cinematic_caller, ctx.r3.u32);':
            'ben10::cinematic_trace::Open(cinematic_caller, ctx.r3.u32);\n'
            '\tben10::cinematic_player::Begin(cinematic_caller, ctx.r3.u32);',
    },
    'sub_82156CD0': {
        'ctx.lr = 0x82157018;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'ctx.lr = 0x82157018;\n'
            '\tif (ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32 != 0;\n'
            '\telse { REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }',
        'ctx.lr = 0x8215707C;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'ctx.lr = 0x8215707C;\n'
            '\tif (!ben10::cinematic_player::Update(ctx.r3.u32)) { REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }',
        'ctx.lr = 0x82157098;\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);':
            'ctx.lr = 0x82157098;\n'
            '\tif (!ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) { REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }',
        'ctx.lr = 0x821570DC;':
            'ben10::cinematic_player::Close(ctx.r3.u32);\n\tctx.lr = 0x821570DC;',
    },
}
for name, (poll, update, complete, close) in {
    'sub_82158018': ('82158438', '8215841C', '821584D4', '8215854C'),
    'sub_821C2510': ('821C263C', '821C26C0', '821C26D8', '821C2710'),
}.items():
    for site, statement in (
        (poll, 'if (ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32 != 0;'),
        (update, 'if (!ben10::cinematic_player::Update(ctx.r3.u32)) { REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }'),
        (complete, 'if (!ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) { REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }'),
        (close, 'ben10::cinematic_player::Close(ctx.r3.u32);'),
    ):
        target = f'ctx.lr = 0x{site};\n\tREX_CALL_INDIRECT_FUNC(ctx.ctr.u32);'
        if site == poll:
            replacement = f'ctx.lr = 0x{site};\n\t{statement}\n\telse {{ REX_CALL_INDIRECT_FUNC(ctx.ctr.u32); }}'
        elif site == close:
            replacement = f'{statement}\n\t{target}'
        else:
            replacement = f'ctx.lr = 0x{site};\n\t{statement}'
        intro_player_hooks.setdefault(name, {})[target] = replacement

subtitle_parser = locate_functions(args.generated, ['sub_821E7EA0'])['sub_821E7EA0']
subtitle_text = subtitle_parser.read_text()
old_capture = re.compile(
    r'(loc_821E8128:)\n\tif \(\(subtitle_caller == 0x82157048.*?'
    r'\n\t}\n(?=\t// addi r1,r1,272)', re.DOTALL)
subtitle_updated = old_capture.sub(r'\1\n', subtitle_text).replace(
    '\n\tconst uint32_t subtitle_caller = ctx.lr;', '')
if subtitle_updated != subtitle_text:
    subtitle_parser.write_text(subtitle_updated)
    changes += 1

for name, hooks in intro_player_hooks.items():
    p = locate_functions(args.generated, [name])[name]
    text = p.read_text()
    start = text.index(f'DEFINE_REX_FUNC({name}) {{')
    end = text.find('\nDEFINE_REX_FUNC(', start + 1)
    if end < 0:
        end = len(text)
    body = text[start:end]
    original = body
    body = body.replace('if (ben10::cinematic_player::Ready(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32;', 'if (ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32 != 0;')
    for target, replacement in hooks.items():
        if replacement in body:
            continue
        if body.count(target) != 1:
            raise RuntimeError(f'Unexpected cinematic player site in {name}: {target}')
        body = body.replace(target, replacement)
    body = body.replace('if (ben10::cinematic_player::Result(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32 != 0;', 'if (ben10::cinematic_player::Ready(ctx.r3.u32, ctx.r3.u32)) ctx.r3.u64 = ctx.r3.u32;')
    if body == original:
        continue
    header = '#include "../../src/cinematic_player.h"\n'
    p.write_text((header if header not in text else "") + text[:start] + body + text[end:])
    changes += 1

# The final battle can enter Pause without a row layout object. Skip only the
# missing object's pause anchor assignment, before the field lookup reads it.
name = 'sub_82239768'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
entry = f'DEFINE_REX_FUNC({name}) {{\n\tREX_FUNC_PROLOGUE();'
guard = entry + '\n\tif (!ctx.r3.u32 && ctx.r4.u32 == 0xb87458ce) return;'
if guard not in text:
    if text.count(entry) != 1:
        raise RuntimeError('Unexpected pause anchor setter entry')
    p.write_text(text.replace(entry, guard))
    changes += 1

way_big_trace_hooks = {
    'sub_821C8060': ('REX_FUNC_PROLOGUE();',
                     'ben10::albedo_textures::TraceWayBigBeamEffect(ctx.r3.u32, uint32_t(ctx.lr), ctx.r1.u32, base);'),
    'sub_82121BD8': ('REX_FUNC_PROLOGUE();', 'ben10::albedo_textures::TraceWayBigBeamCommand(true);'),
    'sub_820E4DD0': ('REX_FUNC_PROLOGUE();', 'ben10::albedo_textures::TraceWayBigBeamCommand(false);'),
    'sub_821FED60': ('REX_FUNC_PROLOGUE();',
                     'ben10::albedo_textures::TraceWayBigLoad(ctx.r3.u32, uint32_t(ctx.lr), ctx.r1.u32, base);'),
    'sub_82234068': ('REX_FUNC_PROLOGUE();',
                     'ben10::albedo_textures::TraceWayBigLoad(ctx.r3.u32, uint32_t(ctx.lr), ctx.r1.u32, base);'),
    'sub_821AF810': ('REX_FUNC_PROLOGUE();',
                     'ben10::albedo_textures::TraceWayBigResource(ctx.r3.u32, uint32_t(ctx.lr), true);'),
    'sub_821E5E18': ('REX_FUNC_PROLOGUE();',
                     'ben10::albedo_textures::TraceWayBigResource(ctx.r4.u32, uint32_t(ctx.lr), true);'),
    'sub_824388E8': ('REX_FUNC_PROLOGUE();',
                     'const uint32_t way_big_caller = uint32_t(ctx.lr), way_big_stack = ctx.r1.u32;'),
}
for name, p in locate_functions(args.generated, way_big_trace_hooks).items():
    text = p.read_text()
    start = text.index(f'DEFINE_REX_FUNC({name}) {{')
    end = text.find('\nDEFINE_REX_FUNC(', start + 1)
    if end < 0:
        end = len(text)
    body = text[start:end]
    anchor, trace = way_big_trace_hooks[name]
    if trace in body:
        continue
    if name == 'sub_824388E8':
        # Upgrade the earlier caller-only trace in already integrated builds.
        old_entry = '\n\tconst uint32_t way_big_caller = uint32_t(ctx.lr);'
        old_bind = ('\n\t\tben10::albedo_textures::TraceWayBigResource('
                    'ben10::albedo_hud::texture_key, way_big_caller, false);')
        body = body.replace(old_entry, '').replace(old_bind, '')
    if body.count(anchor) != 1:
        raise RuntimeError(f'Unexpected Way Big trace site in {name}')
    body = body.replace(anchor, anchor + '\n\t' + trace)
    if name == 'sub_824388E8':
        bind = 'ben10::albedo_hud::TextureBind texture(REX_LOAD_U32(ctx.r1.u32 + 140));'
        if body.count(bind) != 1:
            raise RuntimeError('Unexpected Way Big texture bind site')
        body = body.replace(bind, bind + '\n\t\tben10::albedo_textures::TraceWayBigDraw('
                            'ben10::albedo_hud::texture_key, way_big_caller, way_big_stack, base);')
    header = '#include "../../src/albedo_textures.h"\n'
    p.write_text((header if header not in text else '') + text[:start] + body + text[end:])
    changes += 1

name = 'sub_82201640'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
if 'ben10::way_big::DrawModel' not in body:
    anchor = 'ctx.lr = 0x822016D0;\n\tsub_82234570(ctx, base);'
    if body.count(anchor) != 1:
        raise RuntimeError('Unexpected Way Big skinned draw model read')
    body = body.replace(anchor, 'ben10::way_big::DrawModel(ctx, base);\n\t' + anchor)
    header_end = text.index('\n', text.index('#include "ben10_funcs.')) + 1
    text = text[:start] + body + text[end:]
    p.write_text(text[:header_end] + '#include "../../src/way_big_draw_swap.h"\n' + text[header_end:])
    changes += 1

name = 'sub_821F2FD0'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
old_beam_guard = ('ben10::albedo_textures::way_big_beam_palette_test.load(std::memory_order_relaxed) &&\n'
                  '\t    ')
if old_beam_guard in body:
    body = body.replace(old_beam_guard, '')
    p.write_text(text[:start] + body + text[end:])
    changes += 1
if 'SelectWayBigBeamTint' not in body:
    anchor = 'ctx.lr = 0x821F38BC;\n\tsub_82439168(ctx, base);'
    if body.count(anchor) != 1:
        raise RuntimeError('Unexpected Way Big beam vertex color call')
    old_start = body.find('if (ben10::albedo_textures::final_battle_active.load(std::memory_order_relaxed) &&')
    if old_start >= 0 and 'SwapWayBigBeamTint' in body[old_start:body.index(anchor)]:
        body = body[:old_start] + body[body.index(anchor):]
    hook = (
        'if (ben10::albedo_textures::final_battle_active.load(std::memory_order_relaxed)) {\n'
        '\t  using ben10::albedo_textures::WayBigBeamTint;\n'
        '\t  const auto tint = ben10::albedo_textures::SelectWayBigBeamTint(REX_LOAD_U32(ctx.r31.u32 + 268),\n'
        '\t    {REX_LOAD_U32(ctx.r31.u32 + 136), REX_LOAD_U32(ctx.r31.u32 + 140),\n'
        '\t     REX_LOAD_U32(ctx.r31.u32 + 144), REX_LOAD_U32(ctx.r31.u32 + 148)});\n'
        '\t  if (tint == WayBigBeamTint::SwapRedGreen) std::swap(ctx.f1.u64, ctx.f2.u64);\n'
        '\t  if (tint == WayBigBeamTint::Cyan) {\n'
        '\t    ctx.f3.f64 = ctx.f2.f64;\n'
        '\t    ctx.f1.f64 *= 0.12;\n'
        '\t  }\n\t}\n\t'
    )
    header = '#include "../../src/albedo_textures.h"\n'
    p.write_text((header if header not in text else '') + text[:start] +
                 body.replace(anchor, hook + anchor) + text[end:])
    changes += 1

# Scale positive outgoing damage at the shared combat dispatch. This call has
# the original hit source at caller-stack +84 (current frame +532).
name = 'sub_82140398'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
if 'ultimate_way_big::Damage' not in body:
    anchor = 'ctx.lr = 0x82140D50;\n\tsub_8213D2E8(ctx, base);'
    if body.count(anchor) != 1:
        raise RuntimeError('Unexpected Way Big outgoing damage dispatch')
    call = ('ctx.f1.f64 = ben10::ultimate_way_big::Damage(\n'
            '\t    REX_LOAD_U32(ctx.r1.u32 + 532), ctx.r29.u32, ctx.f1.f64);\n\t')
    include = '#include "../../src/ultimate_way_big.h"\n'
    p.write_text((include if include not in text else '') + text[:start] +
                 body.replace(anchor, call + anchor) + text[end:])
    changes += 1

# Input poll: direct mouse look. sub_821A8E70 turns a raw stick into angle,
# magnitude and clamped x/y; when the mouse moved, run it again for the right
# stick on raw stick + mouse, without the dead zone, so every output agrees.
name = 'sub_821A8FC8'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index('DEFINE_REX_FUNC(' + name + ') {')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
# An earlier local build added the mouse after this call, to the wrong outputs.
previous = 'Ben10MouseCamera(ctx.f28.f64, &ctx.f4.f64, &ctx.f5.f64);\n\t'
original_body = body
body = body.replace(previous, '')
mouse_call = ('\n\tif (double cosmic_x = 0, cosmic_y = 0; Ben10MouseCameraStick(&cosmic_x, &cosmic_y)) {\n'
              '\t\tctx.r3.u64 = ctx.r28.u64;\n'
              '\t\tctx.f1.f64 = double(float(double(int16_t(REX_LOAD_U16(ctx.r1.u32 + 172))) + cosmic_x * 32767.0));\n'
              '\t\tctx.f2.f64 = double(float((double(int16_t(REX_LOAD_U16(ctx.r1.u32 + 174))) + cosmic_y * 32767.0) * ctx.f28.f64));\n'
              '\t\tctx.f3.f64 = 0.0;\n'
              '\t\tctx.r7.s64 = ctx.r1.s64 + 152;\n'
              '\t\tctx.r8.s64 = ctx.r1.s64 + 156;\n'
              '\t\tctx.r9.s64 = ctx.r1.s64 + 128;\n'
              '\t\tctx.r10.s64 = ctx.r1.s64 + 124;\n'
              '\t\tctx.lr = 0x821A9124;\n'
              '\t\tsub_821A8E70(ctx, base);\n')
# The stick function caps magnitude and x/y at full deflection. A fast mouse
# asks for more; restore the uncapped values so the camera can turn faster.
uncapped = ('\t\tconst double cosmic_nx = double(int16_t(REX_LOAD_U16(ctx.r1.u32 + 172))) / 32767.0 + cosmic_x;\n'
            '\t\tconst double cosmic_ny = (double(int16_t(REX_LOAD_U16(ctx.r1.u32 + 174))) / 32767.0 + cosmic_y) * ctx.f28.f64;\n'
            '\t\tconst double cosmic_magnitude = sqrt(cosmic_nx * cosmic_nx + cosmic_ny * cosmic_ny);\n'
            '\t\tif (cosmic_magnitude > 1.0) {\n'
            '\t\t\ttemp.f32 = float(cosmic_magnitude);\n\t\t\tREX_STORE_U32(ctx.r1.u32 + 128, temp.u32);\n'
            '\t\t\ttemp.f32 = float(cosmic_nx);\n\t\t\tREX_STORE_U32(ctx.r1.u32 + 152, temp.u32);\n'
            '\t\t\ttemp.f32 = float(cosmic_ny);\n\t\t\tREX_STORE_U32(ctx.r1.u32 + 156, temp.u32);\n'
            '\t\t}\n')
capped_hook = mouse_call + '\t}'
hook = mouse_call + uncapped + '\t}'
if hook not in body:
    anchor = 'ctx.lr = 0x821A9124;\n\tsub_821A8E70(ctx, base);'
    if capped_hook in body:
        body = body.replace(capped_hook, hook)
    elif body.count(anchor) != 1:
        raise RuntimeError('Unexpected right stick processing call')
    else:
        body = body.replace(anchor, anchor + hook)
if body != original_body:
    p.write_text(text[:start] + body + text[end:])
    changes += 1

# Ultrawide was investigated and dropped: remove its hooks from generated code
# integrated by earlier local builds.
for name, hooks in {
    'sub_824E1058': ['\tctx.f0.f64 = Ben10DisplayAspect(ctx.f0.f64);\n'],
    'sub_820E09B8': ['\tctx.f1.f64 = Ben10DisplayAspect(ctx.f1.f64);\n',
                     '\tctx.f31.f64 = Ben10DisplayAspect(ctx.f31.f64);\n'],
}.items():
    p = locate_functions(args.generated, [name])[name]
    text = p.read_text()
    cleaned = text
    for hook in hooks:
        cleaned = cleaned.replace(hook, '')
    if cleaned != text:
        p.write_text(cleaned)
        changes += 1

# Field of View: the camera keeps its vertical FOV in degrees at offset 80.
# Offset it wherever it is read, so every view agrees: the projection
# builders sub_821A5898 and sub_821A5988, and the per-frame camera setup
# sub_821645F0, which derives the culling frustum from it.
for name, loads in {
    'sub_821A5898': [('r3', 'f13')],
    'sub_821A5988': [('r3', 'f13')],
    'sub_821645F0': [('r30', 'f13'), ('r30', 'f10')],
}.items():
    p = locate_functions(args.generated, [name])[name]
    text = p.read_text()
    start = text.index('DEFINE_REX_FUNC(' + name + ') {')
    end = text.find('\nDEFINE_REX_FUNC(', start + 1)
    if end < 0:
        end = len(text)
    body = text[start:end]
    original_body = body
    for register, value in loads:
        load = ('\ttemp.u32 = REX_LOAD_U32(ctx.' + register + '.u32 + 80);\n'
                '\tctx.' + value + '.f64 = double(temp.f32);\n')
        hooked = load + '\tctx.' + value + '.f64 = Ben10FovDegrees(ctx.' + value + '.f64);\n'
        if hooked in body:
            continue
        if body.count(load) != 1:
            raise RuntimeError('Unexpected camera FOV read in ' + name)
        body = body.replace(load, hooked)
    if body != original_body:
        p.write_text(text[:start] + body + text[end:])
        changes += 1

# Earlier local builds rescaled the uploaded matrices around sub_8247AF40 in
# sub_82166B08, which only reached the lighting copy. Remove those hooks.
name = 'sub_82166B08'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
cleaned = text
for resume in ('82166CDC', '82166D94'):
    call = 'ctx.lr = 0x' + resume + ';\n\tsub_8247AF40(ctx, base);'
    cleaned = cleaned.replace('{\n\tBen10FovBegin(base, ctx.r5.u32, ctx.r6.u32);\n\t' + call +
                              '\n\tBen10FovEnd();\n\t}', call)
    cleaned = cleaned.replace('{\n\tconst uint32_t cosmic_constants = ctx.r3.u32 + ((ctx.r4.u32 + 120) << 4);\n'
                              '\tconst uint32_t cosmic_vectors = ctx.r6.u32;\n\t' + call +
                              '\n\tBen10ScaleProjection(base, cosmic_constants, cosmic_vectors);\n\t}', call)
if cleaned != text:
    p.write_text(cleaned)
    changes += 1

# Weapon diagnostics: person:setweapon's node lookup (sub_821417F8), the
# socket bone found when attaching it (sub_8213E178) and the game's own
# error print (sub_82238A28), all to runtime.log.
weapon_trace_hooks = {
    'sub_821417F8': [
        ('ctx.lr = 0x8214181C;\n\tsub_821E6560(ctx, base);',
         'const uint32_t traced_weapon = ctx.r3.u32;\n\tctx.lr = 0x8214181C;\n\tsub_821E6560(ctx, base);\n'
         '\tben10::weapon_trace::Lookup(ctx.r30.u32, ctx.r29.u32, traced_weapon, ctx.r3.u32, base);'),
        ('ctx.lr = 0x82141840;\n\tsub_821E4B78(ctx, base);',
         'ctx.lr = 0x82141840;\n\tsub_821E4B78(ctx, base);\n'
         '\tben10::weapon_trace::Instance(ctx.r30.u32, ctx.r29.u32, ctx.r3.u32);'),
    ],
    'sub_8213E178': [
        (f'ctx.lr = 0x{resume};\n\tsub_82132F40(ctx, base);',
         f'ctx.lr = 0x{resume};\n\tsub_82132F40(ctx, base);\n'
         '\tben10::weapon_trace::Bone(ctx.r31.u32, ctx.r26.u32, ctx.r3.u32);')
        for resume in ('8213E228', '8213E25C', '8213E27C', '8213E29C')],
    'sub_82238A28': [
        ('REX_FUNC_PROLOGUE();', 'REX_FUNC_PROLOGUE();\n\tben10::weapon_trace::ScriptError(ctx.r3.u32, base);')],
    'sub_8221AD00': [
        ('REX_FUNC_PROLOGUE();', 'REX_FUNC_PROLOGUE();\n\tben10::weapon_trace::Descriptor(ctx.r3.u32, base);')],
    # Events sent to a node, its components and (recurse) its children.
    'sub_821E2680': [
        ('REX_FUNC_PROLOGUE();', 'REX_FUNC_PROLOGUE();\n'
         '\tif (ben10::ucb_effect_owner::Reject(base, ctx.r3.u32, ctx.r4.u32, uint32_t(ctx.lr), ctx.r29.u32)) return;\n'
         '\tben10::weapon_trace::Event(ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, uint32_t(ctx.lr));'),
        ('loc_821E26FC:\n', 'loc_821E26FC:\n'
         '\t// UCB private signals are component-local, not level script messages.\n'
         '\tif (ben10::ucb_effect_owner::Local(base, ctx.r31.u32, ctx.r29.u32)) goto loc_821E275C;\n')],
}
for name, p in locate_functions(args.generated, weapon_trace_hooks).items():
    text = p.read_text()
    start = text.index(f'DEFINE_REX_FUNC({name}) {{')
    end = text.find('\nDEFINE_REX_FUNC(', start + 1)
    if end < 0:
        end = len(text)
    body = text[start:end]
    for anchor, hooked in weapon_trace_hooks[name]:
        if hooked in body:
            continue
        if body.count(anchor) != 1:
            raise RuntimeError(f'Unexpected weapon trace site in {name}')
        body = body.replace(anchor, hooked)
    header = '#include "../../src/weapon_trace.h"\n'
    owner_header = '#include "../../src/ucb_effect_owner.h"\n'
    p.write_text((header if header not in text else '') +
                 (owner_header if name == 'sub_821E2680' and owner_header not in text else '') +
                 text[:start] + body + text[end:])
    changes += 1

# The data-file record manager (sub_821AE518) keeps each .ddf record's 20-byte
# header in a fixed pool of 1000 nodes; imported aliens add hundreds of
# records and exhausted it (null node written while loading a level).
name = 'sub_821AE518'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
old = '\tctx.r4.s64 = 1000;\n\t// bl 0x821a3028'
new = '\tctx.r4.s64 = 8000;\n\t// bl 0x821a3028'
if old in body:
    p.write_text(text[:start] + body.replace(old, new) + text[end:])
    changes += 1
elif new not in body:
    raise RuntimeError('Unexpected record pool size in ' + name)

# A laser beam's ray (sub_82109D70) also tests the capsule of the character
# that fires it and takes a negative distance from a start inside it, so an
# effect starting at an alien's eyes or hands is cut to nothing. Skip hits on
# the beam's owner (laser +72, set by sub_82134D40), as its damage test does.
name = 'sub_82109D70'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
old = '\tif (ctx.cr6.eq) goto loc_82109E6C;\n\t// lwz r7,0(r24)'
new = ('\tif (ctx.cr6.eq) goto loc_82109E6C;\n'
       '\tif (ctx.r7.u32 != 0 && ctx.r7.u32 == REX_LOAD_U32(ctx.r31.u32 + 72)) goto loc_82109E6C;  // Cosmic: not the owner.\n'
       '\t// lwz r7,0(r24)')
if new not in body:
    if body.count(old) != 1:
        raise RuntimeError('Unexpected laser ray body in ' + name)
    p.write_text(text[:start] + body.replace(old, new) + text[end:])
    changes += 1

# Double jump and glide (native-rex/src/glide_abilities.h): the player
# controller update adds the ability bits to imported aliens that carry Big
# Chill's glide settings. Earlier local builds also traced the jump code
# (jump_trace.h); remove those calls.
old_trace_calls = ('\tben10::jump_trace::Press(ctx.r3.u32, base);\n', '\tben10::jump_trace::Air(ctx.r31.u32, base);\n',
                   '\tben10::jump_trace::Input(ctx.r31.u32, base);\n')
for p in args.generated.glob('*.cpp'):
    text = p.read_text()
    cleaned = text
    for call in old_trace_calls:
        cleaned = cleaned.replace(call, '')
    cleaned = cleaned.replace('#include "../../src/jump_trace.h"\n', '')
    if cleaned != text:
        p.write_text(cleaned)
        changes += 1
name = 'sub_8212DAB0'
p = locate_functions(args.generated, [name])[name]
text = p.read_text()
start = text.index(f'DEFINE_REX_FUNC({name}) {{')
end = text.find('\nDEFINE_REX_FUNC(', start + 1)
if end < 0:
    end = len(text)
body = text[start:end]
anchor = 'loc_8212DB5C:\n'
hooked = anchor + '\tben10::glide_abilities::Grant(ctx.r31.u32, base);\n'
if hooked not in body:
    if body.count(anchor) != 1:
        raise RuntimeError('Unexpected jump input site in ' + name)
    body = body.replace(anchor, hooked)
    header = '#include "../../src/glide_abilities.h"\n'
    p.write_text((header if header not in text else '') + text[:start] + body + text[end:])
    changes += 1

subprocess.run([sys.executable, '-B', str(Path(__file__).with_name('apply_form_effects.py')),
                '--generated', str(args.generated.resolve())], check=True)
print('PC integration applied to',changes,'locally generated functions.')
