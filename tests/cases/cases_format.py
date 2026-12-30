"""The bytes of ordinary archives: doc 01 §1 to §4."""
import os
import time

import model
import objects
from harness import OLD, case, same, true
from model import Member


@case()
def empty_archive(t):
    """An archive without members is its first eight bytes."""
    t.good("rc", "x.a")
    t.is_archive("x.a", b"!<arch>\n")


@case()
def headers_say_nothing_of_the_machine(t):
    """By default a member has no date, no owner and the mode 644, whatever its file had."""
    t.file("a.txt", "hello\n", mode=0o755)
    t.good("rc", "x.a", "a.txt")
    t.is_archive("x.a", model.gnu([Member("a.txt", b"hello\n")]))


@case(differs={"llvm": "leaves the type out of the mode"})
def headers_with_the_files_own_data(t):
    """With U there are the date, the owner and the whole mode of the file, its type included."""
    t.file("a.txt", "hello\n", mode=0o750)
    t.good("rcU", "x.a", "a.txt")
    t.is_archive("x.a", model.gnu([Member("a.txt", b"hello\n", date=OLD, uid=os.getuid(), gid=os.getgid(), mode=0o100750)]))


@case()
def odd_member_is_padded(t):
    """Behind a member of odd length stands a newline, also at the end, and its size doesn't count it."""
    t.file("a", "1")
    t.file("b", "333")
    t.good("rc", "x.a", "a", "b")
    t.is_archive("x.a", model.gnu([Member("a", b"1"), Member("b", b"333")]))
    true(t.bytes("x.a").endswith(b"333\n"), "the archive should end in a newline")


@case()
def names_up_to_15_bytes_stand_in_the_header(t):
    """A name of 15 bytes and its slash fill the field; one of 16 goes to the table of long names."""
    members = [Member("n" * k, b"x") for k in (14, 15, 16, 17, 100)]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", *[m.name for m in members])
    t.is_archive("x.a", model.gnu(members))
    t.names("x.a", *[m.name for m in members])


@case(differs={"llvm": "stores each long name once"})
def each_long_name_has_a_row_of_its_own(t):
    """A long name that's there twice stands in the table twice."""
    one, two = "a_name_with_some_length.o", "another_name_with_length.o"
    for name in (one, two):
        t.file(name, name[0])
    order = [one, one, two, one]
    t.good("qc", "x.a", *order)
    t.is_archive("x.a", model.gnu([Member(name, name[0].encode()) for name in order]))


@case(differs={"gnu": "can't read its own archive again", "llvm": "the same"})
def names_that_look_like_something_else(t):
    """A name that a reader would take for an index, a table, or the length of a name in front of the contents stands in the table of long names, however short it is."""
    names = ["__.SYMDEF", "ARFILENAMES", "#1/5", "b"]
    for name in names:
        t.file(name, "x")
    t.good("rcP", "x.a", *names)
    t.names("x.a", *names)
    t.is_archive("x.a", model.gnu([Member(name, b"x") for name in names]))
    for name in names:
        t.says("pP", "x.a", name, out="x")
    t.file("some/#1", "x")
    t.good("rc", "y.a", "some/#1")
    t.is_archive("y.a", model.gnu([Member("#1", b"x")]))


@case(differs={"gnu": "makes no such kinds", "llvm": "the first member is gone if there's no index in front of it"})
def members_called_like_the_index_of_the_bsds(t):
    """In the kinds of the BSDs and macOS, only the first header is an index. A file with such a name is a member anywhere behind it, and if it's the first one, an index stands in front, also an empty one. With S there may be none, and so there's no archive."""
    names = sorted(model.LIKE_INDEX)
    x = b"8 bytes\n"  # macOS's kind fills others up
    for name in [*names, "b"]:
        t.file(name, x)
    for kind in ("bsd", "darwin"):
        t.good(f"--format={kind}", "rc", f"{kind}.a", "b", *names)
        t.is_archive(f"{kind}.a", model.bsd([Member(name, x) for name in ("b", *names)], darwin=kind == "darwin"))
        t.names(f"{kind}.a", "b", *names)
        for name in names:
            t.says("p", f"{kind}.a", name, out="8 bytes\n")
        t.good("d", f"{kind}.a", "b")
        t.is_archive(f"{kind}.a", model.bsd([Member(name, x) for name in names], darwin=kind == "darwin"))
        t.names(f"{kind}.a", *names)
        for name in names:
            t.good("d", f"{kind}.a", name)
        t.names(f"{kind}.a")
        t.refused(f"--format={kind}", "rcS", "new.a", names[0], "b", about=names[0], code="ARC-019")
        if t.there("new.a"):
            raise Wrong("there is an archive that loses its first member")
        t.good(f"--format={kind}", "rcS", f"{kind}2.a", "b", names[0])
        t.names(f"{kind}2.a", "b", names[0])


