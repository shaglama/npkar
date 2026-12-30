"""The index of symbols, and what gets into it: doc 01 §3 and doc 03."""
import json
import os
import shutil
import struct

import ar_audit
import model
import objects
from harness import LLVM_BIN, OLD, case, same, true
from model import Member
from objects import ABS, COMMON, HIDDEN, INTERNAL, LOCAL, PROTECTED, UNDEF, UNIQUE, WEAK


def holds(t, members, *how):
    """An archive of these members has the bytes of the model."""
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", *how, "x.a", *[m.name for m in members])
    t.is_archive("x.a", model.gnu(members))


@case()
def index_of_two_objects(t):
    """The index has each symbol with the place of its member, in the order of members and symbols."""
    holds(t, [Member("o.o", objects.elf("foo", "bar"), ["foo", "bar"]), Member("p.o", objects.elf("a", "zz"), ["a", "zz"])])


@case()
def index_has_a_symbol_twice(t):
    """Two members that define one name are both in the index, the first one first."""
    holds(t, [Member("o.o", objects.elf("foo"), ["foo"]), Member("p.o", objects.elf("foo", "b"), ["foo", "b"])])


@case()
def index_of_every_kind_of_symbol(t):
    """What's defined and not local is in the index: weak, unique, common and absolute symbols too, whatever
    their visibility. What's undefined isn't."""
    one = objects.elf("global", ("local", LOCAL), ("undefined", 1, UNDEF), ("common", 1, COMMON), ("weak", WEAK),
                      ("weak_undefined", WEAK, UNDEF), ("absolute", 1, ABS), ("unique", UNIQUE), ("hidden", 1, 1, HIDDEN),
                      ("internal", 1, 1, INTERNAL), ("protected", 1, 1, PROTECTED), ("thread", 1, 1, 0, 6), ("ifunc", 1, 1, 0, 10))
    holds(t, [Member("o.o", one, ["global", "common", "weak", "absolute", "unique", "hidden", "internal", "protected", "thread", "ifunc"])])


@case()
def index_of_other_processors(t):
    """Objects with 32 or 64 bits, of either byte order and of any processor, share one index."""
    made = [("x86.o", dict(bits=32, machine=objects.EM_386)), ("arm.o", dict(machine=objects.EM_AARCH64)),
            ("ppc.o", dict(order=">", machine=objects.EM_PPC64)), ("old.o", dict(order=">", bits=32, machine=20))]
    holds(t, [Member(name, objects.elf("in_" + name[:3], **how), ["in_" + name[:3]]) for name, how in made])


@case(differs={"llvm": "pads an index without symbols to 8 bytes"})
def index_of_objects_with_odd_headers(t):
    """The number of sections may stand elsewhere, a program may have no sections, and one that doesn't matter may be
    wrong. An object without sections, a core file, and one of another version are files."""
    good = objects.elf("foo")
    beyond = good.replace(struct.pack("<QQ", 64, 8), struct.pack("<QQ", 64, 99999), 1)  # .text
    holds(t, [Member("many.o", objects.elf("foo", extended=True), ["foo"]), Member("many32.o", objects.elf("bar", extended=True, bits=32, order=">"), ["bar"]),
              Member("program", objects.elf(kind=2, headers=False), []), Member("bare.o", objects.elf(headers=False)),
              Member("core", objects.elf("foo", kind=4)), Member("other.o", good[:6] + b"\2" + good[7:])])
    t.file("beyond.o", beyond)
    t.ar("rc", "y.a", "beyond.o")  # GNU ar says something about it
    t.is_archive("y.a", model.gnu([Member("beyond.o", beyond, ["foo"])]))


@case(differs={"llvm": "pads an index without symbols to 8 bytes"})
def index_without_symbols(t):
    """If there's an object but no symbol, the index says 0 and nothing else."""
    holds(t, [Member("o.o", objects.elf(("local", LOCAL)), []), Member("a.txt", b"x")])


