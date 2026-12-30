"""Archives that others wrote, and damaged ones. Doc 01 §7."""
import os

import model
import objects
from harness import case, same, true
from model import MAGIC, Member, header


@case(differs={"gnu": "ends the name at the first space"})
def names_without_a_slash(t):
    """Old archives end a short name with spaces only."""
    t.file("x.a", MAGIC + header("abc", 2) + b"1\n" + header("d e", 2) + b"2\n")
    t.names("x.a", "abc", "d e")


@case(differs={"gnu": "ends the name at the space, and damages the archive with the next change"})
def name_of_15_bytes_with_a_space(t):
    """A name that fills its field but for the slash may have a space in it, and stays so when the archive is changed."""
    t.file("fifteen by es_x", "1")
    t.file("b", "2")
    t.good("rc", "x.a", "fifteen by es_x")
    t.good("r", "x.a", "b")
    t.is_archive("x.a", model.gnu([Member("fifteen by es_x", b"1"), Member("b", b"2")]))
    t.names("x.a", "fifteen by es_x", "b")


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
    for size in (b"2x", b"-2", b"", b"0x2", b"0 2"):
        t.file("x.a", MAGIC + header("a/", 2).replace(b"2         ", size.ljust(10)) + b"1\n")
        t.refused("t", "x.a", about="x.a", code="ARC-004")


@case(differs={"llvm": "refuses it"})
def numbers_at_the_right_of_their_fields(t):
    """Spaces in front of a number do no harm."""
    line = header("a/", 2, date=0, uid=7, gid=8, mode=0o644)
    for there, instead in ((b"2         ", b"         2"), (b"7     8     644     ", b"     7     8  644   ")):
        t.file("x.a", MAGIC + line.replace(there, instead) + b"1\n")
        t.says("tv", "x.a", out="rw-r--r-- 7/8      2 Jan  1 00:00 1970 a\n")


@case(differs={"llvm": "refuses it"})
def date_before_1970(t):
    """A date may be negative, and only a date."""
    t.file("x.a", MAGIC + header("a/", 2, date=-5) + b"1\n")
    t.says("tv", "x.a", out="rw-r--r-- 0/0      2 Dec 31 23:59 1969 a\n")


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


@case()
def slash_left_behind_a_long_name(t):
    """Old versions of GNU ar left the end of a short name in the field when a member moved."""
    t.file("x.a", MAGIC + header("//", 22, None, None, None, None) + b"a_member_with_a_long/\n" + header("/0             /", 2) + b"1\n")
    t.names("x.a", "a_member_with_a_long")


@case(differs={"llvm": "refuses it"})
def table_with_other_row_ends(t):
    """In the table of long names, a 0 or a newline alone ends a row as well."""
    for by in (b"\0", b"\n"):
        rows = b"one_long_name_here" + by + b"other_long_name_here" + by
        t.file("x.a", MAGIC + header("//", len(rows)) + rows + header("/0", 2) + b"1\n" + header("/19", 2) + b"2\n")
        t.names("x.a", "one_long_name_here", "other_long_name_here")


@case(differs={"llvm": "refuses it"})
def table_whose_last_row_has_no_end(t):
    """The last name in the table of long names goes to the end of the table if nothing else ends it."""
    for last in (b"another_name_that_is_long", b"another_name_that_is_long\n"):
        rows = b"a_name_that_is_so_long/\n" + last
        t.file("x.a", MAGIC + model.padded(header("//", len(rows), None, None, None, None) + rows) + header("/0", 2) + b"1\n" + header("/24", 2) + b"2\n")
        t.names("x.a", "a_name_that_is_so_long", "another_name_that_is_long")


@case(differs={"gnu": "takes the slash for a part of the name", "llvm": "refuses it"})
def table_whose_last_row_ends_in_a_slash(t):
    """If only the newline is missing there, the slash ends the name all the same."""
    rows = b"a_name_that_is_so_long/\nanother_name_that_is_long/"
    t.file("x.a", MAGIC + model.padded(header("//", len(rows), None, None, None, None) + rows) + header("/0", 2) + b"1\n" + header("/24", 2) + b"2\n")
    t.names("x.a", "a_name_that_is_so_long", "another_name_that_is_long")


