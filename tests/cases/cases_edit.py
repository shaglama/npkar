"""Changing an archive: r, q, m, d and their modifiers. Doc 02 §3."""
import os
import struct

import model
import objects
from harness import OLD, case, same, true
from model import Member


def made(t, names, archive="x.a", *how):
    t.files(sorted(set(names)))
    t.good("rc", *how, archive, *names)


@case(differs={"llvm": "prints nothing with v, and has another text for a new archive"})
def adding_and_replacing_with_v(t):
    """v prints `a - NAME` for what's added and `r - NAME` for what's replaced."""
    t.files("abcd")
    t.says("rcv", "x.a", "a", "b", "c", out="a - a\na - b\na - c\n")
    t.says("rv", "x.a", "b", "d", out="r - b\na - d\n")


@case(differs={"gnu": "succeeds", "llvm": "prints nothing"})
def names_with_v_that_cant_be_written(t):
    """If what v prints can't be written, that's an error, though the archive has been changed."""
    made(t, "a")
    t.file("a", "new\n")
    ran = t.command(["sh", "-c", 'exec "$@" > /dev/full', "sh", *t.archiver, "rv", "x.a", "a"])
    true(ran.code > 0, f"this should fail:\n{ran}")
    t.says("p", "x.a", out="new\n")


@case()
def new_archive_is_announced(t):
    """Without c, a new archive is worth a message, but it's no error."""
    t.files("a")
    ran = t.ar("r", "x.a", "a")
    same((ran.code, ran.out), (0, b""), "how it ends")
    true(b"creating x.a" in ran.err, f"the message should say that x.a is new:\n{ran}")


@case()
def replaced_member_keeps_its_place(t):
    """A replaced member stays where it was, and new ones go to the end in the order of the command."""
    made(t, "abc")
    t.file("b", "new\n")
    t.files("xd")
    t.good("r", "x.a", "x", "b", "d")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n"), Member("b", b"new\n"), Member("c", b"c\n"), Member("x", b"x\n"), Member("d", b"d\n")]))


@case()
def only_the_first_of_equal_names_is_replaced(t):
    """If several members have the name, r changes the first one."""
    t.files("ab")
    t.good("qc", "x.a", "a", "b", "a")
    t.file("a", "new\n")
    t.good("r", "x.a", "a")
    t.says("p", "x.a", out="new\nb\na\n")


@case()
def quick_append_never_replaces(t):
    """q puts everything at the end, whether the name is there or not."""
    made(t, "ab")
    t.good("q", "x.a", "a", "a")
    t.names("x.a", "a", "b", "a", "a")


@case(differs={"llvm": "refuses it"})
def quick_append_to_a_place(t):
    """With a or b, q puts them there, though the manual of GNU ar says that it doesn't."""
    made(t, "abc")
    t.good("qa", "a", "x.a", "c")
    t.names("x.a", "a", "c", "b", "c")
    t.good("qb", "a", "x.a", "b")
    t.names("x.a", "b", "a", "c", "b", "c")


@case(differs={"llvm": "appends with qs too"})
def quick_append_with_s_replaces(t):
    """qs is r, and so is qS. Even u goes with them."""
    made(t, "ab")
    t.file("a", "new\n")
    t.good("qs", "x.a", "a")
    t.says("p", "x.a", out="new\nb\n")
    t.file("b", "newer\n")
    t.says("qSv", "x.a", "b", out="r - b\n")
    t.says("p", "x.a", out="new\nnewer\n")
    t.good("qsuU", "x.a", "a")
    t.names("x.a", "a", "b")


@case(differs={"llvm": "keeps the order of the command"})
def adding_behind_a_member(t):
    """a puts each new member right behind the one that's named, so the last one stands first."""
    made(t, "abc")
    t.files("xy")
    t.good("ra", "a", "x.a", "x", "y")
    t.names("x.a", "a", "y", "x", "b", "c")


@case()
def adding_before_a_member(t):
    """b and i put them before that member, in the order of the command."""
    made(t, "abc")
    t.files("xyz")
    t.good("rb", "b", "x.a", "x", "y")
    t.good("ri", "a", "x.a", "z")
    t.names("x.a", "z", "a", "x", "y", "b", "c")


