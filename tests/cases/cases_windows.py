"""The kind of Windows, with --format=coff. Doc 01 §6.3. That an archive of this kind stays one is in cases_read.py."""
import model
import objects
from cases_kinds import FILES, NO_FORMAT, holds
from harness import case
from model import Member


@case(differs=NO_FORMAT)
def format_coff(t):
    """The kind of Windows: a second index, sorted by name, and long names that end in 0."""
    windows = [Member("w.obj", objects.coff("zoo", "a_name_with_more_than_8", "b"), ["zoo", "a_name_with_more_than_8", "b"]),
               Member("a_long_name_for_an_object.obj", objects.coff("aa"), ["aa"])]
    holds(t, "coff", model.coff, windows + FILES)


@case(differs=NO_FORMAT)
def format_coff_has_a_name_once(t):
    """In Windows's kind, a name that several members define is in both indexes once, for the first of them."""
    holds(t, "coff", model.coff, [Member("v.obj", objects.coff("same", "b"), ["same", "b"]), Member("w.obj", objects.coff("a", "same"), ["a", "same"])])


@case(differs=NO_FORMAT)
def format_coff_without_an_index(t):
    """With S there's neither index, and the names in the table end as in the usual kind. The next change brings the indexes back."""
    one = Member("a_long_name_for_an_object.obj", objects.coff("aa"), ["aa"])
    t.file(one.name, one.data)
    t.file("b", "b\n")
    t.good("rcS", "--format=coff", "x.lib", one.name)
    t.is_archive("x.lib", model.coff([one], index=False))
    t.good("r", "--format=coff", "x.lib", "b")
    t.is_archive("x.lib", model.coff([one, Member("b", b"b\n")]))


@case(differs={**NO_FORMAT, "llvm": "lists them in the usual kind too"})
def format_coff_lists_weak_names(t):
    """In this kind both indexes have weak symbols that aren't defined, which say what to take if nobody else has the name. The usual index hasn't."""
    data = objects.coff("defined", ("maybe", 105, 0, 0, 1), ("wanted", 2, 0))
    t.file("w.obj", data)
    t.good("rc", "--format=coff", "x.lib", "w.obj")
    t.is_archive("x.lib", model.coff([Member("w.obj", data, ["defined", "maybe"])]))
    t.good("rc", "--format=gnu", "x.a", "w.obj")
    t.is_archive("x.a", model.gnu([Member("w.obj", data, ["defined"])]))


@case(differs={"gnu": "ends such a name at the slash"})
def windows_name_with_a_newline_behind_a_slash(t):
    """Behind two indexes, only a 0 ends a long name, whatever else is in it."""
    t.file("x.a", model.coff([Member("a_directory/\nand_a_name", b"1"), Member("another_name_that_is_long", b"2")]))
    t.says("t", "x.a", out="a_directory/\nand_a_name\nanother_name_that_is_long\n")
