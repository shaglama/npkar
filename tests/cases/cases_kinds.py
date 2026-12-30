"""The kinds of the BSDs, macOS and Windows, with --format. Doc 01 §6. GNU ar has no such option."""
import dataclasses
import os

import model
import objects
from harness import OLD, case, same
from model import Member

NO_FORMAT = {"gnu": "has no --format"}
FILES = [Member("a.txt", b"hello\n"), Member("odd", b"123"), Member("sixteen_chars_xx", b"1"), Member("with space", b"2")]
OBJECTS = [Member("o.o", objects.elf("foo", "bar"), ["foo", "bar"]), Member("a_long_name_for_an_object.o", objects.elf("a", "zz") + b"x", ["a", "zz"])]


def holds(t, kind, write, members):
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", f"--format={kind}", "x.a", *[m.name for m in members])
    t.is_archive("x.a", write(members))


@case(differs=NO_FORMAT)
def format_gnu(t):
    """--format=gnu is the usual kind."""
    holds(t, "gnu", model.gnu, FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_bsd(t):
    """The BSDs' kind: names in front of the contents, which begin at a multiple of 8, and __.SYMDEF."""
    holds(t, "bsd", model.bsd, FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_bsd_without_objects(t):
    """Without objects there's no index in it."""
    holds(t, "bsd", model.bsd, FILES)


@case(differs=NO_FORMAT)
def format_darwin(t):
    """The kind of macOS: contents are filled up to a multiple of 8, and the size counts that."""
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_darwin_without_objects(t):
    """It has an index in any case."""
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), FILES)


@case(differs={"gnu": "can't read these objects, and makes an archive without an index"})
def objects_of_macos_get_their_own_kind(t):
    """If the first member is an object of macOS, a new archive is of macOS's kind."""
    one = objects.macho("_foo", ("_undefined", 1, 0), ("_common", 1, 0, 8), ("_local", 0x0E), ("_private", 0x1F))
    members = [Member("m.o", one, ["_foo", "_common", "_private"]), Member("n.o", objects.macho("_bar", bits=32), ["_bar"])]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", "m.o", "n.o")
    t.is_archive("x.a", model.bsd(members, darwin=True))


@case(differs={"gnu": "has no L"})
def adding_the_members_of_an_archive(t):
    """With L, q adds the members of an archive instead of the archive."""
    for m in OBJECTS + FILES[:1]:
        t.file(m.name, m.data)
    t.good("rc", "one.a", *[m.name for m in OBJECTS])
    t.good("qcL", "x.a", "a.txt", "one.a")
    t.is_archive("x.a", model.gnu([FILES[0], *OBJECTS]))


@case(differs={"gnu": "has no L", "llvm": "prints nothing with v, and knows no place"})
def members_of_an_archive_at_a_place(t):
    """The members stand in their order at the place, and v names each. An archive among them is one of them, and replaces nothing."""
    t.files("abc")
    t.good("rc", "in.a", "a", "b")
    t.good("rc", "out.a", "in.a", "c")
    t.good("rc", "x.a", "a", "c")
    t.says("qLav", "a", "x.a", "in.a", out="a - a\na - b\n")
    t.names("x.a", "a", "a", "b", "c")
    t.good("qcLs", "y.a", "out.a", "in.a")
    t.names("y.a", "in.a", "c", "a", "b")
    t.good("qLs", "y.a", "c")
    t.names("y.a", "in.a", "c", "a", "b", "c")


@case(differs={"gnu": "has no L", "llvm": "stores the whole path as the name"})
def members_of_a_thin_archive_with_L(t):
    """Of a thin archive, L stores the files. Without U their fields say nothing, whatever the archive has."""
    t.file("some/a", "1\n")
    t.good("rcUT", "thin.a", "some/a")
    t.good("rcU", "plain.a", "some/a")
    t.file("some/a", "2 and more\n")
    t.good("qcL", "x.a", "thin.a", "plain.a")
    t.is_archive("x.a", model.gnu([Member("a", b"2 and more\n"), Member("a", b"1\n")]))


@case(differs={"gnu": "has no L"})
def adding_the_members_with_their_own_fields(t):
    """With U, each member has the date, owner and mode that it has in its archive."""
    t.files("a")
    t.good("rcU", "in.a", "a")
    t.good("qcLU", "x.a", "in.a")
    t.is_archive("x.a", t.bytes("in.a"))


