"""Thin archives, which only name their members. Doc 01 §5."""
import os

import model
import objects
from harness import OLD, case, same
from model import Member


@case()
def thin_archive(t):
    """A thin archive has another magic number, all names in the table, and no contents."""
    o = Member("sub/o.o", objects.elf("foo"), ["foo"])
    a = Member("a.txt", b"hello\n")
    for m in (o, a):
        t.file(m.name, m.data)
    t.good("rc", "--thin", "x.a", o.name, a.name)
    t.is_archive("x.a", model.gnu([o, a], thin=True))
    t.names("x.a", "sub/o.o", "a.txt")


@case()
def thin_archive_with_T(t):
    """T is --thin."""
    t.files("a")
    t.good("rcT", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))


@case()
def thin_names_start_at_the_archive(t):
    """Members are named from where the archive is, and from the root if they were given so."""
    t.file("obj/a", "1\n")
    t.file("b", "2\n")
    (t.path / "lib").mkdir()
    whole = f"{t.path}/b"
    t.good("rcT", "lib/x.a", "obj/a", "b", whole)
    t.is_archive("lib/x.a", model.gnu([Member("../obj/a", b"1\n"), Member("../b", b"2\n"), Member(whole, b"2\n")], thin=True))
    t.says("p", "lib/x.a", out="1\n2\n2\n")


@case(differs={"gnu": "stores the way from here, and can't find the file again"})
def thin_archive_by_its_whole_path(t):
    """The archive's own path may begin at the root, and the files are named from the archive all the same."""
    t.file("obj/a", "1\n")
    t.file("b", "2\n")
    (t.path / "lib").mkdir()
    t.good("rcT", f"{t.path}/lib/x.a", "obj/a", "b")
    t.is_archive("lib/x.a", model.gnu([Member("../obj/a", b"1\n"), Member("../b", b"2\n")], thin=True))
    t.says("p", "lib/x.a", out="1\n2\n")


@case(differs={"llvm": "leaves none"})
def thin_names_of_15_bytes_leave_a_slash(t):
    """The header of a member whose name has 15 bytes ends in the slash that it would have in an ordinary archive, but not with f."""
    t.files("a")
    for name in ("exactly15bytes_", "some/exactly15bytes_", "exactly16bytes__"):
        t.file(name, "x")
    names = ("exactly15bytes_", "some/exactly15bytes_", "a", "exactly16bytes__")
    t.good("rcT", "x.a", *names)
    data = model.gnu([Member(name, t.bytes(name)) for name in names], thin=True)
    same(data.count(b" /0           "), 2, "headers with such a slash")
    t.is_archive("x.a", data)
    t.good("rcTf", "y.a", "exactly15bytes_")
    t.is_archive("y.a", data[:8] + model.header("//", 18, None, None, None, None) + b"exactly15bytes_/\n\n" + model.header("/0", 1))


@case(differs={"llvm": "takes links for directories, and can't find the member again"})
def thin_names_look_through_links(t):
    """Symbolic links are followed before the way is worked out, on the archive's side and on the file's."""
    t.file("real/deep/obj/a", "1\n")
    (t.path / "other/place").mkdir(parents=True)
    os.symlink("real/deep", t.path / "to_obj")
    os.symlink("other/place", t.path / "to_lib")
    for archive, name in (("x.a", "to_obj/obj/a"), ("y.a", "real/./deep//obj/a")):
        t.good("rcT", f"to_lib/{archive}", name)
        t.is_archive(f"other/place/{archive}", model.gnu([Member("../../real/deep/obj/a", b"1\n")], thin=True))
        t.says("p", f"to_lib/{archive}", out="1\n")
    os.symlink("deep/obj/a", t.path / "real/link_to_a")
    t.good("rcT", "z.a", "real/link_to_a")
    t.is_archive("z.a", model.gnu([Member("real/deep/obj/a", b"1\n")], thin=True))


@case(differs={"llvm": "names it from where the archive is"})
def thin_archive_that_is_a_link(t):
    """If the archive itself is a link, the names begin where the link is: by that name it's read."""
    t.file("b", "2\n")
    (t.path / "sub").mkdir()
    os.symlink("sub/x.a", t.path / "x.a")
    t.good("rcT", "x.a", "b")
    t.is_archive("sub/x.a", model.gnu([Member("b", b"2\n")], thin=True))
    t.says("p", "x.a", out="2\n")


