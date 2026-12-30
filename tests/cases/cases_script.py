"""Scripts of the MRI librarian, with -M. Doc 02 §7."""
import os
import stat

import model
import objects
from harness import OLD, case, same, true
from model import Member


def script(t, *lines, code=0):
    ran = t.ar("-M", given="".join(line + "\n" for line in lines).encode())
    same((ran.code == 0), (code == 0), f"whether the script works\n{ran}")
    return ran


@case(differs={"llvm": "takes one file for each ADDMOD, and adds it at the end"})
def script_makes_an_archive(t):
    """CREATE, ADDMOD and SAVE make an archive. What an ADDMOD adds goes to the front, in its own order."""
    t.files("abc")
    script(t, "create x.a", "addmod a, b", "addmod c", "save", "end")
    t.names("x.a", "c", "a", "b")


@case()
def script_archive_has_an_index(t):
    """An archive that a script makes has an index."""
    o = Member("o.o", objects.elf("foo"), ["foo"])
    t.file("o.o", o.data)
    script(t, "create x.a", "addmod o.o", "save", "end")
    t.is_archive("x.a", model.gnu([o]))


@case(differs={"llvm": "adds them at the end, and in their order"})
def script_adds_a_library(t):
    """ADDLIB adds all members of an archive, each one at the front, so they stand the other way round."""
    t.files("ab")
    t.good("rc", "one.a", "a", "b")
    script(t, "create x.a", "addlib one.a", "save", "end")
    t.names("x.a", "b", "a")


@case(differs={"llvm": "doesn't know the list behind ADDLIB"})
def script_adds_a_part_of_a_library(t):
    """ADDLIB with names in brackets adds only these members."""
    t.files("abc")
    t.good("rc", "one.a", "a", "b", "c")
    script(t, "create x.a", "addlib one.a (a, c)", "save", "end")
    t.names("x.a", "a", "c")


@case(differs={"gnu": "never ends", "llvm": "doesn't know the list behind ADDLIB"})
def script_adds_a_library_and_a_part_of_it(t):
    """A library can be added again, in whole or in part."""
    t.files("ab")
    t.good("rc", "one.a", "a", "b")
    script(t, "create x.a", "addlib one.a", "addlib one.a (b)", "save", "end")
    t.names("x.a", "b", "b", "a")


@case(differs={"llvm": "doesn't know OPEN"})
def script_changes_an_archive(t):
    """OPEN takes an archive that's there, DELETE and REPLACE change it, and only SAVE writes it."""
    t.files("abc")
    t.good("rc", "x.a", "a", "b", "c")
    before = t.bytes("x.a")
    t.file("b", "new\n")
    script(t, "open x.a", "delete a", "replace b", "end")
    t.is_archive("x.a", before)
    script(t, "open x.a", "delete a", "replace b", "save", "end")
    out = t.good("p", "x.a").out
    same(sorted(out.split()), [b"c", b"new"], "the contents")


@case(differs={"llvm": "doesn't know EXTRACT"})
def script_extracts(t):
    """EXTRACT writes members to the current directory."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2")]))
    script(t, "open x.a", "extract b", "end")
    same(t.bytes("b"), b"2", "the file")
    true(not t.there("a"), "a shouldn't be there")


@case(differs={"llvm": "doesn't know LIST"})
def script_lists(t):
    """LIST shows what's in the current archive, as t does behind a line with its name."""
    t.files("a")
    ran = script(t, "create x.a", "addmod a", "list", "end")
    lines = ran.out.decode().splitlines()
    true(lines[0].startswith("Current open archive is ") and lines[1:] == ["a"], f"the list:\n{ran}")


@case(differs={"gnu": "names its temporary file", "llvm": "doesn't know LIST"})
def script_lists_by_the_name_of_the_archive(t):
    """The first line that LIST prints has the archive as CREATE or OPEN did."""
    t.files("a")
    same(script(t, "create ./x.a", "addmod a", "list", "end").out, b"Current open archive is ./x.a\na\n", "the list")