@case(differs={"llvm": "pads an index without symbols to 8 bytes"})
def index_of_a_stripped_object(t):
    """An object without a table of symbols is an object still."""
    holds(t, [Member("o.o", objects.elf(table=False), [])])


@case()
def no_index_without_objects(t):
    """If no member is an object, s makes no index."""
    t.file("a.txt", "x")
    t.good("rcs", "x.a", "a.txt")
    t.is_archive("x.a", model.gnu([Member("a.txt", b"x")]))


@case()
def index_left_out_with_S(t):
    """S leaves the index out, s adds it later, and the archive is the same as with it from the start."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    t.good("rcS", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([member], index=False))
    t.good("s", "x.a")
    t.is_archive("x.a", model.gnu([member]))


@case()
def index_is_dropped_with_S(t):
    """S takes away an index that was there."""
    members = [Member("o.o", objects.elf("foo"), ["foo"]), Member("p.o", objects.elf("bar"), ["bar"])]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", "o.o")
    t.good("rS", "x.a", "p.o")
    t.is_archive("x.a", model.gnu(members, index=False))


@case()
def last_of_s_and_S_counts(t):
    """If both are there, the last one counts."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    t.good("rcSs", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([member]))
    t.good("rcsS", "y.a", "o.o")
    t.is_archive("y.a", model.gnu([member], index=False))


@case()
def index_follows_every_change(t):
    """Replacing, moving and deleting members make the index anew, without s."""
    one, two, new = (Member(n, objects.elf(s), [s]) for n, s in (("o.o", "foo"), ("p.o", "bar"), ("o.o", "newer_name")))
    for m in (one, two):
        t.file(m.name, m.data)
    t.good("rc", "x.a", "o.o", "p.o")
    t.good("m", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([two, one]))
    t.file("o.o", new.data)
    t.good("r", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([two, new]))
    t.good("d", "x.a", "p.o")
    t.is_archive("x.a", model.gnu([new]))
    t.good("d", "x.a", "o.o")
    t.is_archive("x.a", b"!<arch>\n")


@case()
def ranlib_adds_an_index(t):
    """ranlib does what s does, without a word."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    t.good("rcS", "x.a", "o.o")
    ran = t.ranlib("x.a")
    same((ran.code, ran.out, ran.err), (0, b"", b""), "how ranlib ends")
    t.is_archive("x.a", model.gnu([member]))


@case()
def ranlib_twice_changes_nothing(t):
    """An archive whose index is right has the same bytes afterwards."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    t.good("rc", "x.a", "o.o")
    t.ranlib("x.a")
    t.ranlib("-D", "x.a")
    t.is_archive("x.a", model.gnu([member]))


@case()
def ranlib_takes_several_archives(t):
    """Each archive that's named gets its index."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    for name in ("x.a", "y.a"):
        t.good("rcS", name, "o.o")
    same(t.ranlib("x.a", "y.a").code, 0, "the exit code")
    for name in ("x.a", "y.a"):
        t.is_archive(name, model.gnu([member]))


@case()
def folder_that_is_called_ranlib(t):
    """Only the last part of the program's own name says that it's ranlib."""
    t.file("a", "x")
    (t.path / "ranlib-tools").mkdir()
    (t.path / "ranlib-tools/ar").symlink_to(shutil.which(t.archiver[0]))
    same(t.command(["ranlib-tools/ar", "rc", "x.a", "a"]).code, 0, "the exit code")
    t.names("x.a", "a")


@case()
def ranlib_refuses_what_is_no_archive(t):
    """A missing file, an object, and no name at all are errors."""
    t.file("o.o", objects.elf("foo"))
    t.refused("missing.a", ranlib=True, about="missing.a")
    t.refused("o.o", ranlib=True, about="o.o")
    t.refused(ranlib=True)


@case(differs={"llvm": "stops at the first that it can't read"})
def ranlib_goes_on_without_some(t):
    """An archive that isn't there, a directory and an empty file are errors, but don't keep the others from their index. A file that's no archive does."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", member.data)
    t.file("empty.a", "")
    (t.path / "folder").mkdir()
    for wrong in ("missing.a", "empty.a", "folder"):
        t.good("rcS", "x.a", "o.o")
        ran = t.ranlib(wrong, "x.a")
        true(ran.code > 0, f"this should fail:\n{ran}")
        t.is_archive("x.a", model.gnu([member]))
        os.remove(t.path / "x.a")
    t.good("rcS", "x.a", "o.o")
    t.refused("o.o", "x.a", ranlib=True, about="o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", member.data)]))