@case()
def L_goes_with_q(t):
    """L with another operation is an error, and so is an archive that can't be read. Nothing is changed then."""
    t.files("a")
    t.good("rc", "in.a", "a")
    t.refused("rcL", "x.a", "in.a", code="CLI-005")
    t.file("cut.a", t.bytes("in.a")[:-4])
    t.refused("qcL", "x.a", "a", "cut.a")
    same(t.there("x.a"), False, "whether there's an archive")


@case(differs=NO_FORMAT)
def index_with_64_bits_of_other_kinds(t):
    """When 32 bits aren't enough, macOS has __.SYMDEF_64, and the BSDs get the usual /SYM64/ in front of their names."""
    for m in OBJECTS:
        t.file(m.name, m.data)
    for kind in ("bsd", "darwin"):
        t.good("rc", f"--format={kind}", f"{kind}.a", *[m.name for m in OBJECTS], SYM64_THRESHOLD=1)
        t.is_archive(f"{kind}.a", model.bsd(OBJECTS, darwin=kind == "darwin", wide=True))


@case(differs=NO_FORMAT)
def other_kinds_without_symbols(t):
    """If there's an object but no symbol, the names in the index of the BSDs and of macOS are three zeros."""
    members = [Member("o.o", objects.elf(("local", objects.LOCAL)), [])]
    holds(t, "bsd", model.bsd, members)
    (t.path / "x.a").unlink()
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), members)


@case(differs={**NO_FORMAT, "llvm": "does that too if nothing else is changed"})
def format_of_an_archive_that_is_there(t):
    """--format makes an archive of another kind of one that's there, as soon as something is changed."""
    for m in OBJECTS + FILES[:1]:
        t.file(m.name, m.data)
    t.good("rc", "x.a", *[m.name for m in OBJECTS])
    before = t.bytes("x.a")
    t.good("d", "--format=bsd", "x.a", "zz")
    t.is_archive("x.a", before)
    t.good("r", "--format=bsd", "x.a", "a.txt")
    t.is_archive("x.a", model.bsd([*OBJECTS, FILES[0]]))
    t.good("m", "--format=gnu", "x.a", "o.o")
    t.is_archive("x.a", model.gnu([OBJECTS[1], FILES[0], OBJECTS[0]]))
    t.good("d", "--format=coff", "x.a", "a.txt")
    t.is_archive("x.a", model.coff([OBJECTS[1], OBJECTS[0]]))


@case(differs=NO_FORMAT)
def only_the_usual_kind_is_thin(t):
    """There's no thin archive of another kind, and one that's there doesn't become one."""
    t.files("ab")
    t.refused("rcT", "--format=bsd", "x.a", "a", code="CLI-005")
    same(t.there("x.a"), False, "whether there's an archive")
    t.good("rcT", "--format=gnu", "x.a", "a")
    before = t.bytes("x.a")
    t.refused("d", "--format=darwin", "x.a", "a", code="ARC-012")
    t.is_archive("x.a", before)


@case(differs=NO_FORMAT)
def dates_of_equal_names_for_macos(t):
    """In macOS's kind, members of one name get the dates 1, 2, 3, by which debuggers know them. With U all have their own."""
    t.files("ab")
    t.file("some/a", "2\n")
    t.file("more/a", "3\n")
    kind = "--format=darwin"
    a = lambda data, date: Member("a", data, date=date)
    t.good("qc", kind, "x.a", "a", "b", "some/a", "more/a")
    t.is_archive("x.a", model.bsd([a(b"a\n", 1), Member("b", b"b\n"), a(b"2\n", 2), a(b"3\n", 3)], darwin=True))
    t.good("d", kind, "x.a", "a")
    t.is_archive("x.a", model.bsd([Member("b", b"b\n"), a(b"2\n", 1), a(b"3\n", 2)], darwin=True))


