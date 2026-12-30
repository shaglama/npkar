"""What npkar says about an archive for other programs and for people in doubt: t --json and --check. Doc 02 §4.3, §8.3."""
import json
import struct

import model
import objects
from harness import LLVM_BIN, OLD, case, same, tools, true
from model import Member

NO_JSON = {"gnu": "has no --json", "llvm": "has no --json"}
NO_CHECK = {"gnu": "has no --check", "llvm": "has no --check"}


def objects_and_text(make=objects.elf):
    return [Member("one.o", make("foo", "bar"), ["foo", "bar"]), Member("a_text_with_a_long_name.txt", b"hello"), Member("two.o", make("bazz"), ["bazz"])]


@case(differs=NO_JSON)
def list_as_json(t):
    """t --json prints the members with all their fields, and the index, as one ArchiveListingV1. Bytes that are no UTF-8 stand as Python has them."""
    members = [Member("one.o", objects.elf("foo"), ["foo"], date=OLD, uid=1000, gid=100, mode=0o100755), Member('\u00fc\udcff "\n', b"x", date=-5)]
    data = model.gnu(members)
    t.file("x.a", data)
    got = json.loads(t.good("t", "--json", "x.a").out)
    size = len(members[0].data)
    first = data.index(b"one.o/")
    second = first + 60 + size + size % 2
    same(got, {"archive": "x.a", "kind": "Gnu", "size": len(data), "index": {"bits": 32, "symbols": [{"name": "foo", "member": 0}]}, "members": [
        {"name": "one.o", "header": first, "contents": first + 60, "size": size, "date": OLD, "owner": 1000, "group": 100, "mode": "100755"},
        {"name": '\u00fc\udcff "\n', "header": second, "contents": second + 60, "size": 1, "date": -5, "owner": 0, "group": 0, "mode": "644"}]}, "the list")
    t.file("y.a", model.gnu([]))
    same(json.loads(t.good("t", "--json", "y.a").out), {"archive": "y.a", "kind": "Gnu", "size": 8, "members": [], "index": None}, "that of an empty archive")


@case(differs=NO_JSON)
def list_as_json_of_every_kind(t):
    """The kind and the width of the index are said, and an index that Apple's tools have sorted by name is read as well."""
    elf, macho, coff = (objects_and_text(make) for make in (objects.elf, objects.macho, objects.coff))
    want = [["foo", 0], ["bar", 0], ["bazz", 2]]
    for data, kind, bits, symbols in ((model.gnu(elf, wide=True), "Gnu", 64, want), (model.bsd(elf), "Bsd", 32, want), (model.bsd(macho, darwin=True), "Darwin", 32, want),
                                      (model.bsd(macho, darwin=True, wide=True), "Darwin", 64, want), (model.coff(coff), "Coff", 32, want),
                                      (model.bsd(macho, darwin=True, by_name=True), "Darwin", 32, [["bar", 0], ["bazz", 2], ["foo", 0]])):
        t.file("x.a", data)
        got = json.loads(t.good("t", "--json", "x.a").out)
        same((got["kind"], got["index"]["bits"], [[s["name"], s["member"]] for s in got["index"]["symbols"]]), (kind, bits, symbols), "kind and index")
        same([m["name"] for m in got["members"]], [m.name for m in elf], "the members")


@case(differs=NO_JSON)
def list_as_json_of_a_thin_archive(t):
    """A member of a thin archive has the path of its file from here, and one of another archive the place of its header there."""
    t.file("sub/in.a", model.gnu([Member("b.o", b"12", date=OLD)]))
    t.file("sub/x.a", model.gnu([Member("a", b"1"), Member("in.a", b"12", inside=8), Member("in.a", b"12", inside=70)], thin=True))
    got = json.loads(t.good("t", "--json", "sub/x.a").out)
    same([{k: m.get(k) for k in ("name", "path", "inside", "contents", "size", "date")} for m in got["members"]], [
        {"name": "a", "path": "sub/a", "inside": None, "contents": None, "size": 1, "date": 0},
        {"name": "b.o", "path": "sub/in.a", "inside": 8, "contents": None, "size": 2, "date": OLD},
        {"name": "in.a:70", "path": "sub/in.a", "inside": 70, "contents": None, "size": 2, "date": 0}], "the members")


