"""Archives that others wrote, and damaged ones. Doc 01 §7."""
import model
import objects
from harness import case, true
from model import MAGIC, Member, header


@case(differs={"gnu": "ends the name at the first space"})
def names_without_a_slash(t):
    """Old archives end a short name with spaces only."""
    t.file("x.a", MAGIC + header("abc", 2) + b"1\n" + header("d e", 2) + b"2\n")
    t.names("x.a", "abc", "d e")


@case(differs={"llvm": "prints it, and then calls it an error"})
def last_member_without_its_padding(t):
    """At the end of the file, the newline behind an odd member may be missing."""
    t.file("x.a", MAGIC + header("a/", 3) + b"123")
    t.says("p", "x.a", out="123")


@case(differs={"llvm": "refuses it"})
def newlines_behind_the_last_member(t):
    """A few newlines at the end do no harm."""
    t.file("x.a", MAGIC + header("a/", 4) + b"123\n" + b"\n\n")
    t.names("x.a", "a")


@case()
def names_of_the_bsds(t):
    """A name of the kind #1/N stands in front of the contents, and the member's size counts it."""
    t.file("x.a", model.bsd([Member("a.txt", b"hello\n"), Member("a_long_name_with_ spaces", b"1")]))
    t.names("x.a", "a.txt", "a_long_name_with_ spaces")
    t.says("p", "x.a", "a.txt", out="hello\n")


@case(differs={"gnu": "lists the index as a member"})
def index_of_the_bsds_is_no_member(t):
    """The index __.SYMDEF is no member, whatever kind it is."""
    o = Member("o.o", objects.elf("foo"), ["foo"])
    for name, data in (("bsd.a", model.bsd([o])), ("darwin.a", model.bsd([o], darwin=True))):
        t.file(name, data)
        t.names(name, "o.o")


@case()
def windows_archive_has_three_special_members(t):
    """Neither of the two indexes nor the table of names is a member."""
    t.file("x.lib", model.coff([Member("o.obj", objects.coff("foo"), ["foo"]), Member("a_name_with_more_than_15.obj", b"x")]))
    t.names("x.lib", "o.obj", "a_name_with_more_than_15.obj")


@case(differs={"gnu": "takes what's left for something to skip", "llvm": "doesn't say which archive it is"})
def header_that_is_cut_off(t):
    """A file that ends inside a header is refused."""
    whole = model.gnu([Member("a", b"1\n"), Member("b", b"2\n")])
    for size in (8 + 60 + 2 + 20, 8 + 30):
        t.file("x.a", whole[:size])
        t.refused("t", "x.a", about="x.a", code="ARC-003")


@case()
def header_without_its_end(t):
    """The last two bytes of a header are fixed. If they're others, the archive is refused, and by name."""
    t.file("x.a", MAGIC + header("a/", 2).replace(b"`\n", b"xx") + b"1\n")
    t.refused("t", "x.a", about="x.a", code="ARC-004")


@case(differs={"gnu": "reads the digits in front"})
def size_that_is_no_number(t):
    """A size with anything but digits in it is refused."""
    for size in (b"2x", b"-2", b"", b"0x2", b"0 2", b" 2"):
        t.file("x.a", MAGIC + header("a/", 2).replace(b"2         ", size.ljust(10)) + b"1\n")
        t.refused("t", "x.a", about="x.a", code="ARC-004")


@case(differs={"gnu": "lists it, and prints what there is", "llvm": "doesn't say which archive it is"})
def member_longer_than_the_file(t):
    """A member that ends behind the end of the file is refused."""
    t.file("x.a", MAGIC + header("a/", 400) + b"1\n")
    t.refused("t", "x.a", about="x.a", code="ARC-003")
    t.refused("p", "x.a", about="x.a", code="ARC-003")


@case(differs={"gnu": "shows an empty name", "llvm": "doesn't say which archive it is"})
def long_name_without_a_table(t):
    """A member whose long name can't be found is refused."""
    t.file("x.a", MAGIC + header("/0", 2) + b"1\n")
    t.refused("t", "x.a", about="x.a", code="ARC-004")
    for name in ("/99", "/x"):
        t.file("y.a", MAGIC + header("//", 4) + b"xy/\n" + header(name, 2) + b"1\n")
        t.refused("t", "y.a", about="y.a", code="ARC-004")