@case()
def thin_list_leads_from_here(t):
    """t shows how a member is reached from the current directory."""
    t.file("obj/a", "1\n")
    (t.path / "lib").mkdir()
    t.good("rcT", "lib/x.a", "obj/a")
    out = t.good("t", "lib/x.a").out.decode().strip()
    same(os.path.normpath(t.path / out), str(t.path / "obj/a"), "where the name leads")


@case(differs={"llvm": "compares other paths with P"})
def thin_paths_begin_as_the_archive_was_given(t):
    """What stands in front of the archive's name stands in front of its members too, `./` and doubled slashes included, and with P that's
    what a name is compared with."""
    t.file("obj/a", "1\n")
    t.file("x.a", model.gnu([Member("obj/a", b"1\n")], thin=True))
    for archive, name in (("./x.a", "./obj/a"), (".//x.a", ".//obj/a"), ("obj/../x.a", "obj/../obj/a"), (f"{t.path}/x.a", f"{t.path}/obj/a")):
        t.names(archive, name)
        t.says("tP", archive, name, out=name + "\n")
        t.says("p", archive, out="1\n")


@case(differs={"gnu": "can't even open the archive", "llvm": "stops there"})
def thin_archive_prints_what_is_there(t):
    """If one file is missing, p says so and prints the others."""
    t.file("b", "2\n")
    t.file("x.a", model.gnu([Member("a", b"1\n"), Member("b", b"2\n")], thin=True))
    ran = t.ar("p", "x.a")
    same((ran.code > 0, ran.out, b"a" in ran.err), (True, b"2\n", True), "how it ends")


@case()
def thin_members_arent_extracted(t):
    """x is refused, because the files are there already."""
    t.files("a")
    t.good("rcT", "x.a", "a")
    t.refused("x", "x.a", about="thin")


@case(differs={"llvm": "opens thin ones only"})
def archive_in_a_thin_archive_is_opened(t):
    """Instead of an archive, its members get in, as /NAME:PLACE."""
    o = Member("o.o", objects.elf("foo"), ["foo"])
    a = Member("a.txt", b"hello\n")
    for m in (o, a):
        t.file(m.name, m.data)
    t.good("rc", "plain.a", "o.o", "a.txt")
    t.good("rcT", "inner.a", "o.o")
    t.good("rcT", "x.a", "plain.a", "inner.a")
    first = t.bytes("plain.a").index(b"o.o/")
    second = t.bytes("plain.a").index(b"a.txt/")
    t.is_archive("x.a", model.gnu([Member("plain.a", o.data, ["foo"], inside=first), Member("plain.a", a.data, inside=second),
                                   Member("o.o", o.data, ["foo"])], thin=True))
    t.says("p", "x.a", "a.txt", out="hello\n")


@case(differs={"llvm": "doesn't open ordinary ones"})
def thin_member_of_an_opened_archive_is_replaced(t):
    """A file takes the place of a member that this same command got out of an archive, but no archive takes the place of anything."""
    t.files("abc")
    t.good("rc", "in.a", "a", "b")
    t.says("rcTv", "x.a", "in.a", "a", "c", out="a - a\na - b\nr - a\na - c\n")
    second = t.bytes("in.a").index(b"b/")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n"), Member("in.a", b"b\n", inside=second), Member("c", b"c\n")], thin=True))
    t.good("rc", "other.a", "c")
    t.says("rTv", "x.a", "other.a", out="a - c\n")
    t.names("x.a", "a", "b", "c", "c")
    t.says("rcTv", "y.a", "in.a", "b", out="a - a\na - b\nr - b\n")


@case(differs={"llvm": "doesn't open ordinary ones"})
def opened_archive_at_a_place(t):
    """With a or b, the members of an archive stand there in their own order."""
    t.files("abcd")
    t.good("rc", "in.a", "c", "a", "d")
    t.good("rcT", "x.a", "a", "b")
    t.good("rTa", "a", "x.a", "in.a")
    t.names("x.a", "a", "c", "a", "d", "b")
    t.good("rcT", "y.a", "a", "b")
    t.good("rTb", "a", "y.a", "in.a")
    t.names("y.a", "c", "a", "d", "a", "b")
    t.file("some/d", "new\n")
    t.good("rcT", "z.a", "a", "d")
    t.good("rTb", "a", "z.a", "in.a", "some/d")  # the first d is the one from in.a by then
    t.names("z.a", "c", "some/d", "a", "a", "d")