@case()
def names_may_have_any_bytes(t):
    """Spaces, also at the end, a newline, and bytes that are no ASCII are part of a name."""
    members = [Member(name, b"x") for name in ("with space", "end ", "ü.txt", "two\nlines", "\udcff\udcfe")]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", *[m.name for m in members])
    t.is_archive("x.a", model.gnu(members))


@case()
def only_the_last_part_of_a_path_is_stored(t):
    """A member is called like its file without the directories."""
    t.file("some/where/a.txt", "x")
    t.good("rc", "x.a", "some/where/a.txt")
    t.is_archive("x.a", model.gnu([Member("a.txt", b"x")]))


@case(differs={"llvm": "stores the last part only"})
def full_paths_with_P(t):
    """With P the path is stored as it was given."""
    t.file("dir/a.txt", "x")
    t.file("dir/deeper/and/longer.txt", "y")
    t.good("rcP", "x.a", "dir/a.txt", "dir/deeper/and/longer.txt")
    t.is_archive("x.a", model.gnu([Member("dir/a.txt", b"x"), Member("dir/deeper/and/longer.txt", b"y")]))


@case(differs={"gnu": "cuts a path that stands in the header at its first slash", "llvm": "stores the last part only"})
def full_paths_are_read_again(t):
    """A path that P has stored is read as a whole, wherever it stands."""
    for name in ("dir/a.txt", "dir/deeper/and/longer.txt", "./b"):
        t.file(name, "x")
    t.good("rcP", "x.a", "dir/a.txt", "dir/deeper/and/longer.txt", "./b")
    t.names("x.a", "dir/a.txt", "dir/deeper/and/longer.txt", "./b")


@case(differs={"llvm": "has no f"})
def names_cut_to_15_bytes_with_f(t):
    """With f a longer name is cut to 15 bytes, and there's no table."""
    t.file("a_very_long_name.o", "x")
    t.good("rcf", "x.a", "a_very_long_name.o")
    t.is_archive("x.a", model.gnu([Member("a_very_long_nam", b"x")]))


@case(differs={"llvm": "doesn't know f"})
def old_names_are_cut_with_f(t):
    """Whatever writes the archive with f cuts the names in the table of long names, those of members that stay as well."""
    long, path = "a_name_with_more_than_15.o", "directory/of/more_names.o"
    for name in ("a", "b", long, path):
        t.file(name, "x")
    for words, first in ((("qf", "x.a", "b"), "ab"), (("df", "x.a", "a"), ""), (("mf", "x.a", "a"), ""), (("sf", "x.a"), "a")):
        t.good("rcP", "x.a", "a", long, path)
        t.good(*words)
        t.names("x.a", *(["a"] if "a" in first else []), long[:15], "more_names.o", *(["b"] if "b" in first else []), *(["a"] if words[0] == "mf" else []))
        true(b"//" not in t.bytes("x.a"), "there should be no table of long names any more")
        os.remove(t.path / "x.a")
    t.good("rcP", "x.a", "a", long, path)
    t.good("rfP", "x.a", "b")
    t.is_archive("x.a", model.gnu([Member(name, b"x") for name in ("a", long[:15], path[:15], "b")]))


@case(differs={"llvm": "doesn't know f"})
def names_with_P_are_compared_as_they_are(t):
    """With P, a name isn't cut before it's compared, and so rPf doesn't find what it stored itself."""
    long = "a_name_with_more_than_15.o"
    t.file(long, "x")
    t.good("rcPf", "x.a", long)
    t.says("rvPf", "x.a", long, out=f"a - {long}\n")
    t.says("rvf", "x.a", long, out=f"r - {long}\n")
    t.names("x.a", long[:15], long[:15])