@case(differs={"gnu": "has no such variable", "llvm": "fills the index to an even length only"})
def index_with_64_bits(t):
    """When a member stands beyond what 32 bits can say, the index is /SYM64/ with 64 bits, filled to a multiple of 8. SYM64_THRESHOLD
    lowers that limit, for tests."""
    members = [Member("o.o", objects.elf("foo", "bar"), ["foo", "bar"]), Member("p.o", objects.elf("b"), ["b"])]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", "o.o", "p.o", SYM64_THRESHOLD=1)
    t.is_archive("x.a", model.gnu(members, wide=True))
    last = model.gnu(members).index(b"p.o/")  # the first place that's too far away counts, and not the one in front of it
    for limit, wide in ((last, True), (last + 1, False)):
        t.good("s", "x.a", SYM64_THRESHOLD=limit)
        t.is_archive("x.a", model.gnu(members, wide=wide))


@case(differs={"llvm": "goes on with 64 bits"})
def index_with_64_bits_isnt_kept(t):
    """An archive with such an index is read, and gets the usual one when it's changed, if that's enough."""
    one, two = Member("o.o", objects.elf("foo", "bar"), ["foo", "bar"]), Member("p.o", objects.elf("b"), ["b"])
    t.file("x.a", model.gnu([one], wide=True))
    t.file("p.o", two.data)
    t.names("x.a", "o.o")
    t.good("r", "x.a", "p.o")
    t.is_archive("x.a", model.gnu([one, two]))


@case(differs={"llvm": "makes an archive of the kind of Windows"})
def index_of_windows_objects(t):
    """In the usual kind of archive, Windows objects have their external and common symbols in the index."""
    one = objects.coff("short", "a_name_with_more_than_8", ("static", 3), ("undefined", 2, 0), ("common", 2, 0, 16), ("weak", 105, 0))
    holds(t, [Member("w.obj", one, ["short", "a_name_with_more_than_8", "common"]), Member("v.obj", objects.coff("b", machine=0x14C), ["b"])])


@case(differs={"gnu": "has the names of sections in the index too", "llvm": "makes an archive of the kind of Windows"})
def index_of_an_import_library(t):
    """A short import object has the name with __imp_ in front in the index, and for code the name itself too."""
    holds(t, [Member("f.obj", objects.coff_import("func"), ["__imp_func", "func"]),
              Member("s.obj", objects.coff_import("_func@4", kind=3), ["__imp__func@4", "_func@4"]),
              Member("d.obj", objects.coff_import("data", data=True), ["__imp_data"])])


@case(differs={"gnu": "doesn't know such objects"})
def index_of_macos_objects_among_others(t):
    """In an archive of the usual kind, objects of macOS count like any others."""
    one = objects.macho("_defined", ("_common", 1, 0, 8), ("_undefined", 1, 0), ("_local", 0x0E), ("_private", 0x1F), ("_debug", 0x2F))
    holds(t, [Member("o.o", objects.elf("foo"), ["foo"]), Member("m.o", one, ["_defined", "_common", "_private"]),
              Member("old.o", objects.macho("_old", bits=32), ["_old"])])


@case(differs={"gnu": "takes it for an object without symbols, and its plugin complains on standard output", "llvm": "refuses it"})
def broken_object_is_just_a_file(t):
    """What begins like an object but isn't one goes into the archive like any file."""
    holds(t, [Member("cut.o", objects.elf("foo")[:40]), Member("a.txt", b"x")])


@case(differs={"llvm": "has only the name that GCC marks such objects with"})
def index_of_gccs_own_code(t):
    """An object that GCC wrote for its link-time optimization has the symbols of the code in it in the index."""
    t.compiled("gcc", "o.o", "-flto", "-O1")
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", t.bytes("o.o"), ["fun", "var"])]))