@case(differs={"llvm": "doesn't open ordinary ones"})
def thin_archive_of_thin_archives(t):
    """What another thin archive names gets in with the way from the new archive, and with the fields that it has there."""
    t.file("obj/a", "1\n")
    t.files("bc")
    (t.path / "lib").mkdir()
    t.good("rc", "in.a", "b")
    t.good("rcTU", "lib/inner.a", "obj/a")
    t.good("qcT", "lib/outer.a", "lib/inner.a", "in.a")
    t.says("rcTv", "x.a", "lib/outer.a", "c", out="a - lib/../obj/a\na - b\na - c\n")
    a = t.stat("obj/a")
    t.is_archive("x.a", model.gnu([Member("obj/a", b"1\n", date=OLD, uid=a.st_uid, gid=a.st_gid, mode=a.st_mode), Member("in.a", b"b\n", inside=8), Member("c", b"c\n")], thin=True))
    t.says("p", "x.a", out="1\nb\nc\n")


@case(differs={"gnu": "leaves the member out, and succeeds"})
def opened_archive_whose_file_is_gone(t):
    """If a file is gone that another thin archive names, its members can't be taken over, and nothing is changed."""
    t.files("ab")
    t.good("rcT", "in.a", "a", "b")
    os.remove(t.path / "a")
    t.refused("rcT", "x.a", "in.a", about="a")
    same(t.there("x.a"), False, "whether there's an archive")


@case(differs={"gnu": "stores its name, and succeeds"})
def opened_archive_that_is_damaged(t):
    """An archive that can't be read can't be opened either, and that's an error."""
    t.file("in.a", b"!<arch>\nnot really")
    t.refused("rcT", "x.a", "in.a")
    same(t.there("x.a"), False, "whether there's an archive")


@case(differs={"gnu": "doesn't see what stands between the two", "llvm": "doesn't open ordinary ones"})
def archive_twice_in_a_thin_archive(t):
    """A thin archive may have the members of another one twice."""
    t.files("abc")
    t.good("rc", "in.a", "a", "b")
    t.good("qcT", "x.a", "in.a", "c", "in.a")
    t.names("x.a", "a", "b", "c", "a", "b")
    t.says("p", "x.a", "c", out="c\n")
    t.good("d", "x.a", "a")
    t.names("x.a", "b", "c", "a", "b")


@case(differs={"llvm": "gives each a row"})
def thin_neighbours_share_a_name(t):
    """Members side by side that have one name share its row in the table."""
    t.files("ab")
    t.good("qcT", "x.a", "a", "a", "b", "a")
    t.is_archive("x.a", model.gnu([Member(n, n.encode() + b"\n") for n in "aaba"], thin=True))


@case()
def archive_in_an_ordinary_archive_is_a_member(t):
    """An ordinary archive takes another one as it is, without its symbols."""
    t.file("o.o", objects.elf("foo"))
    t.good("rc", "inner.a", "o.o")
    t.good("rc", "x.a", "inner.a")
    t.is_archive("x.a", model.gnu([Member("inner.a", t.bytes("inner.a"))]))


@case(differs={"llvm": "makes a thin archive of an ordinary one"})
def ordinary_archive_doesnt_become_thin(t):
    """An archive that's there keeps its kind, and to ask for the other one is an error."""
    t.files("ab")
    t.good("rc", "x.a", "a")
    t.refused("rcT", "x.a", "b", about="x.a")
    t.names("x.a", "a")


@case(differs={"gnu": "throws the contents of all members away", "llvm": "makes a thin archive of it"})
def T_with_ts_changes_no_ordinary_archive(t):
    """`ts` makes the index anew like `s`, and with T it's as wrong for an ordinary archive."""
    t.files("ab")
    t.good("rc", "x.a", "a", "b")
    before = t.bytes("x.a")
    for words in (("tsT", "x.a"), ("tTs", "x.a"), ("t", "--thin", "-s", "x.a")):
        t.refused(*words, about="it isn't thin, so leave out T", code="ARC-007")
        t.is_archive("x.a", before)


