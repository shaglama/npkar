"""The command line. Doc 02 §1 and §2."""
import json

import model
from harness import case, same, true
from model import Member


@case()
def letters_with_or_without_a_dash(t):
    """The first word may begin with a dash, the letters stand in any order, and options may be words of their own."""
    t.files("a")
    want = model.gnu([Member("a", b"a\n")])
    for i, words in enumerate((["rc"], ["-rc"], ["cr"], ["crs"], ["-r", "-c"], ["r", "-c"])):
        t.good(*words, f"x{i}.a", "a")
        t.is_archive(f"x{i}.a", want)


@case()
def options_before_the_operation(t):
    """Options may come first, and then the letters need no dash. gcc-ar calls ar so."""
    t.files("a")
    t.good("--thin", "rc", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))


@case()
def letters_that_builds_use(t):
    """What libtool, CMake, Meson, Cargo and the kernel's build pass is taken."""
    t.files("a")
    for i, letters in enumerate(("cru", "cr", "qc", "csrD", "csrDT", "cDPrST", "rcs", "qcsD", "rcsDP")):
        ran = t.ar(letters, f"x{i}.a", "a")
        same((ran.code, ran.out), (0, b""), f"how {letters} ends")
        t.names(f"x{i}.a", "a")


@case()
def options_behind_the_archive(t):
    """Long options may stand anywhere."""
    t.files("a")
    t.good("rc", "x.a", "--thin", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))


@case()
def wrong_command_lines(t):
    """No operation, two of them, an unknown letter or option, and a missing archive are errors."""
    t.files("a")
    for words, code in (([], "CLI-001"), (["r"], "CLI-004"), (["rt", "x.a", "a"], "CLI-002"), (["pt", "x.a"], "CLI-002"), (["z", "x.a"], "CLI-003"),
                        (["rz", "x.a", "a"], "CLI-003"), (["c", "x.a", "a"], ""), (["--nonsense", "x.a"], "CLI-003")):
        t.refused(*words, code=code)
    true(not t.there("x.a"), "there should be no archive")


@case()
def modifiers_that_dont_fit(t):
    """N goes with d and x, and u with r."""
    t.files("a")
    t.good("rc", "x.a", "a")
    for words in (["tN", "1", "x.a", "a"], ["pN", "1", "x.a", "a"], ["qu", "x.a", "a"], ["du", "x.a", "a"]):
        t.refused(*words)


@case()
def words_from_a_file(t):
    """@FILE stands for the words in the file, which quotes and backslashes may hold together."""
    t.files("ab")
    t.file("with space", "x")
    t.file("words", "rc x.a a\n 'with space'\t\"b\"\n")
    t.good("@words")
    t.names("x.a", "a", "with space", "b")
    t.file("more", "a with\\ space")
    t.good("rc", "y.a", "@more", "b")
    t.names("y.a", "a", "with space", "b")


@case(differs={"llvm": "lets a backslash work in quotes too"})
def quotes_in_a_file_of_words(t):
    """'...' holds everything, "..." all but a backslash before a quote or a backslash, and a backslash alone takes the
    meaning from what's behind it."""
    words = [(r"a\ b", "a b"), (r"'c\d'", r"c\d"), (r"'e\'f' g'", r"e\f g"), (r'"h\"i"', 'h"i'), (r'"j\k"', r"j\k"), (r'"l\\m"', r"l\m"), (r"n\\o", r"n\o"),
             ("p'q r's", "pq rs"), ('""t', "t"), ("u\\\nv", "uv"), ("w#x", "w#x"), ("'not closed", "not closed")]
    for _, name in words:
        t.file(name, "x")
    t.file("words", "\t".join(word for word, _ in words))
    t.good("rc", "x.a", "@words")
    t.names("x.a", *[name for _, name in words])


@case()
def file_of_words_that_names_itself(t):
    """A file of words that names itself, and a directory in the place of one, are errors."""
    t.file("words", "a @words")
    t.file("dir/a")
    t.refused("rc", "x.a", "@words", code="CLI-009")
    t.refused("rc", "x.a", "@dir", code="CLI-009")