@case(differs={"llvm": "lists what the first one defines"})
def index_of_several_lists_of_gcc(t):
    """`ld -r` puts the lists of several files with GCC's own code into one. A name counts once then, where it stands first, whichever list defines it."""
    data = objects.elf("slim", more=[objects.gcc_list("one", ("two", 2), "three", "one", part="1"), objects.gcc_list("three", "two", ("four", 1), part="2")])
    t.file("o.o", data)
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", data, ["one", "two", "three", "four"])]))
    for more, names in (([], ["one", "two", "one"]), ([(".gnu.lto_.ext_symtab.1", 1, 0, b"")], ["one", "two"])):  # and one of another kind has the same effect
        data = objects.elf("slim", more=[*more, objects.gcc_list("one", "two", "one", part="1")])
        t.file("o.o", data)
        t.good("r", "x.a", "o.o")
        t.is_archive("x.a", model.gnu([Member("o.o", data, names)]))


@case()
def index_of_llvms_own_code(t):
    """The same for LLVM's bitcode."""
    t.compiled(str(LLVM_BIN / "clang"), "o.o", "-flto", "-O1")
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", t.bytes("o.o"), ["fun", "var"])]))


@case(differs={"llvm": "takes the symbols that the machine code has"})
def index_of_gccs_code_beside_machine_code(t):
    """If an object has both, the symbols of GCC's own code count, in their order."""
    source = "int second; int first(void) { return second; }\nint third = 3;\n"
    t.file("source.c", source)
    t.command(["gcc", "-c", "-flto", "-ffat-lto-objects", "-O0", "source.c", "-o", "o.o"])
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", t.bytes("o.o"), ["first", "second", "third"])]))


@case()
def index_of_assembly_in_llvms_code(t):
    """LLVM's code may hold assembly, whose symbols count too. They come last."""
    t.file("source.c", 'asm(".globl from_asm\\nfrom_asm: ret\\n"); int var; int fun(void) { return var; }\n')
    t.command([str(LLVM_BIN / "clang"), "-c", "-flto", "source.c", "-o", "o.o"])
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", t.bytes("o.o"), ["fun", "var", "from_asm"])]))


@case()
def index_of_more_assembly_in_llvms_code(t):
    """Whatever plain text makes global and defines counts, and what it only mentions doesn't. The order is LLVM's own affair."""
    t.file("source.c", 'asm(".globl label, equal\\nlabel: ret; .globl second\\nsecond: nop # .globl no\\nequal = 5\\n.weak both\\n.comm both,4\\n"'
                       '".globl nowhere\\n.symver label, label@V1\\nlocal: .string \\"; .globl local\\"\\n"); int fun(void) { return 1; }\n')
    t.command([str(LLVM_BIN / "clang"), "-c", "-flto", "source.c", "-o", "o.o"])
    t.good("rc", "x.a", "o.o")
    same(sorted(s["name"] for s in ar_audit.listing(t.path / "x.a")["index"]["symbols"]), ["both", "equal", "fun", "label", "label@V1", "second"], "the names in the index")


@case(differs={"llvm": "takes the symbols that the machine code has"})
def index_of_llvms_code_beside_machine_code(t):
    """If an ELF object has LLVM's code in a section, that counts, in its order."""
    t.file("source.c", "int second; int first(void) { return second; }\nint third = 3; int last(void) { return 1; }\n")
    t.command([str(LLVM_BIN / "clang"), "-c", "-flto", "-ffat-lto-objects", "-O0", "source.c", "-o", "o.o"])
    t.good("rc", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([Member("o.o", t.bytes("o.o"), ["first", "last", "second", "third"])]))