@case(differs={"gnu": "throws the contents of all members away", "llvm": "makes a thin archive of it"})
def T_changes_no_ordinary_archive(t):
    """The other operations don't make a thin archive of an ordinary one either."""
    t.files("ab")
    t.good("rc", "x.a", "a", "b")
    before = t.bytes("x.a")
    for words in (("dT", "x.a", "a"), ("mT", "x.a", "a"), ("sT", "x.a")):
        t.refused(*words, about="it isn't thin, so leave out T", code="ARC-007")
        t.is_archive("x.a", before)
    t.says("tT", "x.a", out="a\nb\n")


@case(differs={"llvm": "goes on with a thin one"})
def thin_archive_needs_T_again(t):
    """To change a thin archive, T has to be given again."""
    t.files("ab")
    t.good("rcT", "x.a", "a")
    t.refused("r", "x.a", "b", about="x.a")
    t.good("rT", "x.a", "b")
    t.names("x.a", "a", "b")


@case()
def thin_members_have_their_whole_path_with_P(t):
    """With P, a member is found by its path. Without it, by the last part."""
    for name in ("one/a", "two/a"):
        t.file(name, name)
    t.good("rcTP", "x.a", "one/a", "two/a")
    t.good("dP", "x.a", "two/a")
    t.names("x.a", "one/a")


@case()
def moving_in_a_thin_archive(t):
    """m works there too."""
    t.files("abc")
    t.good("rcT", "x.a", "a", "b", "c")
    t.good("m", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member(n, n.encode() + b"\n") for n in "bca"], thin=True))


@case(differs={"gnu": "can't even list the archive"})
def thin_member_whose_file_is_gone(t):
    """If a file is gone, the archive can still be listed, and the member deleted. To print it is an error that names the file."""
    t.files("ab")
    t.good("rcT", "x.a", "a", "b")
    os.remove(t.path / "a")
    t.names("x.a", "a", "b")
    t.refused("p", "x.a", "a", about="a")
    t.good("d", "x.a", "a")
    t.names("x.a", "b")


@case(differs={"gnu": "prints as much as the file had, or refuses it when that's more than it has now"})
def thin_member_is_printed_as_it_is_now(t):
    """p prints the whole file, whether it has grown or shrunk since it was added."""
    t.file("x.a", model.gnu([Member("a", b"123456\n")], thin=True))
    for now in ("123456 and more\n", "12\n", ""):
        t.file("a", now)
        t.says("p", "x.a", out=now)
        t.says("tv", "x.a", out="rw-r--r-- 0/0      7 Jan  1 00:00 1970 a\n")


@case(differs={"gnu": "can't even list the archive", "llvm": "doesn't know such members"})
def thin_member_in_an_archive_that_has_changed(t):
    """If another archive that a member is in is gone, or has something else at that place, the rest can still be listed."""
    t.files("ab")
    t.good("rc", "in.a", "a")
    t.good("rcT", "x.a", "in.a", "b")
    t.names("x.a", "a", "b")
    whole = t.bytes("in.a")
    for now in (b"", whole.replace(b"a/", b"//"), whole[:8] + b"\n" + whole[8:]):
        t.file("in.a", now)
        t.names("x.a", "in.a:8", "b")
        t.refused("p", "x.a", about="in.a")
    os.remove(t.path / "in.a")
    t.names("x.a", "in.a:8", "b")
    t.refused("p", "x.a", about="in.a")


@case(differs={"llvm": "doesn't know such members"})
def thin_archive_that_contains_itself(t):
    """A member that's said to be in the archive itself is an error, and nothing goes round for ever."""
    for place in (8, 74):
        t.file("x.a", model.THIN + model.header("//", 6, None, None, None, None) + b"x.a/\n\n" + model.header(f"/0:{place}", 2))
        t.refused("t", "x.a", about="x.a", code="ARC-009")