@case(differs=NO_FORMAT)
def modes_of_files_in_other_kinds(t):
    """With U, the kinds of llvm-ar have a file's permissions alone, and GNU ar's also the bits that say that it's a file. What was a member already keeps its mode, also one of another archive."""
    t.file("plain", "p\n", mode=0o664)
    t.file("program", "x\n", mode=0o4755)
    t.file("object.o", objects.macho("_f"), mode=0o640)
    here = lambda m: Member(m, t.bytes(m), ["_f"] if m == "object.o" else None, date=OLD, uid=os.getuid(), gid=os.getgid(), mode=t.stat(m).st_mode & 0o7777)
    alone = [here("plain"), here("program")]
    whole = [dataclasses.replace(m, mode=m.mode | 0o100000) for m in alone]
    t.file("lib.a", model.gnu(whole))
    for kind, make in (("bsd", model.bsd), ("darwin", lambda members, **how: model.bsd(members, darwin=True, **how)), ("coff", model.coff)):
        t.good(f"--format={kind}", "rcSU", f"{kind}.a", "plain", "program")
        t.is_archive(f"{kind}.a", make(alone, index=False))
        t.good(f"--format={kind}", "qcSLU", f"{kind}2.a", "lib.a")
        t.is_archive(f"{kind}2.a", make(whole, index=False))
        t.file(f"{kind}3.a", model.gnu(whole))
        t.good(f"--format={kind}", "rSU", f"{kind}3.a", "plain")
        t.is_archive(f"{kind}3.a", make([alone[0], whole[1]], index=False))
    t.good("rcSU", "macos.a", "object.o", "plain")
    t.is_archive("macos.a", model.bsd([here("object.o"), alone[0]], darwin=True, index=False))


@case(differs=NO_FORMAT)
def weak_names_of_windows_in_other_kinds(t):
    """A weak name in an object of Windows that only says what to take if nobody else has it is listed in all kinds of llvm-ar. GNU ar leaves it out of its kinds."""
    o = Member("o.obj", objects.coff(("maybe", 105, 0, 0, 1), "f"), ["maybe", "f"])
    first = Member("first.o", objects.macho("_f"), ["_f"])
    for m in (o, first):
        t.file(m.name, m.data)
    for kind, make in (("bsd", model.bsd), ("darwin", lambda members: model.bsd(members, darwin=True)), ("coff", model.coff)):
        t.good(f"--format={kind}", "rc", f"{kind}.a", o.name)
        t.is_archive(f"{kind}.a", make([o]))
        t.good("s", f"--format={kind}", f"{kind}.a")
        t.is_archive(f"{kind}.a", make([o]))
    # The first member makes it one of macOS, and that's known only when all files have been read
    t.good("rc", "macos.a", first.name, o.name)
    t.is_archive("macos.a", model.bsd([first, o], darwin=True))


@case(differs={"gnu": "makes no such archives, and changes them to its own kind"})
def objects_of_macos_among_others_of_the_bsds(t):
    """An archive of the BSDs stays one with an object of macOS in it, and all contents keep their bytes. Only if all begin and end at a multiple of 8 it's taken for one of macOS."""
    o, text = Member("m.o", objects.macho("_foo") + b"\0\0", ["_foo"]), Member("a", b"a\n")
    for m in (o, text):
        t.file(m.name, m.data)
    t.good("rc", "--format=bsd", "x.a", "a", "m.o")
    whole = model.bsd([text, o])
    t.is_archive("x.a", whole)
    t.good("s", "x.a")
    t.is_archive("x.a", whole)
    t.says("p", "x.a", "a", out="a\n")
    t.good("d", "x.a", "a")
    t.is_archive("x.a", model.bsd([o]))


@case(differs={"gnu": "cuts them to their last parts, and makes its own kind of the archive"})
def paths_in_other_kinds_are_kept(t):
    """A member of an archive of llvm-ar's kinds may be called by a whole path, and keeps that when the archive changes."""
    members = [Member("first/directory/of/w.obj", objects.coff("one"), ["one"]), Member("second/directory/of/w.obj", objects.coff("two"), ["two"])]
    text = Member("text", b"text\n")
    t.file("text", text.data)
    for kind, make in (("bsd", model.bsd), ("coff", model.coff)):
        t.file(f"{kind}.a", make(members))
        t.good("s", f"{kind}.a")
        t.is_archive(f"{kind}.a", make(members))
        t.good("q", f"{kind}.a", "text")
        t.is_archive(f"{kind}.a", make([*members, text]))


@case(differs=NO_FORMAT)
def index_of_nothing_in_other_kinds(t):
    """`s` gives an archive without members the kind that --format names, with an empty index where that kind has one."""
    for kind, want in (("bsd", model.bsd([])), ("darwin", model.bsd([], darwin=True)), ("coff", model.coff([]))):
        t.file("x.a", model.MAGIC)
        t.good("s", f"--format={kind}", "x.a")
        t.is_archive("x.a", want)