@case(differs={"llvm": "takes the symbols that the machine code has"})
def index_of_joined_objects_with_gccs_code(t):
    """`ld -r` makes one object of some with GCC's own code and some without. All names count: first those of GCC's code, and then those of the others."""
    for name, text in (("one", "int one(void) { return 1; } __attribute__((weak)) int both;"), ("two", "int two(void) { return 2; } __attribute__((weak)) int both;")):
        t.file(f"{name}.c", text)
        t.command(["gcc", "-c", "-flto", "-ffat-lto-objects", f"{name}.c", "-o", f"{name}_lto.o"])
        t.command(["gcc", "-c", f"{name}.c", "-o", f"{name}.o"])
    t.command(["ld", "-r", "one_lto.o", "two.o", "-o", "joined.o"])
    t.command(["ld", "-r", "one_lto.o", "two_lto.o", "-o", "all_lto.o"])
    t.good("rc", "x.a", "joined.o", "all_lto.o")
    t.is_archive("x.a", model.gnu([Member("joined.o", t.bytes("joined.o"), ["one", "both", "two", "both"]), Member("all_lto.o", t.bytes("all_lto.o"), ["one", "both", "two"])]))


@case(differs={"gnu": "leaves out what the second object defines, or all names", "llvm": "takes the symbols that the machine code has"})
def index_of_joined_objects_with_llvms_code(t):
    """In an object that `ld -r` has made of several, LLVM's code is that of a part only, or can't be read. So its own table counts, which has all names. If there's GCC's code too, its names come first, and then those that it doesn't have."""
    clang = str(LLVM_BIN / "clang")
    for name in ("one", "two"):
        t.file(f"{name}.c", f"int {name}(void) {{ return 1; }}")
        t.command([clang, "-c", "-flto", "-ffat-lto-objects", f"{name}.c", "-o", f"{name}_lto.o"])
        t.command([clang, "-c", f"{name}.c", "-o", f"{name}.o"])
    members = []
    t.file("three.c", "int three(void) { return 1; }")
    t.command(["gcc", "-c", "-flto", "-ffat-lto-objects", "three.c", "-o", "three_gcc.o"])
    for name, parts, want in (("joined.o", ["one_lto.o", "two.o"], ["two", "one"]), ("all_lto.o", ["one_lto.o", "two_lto.o"], ["two", "one"]), ("gcc_too.o", ["one_lto.o", "three_gcc.o"], ["three", "one"]), ("all_three.o", ["one_lto.o", "two.o", "three_gcc.o"], ["three", "two", "one"])):
        t.command(["ld", "-r", *parts, "-o", name])
        members.append(Member(name, t.bytes(name), want))
    t.good("rc", "x.a", *[m.name for m in members])
    t.is_archive("x.a", model.gnu(members))


@case(differs={"gnu": "lists the names in GCC's code alone", "llvm": "takes the symbols that the machine code has"})
def index_of_objects_joined_by_lld(t):
    """`ld.lld -r` joins objects with GCC's code and others without a section that tells them apart. The object's own table has the names of the others. If all have GCC's code, that alone counts, as ever."""
    texts = {"one": "int one(void) { return 1; }", "two": 'asm(".globl from_asm; from_asm:"); int two(void) { return 2; }'}
    for name, text in texts.items():
        t.file(f"{name}.c", text)
        t.command(["gcc", "-c", "-flto", "-ffat-lto-objects", f"{name}.c", "-o", f"{name}_lto.o"])
        t.command(["gcc", "-c", f"{name}.c", "-o", f"{name}.o"])
    lld = str(LLVM_BIN / "ld.lld")
    t.command([lld, "-r", "one_lto.o", "two.o", "-o", "joined.o"])
    t.command([lld, "-r", "one_lto.o", "two_lto.o", "-o", "all_lto.o"])
    t.good("rc", "x.a", "joined.o", "all_lto.o")
    names = {}
    for symbol in ar_audit.listing(t.path / "x.a")["index"]["symbols"]:
        names.setdefault(symbol["member"], []).append(symbol["name"])
    same([sorted(names[0]), sorted(names[1])], [["from_asm", "one", "two"], ["one", "two"]], "the names of the two objects")


