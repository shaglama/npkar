"""The kinds of the BSDs, macOS and Windows, with --format. Doc 01 §6. GNU ar has no such option."""
import model
import objects
from harness import case
from model import Member

NO_FORMAT = {"gnu": "has no --format"}
FILES = [Member("a.txt", b"hello\n"), Member("odd", b"123"), Member("sixteen_chars_xx", b"1"), Member("with space", b"2")]
OBJECTS = [Member("o.o", objects.elf("foo", "bar"), ["foo", "bar"]), Member("a_long_name_for_an_object.o", objects.elf("a", "zz") + b"x", ["a", "zz"])]


def holds(t, kind, write, members):
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", f"--format={kind}", "x.a", *[m.name for m in members])
    t.is_archive("x.a", write(members))


@case(differs=NO_FORMAT)
def format_gnu(t):
    """--format=gnu is the usual kind."""
    holds(t, "gnu", model.gnu, FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_bsd(t):
    """The BSDs' kind: names in front of the contents, which begin at a multiple of 8, and __.SYMDEF."""
    holds(t, "bsd", model.bsd, FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_bsd_without_objects(t):
    """Without objects there's no index in it."""
    holds(t, "bsd", model.bsd, FILES)


@case(differs=NO_FORMAT)
def format_darwin(t):
    """The kind of macOS: contents are filled up to a multiple of 8, and the size counts that."""
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), FILES + OBJECTS)


@case(differs=NO_FORMAT)
def format_darwin_without_objects(t):
    """It has an index in any case."""
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), FILES)


@case(differs=NO_FORMAT)
def format_coff(t):
    """The kind of Windows: a second index, sorted by name, and long names that end in 0."""
    windows = [Member("w.obj", objects.coff("zoo", "a_name_with_more_than_8", "b"), ["zoo", "a_name_with_more_than_8", "b"]),
               Member("a_long_name_for_an_object.obj", objects.coff("aa"), ["aa"])]
    holds(t, "coff", model.coff, windows + FILES)


@case(differs={"gnu": "can't read these objects, and makes an archive without an index"})
def objects_of_macos_get_their_own_kind(t):
    """If the first member is an object of macOS, a new archive is of macOS's kind."""
    one = objects.macho("_foo", ("_undefined", 1, 0), ("_common", 1, 0, 8), ("_local", 0x0E), ("_private", 0x1F))
    members = [Member("m.o", one, ["_foo", "_common", "_private"]), Member("n.o", objects.macho("_bar", bits=32), ["_bar"])]
    for m in members:
        t.file(m.name, m.data)
    t.good("rc", "x.a", "m.o", "n.o")
    t.is_archive("x.a", model.bsd(members, darwin=True))


@case(differs={"gnu": "has no L"})
def adding_the_members_of_an_archive(t):
    """With L, q adds the members of an archive instead of the archive."""
    for m in OBJECTS + FILES[:1]:
        t.file(m.name, m.data)
    t.good("rc", "one.a", *[m.name for m in OBJECTS])
    t.good("qcL", "x.a", "a.txt", "one.a")
    t.is_archive("x.a", model.gnu([FILES[0], *OBJECTS]))


@case(differs=NO_FORMAT)
def index_with_64_bits_of_other_kinds(t):
    """When 32 bits aren't enough, macOS has __.SYMDEF_64, and the BSDs get the usual /SYM64/ in front of their names."""
    for m in OBJECTS:
        t.file(m.name, m.data)
    for kind in ("bsd", "darwin"):
        t.good("rc", f"--format={kind}", f"{kind}.a", *[m.name for m in OBJECTS], SYM64_THRESHOLD=1)
        t.is_archive(f"{kind}.a", model.bsd(OBJECTS, darwin=kind == "darwin", wide=True))


@case(differs=NO_FORMAT)
def format_coff_has_a_name_once(t):
    """In Windows's kind, a name that several members define is in both indexes once, for the first of them."""
    holds(t, "coff", model.coff, [Member("v.obj", objects.coff("same", "b"), ["same", "b"]), Member("w.obj", objects.coff("a", "same"), ["a", "same"])])


@case(differs=NO_FORMAT)
def other_kinds_without_symbols(t):
    """If there's an object but no symbol, the names in the index of the BSDs and of macOS are three zeros."""
    members = [Member("o.o", objects.elf(("local", objects.LOCAL)), [])]
    holds(t, "bsd", model.bsd, members)
    (t.path / "x.a").unlink()
    holds(t, "darwin", lambda m: model.bsd(m, darwin=True), members)