@case(differs={"llvm": "wants whole names"})
def long_options_may_be_cut(t):
    """A long option may be cut to what still says which it is."""
    t.files("a")
    t.good("rc", "--thi", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")], thin=True))
    t.good("--vers")


@case()
def long_option_that_could_be_two(t):
    """If what's left of a long option could be several, it's an error."""
    t.refused("--t", "x.a", code="CLI-003")


@case()
def names_behind_two_dashes(t):
    """Behind -- nothing is an option, even if it begins with a dash."""
    t.file("-v", "x")
    t.good("rc", "--", "x.a", "-v")
    t.is_archive("x.a", model.gnu([Member("-v", b"x")]))


@case(differs={"gnu": "refuses it, though its manual says that it's ignored", "llvm": "knows it on AIX only"})
def option_of_aix(t):
    """-X32_64, which scripts for AIX pass, does nothing."""
    t.files("a")
    t.good("-X32_64", "rc", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")]))


@case(differs={"gnu": "has no --json-diag", "llvm": "has no --json-diag"})
def messages_as_json(t):
    """--json-diag writes one report to standard error, and --json-diag=FILE to a file beside the text."""
    want = {"code": "NPKAR-FILE-005", "severity": "Fatal", "message": "the archive isn't there", "file": "m\u00fc\udcff \".a"}
    name = 'm\u00fc\udcff ".a'
    for option, text in (("--json-diag", False), ("--json-diag=report", True)):
        ran = t.refused(option, "t", name)
        true((b"[Fatal]" in ran.err) == text, f"whether there's text too:\n{ran}")
        report = json.loads(t.bytes("report") if text else ran.err)
        same((report["operation"], report["exitCode"], report["diagnostics"]), ("List", 2, [want]), "the report")


@case()
def file_of_words_that_names_another(t):
    """A file of words may name another one."""
    t.files("ab")
    t.file("one", "a @two")
    t.file("two", "b")
    t.good("rc", "x.a", "@one")
    t.names("x.a", "a", "b")


@case()
def file_of_words_that_isnt_there(t):
    """If there's no such file, the word stands for itself."""
    t.file("@a", "x")
    t.good("rc", "x.a", "@a")
    t.names("x.a", "@a")


@case()
def many_words_from_a_file(t):
    """2,000 words are no trouble."""
    names = [f"f{i:04}" for i in range(2000)]
    data = model.gnu([Member(n, b"") for n in names[:-1]])
    t.file("x.a", data)
    t.file(names[-1])
    t.file("words", "\n".join(names))
    t.good("q", "x.a", names[-1])
    same(t.good("t", "x.a", "@words").out.decode().split(), names, "the members")


@case()
def last_of_D_and_U_counts(t):
    """If both are there, the last one counts."""
    t.files("a")
    t.good("rcUD", "x.a", "a")
    t.is_archive("x.a", model.gnu([Member("a", b"a\n")]))
    t.good("rcDU", "y.a", "a")
    true(t.bytes("y.a") != t.bytes("x.a"), "the second archive should have the file's own data")


@case()
def version_and_help(t):
    """--version, V and --help print to standard output and succeed."""
    for words in (["--version"], ["V"], ["--help"], ["-h"]):
        ran = t.ar(*words)
        same((ran.code, ran.err, bool(ran.out)), (0, b"", True), f"how {words[0]} ends")


@case(differs={"gnu": "waits for a script, for ever"})
def dash_alone(t):
    """A dash without letters is an error, like no operation."""
    t.refused("-", "x.a")


@case()
def standard_output_that_is_full(t):
    """If what's printed can't be written, that's an error."""
    t.file("x.a", model.gnu([Member("a", b"x" * 100000)]))
    ran = t.command(["sh", "-c", 'exec "$@" > /dev/full', "sh", *t.archiver, "p", "x.a"])
    true(ran.code > 0, f"this should fail:\n{ran}")