@case(differs={"llvm": "doesn't know DIRECTORY"})
def script_writes_a_directory(t):
    """DIRECTORY shows members of an archive that's named, on the screen or in a file."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2")]))
    ran = script(t, "directory x.a", "directory x.a (b) list.txt", "end")
    true(b"a" in ran.out and b"b" in ran.out, f"the first list:\n{ran}")
    true(b"b" in t.bytes("list.txt") and b"a\n" not in t.bytes("list.txt"), "the second list")


@case(differs={"llvm": "doesn't know CLEAR"})
def script_starts_over(t):
    """CLEAR forgets what was done since the archive was opened."""
    t.files("ab")
    script(t, "create x.a", "addmod a", "clear", "addmod b", "save", "end")
    t.names("x.a", "b")


@case(differs={"llvm": "takes a comment only at the beginning of a line"})
def script_with_comments(t):
    """What stands behind * or ; is a comment. Commands may be written large or small."""
    t.files("ab")
    script(t, "* a comment", "; another", "CREATE x.a", "ADDMOD a ; the first", "addmod b * the second", "SAVE", "END")
    t.names("x.a", "b", "a")


@case(differs={"gnu": "knows them in large or in small letters only"})
def script_in_mixed_letters(t):
    """A command may have large and small letters."""
    t.files("a")
    script(t, "Create x.a", "AddMod a", "Save", "End")
    t.names("x.a", "a")


@case(differs={"llvm": "adds what isn't there without a word, and deletes it so too"})
def script_with_names_that_arent_there(t):
    """REPLACE adds a file that's no member yet, at the end, and says so. To DELETE one is an error."""
    t.files("abc")
    t.good("rc", "x.a", "a", "b")
    ran = script(t, "open x.a", "replace c", "save", "end")
    true(b"c" in ran.err, f"a message should name c:\n{ran}")
    t.names("x.a", "a", "b", "c")
    script(t, "open x.a", "delete zz", "save", "end", code=1)
    t.names("x.a", "a", "b", "c")


@case(differs={"llvm": "has no such lines"})
def script_with_long_lines(t):
    """A + at the end of a line continues it."""
    t.files("ab")
    script(t, "create +", "x.a", "addmod a +", " b", "save", "end")
    t.names("x.a", "a", "b")


@case(differs={"gnu": "ends with the exit code 0"})
def script_with_a_mistake(t):
    """A command that isn't known is an error with the number of its line, and nothing is written."""
    t.files("a")
    ran = script(t, "create x.a", "addmod a", "nonsense", "save", "end", code=1)
    true(b"3" in ran.out + ran.err, f"the message should have the line:\n{ran}")
    true(not t.there("x.a"), "there should be no archive")


@case()
def script_without_an_archive(t):
    """ADDMOD and SAVE before CREATE or OPEN are errors, and so is an archive or a file that isn't there."""
    t.files("a")
    script(t, "addmod a", "end", code=1)
    script(t, "save", "end", code=1)
    script(t, "open missing.a", "end", code=1)
    ran = script(t, "create x.a", "addmod missing", "save", "end", code=1)
    if t.which == "npkar" and "NPKAR_HAS_NO_CODES" not in os.environ:
        true(b"missing: line 2: " in ran.err, f"the message should have the line:\n{ran}")


@case(differs={"gnu": "leaves its temporary file behind"})
def script_leaves_nothing_behind(t):
    """A script that fails, or never saves, leaves no files."""
    t.files("a")
    script(t, "create x.a", "addmod missing", "save", "end", code=1)
    t.ar("-M", given=b"create x.a\naddmod a\nend\n")
    same(sorted(os.listdir(t.path)), ["a"], "the files")


@case(differs={"gnu": "doesn't know CREATETHIN"})
def script_makes_a_thin_archive(t):
    """CREATETHIN begins a thin archive."""
    t.files("a")
    script(t, "createthin x.a", "addmod a", "save", "end")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))


@case(differs={"llvm": "doesn't know these"})
def script_goes_on_without_a_member(t):
    """If ADDLIB, DIRECTORY or EXTRACT names a member that isn't there, a message says so, and the script goes on."""
    t.files("ab")
    t.good("rc", "one.a", "a")
    for line in ("addlib one.a (zz)", "directory one.a (zz)", "extract zz"):
        ran = script(t, "open one.a", line, "addmod b", "save", "end")
        true(b"zz" in ran.err + ran.out, f"a message should name zz:\n{ran}")
        true(b"b" in t.good("t", "one.a").out, "b should be there")