@case(differs={"llvm": "takes it for a member, and finds no name"})
def table_with_its_old_name(t):
    """The table of long names was called ARFILENAMES/ once."""
    t.file("x.a", MAGIC + header("ARFILENAMES/", 22) + b"a_member_with_a_long/\n" + header("/0", 2) + b"1\n")
    t.names("x.a", "a_member_with_a_long")


@case(differs={"llvm": "has the 0 in the name"})
def zero_in_a_short_name(t):
    """A name ends at a 0, wherever it stands."""
    t.file("x.a", MAGIC + header(b"a\0b/", 2) + b"1\n" + header(b"c\0", 2) + b"2\n" + header("d/", 2) + b"3\n")
    t.names("x.a", "a", "c", "d")
    t.good("x", "x.a")
    same(t.bytes("a") + t.bytes("c"), b"1\n2\n", "the files")


@case(differs={"gnu": "ends the name at the newline", "llvm": "refuses it"})
def long_name_with_a_newline(t):
    """In the table a row ends with a slash and a newline. A newline alone belongs to the name."""
    names = ["two\nlines, and more than 15 bytes", "another_long_name_here"]
    t.file("x.a", model.gnu([Member(name, b"x") for name in names]))
    t.says("t", "x.a", out="".join(name + "\n" for name in names))


@case(differs={"gnu": "shows a slash for it, and doesn't find the member by its name"})
def long_name_with_a_backslash(t):
    """A backslash is a part of a long name like any other letter."""
    name = "a_long_name_with\\one.o"
    t.file(name, "x")
    t.good("rc", "x.a", name)
    t.names("x.a", name)
    t.says("p", "x.a", name, out="x")


@case(differs={"llvm": "finds no member in this one, and reads real ones"})
def archive_of_aix(t):
    """An archive of AIX is refused, and by name."""
    t.file("x.a", b"<bigaf>\n" + b"0".ljust(20) * 6)
    t.refused("t", "x.a", about="x.a", code="ARC-002")


@case(differs={"gnu": "waits for somebody to write into the pipe", "llvm": "waits for that as well"})
def pipe_in_the_place_of_a_file(t):
    """A named pipe is neither an archive nor a member, and nobody waits for it."""
    os.mkfifo(t.path / "pipe")
    t.files("a")
    t.refused("t", "pipe", about="pipe", code="ARC-001")
    t.refused("rc", "x.a", "a", "pipe", about="pipe", code="FILE-003")


@case()
def files_that_are_no_archives(t):
    """A file that's empty, too short, or something else is no archive."""
    for data in (b"", b"!<arch>", b"!<arch>\r\n", b"\x7fELF" + bytes(60)):
        t.file("x.a", data)
        t.refused("t", "x.a", about="x.a", code="ARC-001")
    t.refused("t", ".", about=".", code="ARC-001")
    t.refused("t", "missing.a", about="missing.a", code="FILE-005")


@case(differs={"gnu": "joins the owner's number with the group's when it fills its field", "llvm": "has the date from its lowest 32 bits"})
def fields_that_are_full(t):
    """The fields of a header stand side by side, and each ends where the next one begins."""
    t.file("x.a", MAGIC + header("a/", 2, date=999999999999, uid=123456, gid=654321, mode=0o100644) + b"1\n")
    t.says("tv", "x.a", out="rw-r--r-- 123456/654321      2 Sep 27 01:46 33658 a\n")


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


@case(differs={"gnu": "asks for more memory than there is", "llvm": "takes the name"})
def name_without_an_end(t):
    """A name of a megabyte is none, and many headers with it don't take long."""
    t.file("x.a", model.MAGIC + model.header("//", 2_000_000, None, None, None, None) + b"a" * 2_000_000 + model.header("/0", 0) * 30_000)
    t.refused("t", "x.a", about="its long name isn't in the table", code="ARC-004")