@case()
def replaced_member_moves_with_a_place(t):
    """With a or b, a member that's replaced goes to the place that's named as well."""
    made(t, "abcd")
    t.good("rb", "b", "x.a", "d")
    t.names("x.a", "a", "d", "b", "c")


@case(differs={"gnu": "loses the new file", "llvm": "puts it at the end if PLACE is the member itself"})
def replacing_the_place_itself(t):
    """PLACE may be the member that's replaced, or stand right in front of it. The new file is in the archive in any case."""
    made(t, "abc")
    for modifier, place, order in (("b", "b", "abc"), ("a", "b", "abc"), ("i", "a", "abc"), ("a", "a", "abc")):
        t.file("b", f"new {modifier} {place}\n")
        t.good("r" + modifier, place, "x.a", "b")
        t.names("x.a", *("bac" if place == "a" and modifier == "i" else order))
        t.says("p", "x.a", "b", out=f"new {modifier} {place}\n")
    t.file("y", "y\n")
    t.good("ra", "b", "x.a", "b", "y")  # and then the new one is PLACE
    t.names("x.a", "a", "b", "y", "c")


@case(differs={"gnu": "loses the second file"})
def replacing_two_of_one_name(t):
    """Two files of one name replace two members of it, each in its place, whether these are neighbours or not."""
    t.file("a", "old 1\n")
    t.file("some/a", "old 2\n")
    t.good("rc", "x.a", "a", "some/a")
    t.file("a", "new 1\n")
    t.file("some/a", "new 2\n")
    t.good("r", "x.a", "a", "some/a")
    t.says("p", "x.a", out="new 1\nnew 2\n")
    t.file("b", "b\n")
    t.good("rc", "y.a", "b")
    t.good("rb", "b", "y.a", "a")
    t.good("q", "y.a", "a")
    t.good("r", "y.a", "a", "some/a")
    t.names("y.a", "a", "b", "a")
    t.says("p", "y.a", out="new 1\nb\nnew 2\n")


@case(differs={"gnu": "drops the third, and says that it's in"})
def replacing_two_and_adding_one_of_one_path(t):
    """In a thin archive too, three files of one path replace two members of it, and the third is added."""
    t.file("some/a", "a")
    t.good("rcT", "x.a", "some/a", "some/a")
    t.good("rT", "x.a", "some/a", "some/a", "some/a")
    t.names("x.a", "some/a", "some/a", "some/a")


@case(differs={"llvm": "refuses it"})
def unknown_place_is_the_end(t):
    """If there's no member of that name, new ones go to the end."""
    made(t, "ab")
    t.files("x")
    t.good("ra", "zz", "x.a", "x")
    t.names("x.a", "a", "b", "x")


@case(differs={"llvm": "refuses it"})
def new_member_that_is_the_place(t):
    """PLACE may be a file that this very command adds."""
    made(t, "ab")
    t.files("xyz")
    t.good("rb", "x", "x.a", "x", "y")
    t.names("x.a", "a", "b", "y", "x")
    t.good("ra", "z", "x.a", "z")
    t.names("x.a", "a", "b", "y", "x", "z")


@case(differs={"llvm": "keeps the order that they had"})
def moving_to_the_end(t):
    """m moves members to the end, in the order of the command."""
    made(t, "abcd")
    t.good("m", "x.a", "b", "a")
    t.names("x.a", "c", "d", "b", "a")


@case(differs={"llvm": "keeps the order that they had"})
def moving_to_a_place(t):
    """With a, b or i they go behind or before a member, in the same order as new ones."""
    made(t, "abcde")
    t.good("ma", "a", "x.a", "d", "e")
    t.names("x.a", "a", "e", "d", "b", "c")
    t.good("mb", "a", "x.a", "c")
    t.names("x.a", "c", "a", "e", "d", "b")


