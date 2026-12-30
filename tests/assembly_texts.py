"""Random modules in the language of llvm-as, for tests/symbols.py (plan doc 03 §5): assembly outside of functions, and functions that are called in
ways that show in their names.

A text is made of labels, directives and instructions, with comments, quotes and single characters in odd places, for processors whose
assemblers take different characters for a comment and for the end of a statement.
"""

# for each triple: an instruction with a number in it, what begins a comment, and what ends a statement
TARGETS = {
    "x86_64-linux-gnu": ("mov $1, %eax", "#", ";"), "x86_64-pc-windows-msvc": ("mov $1, %eax", "#", ";"), "riscv64-linux-gnu": ("li a0, 1", "#", ";"),
    "aarch64-linux-gnu": ("mov w0, #1", "//", ";"), "arm64-apple-macosx": ("mov w0, #1", ";", "%%"), "armv7-linux-gnueabihf": ("mov r0, #1", "@", ";"),
    "arm64-apple-none-elf": ("mov w0, #1", "//", ";"), "mips-linux-gnu": ("li $4, 1", "#", ";"), "sparcv9-linux-gnu": ("mov 1, %o0", "!", ";"),
    "avr": ("ldi r16, 1", ";", "$"), "msp430-elf": ("mov #1, r4", ";", "{"), "hexagon-elf": ("{ r0 = #1 }", "//", ";"),
}
NAMES = ["a", "b", "c", "_d", "e.f", ".g", "h$i", "j1", '"k l"', '"m"', "K", '"n\\"o"']
BEHIND_LABELS = ["", "", "nop", ".byte 1", "# x: y", "# x: SPLIT b: ", ".byte ';'", ".byte '\"'", ".byte '#'", '.ascii "x; y: \\" "', ".byte '\\''"]


def statement(dice, target):
    # LLVM 20 forgets what `.set` defines on MIPS, though the object has it, and later versions don't
    instruction, name = TARGETS[target][0], dice.choice(NAMES)

    def blank():
        return dice.choice(["\t", "  ", " /* c; x: */ ", " /*\n .globl z\n*/ ", "/**/", "/*/ b: */"]) if dice.random() < 0.3 else " "
    if target == "hexagon-elf" and dice.random() < 0.2:
        return f"{{ {name}: nop }}"
    kind = dice.random()
    if kind < 0.3:
        return dice.choice([".globl", ".global", ".weak", ".GLOBL"]) + blank() + dice.choice([",", ", ", " , "]).join(dice.choice(NAMES) for _ in range(dice.randint(1, 3)))
    if kind < 0.55:
        return name + dice.choice(["", " "]) + ":" + blank() + dice.choice([*BEHIND_LABELS, instruction])
    if kind < 0.7:
        value = dice.choice(["1", "2+3", dice.choice(NAMES)])
        return name + blank() + "=" + blank() + value if dice.random() < 0.4 else dice.choice([".set" if target != "mips-linux-gnu" else ".equ", ".equ", ".equiv"]) + blank() + name + blank() + "," + blank() + value
    if kind < 0.8:
        return dice.choice([f".comm {name},4", f".symver {name}, " + dice.choice(["v@V1", "v@@V2", "v@@@V3", "w@V1"])])
    if kind < 0.85:
        return dice.choice([".hidden ", ".protected ", ".local ", ".end "]) + name
    return dice.choice([instruction, ".byte 1, 2", ".text", ".data", ".long 5", "", ".end"] if kind < 0.95 else ["", "nop", "# c: SPLIT .globl b SPLIT b:"])


def random_text(dice, target):
    _, comment, split = TARGETS[target]
    text = ""
    for _ in range(dice.randint(2, 9)):
        text += statement(dice, target).replace("SPLIT", split)
        if dice.random() < 0.2:
            text += " " + dice.choice([comment, "//"]) + " note: .globl a \n"
        else:
            text += dice.choice([split, "\n", "\n", f" {split} ", "\r\n", "\r"])
    return text


def module_with(target, text):
    """A module in the language of llvm-as that has nothing else in it."""
    quoted = "".join(c if " " <= c <= "~" and c not in '"\\' else f"\\{ord(c):02X}" for c in text)
    return f'target triple = "{target}"\nmodule asm "{quoted}"\n'


# for each system on x86 what LLVM's code says of its data
LAYOUTS = {
    "x86_64-linux-gnu": "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128",
    "i686-linux-gnu": "e-m:e-p:32:32-p270:32:32-p271:32:32-p272:64:64-i128:128-f64:32:64-f80:32-n8:16:32-S128",
    "x86_64-pc-windows-msvc": "e-m:w-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128",
    "i686-pc-windows-msvc": "e-m:x-p:32:32-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32-a:0:32-S32",
    "x86_64-apple-macosx": "e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128",
}
TYPES = ["i1", "i7", "i8", "i16", "i24", "i32", "i64", "i96", "i128", "half", "bfloat", "float", "double", "x86_fp80", "fp128", "ptr", "ptr"]
CALLS = ["x86_vectorcallcc", "x86_vectorcallcc", "x86_vectorcallcc", "x86_stdcallcc", "x86_fastcallcc", "x86_thiscallcc", ""]


def a_type(dice, depth=0):
    kind = dice.random()
    if kind < 0.6 or depth > 2:
        return dice.choice(TYPES)
    if kind < 0.75:
        return f"<{dice.randint(1, 9)} x {dice.choice(['i1', 'i8', 'i24', 'i32', 'i64', 'half', 'float', 'double', 'ptr'])}>"
    if kind < 0.85:
        return f"[{dice.randint(0, 5)} x {a_type(dice, depth + 1)}]"
    fields = "{ " + ", ".join(a_type(dice, depth + 1) for _ in range(dice.randint(0, 4))) + " }"
    return f"<{fields}>" if dice.random() < 0.3 else fields


def a_parameter(dice, number):
    kind = dice.random()
    if kind < 0.12:
        return f"ptr byval({dice.choice(['%A', '%B', '[3 x i16]'])}) align 4 %{number}"
    if kind < 0.2 and number == 0:
        return f"ptr sret(%A) %{number}"
    if kind < 0.3:
        return f'ptr nocapture readonly align 8 dereferenceable(16) "a"="b" "c" %{number}'
    return f"{a_type(dice)} %{number}"


def module_of_functions(dice, count):
    """A module with so many functions, each with parameters of any types and called in any way."""
    target = dice.choice(list(LAYOUTS))
    lines = [f'target datalayout = "{LAYOUTS[target]}"', f'target triple = "{target}"', "%A = type { i8, double, i16 }", "%B = type <{ i8, i64 }>"]
    for i in range(count):
        call, parameters = dice.choice(CALLS), [a_parameter(dice, k) for k in range(dice.randint(0, 4))]
        if dice.random() < 0.12 and call != "x86_thiscallcc":
            parameters.append("...")
        name = dice.choice(["f", "g_", "?h@", "\\01raw"]) + str(i)
        lines.append(f'define {call} void @"{name}"({", ".join(parameters)}) {{ ret void }}')
    return "\n".join(lines) + "\n"