@case(differs={"llvm": "keeps it open"})
def script_after_save(t):
    """SAVE closes the archive. To go on with it takes OPEN."""
    t.files("ab")
    script(t, "create x.a", "addmod a", "save", "addmod b", "end", code=1)
    t.names("x.a", "a")


@case()
def script_with_line_ends_of_windows(t):
    """A carriage return at the end of a line isn't part of a name."""
    t.files("a")
    script(t, "create x.a\r", "addmod a\r", "save\r", "end\r")
    t.names("x.a", "a")


@case(differs={"gnu": "makes an ordinary archive of it, though the members' files may go away with the build", "llvm": "doesn't know OPEN"})
def script_keeps_a_thin_archive_thin(t):
    """A thin archive that a script opens and saves is a thin one still."""
    t.files("ab")
    t.good("rcT", "x.a", "a")
    script(t, "open x.a", "addmod b", "save", "end")
    true(t.bytes("x.a").startswith(model.THIN), "it should be thin")


LLVM_KNOWS_LESS = {"llvm": "knows CREATE, CREATETHIN, ADDLIB, ADDMOD, SAVE and END only"}


@case(differs=LLVM_KNOWS_LESS)
def script_takes_all_of_one_name(t):
    """DELETE takes all members of a name out, and REPLACE replaces each of them. EXTRACT writes the first one."""
    t.file("x.a", model.gnu([Member(name, data) for name, data in (("a", b"1"), ("b", b"2"), ("a", b"3"))]))
    script(t, "open x.a", "extract a", "end")
    same(t.bytes("a"), b"1", "the file")
    t.file("a", "new")
    script(t, "open x.a", "replace a", "save", "end")
    t.says("p", "x.a", out="new2new")
    script(t, "open x.a", "delete a", "save", "end")
    t.names("x.a", "b")
    script(t, "open x.a", "delete b b", "save", "end", code=1)
    t.names("x.a", "b")
    t.file("other.a", model.gnu([Member("b", b"other")]))
    script(t, "open x.a", "addlib other.a", "extract b", "end")
    same(t.bytes("b"), b"other", "the file that stands first now")


@case(differs={"gnu": "drops all but the first", "llvm": "doesn't know REPLACE"})
def script_replaces_neighbours(t):
    """If members of one name stand side by side, REPLACE replaces each of them too."""
    t.file("x.a", model.gnu([Member(name, data) for name, data in (("a", b"1"), ("a", b"2"), ("b", b"3"))]))
    t.file("a", "new")
    script(t, "open x.a", "replace a", "save", "end")
    t.says("p", "x.a", out="newnew3")


@case(differs={"gnu": "can't find a file that's new", "llvm": "doesn't know EXTRACT"})
def script_extracts_a_new_file(t):
    """EXTRACT writes a file that isn't in the archive yet as well, but not over itself."""
    t.file("some/a", "x")
    script(t, "create x.a", "addmod some/a", "extract some/a", "end")
    same(t.bytes("a"), b"x", "the file")
    script(t, "create x.a", "addmod a", "extract a", "end", code=1)
    same(t.bytes("a"), b"x", "the file that's new")
    t.file("x.a", model.gnu([Member("b", b"1")]))
    t.file("some/x.a", "y")
    script(t, "open x.a", "addmod some/x.a", "extract some/x.a", "end", code=1)
    t.names("x.a", "b")


@case(differs=LLVM_KNOWS_LESS)
def script_takes_names_from_the_last(t):
    """REPLACE adds what isn't there from the last name to the first, and EXTRACT and DIRECTORY go the same way."""
    t.files("abc")
    script(t, "create x.a", "replace a b c", "save", "end")
    t.names("x.a", "c", "b", "a")
    ran = script(t, "verbose", "open x.a", "extract a, b", "verbose", "directory x.a (a, c)", "end")
    same(ran.out, b"x - b\nx - a\nc\na\n", "what it prints")