@case()
def index_of_modules_with_a_table_each(t):
    """`llvm-cat -b` puts modules one behind the other, each with its own table of names. All count."""
    for name in ("one", "two"):
        t.file(f"{name}.c", f"int {name}(void) {{ return 1; }}")
        t.command([str(LLVM_BIN / "clang"), "-c", "-flto", f"{name}.c", "-o", f"{name}.o"])
    t.command([str(LLVM_BIN / "llvm-cat"), "-b", "one.o", "two.o", "-o", "both.o"])
    t.good("rc", "x.a", "both.o")
    t.is_archive("x.a", model.gnu([Member("both.o", t.bytes("both.o"), ["one", "two"])]))


@case()
def index_of_assembly_for_other_processors(t):
    """What begins a comment in assembly and what ends a statement depends on the processor. In quotes it's text, and a single character is no quote. Whatever stands behind `.end` isn't read."""
    texts = {
        "x86_64-linux-gnu": (".globl a, b; a: cmpb $'#', %al; .GLOBL /* why */ c\nc: b: .byte '\"'; .globl d; d: # e: \n.globl e\n.end\ne:", "abcd"),
        "aarch64-linux-gnu": (".globl a; a: mov w0, #1; .globl b; b: ret // c:\n.globl c, d\n# c:\nd: /* \n c: */ ret", "abd"),
        "armv7-linux-gnueabihf": (".globl a; a: mov r0, #1; .globl b; b: bx lr @ c:\n.globl c, d\n# c: ; c:\nd: # c: ; c:", "abcd"),
        "arm64-apple-macosx": (".globl a %% a: mov w0, #1 %% .globl b %% b: ret ; c:\n.globl c", "ab"),
        "sparcv9-linux-gnu": (".globl a, b; a: nop ! b:\n.globl c; c:", "ac"),
        "mips-linux-gnu": (".globl a, b, c; .ent a; a: nop; .end a; b: li $4, 1 # c:", "ab"),
        "arm64-apple-none-elf": (".globl a; a: mov w0, #1; .globl b; b: ret // c:\n.globl c", "ab"),
    }
    for system, (text, want) in texts.items():
        t.file("code.c", f"asm({json.dumps(text)});")
        t.command([str(LLVM_BIN / "clang"), "-target", system, "-flto", "-c", "code.c", "-o", "code.o"])
        t.good("rcD", f"{system}.a", "code.o")
        same(sorted(s["name"] for s in ar_audit.listing(t.path / f"{system}.a")["index"]["symbols"]), list(want), f"the names for {system}")


@case()
def index_of_functions_that_say_how_theyre_called(t):
    """With `vectorcall`, the machine has the bytes of a function's arguments behind its name, each filled up to the size of a pointer. LLVM's code has only the name and the types."""
    t.file("source.c", "#define V __attribute__((vectorcall))\nstruct big { char a; double b; short c; };\nV int none(void) { return 1; }\nV int two(char a, double b) { return a; }\n"
                       "V int text(const char *s, __int128 n) { return *s; }\nV struct big large(struct big x, int y) { return x; }\nint plain(int a) { return a; }\n")
    t.file("small.c", "#define V __attribute__((vectorcall))\nstruct mixed { char a; long long b; char c[30]; };\nV int two(char a, int b) { return a; }\nV int by_value(struct mixed x, int y) { return y; }\n")
    for system, source, some in (("x86_64-linux-gnu", "source.c", {"none@@0", "two@@16", "plain"}), ("i686-linux-gnu", "small.c", {"two@@8", "by_value@@48"})):
        names = {}
        for level in ("-flto", "-c"):
            t.command([str(LLVM_BIN / "clang"), "-target", system, "-c", level, source, "-o", "o.o"])
            t.good("rcD", f"{system}{level}.a", "o.o")
            names[level] = sorted(s["name"] for s in ar_audit.listing(t.path / f"{system}{level}.a")["index"]["symbols"])
        same(names["-flto"], names["-c"], f"the names in LLVM's code for {system}, beside those of the machine")
        true(some <= set(names["-c"]), f"the machine's names are {names['-c']}")