@case(differs={"llvm": "keeps the order that they had"})
def moving_a_name_twice(t):
    """Each time it's the member of this name that stands first now."""
    made(t, "ab")
    t.good("m", "x.a", "a", "a")
    t.names("x.a", "b", "a")
    t.file("some/a", "second\n")
    t.good("q", "x.a", "some/a")
    t.says("p", "x.a", out="b\na\nsecond\n")
    t.good("m", "x.a", "a")
    t.says("p", "x.a", out="b\nsecond\na\n")
    t.good("m", "x.a", "a", "a", "b")
    t.says("p", "x.a", out="second\na\nb\n")


@case(differs={"llvm": "keeps the order that they had"})
def moving_the_place_itself(t):
    """A member can't stand beside itself: it goes to the end. What's moved next goes to where it's now, or to another one of its name."""
    for modifier, words, order in (("a", "b", "acb"), ("a", "bc", "abc"), ("b", "bc", "acb"), ("b", "ba", "cab"), ("a", "ba", "cba")):
        made(t, "abc")
        t.good("m" + modifier, "b", "x.a", *words)
        t.names("x.a", *order)
        os.remove(t.path / "x.a")
    made(t, "abc")
    t.file("some/b", "second\n")
    t.good("q", "x.a", "some/b")
    t.good("ma", "b", "x.a", "b", "a")
    t.says("p", "x.a", out="c\nsecond\na\nb\n")


@case()
def moving_nothing(t):
    """m without names leaves the members as they are."""
    made(t, "ab")
    before = t.bytes("x.a")
    t.good("m", "x.a")
    t.is_archive("x.a", before)


@case()
def moving_what_isnt_there(t):
    """To move a member that isn't there is an error, and the archive stays as it was."""
    made(t, "ab")
    before = t.bytes("x.a")
    t.refused("m", "x.a", "zz", about="zz")
    t.refused("m", "x.a", "a", "zz", about="zz")
    t.is_archive("x.a", before)


@case(differs={"llvm": "moves all the same"})
def moving_with_c_is_replacing(t):
    """mc is r: it replaces and adds, and makes an archive that isn't there."""
    made(t, "ab")
    t.file("a", "new\n")
    t.file("c", "c\n")
    t.good("mc", "x.a", "a", "c")
    t.says("p", "x.a", out="new\nb\nc\n")
    t.good("mc", "y.a", "c")
    t.names("y.a", "c")


@case(differs={"llvm": "prints nothing with v"})
def names_with_v_are_as_given(t):
    """What v prints is the name on the command line, directories included."""
    t.files("a")
    t.file("some/b", "x")
    t.says("rcv", "x.a", "a", "some/b", out="a - a\na - some/b\n")
    t.says("rv", "x.a", "some/b", out="r - some/b\n")
    t.says("dv", "x.a", "some/b", out="d - some/b\n")
    t.names("x.a", "a")


@case(differs={"llvm": "prints nothing"})
def moving_with_v(t):
    """v prints `m - NAME`."""
    made(t, "ab")
    t.says("mv", "x.a", "a", out="m - a\n")


@case()
def deleting(t):
    """d takes members out, and the rest stay in order."""
    made(t, "abcd")
    t.good("d", "x.a", "c", "a")
    t.is_archive("x.a", model.gnu([Member("b", b"b\n"), Member("d", b"d\n")]))


@case(differs={"llvm": "says nothing of what it deletes, nor of what isn't there"})
def deleting_with_v(t):
    """v prints `d - NAME`, and names what isn't there. That's no error."""
    made(t, "ab")
    t.says("dv", "x.a", "a", "zz", out="d - a\nNo member named `zz'\n")
    t.good("d", "x.a", "zz")
    t.names("x.a", "b")


@case()
def deleting_one_of_equal_names(t):
    """d takes the first one, and with N the one with that number."""
    t.files("ab")
    t.file("v/a", "second\n")
    t.good("qc", "x.a", "a", "b", "v/a")
    t.good("dN", "2", "x.a", "a")
    t.says("p", "x.a", out="a\nb\n")
    t.good("q", "x.a", "v/a")
    t.good("d", "x.a", "a")
    t.says("p", "x.a", out="b\nsecond\n")


@case()
def number_must_be_positive(t):
    """N wants a number from 1."""
    made(t, "a")
    for number, code in (("0", "CLI-007"), ("x", "CLI-007"), ("-1", "CLI-003")):  # the last is an option
        t.refused("dN", number, "x.a", "a", code=code)
    t.names("x.a", "a")