@case(differs=LLVM_KNOWS_LESS)
def script_shows_tables_with_v(t):
    """VERBOSE turns tables with dates on and off, and LIST turns them on. DIRECTORY shows all members of a name."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2"), Member("a", b"3")]))
    row = "rw-r--r-- 0/0      1 Jan  1 00:00 1970 "
    ran = script(t, "directory x.a (a)", "verbose", "directory x.a (a)", "verbose", "directory x.a (b)", "end")
    same(ran.out.decode(), f"a\na\n{row}a\n{row}a\nb\n", "what it prints")
    ran = script(t, "open x.a", "list", "directory x.a (b)", "end")
    same(ran.out.decode().split("\n", 1)[1], f"{row}a\n{row}b\n{row}a\n{row}b\n", "what it prints behind the first line")


@case(differs={"llvm": "adds all, at the end"})
def script_adds_nothing_twice_by_accident(t):
    """Brackets without a name say nothing, so ADDLIB adds all members then."""
    t.file("one.a", model.gnu([Member("a", b"1"), Member("b", b"2")]))
    script(t, "create x.a", "addlib one.a ()", "save", "end")
    t.names("x.a", "b", "a")


@case(differs={"gnu": "never ends", "llvm": "doesn't know the list behind ADDLIB"})
def script_adds_members_of_one_name(t):
    """In the list of ADDLIB, each name takes the next member that has it, and a message says when there's none left."""
    t.file("one.a", model.gnu([Member("a", b"1"), Member("b", b"2"), Member("a", b"3")]))
    ran = script(t, "create x.a", "addlib one.a (a, b, a, a)", "save", "end")
    true(b"a" in ran.err, f"a message should name a:\n{ran}")
    t.says("p", "x.a", out="123")


@case(differs={"llvm": "sets them to 0"})
def script_keeps_the_fields_of_a_library(t):
    """Members that ADDLIB adds keep date, owner and mode. Files get theirs with U only."""
    kept = Member("a", b"1", date=OLD, uid=12, gid=34, mode=0o100755)
    t.file("one.a", model.gnu([kept]))
    t.files("b")
    script(t, "create x.a", "addmod b", "addlib one.a", "save", "end")
    t.is_archive("x.a", model.gnu([kept, Member("b", b"b\n")]))


@case(differs=LLVM_KNOWS_LESS)
def script_clears_an_archive(t):
    """CLEAR throws all members away, also those that were there before."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    t.files("b")
    script(t, "clear", "open x.a", "clear", "addmod b", "save", "end")
    t.names("x.a", "b")
    script(t, "open x.a", "clear", "save", "end")
    t.is_archive("x.a", b"!<arch>\n")


@case(differs={"llvm": "puts another file in its place"})
def script_writes_over_what_is_there(t):
    """CREATE doesn't care what is there. The new archive has its mode, and a second name of it sees the change."""
    t.file("x.a", "no archive", mode=0o640)
    os.link(t.path / "x.a", t.path / "other")
    t.files("a")
    script(t, "create x.a", "end")
    same(t.bytes("x.a"), b"no archive", "the file before SAVE")
    script(t, "create x.a", "addmod a", "save", "end")
    t.is_archive("other", model.gnu([Member("a", b"a\n")]))
    same(t.stat("x.a").st_mode & 0o777, 0o640, "the mode")


@case(differs={"gnu": "succeeds", "llvm": "puts another file in its place"})
def script_that_cant_save(t):
    """If the archive can't be written, that's an error, and nothing else of the script is done."""
    t.files("ab")
    t.good("rc", "x.a", "a")
    before = t.bytes("x.a")
    os.chmod(t.path / "x.a", 0o444)
    script(t, "create x.a", "addmod b", "save", "end", code=1)
    t.is_archive("x.a", before)


@case(differs={"gnu": "prints the table on standard output, and succeeds"})
def script_with_a_directory_that_cant_be_written(t):
    """If the file for the table can't be made, that's an error."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    ran = script(t, "directory x.a missing/list.txt", "end", code=1)
    same(ran.out, b"", "what it prints")
    script(t, "directory missing.a list.txt", "end", code=1)
    same(t.there("list.txt"), False, "whether there's a table of nothing")


@case(differs={"gnu": "writes the table over it", "llvm": "doesn't know DIRECTORY"})
def script_with_a_directory_over_an_archive(t):
    """DIRECTORY writes its table over an earlier one, but not over an archive or an object: then the brackets around a member's name are missing, or the second archive was to be shown too."""
    t.file("a.o", objects.elf("f"))
    for name in ("x.a", "y.a"):
        t.good("rc", name, "a.o")
    before, other, old = t.bytes("x.a"), t.bytes("y.a"), t.bytes("a.o")
    for output in ("x.a", "y.a", "a.o"):
        ran = script(t, "open x.a", f"directory x.a {output}", "end", code=1)
        true(not ran.out, f"it prints {ran.out}")
        same((t.bytes("x.a"), t.bytes("y.a"), t.bytes("a.o")), (before, other, old), f"the files after a table over {output}")
    t.file("list.txt", "an earlier table\n")
    script(t, "directory x.a list.txt", "end")
    same(t.bytes("list.txt"), b"a.o\n", "the table")