@case()
def order_of_the_special_members(t):
    """First the index, then the long names, then the members."""
    one = objects.elf("foo")
    t.file("an_object_with_a_long_name.o", one)
    t.file("a.txt", "x")
    t.good("rc", "x.a", "a.txt", "an_object_with_a_long_name.o")
    t.is_archive("x.a", model.gnu([Member("a.txt", b"x"), Member("an_object_with_a_long_name.o", one, ["foo"])]))


@case(differs={"llvm": "gives the index the date 0 with U too"})
def index_has_the_time_with_U(t):
    """With U the index has the time of now, but neither owner nor mode."""
    one = objects.elf("foo")
    t.file("o.o", one)
    before = int(time.time())
    t.good("rcU", "x.a", "o.o")
    after = int(time.time())
    date = int(t.bytes("x.a")[24:36])
    true(before <= date <= after, f"the index is dated {date}, and it was made from {before} to {after}")
    member = Member("o.o", one, ["foo"], OLD, os.getuid(), os.getgid(), 0o100644)
    t.is_archive("x.a", model.gnu([member], date=date))


@case()
def same_inputs_same_bytes(t):
    """Dates, owners and modes of the files, the directory and the time don't show."""
    for folder, mode, date in (("one", 0o600, OLD), ("two/deeper", 0o755, OLD + 12345)):
        t.file(f"{folder}/o.o", objects.elf("foo"), mode=mode, date=date)
        t.good("rcs", "x.a", "o.o", folder=folder)
    same(t.bytes("one/x.a"), t.bytes("two/deeper/x.a"), "the second archive")


@case()
def worked_example(t):
    """The example of the plan, doc 01 §2, with its places."""
    t.file("a.txt", "x")
    t.file("an_object_with_a_long_name.o", objects.elf("foo"))
    t.good("rc", "x.a", "a.txt", "an_object_with_a_long_name.o")
    got = t.bytes("x.a")
    for at, want in ((0, b"!<arch>\n"), (8, b"/ "), (56, b"12 "), (68, b"\0\0\0\1\0\0\0\xe8foo\0"), (80, b"// "), (128, b"30 "),
                     (140, b"an_object_with_a_long_name.o/\n"), (170, b"a.txt/ "), (218, b"1 "), (230, b"x\n"), (232, b"/0 "),
                     (280, b"488 "), (292, b"\x7fELF")):
        same(got[at:at + len(want)], want, f"what stands at {at}")
    same(len(got), 780, "the length")


@case(differs={"gnu": "leaves digits of the old number behind the name"})
def names_with_digits_left_behind(t):
    """When GNU ar cuts a long name to its last part, it writes that over the number in the header, and digits of it may stay there. They're no part of the name, and npkar leaves none."""
    names = ["some/directory/of/a", "some/directory/of/b"]
    for name in names:
        t.file(name, name[-1])
    t.file("c", "c")
    whole = model.gnu([Member(name, b"x") for name in "abc"])
    t.file("old.a", whole.replace(b"b/  ", b"b/1 ").replace(b"c/     ", b"c/12345"))
    t.names("old.a", "a", "b", "c")
    t.good("d", "old.a", "b")
    t.is_archive("old.a", model.gnu([Member(name, b"x") for name in "ac"]))
    t.good("rcP", "x.a", *names)
    t.good("q", "x.a", "c")
    t.is_archive("x.a", model.gnu([Member(name, name.encode()) for name in "abc"]))


@case(differs={"gnu": "ends the name at the slash when it reads it again", "llvm": "the same"})
def path_with_a_newline_behind_a_slash(t):
    """A slash and a newline end a row of the table of long names. So a path that has both in it can't be stored there, and is cut to its last part, with a warning. In a thin archive it has to lead to the file, and is an error. A short one stands in the header."""
    path = t.file("d/\na_name_with_more_than_15", "x")
    ran = t.ar("rcP", "x.a", path)
    true(ran.code == 0 and b"NPKAR-ARC-014" in ran.err, f"there should be a warning:\n{ran}")
    t.is_archive("x.a", model.gnu([Member("\na_name_with_more_than_15", b"x")]))
    t.refused("rcT", "y.a", path, about="a newline stands behind a slash in its path", code="FILE-003")
    true(not t.there("y.a"), "there should be no thin archive")
    short = t.file("d/\nf", "y")
    t.good("rcP", "z.a", short)
    t.good("rcP", "z.a", short)
    t.is_archive("z.a", model.gnu([Member(short, b"y")]))