@case(differs={"llvm": "wants nothing but digits"})
def number_with_blanks_around_it(t):
    """A plus in front of NUMBER and blanks around it are part of it."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("a", b"2")]))
    for number in ("2", "+2", " 2", "2 ", "\t02\n"):
        t.good("xN", number, "x.a", "a")
        same(t.bytes("a"), b"2", f"the file after xN {number!r}")
        os.remove(t.path / "a")


@case(differs={"llvm": "puts a file in the place of the link"})
def new_archive_through_a_link(t):
    """If a link leads to where there's nothing yet, the archive is made there, and the link stays one."""
    t.files("a")
    (t.path / "lib").mkdir()
    os.symlink("lib/real.a", t.path / "x.a")
    t.good("rc", "x.a", "a")
    same(os.readlink(t.path / "x.a"), "lib/real.a", "where the link leads")
    t.is_archive("lib/real.a", model.gnu([Member("a", b"a\n")]))
    os.symlink("missing/real.a", t.path / "y.a")
    t.refused("rc", "y.a", "a", about="y.a", code="FILE-002")


@case()
def new_archive_at_a_path_that_isnt_there(t):
    """An archive isn't made at a path that ends in a slash, or that leads through a directory that isn't there and back."""
    t.files("a")
    for path in ("build/", "x.a/", "missing/../x.a", "missing/x.a"):
        t.refused("rc", path, "a", about=path, code="FILE-002")
    same(sorted(os.listdir(t.path)), ["a"], "the files")


@case()
def archive_below_a_closed_directory(t):
    """It does no harm if a directory above the current one may not be looked into."""
    t.file("above/here/a", "a\n")
    os.chmod(t.path / "above", 0)
    try:
        if os.access(t.path / "above/here", os.F_OK):
            return  # nothing is closed to root
    finally:
        os.chmod(t.path / "above", 0o755)
    shell = 'cd above/here && chmod 0 .. && "$@"; code=$?; chmod 755 "$OLDPWD/above"; exit $code'
    for words in (("rc", "x.a", "a"), ("r", "x.a", "a"), ("s", "x.a"), ("rcT", "y.a", "a"), ("t", "y.a")):
        ran = t.command(["sh", "-c", shell, "sh", *t.archiver, *words])
        same((ran.code, ran.err), (0, b""), f"how {' '.join(words)} ends")


@case(differs={"gnu": "takes both for 1, and deletes the member"})
def number_that_is_only_partly_one(t):
    """1x is no number, and 2 to the 32nd and one isn't 1."""
    made(t, "a")
    t.refused("dN", "1x", "x.a", "a", code="CLI-007")
    t.names("x.a", "a")
    t.ar("dN", "4294967297", "x.a", "a")
    t.names("x.a", "a")
    t.good("dN", "1", "x.a", "a")
    t.names("x.a")


@case()
def deleting_all(t):
    """What's left without members is an empty archive."""
    made(t, "ab")
    t.good("d", "x.a", "a", "b")
    t.is_archive("x.a", b"!<arch>\n")


@case()
def nothing_to_delete(t):
    """d without names leaves the archive alone."""
    made(t, "ab")
    t.good("d", "x.a")
    t.names("x.a", "a", "b")


@case(differs={"llvm": "takes a file of the same date too"})
def newer_files_only_with_u(t):
    """ru replaces a member only by a file with a later date. The archive has to know dates, so U."""
    made(t, "ab", "x.a", "-U")
    t.file("a", "newer\n", date=OLD + 1)
    t.file("b", "older\n", date=OLD - 1)
    t.good("ruU", "x.a", "a", "b")
    t.says("p", "x.a", out="newer\nb\n")
    t.file("a", "same date\n", date=OLD + 1)
    t.good("ruU", "x.a", "a")
    t.says("p", "x.a", out="newer\nb\n")


