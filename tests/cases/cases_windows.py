"""The kind of Windows, with --format=coff. Doc 01 §6.3. That an archive of this kind stays one is in cases_read.py."""
import model
import objects
from cases_kinds import FILES, NO_FORMAT, holds
from harness import LLVM_BIN, case, true
from model import Member


@case(differs=NO_FORMAT)
def format_coff(t):
    """The kind of Windows: a second index, sorted by name, and long names that end in 0."""
    windows = [Member("w.obj", objects.coff("zoo", "a_name_with_more_than_8", "b"), ["zoo", "a_name_with_more_than_8", "b"]),
               Member("a_long_name_for_an_object.obj", objects.coff("aa"), ["aa"])]
    holds(t, "coff", model.coff, windows + FILES)


@case(differs=NO_FORMAT)
def format_coff_has_a_name_once(t):
    """In Windows's kind, a name that several members define is in both indexes once, for the first of them."""
    holds(t, "coff", model.coff, [Member("v.obj", objects.coff("same", "b"), ["same", "b"]), Member("w.obj", objects.coff("a", "same"), ["a", "same"])])


def of(machine, name, *symbols):
    return Member(name, objects.coff(*symbols, machine=machine), [symbol if isinstance(symbol, str) else symbol[0] for symbol in symbols], machine=machine)


def each_holds(t, *archives):
    for members in archives:
        (t.path / "x.a").unlink(missing_ok=True)
        holds(t, "coff", model.coff, members)


@case(differs=NO_FORMAT)
def format_coff_for_arm64ec(t):
    """Beside code for ARM64, the names of all other code are in a third index, `/<ECSYMBOLS>/`: those of ARM64EC, which has functions called `#f`, and of
    x86-64. A program that's made of these doesn't look into the others. Text and code for one of the two don't bring it about."""
    own, ec, x64 = of(model.ARM64, "own.obj", "value", "f"), of(model.ARM64EC, "a_long_name_for_an_object.obj", "value", "#f"), of(0x8664, "x64.obj", "value", "g", "a")
    text = Member("text", b"text")
    each_holds(t, [own, ec, text, x64], [ec, x64], [x64, own], [own, text], [x64, text])


@case(differs=NO_FORMAT)
def format_coff_for_arm64ec_lists_imports_twice(t):
    """What names a DLL for ARM64's own programs is for others too, and is in both indexes then, taken from ARM64's own object."""
    names = "__IMPORT_DESCRIPTOR_dll", "__NULL_IMPORT_DESCRIPTOR", "\x7fdll_NULL_THUNK_DATA"
    own, x64 = of(model.ARM64, "own.obj", *names, "__IMPORT_DESCRIPTOR", "f"), of(0x8664, "x64.obj", *names, "g")
    each_holds(t, [own, of(model.ARM64X, "x.obj", "h")], [x64, own], [own], [of(model.ARM64X, "x.obj", "h"), x64])


@case(differs=NO_FORMAT)
def format_coff_for_arm64ec_goes_by_the_triple_of_llvms_code(t):
    """LLVM's code says for which processor and system it is. The third index has only that for x86-64 and ARM64EC, and only the code for Windows on ARM64 brings it about."""
    x64, own = of(0x8664, "x64.obj", "g"), of(model.ARM64, "own.obj", "h")
    triples = {
        0x8664: ["x86_64-pc-windows-msvc", "x86_64-unknown-linux-gnu", "amd64-pc-windows-msvc", "x86_64h-apple-macosx", "arm64ec-pc-linux"],
        model.ARM64: ["aarch64-pc-windows-msvc19.33.0", "arm64-pc-win32", "arm64e-pc-windows", "arm64x-pc-windows"],
        model.ARM64EC: ["arm64ec-pc-windows-msvc", "arm64ec-uwp-windows"],
        0: ["", "i686-pc-windows-msvc", "thumbv7-pc-windows-msvc", "riscv64-unknown-elf", "wasm32-unknown-unknown", "x86_64_v3-pc-linux", "aarch64-unknown-linux-gnu", "arm64-apple-macosx",
            "aarch64-windows", "aarch64-pc-linux-windows", "aarch64_be-pc-windows", "aarch64--", "aarch64"],
    }
    for machine, all_of_it in triples.items():
        for triple in all_of_it:
            t.file("code.ll", f'target triple = "{triple}"\ndefine void @f() {{\n  ret void\n}}\n')
            t.command([str(LLVM_BIN / "llvm-as"), "code.ll", "-o", "code.obj"])
            code = Member("code.obj", t.bytes("code.obj"), ["f"], machine=machine)
            each_holds(t, [code, x64], [code, own], [own, x64, code], [code])