@case(differs={"llvm": "makes a thin one"})
def thin_archive_without_members(t):
    """A new archive without members is an ordinary one, also with T. T makes a thin one of it later."""
    t.files("a")
    t.good("rcT", "x.a")
    t.is_archive("x.a", b"!<arch>\n")
    t.good("rT", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))


@case(differs={"llvm": "opens the archive in any case"})
def thin_archive_without_T_takes_an_archive_as_a_file(t):
    """`mc` adds to a thin archive without T, and so do `r` and `q` if it has no members. Only T opens an archive that's added, and if that's a member already, it's replaced by itself."""
    t.files("ab")
    t.good("rc", "lib.a", "b")
    lib = Member("lib.a", t.bytes("lib.a"))
    a, inner = Member("a", b"a\n"), Member("lib.a", b"b\n", inside=8, called="b")
    t.good("rcT", "x.a", "a")
    t.good("mc", "x.a")
    t.good("mc", "x.a", "lib.a", "a")
    t.is_archive("x.a", model.gnu([a, lib], thin=True))
    t.good("rT", "x.a", "lib.a")
    t.is_archive("x.a", model.gnu([a, lib], thin=True))
    t.good("rT", "x.a", "lib.a", "lib.a")
    t.is_archive("x.a", model.gnu([a, lib, inner], thin=True))
    for operation in "rq":
        t.file("y.a", model.THIN)
        t.good(operation, "y.a", "lib.a")
        t.is_archive("y.a", model.gnu([lib], thin=True))


@case()
def thin_archive_stays_thin(t):
    """If its last member is deleted, a thin archive is a thin one still."""
    t.files("a")
    t.good("rcT", "x.a", "a")
    t.good("dT", "x.a", "a")
    t.is_archive("x.a", b"!<thin>\n")


@case(differs={"llvm": "compares whole paths in any case"})
def thin_members_without_P(t):
    """Without P, t and p find a member by the last part of its path, and d doesn't find it at all."""
    t.file("one/a", "1\n")
    t.good("rcT", "x.a", "one/a")
    t.says("t", "x.a", "a", out="one/a\n")
    t.says("p", "x.a", "one/a", out="1\n")
    t.good("dT", "x.a", "a")
    t.good("dT", "x.a", "one/a")
    t.names("x.a", "one/a")


@case(differs={"llvm": "compares other paths"})
def replacing_in_a_thin_archive(t):
    """r finds a member by the last part of its path, and with P by the path that t shows."""
    for name in ("one/a", "two/a"):
        t.file(name, name)
    (t.path / "lib").mkdir()
    t.good("rcT", "lib/x.a", "one/a")
    t.says("rTv", "lib/x.a", "two/a", out="r - two/a\n")
    t.says("rTPv", "lib/x.a", "one/a", "lib/../two/a", out="a - one/a\nr - lib/../two/a\n")
    t.is_archive("lib/x.a", model.gnu([Member("../two/a", b"two/a"), Member("../one/a", b"one/a")], thin=True))


@case(differs={"llvm": "looks at every file again"})
def thin_member_keeps_the_size_it_had(t):
    """The size in a thin archive is that of the file when it was added."""
    t.files("ab")
    t.good("rcT", "x.a", "a", "b")
    t.file("a", "longer than before\n")
    t.good("rT", "x.a", "b")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n"), Member("b", b"b\n")], thin=True))


@case(differs={"gnu": "writes over the next field, and can't read the archive again", "llvm": "doesn't look into the archive"})
def thin_archive_with_numbers_that_dont_fit(t):
    """What names a member of another archive is a place in the table and one in that archive. If both together are too long for the field, that's an error, and the archive stays."""
    (t.path / "d").mkdir()
    names = [t.file(f"d/n{i:03}_" + "x" * 200, "t") for i in range(520)]
    header = model.header("big/", 150_000_000)
    t.file("in.a", model.MAGIC + header)
    os.truncate(t.path / "in.a", 8 + 60 + 150_000_000)
    with open(t.path / "in.a", "ab") as f:
        f.write(model.header("tail/", 2) + b"t\n")
    t.good("rcT", "x.a", *names)
    before = t.bytes("x.a")
    t.refused("qT", "x.a", "in.a", about="a number doesn't fit into its field: its place in another archive", code="ARC-010")
    same(t.bytes("x.a"), before, "the archive")