@case(differs={"llvm": "takes a file of the same date too"})
def two_files_that_may_be_newer(t):
    """A file that isn't newer leaves the member to the next one of its name, and isn't added."""
    made(t, "a", "x.a", "-U")
    t.file("some/a", "older\n", date=OLD - 1)
    t.file("more/a", "newer\n", date=OLD + 1)
    t.says("rvuU", "x.a", "some/a", "more/a", "some/a", out="r - more/a\na - some/a\n")
    t.says("p", "x.a", out="newer\nolder\n")
    same(t.ar("ru", "x.a", "a", "a", "a").code, 0, "the exit code")  # with a message about u without U
    t.says("p", "x.a", out="newer\nolder\n")


@case(differs={"llvm": "compares with the date 0 without a word"})
def u_without_dates_is_said_to_be_useless(t):
    """Without U every date is 0, so u replaces everything, and a message says why."""
    made(t, "a")
    t.file("a", "older\n", date=OLD - 5)
    ran = t.ar("ru", "x.a", "a")
    same(ran.code, 0, "the exit code")
    true(b"`u'" in ran.err and b"`U'" in ran.err, f"a message should name u and U:\n{ran}")
    t.says("p", "x.a", out="older\n")


@case(differs={"llvm": "sets them to 0 without U"})
def stored_fields_are_kept(t):
    """A member that stays keeps its date, owner and mode, also when U isn't given any more. Only new ones go by that."""
    one = Member("a", b"a\n", date=OLD, uid=1234, gid=567, mode=0o100755)
    t.file("x.a", model.gnu([one]))
    t.files("b")
    t.good("r", "x.a", "b")
    t.is_archive("x.a", model.gnu([one, Member("b", b"b\n")]))


@case()
def missing_file_changes_nothing(t):
    """If one of the files isn't there, that's an error, and the archive stays as it was."""
    made(t, "ab")
    before = t.bytes("x.a")
    t.files("c")
    t.refused("r", "x.a", "c", "missing", about="missing", code="FILE-001")
    t.is_archive("x.a", before)
    t.refused("rc", "new.a", "c", "missing", about="missing")
    true(not t.there("new.a"), "a new archive shouldn't be left behind")


@case(differs={"gnu": "stores the archive that it has just begun"})
def new_archive_in_itself(t):
    """An archive that isn't there can't become a member of itself."""
    t.files("a")
    t.refused("rc", "x.a", "a", "x.a", about="x.a", code="FILE-001")
    true(not t.there("x.a"), "there should be no archive")
    t.good("rc", "x.a", "a")
    t.good("r", "x.a", "x.a")  # but one that's there can
    t.names("x.a", "a", "x.a")


@case()
def directory_is_no_member(t):
    """A directory can't be added."""
    t.file("dir/a", "x")
    t.refused("rc", "x.a", "dir", about="dir", code="FILE-003")
    true(not t.there("x.a"), "there should be no archive")


@case(differs={"llvm": "prints something else"})
def deleting_from_an_archive_that_isnt_there(t):
    """d makes an empty archive then, with the same message as r."""
    ran = t.ar("d", "x.a", "a")
    same(ran.code, 0, "the exit code")
    true(b"creating x.a" in ran.err, f"the message should say that x.a is new:\n{ran}")
    t.is_archive("x.a", b"!<arch>\n")


@case(differs={"llvm": "gives it the mode of a new file"})
def archive_keeps_its_mode(t):
    """Changing an archive leaves its rights as they are."""
    made(t, "ab")
    os.chmod(t.path / "x.a", 0o640)
    t.good("d", "x.a", "a")
    same(oct(t.stat("x.a").st_mode & 0o7777), oct(0o640), "the mode")


@case(differs={"llvm": "takes none of these bits away"})
def archive_loses_the_bits_that_run_it_for_others(t):
    """Setuid goes, and setgid if the group may run the file, as with every file that's written to. The sticky bit stays."""
    made(t, "ab")
    for mode, then in ((0o6775, 0o775), (0o2664, 0o2664), (0o1644, 0o1644)):
        os.chmod(t.path / "x.a", mode)
        t.good("r", "x.a", "a")
        same(oct(t.stat("x.a").st_mode & 0o7777), oct(then), f"the mode after {mode:o}")


