"""Random assembly as it may stand outside of functions, for tests/symbols.py (plan doc 03 §5).

A text is made of labels, directives and instructions, with comments, quotes and single characters in odd places, for processors whose
assemblers take different characters for a comment and for the end of a statement.
"""

# for each triple: an instruction with a number in it, what begins a comment, and what ends a statement
TARGETS = {
    "x86_64-linux-gnu": ("mov $1, %eax", "#", ";"), "x86_64-pc-windows-msvc": ("mov $1, %eax", "#", ";"), "riscv64-linux-gnu": ("li a0, 1", "#", ";"),
    "aarch64-linux-gnu": ("mov w0, #1", "//", ";"), "arm64-apple-macosx": ("mov w0, #1", ";", "%%"), "armv7-linux-gnueabihf": ("mov r0, #1", "@", ";"),
}
NAMES = ["a", "b", "c", "_d", "e.f", ".g", "h$i", "j1", '"k l"', '"m"', "K", '"n\\"o"']
BEHIND_LABELS = ["", "", "nop", ".byte 1", "# x: y", ".byte ';'", ".byte '\"'", ".byte '#'", '.ascii "x; y: \\" "', ".byte '\\''"]


def statement(dice, target):
    instruction, name = TARGETS[target][0], dice.choice(NAMES)

    def blank():
        return dice.choice(["\t", "  ", " /* c; x: */ ", " /*\n .globl z\n*/ ", "/**/"]) if dice.random() < 0.3 else " "
    kind = dice.random()
    if kind < 0.3:
        return dice.choice([".globl", ".global", ".weak", ".GLOBL"]) + blank() + dice.choice([",", ", ", " , "]).join(dice.choice(NAMES) for _ in range(dice.randint(1, 3)))
    if kind < 0.55:
        return name + dice.choice(["", " "]) + ":" + blank() + dice.choice([*BEHIND_LABELS, instruction])
    if kind < 0.7:
        value = dice.choice(["1", "2+3", dice.choice(NAMES)])
        return name + blank() + "=" + blank() + value if dice.random() < 0.4 else dice.choice([".set", ".equ", ".equiv"]) + blank() + name + blank() + "," + blank() + value
    if kind < 0.8:
        return dice.choice([f".comm {name},4", f".symver {name}, " + dice.choice(["v@V1", "v@@V2", "v@@@V3", "w@V1"])])
    if kind < 0.85:
        return dice.choice([".hidden ", ".protected ", ".local "]) + name
    return dice.choice([instruction, ".byte 1, 2", ".text", ".data", ".long 5", "", ".end"] if kind < 0.95 else ["", "nop", "# c: .globl b"])


def random_text(dice, target):
    _, comment, split = TARGETS[target]
    text = ""
    for _ in range(dice.randint(2, 9)):
        text += statement(dice, target)
        if dice.random() < 0.2:
            text += " " + dice.choice([comment, "//"]) + " note: .globl a \n"
        else:
            text += dice.choice([split, "\n", "\n", f" {split} ", "\r\n", "\r"])
    return text


def module_with(target, text):
    """A module in the language of llvm-as that has nothing else in it."""
    quoted = "".join(c if " " <= c <= "~" and c not in '"\\' else f"\\{ord(c):02X}" for c in text)
    return f'target triple = "{target}"\nmodule asm "{quoted}"\n'