@case()
def index_of_versions_in_llvms_code(t):
    """`.symver` gives what's offered another name with a version, once. `@@@` stands for `@@` there."""
    t.file("source.c", 'asm(".symver fun, api@V1\\n.symver fun, api@@@V2\\n.symver fun, api@V1\\n.symver local, api@V3\\nlocal: ret\\n.symver other, api@V4");'
                       " int other(void); int fun(void) { return other(); }\n")
    t.command([str(LLVM_BIN / "clang"), "-c", "-flto", "-fPIC", "source.c", "-o", "o.o"])
    t.good("rc", "x.a", "o.o")
    same(sorted(s["name"] for s in ar_audit.listing(t.path / "x.a")["index"]["symbols"]), ["api@@V2", "api@V1", "fun"], "the names in the index")


@case(differs={"llvm": "takes the symbols that the machine code has"})
def index_of_gccs_code_for_windows(t):
    """GCC's own code counts in Windows objects too, where its sections have long names."""
    t.file("source.c", "int one(void) { return 1; }\nint two = 2;\n")
    t.command(["gcc", "-c", "-flto", "source.c", "-o", "elf.o"])
    t.command(["objcopy", "-O", "pe-x86-64", "elf.o", "one.obj"])
    t.good("rc", "x.a", "one.obj")
    t.is_archive("x.a", model.gnu([Member("one.obj", t.bytes("one.obj"), ["one", "two"])]))


@case(differs={"llvm": "takes the symbols that the machine code has"})
def index_of_joined_windows_objects_with_gccs_code(t):
    """`ld -r` does with Windows objects what it does with others: GCC's names come first, and then those of the objects without its code."""
    t.file("one.c", "int one(void) { return 1; }\n")
    t.command(["gcc", "-c", "-flto", "one.c", "-o", "elf.o"])
    t.command(["objcopy", "-O", "pe-x86-64", "elf.o", "one.obj"])
    t.file("two.obj", objects.coff("two", "a_name_with_more_than_8"))
    t.command(["ld", "-r", "-m", "i386pep", "one.obj", "two.obj", "-o", "both.obj"])
    t.good("rc", "x.a", "both.obj")
    t.is_archive("x.a", model.gnu([Member("both.obj", t.bytes("both.obj"), ["one", "two", "a_name_with_more_than_8"])]))


@case(differs={"llvm": "makes an archive of the kind of Windows"})
def index_of_programs_of_windows(t):
    """A program or DLL is an object with something in front, and `ld -r` leaves a program's header in its objects. All their symbols count."""
    one, two = objects.coff("foo", "a_name_with_more_than_8"), objects.coff("bar", machine=0x14C)
    holds(t, [Member("one.exe", objects.windows_program(one), ["foo", "a_name_with_more_than_8"]), Member("two.dll", objects.windows_program(two, wide=False), ["bar"]),
              Member("joined.obj", objects.coff_with_more(one), ["foo", "a_name_with_more_than_8"])])


@case(differs={"llvm": "makes an archive of the kind of Windows"})
def index_of_resources_of_windows(t):
    """An object of resources has nothing to offer, but it's an object. Its table of long names has the length 0."""
    holds(t, [Member("resources.obj", objects.coff(("res", 3), "foo")[:-4] + bytes(4), ["foo"])])


@case(differs={"gnu": "can't read objects for ARM", "llvm": "makes an archive of the kind of Windows"})
def index_of_windows_objects_for_arm(t):
    """Windows objects count whatever their processor."""
    holds(t, [Member("w.obj", objects.coff("foo", machine=0xAA64), ["foo"])])


@case(differs={"llvm": "makes an archive of the kind of Windows"})
def index_of_windows_objects_with_many_sections(t):
    """The form for more than 65,279 sections has another header and longer rows. Records that say more about a symbol aren't symbols."""
    one = objects.coff("short", "a_name_with_more_than_8", ("more", 2, 1, 0, 2), ("undefined", 2, 0), ("common", 2, 0, 16), ("absolute", 2, -1), big=True)
    holds(t, [Member("big.obj", one, ["short", "a_name_with_more_than_8", "more", "common", "absolute"]),
              Member("small.obj", objects.coff(("more", 2, 1, 0, 3), "b"), ["more", "b"])])