@case(differs=NO_JSON)
def list_as_json_of_some_members(t):
    """With names, only these members are listed, in the order of the names, and only their symbols."""
    t.file("x.a", model.gnu(objects_and_text()))
    ran = t.ar("t", "--json", "x.a", "two.o", "nobody", "one.o")
    true(ran.code == 0 and b"nobody" in ran.err, f"a name that isn't there is worth a warning:\n{ran}")
    got = json.loads(ran.out)
    same([m["name"] for m in got["members"]], ["two.o", "one.o"], "the members")
    same(sorted((s["name"], s["member"]) for s in got["index"]["symbols"]), [("bar", 1), ("bazz", 0), ("foo", 1)], "their symbols")


@case()
def json_goes_with_t(t):
    """--json with another operation is an error, and nothing is done. So it is with s, which makes an index and lists nothing."""
    t.files("a")
    t.refused("rc", "--json", "x.a", "a", code="CLI-005")
    true(not t.there("x.a"), "there's an archive")
    t.refused("-M", "--json", code="CLI-005")
    t.good("rc", "x.a", "a")
    t.refused("ts", "--json", "x.a", code="CLI-005")


@case()
def check_goes_with_nothing_else(t):
    """--check with a modifier that changes something is an error: it only looks."""
    t.files("a")
    t.good("rc", "x.a", "a")
    for words in (["-T"], ["-S"], ["-l", "text"], ["--format=bsd"], ["--output", "."]):
        t.refused("--check", *words, "x.a", code="CLI-005")

@case(differs=NO_CHECK)
def check_of_right_archives(t):
    """--check says nothing about archives as GNU ar, llvm-ar, Apple's tools and the BSDs' write them, and looks at all that it gets."""
    elf, macho, coff = (objects_and_text(make) for make in (objects.elf, objects.macho, objects.coff))
    texts = [Member("debian-binary", b"2.0\n"), Member("control.tar", b"xyz")]
    plain = model.gnu(texts).replace(b"debian-binary/", b"debian-binary ").replace(b"control.tar/", b"control.tar ")
    free = model.MAGIC + model.header("#1/14", 18) + b"with a space.c" + b"text"  # as FreeBSD has it, without zeros
    archives = [model.gnu([]), model.gnu(elf), model.gnu(elf, wide=True), model.bsd(elf), model.bsd(elf, wide=True), model.bsd(macho, darwin=True), model.bsd(macho, darwin=True, wide=True),
                model.bsd(macho, darwin=True, by_name=True), model.coff(coff), model.coff(coff, wide=True), plain, free]
    names = [t.file(f"{i}.a", data) for i, data in enumerate(archives)]
    t.says("--check", *names, out="")


# What's wrong, the bytes that are changed for it, what they become, and what has to be said about it
DAMAGE = [
    ("a field that's no number", b"644     5 ", b"64x     5 ", "the mode is `64x'"),
    ("a number behind a space", b"0     0     644     5 ", b" 0    0     644     5 ", "the owner is ` 0'"),
    ("the padding", b"hello\n", b"hello\0", "its odd length is filled with something else"), ("a name without a slash", b"one.o/", b"one.o ", "no slash follows its name"),
    ("a zero in a name", b"one.o/", b"on\0.o/", "a zero in its name"), ("a name for somebody else", b"one.o/     ", b"__.SYMDEF/ ", "it's taken for something else"),
    ("a name in the middle of another", b"/0   ", b"/3   ", "in the middle of another"), ("the table", b".txt/\n\n", b".txt/\nx", "follows the names"),
    ("a symbol that's another", b"foo\0bar\0", b"fox\0bar\0", "the index has `fox'"), ("symbols in another order", b"foo\0bar\0", b"bar\0foo\0", "in another order"),
    ("what's behind the names of the index", b"bazz\0\0", b"bazz\0x", "something else than zeros")]


@case(differs=NO_CHECK)
def check_finds_what_is_wrong(t):
    """--check finds what a reader passes over, says at which place it is, and writes nothing."""
    whole = model.gnu(objects_and_text())
    for what, old, new, about in DAMAGE:
        true(old in whole, f"{what}: {old} isn't in the archive")
        damaged = whole.replace(old, new, 1)
        t.file("x.a", damaged)
        t.refused("--check", "x.a", about=about, code="ARC-016")
        same(t.bytes("x.a"), damaged, "the archive")


