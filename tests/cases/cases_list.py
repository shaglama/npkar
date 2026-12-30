"""Looking into an archive: t and p. Doc 02 §4."""
import os

import model
from harness import OLD, case, same, true
from model import Member


def dated(t):
    t.file("x.a", model.gnu([Member("a", b"a\n", date=OLD, uid=1000, gid=100, mode=0o100755), Member("b", b"12345", date=0)]))


@case()
def table_of_members(t):
    """t prints one name a line."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("a_long_name_for_the_table", b"2"), Member("a", b"3")]))
    t.says("t", "x.a", out="a\na_long_name_for_the_table\na\n")


@case()
def table_with_v(t):
    """tv prints the mode, owner, size and date of each, as `ls -l` once did."""
    dated(t)
    t.says("tv", "x.a", out="rwxr-xr-x 1000/100      2 Sep  9 01:46 2001 a\nrw-r--r-- 0/0      5 Jan  1 00:00 1970 b\n")


@case()
def table_in_local_time(t):
    """The date is that of the time zone in TZ, whether it's a name or a rule, and its daylight time counts."""
    dated(t)
    for zone, want in (("America/New_York", "Sep  8 21:46 2001"), ("Asia/Kolkata", "Sep  9 07:16 2001"), ("XYZ-3:30", "Sep  9 05:16 2001"),
                       ("EST5EDT,M3.2.0,M11.1.0", "Sep  8 21:46 2001"), (":Asia/Tokyo", "Sep  9 10:46 2001"), ("", "Sep  9 01:46 2001"), ("No/Where", "Sep  9 01:46 2001")):
        out = t.good("tv", "x.a", TZ=zone).out.decode().splitlines()[0]
        same(out, f"rwxr-xr-x 1000/100      2 {want} a", f"the first line with TZ={zone!r}")


@case(differs={"llvm": "doesn't show these three bits"})
def table_shows_special_modes(t):
    """The bits for setuid, setgid and sticky are shown as `ls` shows them."""
    t.file("x.a", model.gnu([Member("a", mode=0o104755), Member("b", mode=0o102644), Member("c", mode=0o101777), Member("d", mode=0o101666)]))
    lines = t.good("tv", "x.a").out.decode().splitlines()
    same([line[:9] for line in lines], ["rwsr-xr-x", "rw-r-Sr--", "rwxrwxrwt", "rw-rw-rwT"], "the modes")


@case()
def table_with_places(t):
    """O adds where the contents of each member begin."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2")]))
    t.says("tO", "x.a", out="a 0x44\nb 0x82\n")
    t.says("tOv", "x.a", "b", out="rw-r--r-- 0/0      1 Jan  1 00:00 1970 b 0x82\n")


@case(differs={"llvm": "doesn't know members of other archives"})
def table_with_places_of_a_thin_archive(t):
    """A file has no place in a thin archive, and a member of another archive has the one that it has there."""
    t.files("a")
    t.file("in.a", model.gnu([Member("b", b"2")]))
    t.file("x.a", model.gnu([Member("a", b"a\n"), Member("in.a", b"2", inside=8)], thin=True))
    t.says("tO", "x.a", out="a\nb 0x44\n")


@case(differs={"llvm": "keeps the order of the archive"})
def table_of_some_members(t):
    """With names, only these are listed, in the order of the command, and of equal ones the first."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2"), Member("a", b"3"), Member("c", b"4")]))
    t.says("t", "x.a", "a", out="a\n")
    t.says("t", "x.a", "c", "b", out="c\nb\n")
    t.says("p", "x.a", "c", "b", out="42")


@case(differs={"llvm": "takes the first for each"})
def each_name_is_another_member(t):
    """A name that's given twice is two members, as long as there are any."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2"), Member("a", b"3")]))
    t.says("p", "x.a", "a", "b", "a", out="123")
    ran = t.ar("p", "x.a", "a", "a", "a")
    same((ran.code, ran.out, ran.err.count(b"\n")), (0, b"13", 1), "how it ends")


@case(differs={"llvm": "has no f"})
def names_are_cut_with_f(t):
    """With f, the first 15 bytes of a name on the command line count, and in a thin archive those of the member too."""
    long, short = "a_very_long_name.o", "a_very_long_nam"
    t.file("x.a", model.gnu([Member(long, b"1"), Member(short, b"2")]))
    t.says("pf", "x.a", long, out="2")
    t.says("pfP", "x.a", long, out="1")
    t.file(long, b"1")
    t.file("y.a", model.gnu([Member(long, b"1")], thin=True))
    t.says("pf", "y.a", "a_very_long_nam_and_others", out="1")


@case(differs={"llvm": "calls it an error"})
def table_of_what_isnt_there(t):
    """A name that isn't there is worth a message, and the exit code stays 0."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    ran = t.ar("t", "x.a", "zz", "a")
    same((ran.code, ran.out), (0, b"a\n"), "how it ends")
    true(b"zz" in ran.err, f"the message should name zz:\n{ran}")