@case(differs={"gnu": "prints tabs and some other characters, and takes them for spaces", "llvm": "takes a line for the name"})
def script_with_other_characters(t):
    """Tabs part words like spaces, and names may have all characters but those that mean something."""
    names = ["a=b", "it's", "ü", "c@d#e", "[1]{2}"]
    for name in names:
        t.file(name, "x")
    ran = script(t, "\tcreate\tx.a", "addmod " + "\t".join(names), "save", "end")
    same(ran.out, b"", "what it prints")
    t.names("x.a", *names)


@case(differs={"gnu": "takes the name for a command", "llvm": "adds them at the end"})
def script_with_files_called_like_commands(t):
    """The name of a command is one at the beginning of a line only."""
    for name in ("save", "end", "a"):
        t.file(name, "x")
    script(t, "create list", "addmod a", "addmod save, end", "save", "end")
    t.names("list", "save", "end", "a")


@case(differs={"gnu": "says that there's a mistake, and does it all the same"})
def script_without_a_last_newline(t):
    """The last line needs no newline, and END isn't needed either."""
    t.files("a")
    ran = t.ar("-M", given=b"create x.a\naddmod a\nsave")
    same((ran.code, ran.out, ran.err), (0, b"", b""), "how it ends")
    t.names("x.a", "a")


@case(differs={"llvm": "wants no other word"})
def script_beside_other_letters(t):
    """What the command line says beside -M doesn't count, but for U, o, v and --output."""
    t.file("some/a", "x")
    t.files("b")
    for words in (["-M", "y.a", "b"], ["rcSPM", "y.a"], ["-MfT"], ["-Mu"]):
        ran = t.ar(*words, given=b"create x.a\naddmod some/a\nsave\nend\n")
        same(ran.code, 0, f"the exit code of {words}")
        t.is_archive("x.a", model.gnu([Member("a", b"x")]))
    same(t.there("y.a"), False, "whether there's another archive")
    t.ar("-MU", given=b"create x.a\naddmod b\nsave\nend\n")
    same(t.bytes("x.a")[24:36], str(OLD).encode().ljust(12), "the date")


@case(differs={"gnu": "goes on, writes the archive and succeeds", "llvm": "takes more names, and brackets as names"})
def script_with_a_name_too_many(t):
    """A command with a name too many or too few, or with one bracket, is a mistake."""
    t.files("ab")
    t.good("rc", "one.a", "a")
    for line in ("save now", "create y.a z.a", "addlib one.a (a", "addlib one.a one.a", "addmod (a)", "list all", "create", "directory"):
        script(t, "create x.a", "addmod a", line, "save", "end", code=1)
        true(not t.there("x.a"), f"there should be no archive after {line!r}")


@case(differs={"gnu": "waits for ever", "llvm": "puts a file in its place"})
def script_makes_no_file_of_a_pipe(t):
    """CREATE replaces a file, and nothing else."""
    t.files("a")
    os.mkfifo(t.path / "x.a")
    script(t, "create x.a", "addmod a", "save", "end", code=1)
    true(stat.S_ISFIFO(t.stat("x.a").st_mode), "the pipe should be there still")


@case(differs={"gnu": "has no --format, and no kind for macOS", "llvm": "makes its own kind of it"})
def script_opens_an_archive_without_members(t):
    """An archive without members gets the kind that --format names or that its first member asks for, as if it were new."""
    t.files("a")
    t.file("m.o", objects.macho("_foo"))
    for words, name, want in ((["--format=bsd"], "a", model.bsd([Member("a", b"a\n")])), ([], "m.o", model.bsd([Member("m.o", t.bytes("m.o"), ["_foo"])], darwin=True)), ([], "a", model.gnu([Member("a", b"a\n")]))):
        t.file("x.a", model.MAGIC)
        t.good("-M", *words, given=f"open x.a\naddmod {name}\nsave\n".encode())
        t.is_archive("x.a", want)
