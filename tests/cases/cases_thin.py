"""Thin archives, which only name their members. Doc 01 §5."""
import os

import model
import objects
from harness import case, same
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


@case(differs={"llvm": "looks at every file again"})
def thin_member_keeps_the_size_it_had(t):
    """The size in a thin archive is that of the file when it was added."""
    t.files("ab")
    t.good("rcT", "x.a", "a", "b")
    t.file("a", "longer than before\n")
    t.good("rT", "x.a", "b")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n"), Member("b", b"b\n")], thin=True))