@case(differs={"gnu": "drops all indexes but the usual one, and no linker finds the names of ARM64EC then"})
def changing_an_archive_for_arm64ec(t):
    """The third index is made anew with every change, and goes when it isn't needed any more."""
    own, ec, x64 = of(model.ARM64, "own.obj", "value", "f"), of(model.ARM64EC, "ec.obj", "value", "#f"), of(0x8664, "x64.obj", "g")
    t.file("x.lib", model.coff([own, ec]))
    t.file("x64.obj", x64.data)
    t.good("r", "x.lib", "x64.obj")
    t.is_archive("x.lib", model.coff([own, ec, x64]))
    t.ranlib("x.lib")
    t.is_archive("x.lib", model.coff([own, ec, x64]))
    t.good("d", "x.lib", "ec.obj", "x64.obj")
    t.is_archive("x.lib", model.coff([own]))


@case(differs=NO_FORMAT)
def format_coff_without_an_index(t):
    """With S there's neither index, and the names in the table end as in the usual kind. The next change brings the indexes back."""
    one = Member("a_long_name_for_an_object.obj", objects.coff("aa"), ["aa"])
    t.file(one.name, one.data)
    t.file("b", "b\n")
    t.good("rcS", "--format=coff", "x.lib", one.name)
    t.is_archive("x.lib", model.coff([one], index=False))
    t.good("r", "--format=coff", "x.lib", "b")
    t.is_archive("x.lib", model.coff([one, Member("b", b"b\n")]))


@case(differs={**NO_FORMAT, "llvm": "lists them in the usual kind too"})
def format_coff_lists_weak_names(t):
    """In this kind both indexes have weak symbols that aren't defined, which say what to take if nobody else has the name. The usual index hasn't."""
    data = objects.coff("defined", ("maybe", 105, 0, 0, 1), ("wanted", 2, 0))
    t.file("w.obj", data)
    t.good("rc", "--format=coff", "x.lib", "w.obj")
    t.is_archive("x.lib", model.coff([Member("w.obj", data, ["defined", "maybe"])]))
    t.good("rc", "--format=gnu", "x.a", "w.obj")
    t.is_archive("x.a", model.gnu([Member("w.obj", data, ["defined"])]))


@case(differs={"gnu": "ends such a name at the slash"})
def windows_name_with_a_newline_behind_a_slash(t):
    """Behind two indexes, only a 0 ends a long name, whatever else is in it."""
    t.file("x.a", model.coff([Member("a_directory/\nand_a_name", b"1"), Member("another_name_that_is_long", b"2")]))
    t.says("t", "x.a", out="a_directory/\nand_a_name\nanother_name_that_is_long\n")


@case(differs={"gnu": "drops all indexes but the usual one", "llvm": "writes wrong places into the wide index"})
def changing_a_wide_archive_for_arm64ec(t):
    """An archive with an index of 64 bits has no second one, but the third one says too that it's of the kind of Windows, and it stays one."""
    own, x64 = of(model.ARM64, "own.obj", "value", "f"), of(0x8664, "x64_with_a_long_name.obj", "f", "g")
    text = Member("text", b"text")
    for m in (own, x64, text):
        t.file(m.name, m.data)
    t.good("qc", "--format=coff", "w.lib", own.name, x64.name, SYM64_THRESHOLD=1)
    t.is_archive("w.lib", model.coff([own, x64], wide=True))
    t.good("q", "w.lib", "text", SYM64_THRESHOLD=1)
    t.is_archive("w.lib", model.coff([own, x64, text], wide=True))
    t.good("s", "w.lib")
    t.is_archive("w.lib", model.coff([own, x64, text]))


@case(differs={"gnu": "drops it without a word", "llvm": "keeps it as it is, or can't read the archive"})
def other_special_members_of_windows(t):
    """Microsoft's tools write special members of which nobody else knows what they say. They're no members, and when the archive changes, a warning says that they're left out."""
    one = of(0x8664, "one.obj", "foo")
    whole = model.coff([one])
    at = whole.index(b"one.obj/")
    for name in ("/<HYBRIDMAP>/", "/<XFGHASHMAP>/"):
        t.file("x.lib", whole[:at] + model.header(name, 8, 0, 0, 0, 0) + b"whatever" + whole[at:])
        t.names("x.lib", "one.obj")
        ran = t.ar("s", "x.lib")
        true(ran.code == 0 and name.encode() in ran.err and b"NPKAR-ARC-020" in ran.err, f"a warning should name {name}:\n{ran}")
        t.is_archive("x.lib", whole)