@case(differs=NO_CHECK)
def check_compares_the_index_with_the_members(t):
    """An index that lacks a symbol, names a place without a member, isn't there, or is there for nothing, is a fault. Members of Windows are looked up
    in both indexes."""
    whole = model.gnu(objects_and_text())
    third = whole.index(b"two.o/").to_bytes(4, "big")
    t.file("x.a", whole.replace(third, b"\0\0\0\7", 1))
    ran = t.refused("--check", "x.a", about="`bazz' is at a place where no member begins", code="ARC-016")
    true(b"two.o: member at" in ran.err and b"doesn't have its symbol `bazz'" in ran.err, f"the member without its symbol is named:\n{ran}")
    t.file("y.a", model.gnu(objects_and_text(), index=False))
    t.refused("--check", "y.a", about="there's no index, though members have symbols: 2", code="ARC-016")
    t.file("z.a", model.gnu([Member("a", b"x", [])]))
    t.refused("--check", "z.a", about="no member is an object", code="ARC-016")
    whole = model.gnu([Member("a.o", objects.elf("foo"), ["foo"]), Member("b.o", objects.elf("bar"), ["bar"])])
    true(whole[80:88] == b"foo\0bar\0", "the names stand elsewhere")
    t.file("v.a", whole[:72] + whole[76:80] + whole[72:76] + b"bar\0foo\0" + whole[88:])
    t.refused("--check", "v.a", about="aren't in the order of the members", code="ARC-016")
    whole = model.coff(objects_and_text(objects.coff))
    numbers = b"\1\0\3\0\1\0bar\0bazz\0foo\0"
    t.file("u.lib", whole.replace(b"bazz\0foo\0\0", b"bazz\0foo\0x", 1))
    t.refused("--check", "u.lib", about="follows the names of the second index", code="ARC-016")
    t.file("u.a", model.bsd(objects_and_text()).replace(b"__.SYMDEF\0\0\0", b"__.SYMDEF\0XX", 1))
    t.refused("--check", "u.a", about="__.SYMDEF: member at 8: --check found a fault: something else than zeros follows its name", code="ARC-016")
    own, ec = (Member(f"{name}.obj", objects.coff(name, "both", machine=machine), [name, "both"], machine=machine) for name, machine in (("own", model.ARM64), ("ec", model.ARM64EC)))
    arm = model.coff([own, ec])
    t.file("v.a", arm)
    t.says("--check", "v.a", out="")
    same(json.loads(t.good("t", "--json", "v.a").out)["index"], {"bits": 32, "symbols": [{"name": "own", "member": 0}, {"name": "both", "member": 0}],
                                                                "ecSymbols": [{"name": "both", "member": 1}, {"name": "ec", "member": 1}]}, "the indexes")
    t.file("v.a", arm.replace(b"both\0ec\0", b"both\0ed\0"))
    t.refused("--check", "v.a", about="the third index has `ed'", code="ARC-016")
    t.file("v.a", model.coff([own, Member("ec.obj", ec.data, ec.symbols)]))
    t.refused("--check", "v.a", about="no third index", code="ARC-016")
    for old, new, about in ((numbers, b"\1\0\1\0" + numbers[4:], "where the first one doesn't"), (numbers, b"\3\0\1\0\1\0bazz\0bar\0foo\0", "aren't sorted"),
                            (b"\3\0\0\0", b"\2\0\0\0", "as many members")):
        true(old in whole, f"{old} isn't in the archive")
        t.file("w.a", whole.replace(old, new, 1))
        t.refused("--check", "w.a", about=about, code="ARC-016")


@case(differs=NO_CHECK)
def check_of_an_index_for_code_of_gcc(t):
    """If an object has GCC's own code and the machine's, the index may have the names of either. If it has nothing but GCC's, an index without its
    names is a fault: that's what an archiver makes that doesn't know such code, and then no linker finds them."""
    for name, option in (("both.o", "-ffat-lto-objects"), ("only.o", "-fno-fat-lto-objects")):
        t.compiled("gcc", name, "-flto", option)
    t.command([*tools("llvm")[0], "rc", "both.a", "both.o"])
    t.says("--check", "both.a", out="")
    # GCC's own list doesn't have what assembly outside of functions defines, and the machine's table does
    t.file("more.c", 'int f(void) { return 2; }\n__asm__(".globl one\\none: .long 1\\n");\n')
    t.command(["gcc", "-flto", "-ffat-lto-objects", "-c", "more.c"])
    t.command([*tools("llvm")[0], "rc", "more.a", "more.o"])
    t.says("--check", "more.a", out="")
    t.command([*tools("llvm")[0], "rcs", "only.a", "only.o"])
    t.refused("--check", "only.a", about="couldn't read that", code="ARC-016")