@case(differs={"llvm": "drops them"})
def archive_keeps_its_attributes(t):
    """Extended attributes stay, and an access list that its directory gives to new files doesn't get onto the archive."""
    made(t, "ab")
    entry = lambda tag, perm, who=0xFFFFFFFF: struct.pack("<HHI", tag, perm, who)
    access = struct.pack("<I", 2) + entry(1, 6) + entry(2, 6, 65534) + entry(4, 6) + entry(0x10, 6) + entry(0x20, 0)  # user:nobody:rw-
    try:
        os.setxattr(t.path / "x.a", "user.npkar", b"kept")
        os.setxattr(t.path, "system.posix_acl_default", access)
    except OSError:
        return  # the file system has none
    t.good("r", "x.a", "a")
    same({name: os.getxattr(t.path / "x.a", name) for name in os.listxattr(t.path / "x.a")}, {"user.npkar": b"kept"}, "the attributes")
    os.setxattr(t.path / "x.a", "system.posix_acl_access", access)
    t.good("d", "x.a", "b")
    same(os.getxattr(t.path / "x.a", "system.posix_acl_access"), access, "the access list")
    same(oct(t.stat("x.a").st_mode & 0o777), oct(0o660), "the mode")


@case()
def new_archive_obeys_the_umask(t):
    """A new archive has the mode 666 without what the umask takes away."""
    t.files("a")
    for mask, mode in ((0o022, 0o644), (0o077, 0o600), (0, 0o666)):
        t.good("rc", f"x{mask:o}.a", "a", umask=mask)
        same(oct(t.stat(f"x{mask:o}.a").st_mode & 0o7777), oct(mode), f"the mode with umask {mask:o}")


@case(differs={"llvm": "puts a file in the place of the link"})
def link_to_an_archive_stays_a_link(t):
    """If the archive is a symbolic link, the file it leads to is changed."""
    made(t, "ab")
    os.symlink("x.a", t.path / "link.a")
    t.good("d", "link.a", "a")
    true((t.path / "link.a").is_symlink(), "link.a should be a link still")
    t.names("x.a", "b")
    (t.path / "some").mkdir()
    os.symlink("../x.a", t.path / "some/link.a")
    t.file("c", "c\n")
    t.good("r", "some/link.a", "c")
    t.names("x.a", "b", "c")


@case(differs={"llvm": "breaks the link"})
def second_name_of_an_archive_sees_the_change(t):
    """If the archive has another name in the file system, that shows the change too."""
    made(t, "ab")
    os.link(t.path / "x.a", t.path / "same.a")
    t.good("d", "x.a", "a")
    t.names("same.a", "b")


@case(differs={"llvm": "puts another file in its place"})
def archive_that_cant_be_written(t):
    """If the archive may not be written, that's an error, and it stays as it was, though its directory may be written.
    The same if the archive may be written, and its directory not."""
    made(t, "ab")
    before = t.bytes("x.a")
    for archive, directory in ((0o444, 0o755), (0o644, 0o555)):
        os.chmod(t.path / "x.a", archive)
        os.chmod(t.path, directory)
        ran = t.ar("d", "x.a", "a")
        os.chmod(t.path, 0o755)
        true(ran.code > 0 and ran.err, f"this should fail:\n{ran}")
        t.is_archive("x.a", before)


@case()
def nothing_else_is_left_behind(t):
    """After a change, and after one that failed, there are no other files."""
    made(t, "ab")
    t.good("d", "x.a", "a")
    t.ar("r", "x.a", "missing")
    same(sorted(os.listdir(t.path)), ["a", "b", "x.a"], "the files")


@case(differs={"llvm": "ignores l and its text"})
def dependencies_of_a_library(t):
    """l TEXT stores the text, with a 0 behind it, as the member __.LIBDEP."""
    t.files("a")
    t.good("rcl", "-L/lib -lfoo", "x.a", "a")
    t.good("rc", "--record-libdeps=-L/lib -lfoo", "y.a", "a")
    want = model.gnu([Member("a", b"a\n"), Member("__.LIBDEP", b"-L/lib -lfoo\0")])
    t.is_archive("x.a", want)
    t.is_archive("y.a", want)


