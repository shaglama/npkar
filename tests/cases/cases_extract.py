"""Taking members out: x. Doc 02 §5."""
import os
import time

import model
from harness import OLD, case, same, true
from model import Member


def two(t, **how):
    t.file("x.a", model.gnu([Member("a", b"1\n", **how), Member("b", b"22\n", **how)]))
    (t.path / "in").mkdir()


@case()
def extracting_all(t):
    """x writes each member to a file of its name, in the current directory."""
    two(t)
    t.says("x", "../x.a", out="", folder="in")
    same((t.bytes("in/a"), t.bytes("in/b")), (b"1\n", b"22\n"), "the files")
    t.is_archive("x.a", model.gnu([Member("a", b"1\n"), Member("b", b"22\n")]))


@case()
def extracting_with_v(t):
    """v prints `x - NAME`."""
    two(t)
    t.says("xv", "../x.a", out="x - a\nx - b\n", folder="in")


@case()
def extracting_some(t):
    """With names, only these are written."""
    two(t)
    t.good("x", "../x.a", "b", folder="in")
    same(os.listdir(t.path / "in"), ["b"], "the files")


@case(differs={"llvm": "calls it an error"})
def extracting_what_isnt_there(t):
    """A name that isn't there is worth a message, and the exit code stays 0."""
    two(t)
    ran = t.ar("x", "../x.a", "zz", "a", folder="in")
    same(ran.code, 0, "the exit code")
    true(b"zz" in ran.err, f"the message should name zz:\n{ran}")
    same(os.listdir(t.path / "in"), ["a"], "the files")


@case(differs={"llvm": "takes the umask from it"})
def extracted_file_has_its_mode(t):
    """The file gets the member's mode, whatever the umask, and the time of now."""
    two(t, mode=0o100751, date=OLD)
    t.good("x", "../x.a", folder="in", umask=0o077)
    same(oct(t.stat("in/a").st_mode & 0o7777), oct(0o751), "the mode")
    true(abs(t.stat("in/a").st_mtime - time.time()) < 60, "its date should be now")


@case()
def extracted_file_has_its_date_with_o(t):
    """With o it gets the member's date."""
    two(t, date=OLD)
    t.good("xo", "../x.a", folder="in")
    same(int(t.stat("in/a").st_mtime), OLD, "the date")


@case()
def extracting_equal_names(t):
    """Of members with one name, the last one stays when all are extracted. A name takes the first, and N a certain one."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("a", b"2"), Member("a", b"3")]))
    t.good("x", "x.a")
    same(t.bytes("a"), b"3", "the file after x")
    t.good("x", "x.a", "a")
    same(t.bytes("a"), b"1", "the file after x with the name")
    t.good("xN", "2", "x.a", "a")
    same(t.bytes("a"), b"2", "the file after xN 2")


@case(differs={"llvm": "makes the directory"})
def extracting_to_a_directory(t):
    """--output names the directory for the files. It has to be there."""
    two(t)
    t.good("x", "--output", "in", "x.a")
    t.good("x", "--output=in", "x.a", "a")
    same(sorted(os.listdir(t.path / "in")), ["a", "b"], "the files")
    t.says("xv", "--output=in", "x.a", "b", out="x - in/b\n")
    for directory, path in ((".", "./b"), ("in/", "in/b"), ("./in", "./in/b"), ("in//", "in//b")):
        t.says("xv", "--output", directory, "x.a", "b", out=f"x - {path}\n")
    t.refused("x", "--output=missing", "x.a", about="missing")


@case()
def extracting_over_a_file(t):
    """A file of that name is overwritten."""
    two(t)
    t.file("in/a", "something longer than the member")
    t.good("x", "../x.a", folder="in")
    same(t.bytes("in/a"), b"1\n", "the file")


@case(differs={"gnu": "removes the file that it couldn't write to"})
def extracting_over_a_protected_file(t):
    """A file that can't be written is an error, and it stays."""
    two(t)
    t.file("in/a", "precious", mode=0o444)
    t.refused("x", "../x.a", about="a", folder="in")
    same(t.bytes("in/a"), b"precious", "the file")


@case(differs={"gnu": "puts the member in the place of the archive", "llvm": "does the same"})
def extracting_over_the_archive_itself(t):
    """A member with the archive's own name isn't written over it, whatever way leads there."""
    whole = model.gnu([Member("x.a", b"1\n"), Member("b", b"2\n")])
    t.file("x.a", whole)
    t.refused("x", "x.a", about="x.a", code="FILE-002")
    (t.path / "in").mkdir()
    os.symlink("../x.a", t.path / "in/x.a")
    t.refused("x", "../x.a", about="x.a", folder="in", code="FILE-002")
    same(t.bytes("x.a"), whole, "the archive")