@case()
def names_are_compared_without_their_directory(t):
    """A name on the command line counts without its directories, unless P is given."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    t.says("t", "x.a", "some/where/a", out="a\n")


@case()
def printing(t):
    """p writes the contents one behind the other, with nothing between."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"\0\xff\n"), Member("c", b"")]))
    t.says("p", "x.a", out=b"1\0\xff\n")
    t.says("p", "x.a", "b", out=b"\0\xff\n")


@case(differs={"llvm": "has another text"})
def printing_with_v(t):
    """v puts the name in angle brackets in front."""
    t.file("x.a", model.gnu([Member("a", b"1\n"), Member("b", b"2\n")]))
    t.says("pv", "x.a", out="\n<a>\n\n1\n\n<b>\n\n2\n")


@case()
def printing_to_all_kinds_of_files(t):
    """What p writes is the same in a new file, behind something in an old one, and in a pipe."""
    t.file("x.a", model.gnu([Member("a", b"1" * 100_000), Member("b", b"2")]))
    for to in ("> out", ">> out", "| cat >> out"):
        t.command(["sh", "-c", f'"$@" {to}', "sh", *t.archiver, "p", "x.a"])
    same(t.bytes("out"), (b"1" * 100_000 + b"2") * 3, "the file")


@case()
def archive_that_isnt_there(t):
    """To list, print or extract from an archive that isn't there is an error."""
    for operation in "tpx":
        t.refused(operation, "missing.a", about="missing.a", code="FILE-005")
    true(not t.there("missing.a"), "it shouldn't be made")


@case()
def archive_that_cant_be_read(t):
    """An archive that may not be read is another error than one that isn't there."""
    t.file("x.a", model.gnu([Member("a", b"1")]), mode=0)
    if os.getuid():
        t.refused("t", "x.a", about="x.a", code="FILE-001")


@case()
def limited_address_space(t):
    """`ulimit -v` is no trouble as long as there's enough for the program itself."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    for kilobytes in (20_000, 40_000, 100_000, 150_000, 300_000, 1_060_000, 9_000_000):
        ran = t.command(["bash", "-c", f'ulimit -v {kilobytes}; exec "$@"', "bash", *t.archiver, "t", "x.a"])
        if ran.code != 0 and t.which == "llvm":
            continue  # it takes more for itself
        same((ran.code, ran.out), (0, b"a\n"), f"how it ends with {kilobytes} KB")


@case()
def file_that_is_no_archive(t):
    """Text, an empty file, half a magic number, a directory and a device are refused."""
    t.file("text", "this is no archive at all\n")
    t.file("empty")
    t.file("half", "!<ar")
    t.file("dir/a")
    for name in ("text", "empty", "half", "dir", "/dev/null"):
        t.refused("t", name, about=name, code="ARC-001")


@case()
def file_that_is_no_archive_isnt_overwritten(t):
    """r doesn't replace a file that's no archive."""
    t.files("a")
    t.file("text", "this is no archive at all\n")
    t.refused("r", "text", "a", about="text")
    same(t.bytes("text"), b"this is no archive at all\n", "the file")


@case()
def table_with_large_sizes(t):
    """The size has at least six places behind a space."""
    t.file("x.a", model.gnu([Member("a", bytes(123456), uid=1000, gid=1000), Member("b", bytes(1234567), uid=1000, gid=1000)]))
    t.says("tv", "x.a", out="rw-r--r-- 1000/1000 123456 Jan  1 00:00 1970 a\nrw-r--r-- 1000/1000 1234567 Jan  1 00:00 1970 b\n")


@case(differs={"gnu": "takes the digits in front", "llvm": "refuses it"})
def fields_with_other_characters(t):
    """A date, owner or mode that's no number counts as 0, and a message says so."""
    t.file("x.a", model.MAGIC + model.header("a/", 2, date=5, uid=1, gid=2).replace(b"5  ", b"5x ").replace(b"1     2     ", b"1y    2     ") + b"1\n")
    ran = t.ar("tv", "x.a")
    same((ran.code, ran.out), (0, b"rw-r--r-- 0/2      2 Jan  1 00:00 1970 a\n"), "how it ends")
    true(b"x.a" in ran.err, f"a message should name the archive:\n{ran}")


@case(differs={"gnu": "succeeds"})
def table_that_cant_be_written(t):
    """If the list can't be written, that's an error too."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    ran = t.command(["sh", "-c", 'exec "$@" > /dev/full', "sh", *t.archiver, "t", "x.a"])
    true(ran.code > 0, f"this should fail:\n{ran}")


@case()
def reader_that_goes_away(t):
    """If nobody reads the output any more, as with `| head`, the command ends without a word."""
    t.file("x.a", model.gnu([Member("a", bytes(1000000))]))
    ran = t.command(["bash", "-c", '"$@" | true; exit ${PIPESTATUS[0]}', "bash", *t.archiver, "p", "x.a"])
    same((ran.code > 0, ran.err), (True, b""), "whether it fails, and what it says")
