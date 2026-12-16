"""Skip model setup when the nullable resource lookup returns no object.

sub_821C8178 can leave r3 null. sub_821DF390 previously passed that result
through sub_821DC890 to sub_82242CB8, whose lwz r3,8(r3) faults on guest 0x8.
Take the existing absent-entry path instead. Why a particular resource is
unavailable remains a separate question.
"""
from generated_functions import locate_functions

NAME = "sub_821DF390"
OLD = (
    "ctx.lr = 0x821DF690;\n"
    "\tsub_821C8178(ctx, base);\n"
    "\t// addi r11,r27,171"
)
NEW = (
    "ctx.lr = 0x821DF690;\n"
    "\tsub_821C8178(ctx, base);\n"
    "\tif (ctx.r3.u32 == 0) goto loc_821DF81C;\n"
    "\t// addi r11,r27,171"
)


def apply(generated):
    path = locate_functions(generated, [NAME])[NAME]
    text = path.read_text()
    start = text.index(f"DEFINE_REX_FUNC({NAME}) {{")
    end = text.find("\nDEFINE_REX_FUNC(", start + 1)
    end = len(text) if end < 0 else end
    body = text[start:end]

    if NEW in body:
        return 0
    if body.count("loc_821DF81C:") != 1:
        raise RuntimeError(f"Unexpected shared absent-entry path in {NAME}")
    if body.count("if (ctx.cr6.eq) goto loc_821DF81C;") != 1:
        raise RuntimeError(f"Expected original null-entry branch in {NAME}")
    if body.count(OLD) != 1:
        raise RuntimeError(f"Unexpected generated lookup site in {NAME}")

    path.write_text(text[:start] + body.replace(OLD, NEW) + text[end:])
    return 1