@case(differs={"llvm": "leaves the half"})
def half_a_file_is_removed(t):
    """If a member can't be written to its end, no part of it stays, and what was written before does."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", bytes(100_000)), Member("c", b"3")]))
    ran = t.command(["bash", "-c", "trap '' XFSZ; ulimit -f 20; exec \"$@\"", "bash", *t.archiver, "x", "x.a"])
    true(ran.code > 0 and b"b" in ran.err, f"this should fail, and name the file:\n{ran}")
    same(sorted(os.listdir(t.path)), ["a", "x.a"], "the files")


@case(differs={"gnu": "leaves the half in the file that the link leads to", "llvm": "leaves it too"})
def half_a_file_behind_a_link(t):
    """If the file is a link, what it leads to is written, and emptied if that fails. The link stays."""
    t.file("x.a", model.gnu([Member("b", bytes(100_000))]))
    t.file("other", "something")
    os.symlink("other", t.path / "b")
    ran = t.command(["bash", "-c", "trap '' XFSZ; ulimit -f 20; exec \"$@\"", "bash", *t.archiver, "x", "x.a"])
    same((ran.code > 0, os.readlink(t.path / "b"), t.bytes("other")), (True, "other", b""), "whether it fails, where the link leads, and what's there")


@case()
def extracting_to_a_device(t):
    """A name that leads to a device or a pipe is written there. Contents of more than one piece come out in order."""
    data = b"".join(b"%06d\n" % i for i in range(30_000))
    t.file("x.a", model.gnu([Member("a", b"1"), Member("out", data)]))
    os.symlink("/dev/stdout", t.path / "out")
    os.symlink("/dev/null", t.path / "a")
    ran = t.command(["sh", "-c", '"$@" | cat', "sh", *t.archiver, "x", "x.a"])
    same(ran.out, data, "what comes out")
    true(os.path.islink(t.path / "out"), "the link should stay")


@case(differs={"gnu": "waits for somebody to read the pipe", "llvm": "waits for that as well"})
def extracting_into_a_pipe(t):
    """A named pipe that nobody reads is an error, and nobody waits."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    os.mkfifo(t.path / "a")
    t.refused("x", "x.a", about="a", code="FILE-002")


@case()
def names_with_nothing_left(t):
    """A name without a last part, or whose last part is a dot or two, is an error, and nothing is written."""
    (t.path / "in").mkdir()
    for name in ("dir/", "..", ".", "dir/..", "/", "../."):
        t.file("x.a", model.bsd([Member(name, b"evil")]))
        t.refused("x", "../x.a", folder="in", code="ARC-015")
        same(sorted(os.listdir(t.path)), ["in", "x.a"], f"the files after {name!r}")


@case(differs={"llvm": "does the same without a word"})
def names_that_lead_out_of_the_directory(t):
    """No member is written above the directory or to a path from the root. Of such a name only the last part counts."""
    for i, name in enumerate(("../outside_of_here.txt", "in/../../outside_of_here.txt", f"{t.path}/outside_of_here.txt")):
        t.file("x.a", model.gnu([Member(name, b"evil")]))
        (t.path / f"at{i}/in").mkdir(parents=True)
        ran = t.ar("x", "../x.a", folder=f"at{i}")
        true(not t.there("outside_of_here.txt"), f"{name} was written outside")
        same((ran.code, t.bytes(f"at{i}/outside_of_here.txt"), b"outside_of_here.txt" in ran.err), (0, b"evil", True), f"how {name} ends, the file, and whether it's named")


@case(differs={"llvm": "takes the last part of the name"})
def name_with_directories(t):
    """A name with directories in it, which P has stored, is written there if they exist, with or without P."""
    t.file("x.a", model.gnu([Member("some_dir/deeper/a.txt", b"1")]))
    (t.path / "in/some_dir/deeper").mkdir(parents=True)
    for words in ("xP", "x"):
        t.good(words, "../x.a", folder="in")
        same(t.bytes("in/some_dir/deeper/a.txt"), b"1", "the file")
        os.remove(t.path / "in/some_dir/deeper/a.txt")
    t.refused("x", "x.a", about="some_dir")