@case(differs={"gnu": "joins the owner's number with the group's when it fills its field"})
def fields_that_are_full(t):
    """The fields of a header stand side by side, and each ends where the next one begins."""
    t.file("x.a", MAGIC + header("a/", 2, date=999999999999, uid=123456, gid=654321, mode=0o100644) + b"1\n")
    out = t.good("tv", "x.a").out
    true(out.startswith(b"rw-r--r-- 123456/654321      2 "), f"the owner in {out!r}")


@case(differs={"gnu": "takes another number from what stands behind", "llvm": "refuses it"})
def empty_fields(t):
    """A field that's empty is 0, as in the archives of some old tools."""
    t.file("x.a", MAGIC + header("a/", 2, None, None, None, None) + b"1\n")
    t.says("tv", "x.a", out="--------- 0/0      2 Jan  1 00:00 1970 a\n")


@case(differs={"gnu": "writes a member of the wrong length, and the archive can't be read any more"})
def changing_names_of_the_bsds(t):
    """An archive whose names are of the BSDs' kind stays of that kind when it's changed, also without an index."""
    t.file("x.a", model.bsd([Member("a.txt", b"hello\n")]))
    t.files("b")
    t.good("r", "x.a", "b")
    t.is_archive("x.a", model.bsd([Member("a.txt", b"hello\n"), Member("b", b"b\n")]))


@case(differs={"gnu": "makes an archive that it can't read itself"})
def changing_an_archive_of_the_bsds(t):
    """The same with an index."""
    o, p = (Member(f"{n}.o", objects.elf(n), [n]) for n in "op")
    t.file("x.a", model.bsd([o]))
    t.file("p.o", p.data)
    t.good("r", "x.a", "p.o")
    t.is_archive("x.a", model.bsd([o, p]))


@case(differs={"gnu": "makes an archive that it can't read itself"})
def changing_an_archive_of_macos(t):
    """An archive of macOS's kind stays of that kind."""
    m, n = (Member(f"{name}.o", objects.macho("_" + name), ["_" + name]) for name in "mn")
    t.file("x.a", model.bsd([m], darwin=True))
    t.file("n.o", n.data)
    t.good("r", "x.a", "n.o")
    t.is_archive("x.a", model.bsd([m, n], darwin=True))


@case(differs={"gnu": "makes a usual archive of it"})
def changing_an_archive_of_windows(t):
    """An archive of Windows's kind stays of that kind."""
    v, w = (Member(f"{name}.obj", objects.coff(name), [name]) for name in "vw")
    t.file("x.lib", model.coff([v]))
    t.file("w.obj", w.data)
    t.good("r", "x.lib", "w.obj")
    t.is_archive("x.lib", model.coff([v, w]))


@case(differs={"llvm": "leaves an index as it is"})
def index_that_is_wrong_is_made_anew(t):
    """s doesn't believe an index that's there."""
    o = Member("o.o", objects.elf("foo"), ["foo"])
    good = model.gnu([o])
    t.file("x.a", good.replace(b"foo\0", b"bar\0", 1))
    t.good("s", "x.a")
    t.is_archive("x.a", good)


@case(differs={"gnu": "refuses the whole archive"})
def damaged_index_leaves_the_members_readable(t):
    """An index that makes no sense keeps nobody from the members."""
    t.file("x.a", MAGIC + header("/", 4, mode=0) + b"\xff\xff\xff\xff" + header("a/", 2) + b"1\n")
    t.names("x.a", "a")


@case()
def endless_archives_end(t):
    """No size leads back: a header can't make the reader go round for ever."""
    for size in (b"9999999999", b"18446744073", b"-60"):
        t.file("x.a", MAGIC + header("a/", 2).replace(b"2         ", size.ljust(10)) + b"1\n")
        t.ar("t", "x.a")