@case(differs={"llvm": "takes l without a value"})
def dependencies_stand_behind_the_first_file(t):
    """The member that l makes is added or replaced like a file that's named behind the first one, and other operations find it there."""
    t.files("abc")
    t.says("rcvl", "one", "x.a", "a", "b", "c", out="a - a\na - __.LIBDEP\na - b\na - c\n")
    t.says("rvl", "other", "x.a", out="r - __.LIBDEP\n")
    same(t.ar("ruvl", "new", "x.a").out, b"", "what u prints")  # its date is 0 like the other's
    t.says("p", "x.a", out="a\nother\0b\nc\n")
    t.says("tl", "any", "x.a", "c", out="c\n__.LIBDEP\n")
    t.says("dvl", "any", "x.a", "a", "b", out="d - a\nd - __.LIBDEP\nd - b\n")
    t.names("x.a", "c")


@case(differs={"llvm": "takes l without a value"})
def value_in_the_word_of_letters(t):
    """If l isn't the last letter, the rest of its word is its value. In a first word without a dash, each letter is a word with a dash of its own."""
    t.files("a")
    t.good("-rclabc", "x.a", "a")
    t.says("p", "x.a", "__.LIBDEP", out="abc\0")
    t.file("some/a", "x")
    t.good("rclPv", "y.a", "some/a")
    t.says("p", "y.a", out="x-P\0")
    t.names("y.a", "a", "__.LIBDEP")


@case(differs={"gnu": "stores the way to a file that it has removed"})
def dependencies_of_a_thin_archive(t):
    """A thin archive only names files, so it can't have the text of l."""
    t.files("a")
    t.refused("rcTl", "-lfoo", "x.a", "a", code="CLI-005")
    same(t.there("x.a"), False, "whether there's an archive")


def written(t, *words):
    """Whether a command that works writes the archive x.a."""
    os.utime(t.path / "x.a", (OLD, OLD))
    ran = t.ar(*words)
    same(ran.code, 0, f"the exit code of {' '.join(words)}")
    return int(t.stat("x.a").st_mtime) != OLD


@case(differs={"llvm": "writes it in any case"})
def archive_is_written_only_if_something_is_done(t):
    """If no member is added, replaced, moved or deleted, the archive isn't touched, and keeps its date."""
    made(t, "abc")
    for words in (["r", "x.a"], ["q", "x.a"], ["d", "x.a"], ["m", "x.a"], ["d", "x.a", "zz"], ["rs", "x.a"], ["dS", "x.a", "zz"], ["t", "x.a"]):
        true(not written(t, *words), f"{' '.join(words)} shouldn't write the archive")
    for words in (["r", "x.a", "a"], ["m", "x.a", "c"], ["s", "x.a"], ["d", "x.a", "b"]):
        true(written(t, *words), f"{' '.join(words)} should write the archive")


@case(differs={"llvm": "makes it with r already"})
def index_comes_with_a_change(t):
    """r without files makes no index, even with s. t with s does, and lists nothing then."""
    o = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("x.a", model.gnu([o], index=False))
    t.good("rs", "x.a")
    t.is_archive("x.a", model.gnu([o], index=False))
    t.says("ts", "x.a", out="")
    t.is_archive("x.a", model.gnu([o]))


@case(differs={"llvm": "prints nothing with v"})
def each_name_takes_the_next_member(t):
    """If a name is there twice, on the command line and in the archive, the first takes the first and the second the second."""
    for i in "12":
        t.file(f"{i}/a", i)
    t.says("rcv", "x.a", "1/a", "2/a", out="a - 1/a\na - 2/a\n")
    t.says("rv", "x.a", "2/a", "1/a", out="r - 2/a\nr - 1/a\n")
    t.says("p", "x.a", out="21")
    t.says("p", "x.a", "a", "a", out="21")
    t.says("t", "x.a", "a", "a", out="a\na\n")
    t.good("d", "x.a", "a")
    t.says("rv", "x.a", "1/a", "2/a", out="r - 1/a\na - 2/a\n")
    t.good("d", "x.a", "a", "a")
    t.is_archive("x.a", b"!<arch>\n")