@case(differs=NO_CHECK)
def check_of_a_thin_archive(t):
    """Files that a thin archive misses, or whose size has changed since, and members that aren't in another archive any more are faults."""
    t.file("one", b"1")
    t.file("in.a", model.gnu([Member("b", b"12")]))
    members = [Member("one", b"1"), Member("in.a", b"12", inside=8)]
    t.file("x.a", model.gnu(members, thin=True))
    t.says("--check", "x.a", out="")
    t.file("y.a", model.gnu([Member("one", b"12"), Member("two", b"1"), Member("in.a", b"12", inside=70), Member("in.a", b"123", inside=8)], thin=True))
    said = t.refused("--check", "y.a", code="ARC-016").err.decode().splitlines()
    same([line.split("fault: ")[1] for line in said], ["it has 1 bytes, and the archive says 2", "its file can't be read: No such file or directory",
                                                       "no member begins at 70 of that archive", "it has 2 bytes, and the archive says 3"], "the faults")


@case(differs=NO_CHECK)
def check_goes_on(t):
    """--check looks at every archive, also behind one that isn't there or can't be read, and its exit code is that of the worst."""
    whole = model.gnu([Member("a", b"1")])
    t.file("good.a", whole)
    t.file("odd.a", whole[:-1])
    t.file("cut.a", whole[:-2])
    ran = t.refused("--check", "good.a", "missing.a", "cut.a", "odd.a", code="ARC-016", about="odd.a: a: member at 8")
    true(ran.code == 1 and b"NPKAR-FILE-005" in ran.err and b"NPKAR-ARC-003" in ran.err and b"good.a" not in ran.err, f"each archive has its message:\n{ran}")
    same(t.refused("--check", "missing.a").code, 2, "the exit code for one that isn't there")
    t.refused("--check", code="CLI-004")


@case(differs=NO_CHECK)
def check_of_an_index_for_code_of_clang(t):
    """If an ELF object has LLVM's own code beside the machine's, the order of the names that assembly defines may be any."""
    t.file("a.c", 'int tgt(void) { return 2; }\n__asm__(".globl asm_one\\nasm_one: .long 1\\n.globl asm_two\\n.set asm_two, 7\\n");\n')
    t.command([str(LLVM_BIN / "clang"), "-flto", "-ffat-lto-objects", "-c", "a.c"])
    t.command(["ar", "rc", "x.a", "a.o"])
    t.says("--check", "x.a", out="")


@case(differs=NO_JSON)
def index_whose_names_are_all_the_same_text(t):
    """An index that's sorted by name says for each symbol where its name is. If they all say the same place, a small file could ask for any amount of memory."""
    pairs, length = 20000, 200000
    body = struct.pack("<I", 8 * pairs) + bytes(8 * pairs) + struct.pack("<I", length) + b"n" * (length - 1) + b"\0"
    t.file("x.a", model.MAGIC + model.header("__.SYMDEF SORTED", len(body)) + body + model.header("a", 2) + b"hi")
    true(len(t.good("t", "--json", "x.a").out) < 1_000_000, "the list is far longer than the archive")
    t.refused("--check", "x.a", about="its names", code="ARC-016")


@case(differs=NO_CHECK)
def check_of_assembly_that_nobody_can_read(t):
    """If LLVM's code has assembly with conditions or macros in it, npkar can't tell which names it has, and doesn't call an index wrong for that."""
    t.file("c.c", 'asm(".if 0\\n.globl never\\nnever: ret\\n.endif\\n.globl there\\nthere: ret");\n')
    t.command([str(LLVM_BIN / "clang"), "-c", "-flto", "c.c", "-o", "c.o"])
    t.file("x.a", model.gnu([Member("c.o", t.bytes("c.o"), ["there"])]))
    t.says("--check", "x.a", out="")