@case(differs={"gnu": "makes an index for what it can't read, and complains on standard output", "llvm": "makes an archive of the kind of Windows"})
def windows_objects_with_odd_headers(t):
    """An optional header is for programs, and tables that lie outside make a file of it. Bytes that aren't read may be wrong."""
    good = objects.coff("foo", "a_name_with_more_than_8")
    holds(t, [Member("program", good[:16] + b"\4\0" + good[18:]), Member("sections", good[:2] + b"\x63\0" + good[4:]),
              Member("contents.obj", good[:40] + b"\xff\xff\0\0" + good[44:], ["foo", "a_name_with_more_than_8"]),
              Member("text", b"d\x86 is how this text begins, and it isn't an object of Windows for all that.\n")])


@case(differs={"llvm": "makes an archive of the kind of Windows"})
def index_of_weak_windows_symbols(t):
    """A weak external of Windows is in the index if it has a section. That holds for a member of a library that's added in a script as well."""
    members = [Member("w.obj", objects.coff("a", ("weak_here", 105, 1), ("weak_elsewhere", 105, 0, 0, 1)), ["a", "weak_here"])]
    holds(t, members)
    t.good("-M", given=b"create library.a\naddlib x.a\nsave\n")
    t.is_archive("library.a", model.gnu(members))


@case(differs={"gnu": "takes it for an object, and makes an empty index"})
def text_that_a_loader_reads_is_a_file(t):
    """S-records and Intel hex are text, and have no symbols."""
    t.file("a.srec", "S0030000FC\nS1050000C30037\nS9030000FC\n")
    t.file("a.hex", ":01000000C33C\n:00000001FF\n")
    t.good("rc", "x.a", "a.srec", "a.hex")
    t.is_archive("x.a", model.gnu([Member(n, t.bytes(n)) for n in ("a.srec", "a.hex")]))


@case()
def ranlib_stops_at_an_error(t):
    """If one of several archives is none, those behind it aren't done."""
    member = Member("o.o", objects.elf("foo"), ["foo"])
    for name in ("x.a", "y.a"):
        t.file(name, model.gnu([member], index=False))
    t.files("b")
    t.refused("x.a", "b", "y.a", ranlib=True, about="b")
    t.is_archive("x.a", model.gnu([member]))
    t.is_archive("y.a", model.gnu([member], index=False))


@case(differs={"gnu": "says so, makes the index and succeeds"})
def ranlib_with_an_unknown_option(t):
    """An option that ranlib doesn't know is an error."""
    t.file("x.a", model.gnu([Member("o.o", objects.elf("foo"), ["foo"])], index=False))
    before = t.bytes("x.a")
    t.refused("-c", "x.a", ranlib=True)
    t.is_archive("x.a", before)


@case(differs={"llvm": "wants whole words"})
def ranlib_ends_with_the_first_such_letter(t):
    """-v, -V, -h and -H end ranlib at once, so -version works as well."""
    t.file("o.o", objects.elf("foo"))
    t.good("rcS", "x.a", "o.o")
    before = t.bytes("x.a")
    for word in ("-version", "-vX", "-hX", "-DVX"):
        ran = t.ranlib(word, "x.a")
        same((ran.code, bool(ran.out)), (0, True), f"how ranlib {word} ends")
    t.is_archive("x.a", before)


@case(differs={"llvm": "has no -t"})
def ranlib_gives_the_date_of_now(t):
    """-t sets the date of the file and leaves what's in it alone. Without an index it's an error."""
    one = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("x.a", model.gnu([one]))
    same(t.ranlib("-t", "x.a").code, 0, "the exit code")
    t.is_archive("x.a", model.gnu([one]))
    true(t.stat("x.a").st_mtime > OLD + 1000, "the date should be now")
    t.file("y.a", model.gnu([one], index=False))
    t.refused("-t", "y.a", ranlib=True)
