"""Scripts of the MRI librarian, with -M. Doc 02 §7."""
import os

import model
import objects
from harness import case, same, true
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
    script(t, "create x.a", "addmod missing", "save", "end", code=1)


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