@case(differs={"llvm": "stores no paths"})
def stored_paths_need_P_again(t):
    """If an archive with paths is changed without P, a path in the table of names is cut to its last part. One in a header stays."""
    long, short = "dir/deeper/longer_name.txt", "dir/a"
    for name in (long, short):
        t.file(name, "x")
    t.good("rcP", "x.a", long, short)
    t.good("sP", "x.a")
    t.is_archive("x.a", model.gnu([Member(long, b"x"), Member(short, b"x")]))
    t.good("s", "x.a")
    t.is_archive("x.a", model.gnu([Member("longer_name.txt", b"x"), Member(short, b"x")]))


@case(differs={"llvm": "stores no paths"})
def stored_paths_are_compared_whole(t):
    """Without P, the name on the command line is cut to its last part, and a member's isn't, so a path is found with P only.
    r cuts both."""
    long = "dir/deeper/longer_name.txt"
    t.file(long, "x")
    t.file("longer_name.txt", "new")
    t.good("rcP", "x.a", long)
    for name in (long, "longer_name.txt"):
        same(t.ar("t", "x.a", name).out, b"", f"what t finds for {name}")
    t.says("tP", "x.a", long, out=long + "\n")
    t.good("d", "x.a", long)
    t.says("rv", "x.a", "longer_name.txt", out="r - longer_name.txt\n")


@case()
def place_is_compared_whole(t):
    """PLACE is taken as it stands, with its directories."""
    made(t, "ab")
    t.files("x")
    if t.which != "llvm":  # which refuses a place that isn't there
        t.good("ra", "some/a", "x.a", "x")
        t.names("x.a", "a", "b", "x")


@case(differs={"llvm": "doesn't know the variable"})
def dates_from_the_environment(t):
    """With U, SOURCE_DATE_EPOCH is the date of all new members."""
    t.files("a")
    t.good("rcU", "x.a", "a", SOURCE_DATE_EPOCH=12345)
    same(t.bytes("x.a")[24:36], b"12345       ", "the date")
    t.good("rc", "y.a", "a", SOURCE_DATE_EPOCH=12345)
    t.is_archive("y.a", model.gnu([Member("a", b"a\n")]))


@case(differs={"llvm": "doesn't know SOURCE_DATE_EPOCH"})
def odd_dates_of_the_environment(t):
    """What SOURCE_DATE_EPOCH begins with is the date, written as a number in C. If that's none, it's 0."""
    t.files("a")
    for text, date in (("", 0), ("x", 0), ("12x", 12), (" +12 ", 12), ("-5", -5), ("0x10", 16), ("0x", 0), ("010", 8), ("999999999999", 999999999999), ("99999999999999999999", -1), ("0b101", 5), ("0b2", 0)):
        t.good("rcU", "x.a", "a", SOURCE_DATE_EPOCH=text)
        same(t.bytes("x.a")[24:36], str(date).encode().ljust(12), f"the date by {text!r}")


@case(differs={"gnu": "cuts off the last digits", "llvm": "doesn't know SOURCE_DATE_EPOCH"})
def dates_of_the_environment_that_dont_fit(t):
    """A date has 12 characters at most, so a number with more is an error."""
    t.files("a")
    for text in ("1000000000000", "9223372036854775807", "-9223372036854775808", "0x7fffffffffffffff"):
        t.refused("rcU", "x.a", "a", about="a number doesn't fit into its field: the date", code="ARC-010", SOURCE_DATE_EPOCH=text)
    true(not t.there("x.a"), "there should be no archive")


@case()
def special_files_go_by_their_size(t):
    """A device, and a file that says that it's empty, become empty members."""
    t.good("rc", "x.a", "/dev/null", "/dev/zero", "/proc/version")
    t.is_archive("x.a", model.gnu([Member("null"), Member("zero"), Member("version")]))


@case(differs={"gnu": "stores an empty member", "llvm": "reads it to its end"})
def pipe_on_standard_input_is_no_member(t):
    """/dev/stdin can't become a member if it's a pipe: nobody knows how long that is."""
    ran = t.command([*t.archiver, "rc", "x.a", "/dev/stdin"], given=b"some text")
    true(ran.code > 0, f"this should fail:\n{ran}")
    same(t.there("x.a"), False, "whether there's an archive")
