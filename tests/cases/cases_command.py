"""The command line. Doc 02 §1 and §2."""
import os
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
    """'...' holds everything, "..." all but a backslash before a quote, a backslash or a newline, and a backslash alone takes the
    meaning from what's behind it."""
    words = [(r"a\ b", "a b"), (r"'c\d'", r"c\d"), (r"'e\'f' g'", r"e\f g"), (r'"h\"i"', 'h"i'), (r'"j\k"', r"j\k"), (r'"l\\m"', r"l\m"), (r"n\\o", r"n\o"),
             ("p'q r's", "pq rs"), ('""t', "t"), ("u\\\nv", "uv"), ('"y\\\nz"', "yz"), ("w#x", "w#x"), ("'not closed", "not closed")]
    for _, name in words:
        t.file(name, "x")
    t.file("words", "\t".join(word for word, _ in words))
    t.good("rc", "x.a", "@words")
    t.names("x.a", *[name for _, name in words])
    # All white space parts words, and a backslash at the very end is nothing
    t.file("words", "p\vx.a\f'a b'\r\"j\\k\"\nuv\\")
    t.says("@words", out="xxx")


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


@case(differs={"llvm": "knows only one form"})
def dashes_around_the_letters(t):
    """In front of the operation `--` does nothing. A dash among letters that have none in front is `--`, and what's behind it are words."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    for words in (("--", "t", "x.a"), ("--", "-t", "x.a"), ("-c", "--", "t", "x.a"), ("t-", "x.a"), ("t", "--", "x.a"), ("t", "x.a", "--", "a")):
        t.says(*words, out="a\n")
    t.file("-v", model.gnu([Member("b", b"2")]))
    t.says("t-v", out="b\n")
    t.refused("-t-", "x.a", code="CLI-003")


@case(differs={"gnu": "takes the word as it stands"})
def words_from_a_pipe(t):
    """@FILE may be a pipe, as the shell makes it for <(...)."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    ran = t.command(["bash", "-c", '"$@" @<(echo x.a a)', "bash", *t.archiver, "t"])
    same((ran.code, ran.out, ran.err), (0, b"a\n", b""), "how it ends")


@case(differs={"gnu": "knows only the formats that it was built with", "llvm": "has no --target"})
def target_of_another_machine(t):
    """--target has no effect, whatever format it names: npkar reads objects of all machines anyhow."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    for name in ("elf64-x86-64", "elf64-littleaarch64", "elf32-tradbigmips"):
        t.says("t", f"--target={name}", "x.a", out="a\n")


@case(differs={"gnu": "has no --json-diag", "llvm": "has no --json-diag"})
def report_with_all_parts(t):
    """A message in the report has the member or the place that it's about, and control characters are written as JSON wants them. What's wrong with a
    file of words gets into it too."""
    t.file("x.a", model.gnu([Member("a", b"1")]))
    ran = t.ar("--json-diag", "t", "x.a", "b\1\n")
    same(json.loads(ran.err)["diagnostics"], [{"code": "NPKAR-ARC-005", "severity": "Warning", "message": "no member of this name", "file": "x.a", "member": "b\1\n"}], "one about a member")
    t.file("y.a", model.gnu([Member("a", b"1")]) + b"x")
    ran = t.ar("--json-diag", "t", "y.a")
    same([d["offset"] for d in json.loads(ran.err)["diagnostics"]], [70], "the place of one about a header")
    (t.path / "dir").mkdir()
    ran = t.ar("--json-diag", "t", "x.a", "@dir")
    same([d["code"] for d in json.loads(ran.err)["diagnostics"]], ["NPKAR-CLI-009"], "one about a file of words")


@case(differs={"gnu": "has no --json-diag", "llvm": "has no --json-diag"})
def report_that_has_no_place(t):
    """A report that can't be written is an error of its own, and none is written over the archive."""
    whole = model.gnu([Member("a", b"1")])
    t.file("x.a", whole)
    t.says("--json-diag=report", "t", "x.a", out="a\n")
    t.refused("--json-diag=missing/report", "t", "x.a", about="missing/report", code="FILE-002")
    t.refused("--json-diag=./x.a", "t", "x.a", about="x.a", code="FILE-002")
    same(t.bytes("x.a"), whole, "the archive")


@case(differs={"gnu": "has no --json-diag", "llvm": "has no --json-diag"})
def report_writes_over_reports_only(t):
    """A report takes the place of an earlier one or of an empty file, and of nothing else: no other archive on the command line, no object that's added,
    and nothing that somebody has written."""
    whole = model.gnu([Member("a", b"1")])
    for name in ("x.a", "y.a"):
        t.file(name, whole)
    t.file("o", "an object")
    t.file("empty")
    t.refused("--check", "--json-diag=y.a", "x.a", "y.a", about="y.a", code="FILE-002")
    t.refused("--json-diag=x.a", "x.a", "y.a", ranlib=True, about="x.a", code="FILE-002")
    t.refused("r", "x.a", "o", "--json-diag=o", about="o", code="FILE-002")
    t.names("y.a", "a")
    same(t.bytes("o"), b"an object", "the object")
    for _ in range(2):
        t.good("t", "--json-diag=empty", "x.a")
    same(json.loads(t.bytes("empty"))["exitCode"], 0, "the exit code in the report")
    t.good("t", "--json-diag=/dev/null", "x.a")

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
    for i in range(20):
        t.file(f"file{i}", f"@file{i + 1}" if i < 19 else "x.a b")
    t.says("t", "@file0", out="b\n")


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
    if t.which != "llvm":  # configure scripts look for this word
        true(b"GNU ar" in t.ar("--version").out, "--version should have the words GNU ar in it")


@case()
def help_that_builds_read(t):
    """Meson finds out by these three texts in the help what an archiver can do."""
    out = t.ar("-h").out
    for text in (b"[D]", b"[T]", b"@<"):
        true(text in out, f"the help should have {text.decode()} in it")


@case(differs={"llvm": "looks for options everywhere"})
def options_with_POSIXLY_CORRECT(t):
    """If this variable is there, even empty, the first word that's no option ends the options."""
    t.files("a")
    t.good("rc", "x.a", "a")
    (t.path / "out").mkdir()
    t.ar("x", "x.a", "--output", "out", POSIXLY_CORRECT="")
    same(os.listdir(t.path / "out"), [], "the files in the directory")
    t.good("x", "--output", "out", "x.a", POSIXLY_CORRECT="1")
    same(os.listdir(t.path / "out"), ["a"], "the files in the directory")
    t.file("-v", "x")
    t.good("rc", "y.a", "-v", POSIXLY_CORRECT="1")
    t.names("y.a", "-v")


@case(differs={"llvm": "takes no such letters with s"})
def letters_without_a_meaning_for_s(t):
    """u and N mean nothing with s and with ts, and there's no NUMBER then."""
    t.files("a")
    t.good("rc", "x.a", "a")
    for letters in ("su", "sN", "tsu", "tNs"):
        t.good(letters, "x.a")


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


@case(differs={"llvm": "takes the first word alone for the letters"})
def letters_in_several_words(t):
    """If the first word doesn't say what's to be done, the next one is read as letters too, and the next one, up to an operation."""
    t.files("ab")
    t.good("c", "r", "x.a", "a")
    t.good("D", "c", "q", "x.a", "b")
    t.names("x.a", "a", "b")
    t.says("P", "O", "t", "x.a", "b", out="b 0x82\n")
    t.good("-c", "y.a", "-r", "a")
    t.names("y.a", "a")
    t.good("--thin", "c", "r", "z.a", "a")
    t.is_archive("z.a", model.gnu([Member("a", b"a\n")], thin=True))
    t.refused("c", "x.a", code="CLI-003")


@case(differs={"llvm": "makes the index, or wants no name of a member"})
def letters_that_undo_s(t):
    """`S` behind `s` leaves no operation, and beside `s` the letters a, b and i want no PLACE."""
    t.files("a")
    t.good("rcS", "x.a", "a")
    before = t.bytes("x.a")
    t.refused("sS", "x.a")
    t.refused("-s", "-S", "x.a")
    t.is_archive("x.a", before)
    for words in (("sa",), ("bs",), ("tsi",), ("-i", "-s")):
        t.good(*words, "x.a")
    t.good("Ss", "x.a")


@case()
def dependencies_given_twice(t):
    """`l` stands once on a command line."""
    t.files("a")
    t.refused("rclx", "x.a", "-lbar", "a", about="l", code="CLI-005")
    t.refused("rcl", "-lbar", "-l", "-lfoo", "x.a", "a", about="l", code="CLI-005")
    true(not t.there("x.a"), "there should be no archive")


@case(differs={"llvm": "takes the first word alone for the letters"})
def letters_with_a_dash_among_them(t):
    """Behind a dash among the letters, each one is an option of its own. If there's no operation in front of it, one of these may be it. A name in the place of the letters is an error, and nothing goes round for ever."""
    t.files("a")
    t.good("c-r", "x.a", "a")
    t.names("x.a", "a")
    t.says("O-t", "x.a", out="a 0x44\n")
    t.says("--", "c", "-t", "x.a", out="a\n")
    t.file("words", "c" + "-" * 30_000)
    t.refused("@words", code="CLI-001")
    for words in (("c", "lib-foo.a", "a"), ("v", "lib-foo.a"), ("cv", "lib-foo.a", "a"), ("c-c",), ("c-c", "x.a", "a"), ("--version", "x.a"), ("-h", "x.a")):
        t.refused(*words)
    true(not t.there("lib-foo.a"), "there should be no archive")


@case(differs={"llvm": "wants an archive"})
def ranlib_without_archives(t):
    """If only options stand on the command line of ranlib, there's nothing to do: a makefile may have an empty list of libraries. Without any word it's a mistake."""
    for words in (("-D",), ("-U",), ("-t",), ("--",), ("--plugin", "x")):
        ran = t.ranlib(*words)
        same((ran.code, ran.out), (0, b""), f"how `ranlib {' '.join(words)}` ends")
    t.refused(ranlib=True, code="CLI-004")
