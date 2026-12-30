#!/usr/bin/env python3
"""Gate `links` (AT-18, plan doc 04 §7): linkers find what they need in npkar's archives, and the programs run.

    links.py [--without-npkld] [WORD...]

Each program has a library or two that npkar makes. GNU ld, ld.lld and the sister linker npkld take from them what the program needs: a
member for a strong, a common and a weak symbol, from libraries that need each other, from thin archives in other directories, from an
archive changed by every operation, and from GCC's and LLVM's own code. Then the program has to say what it should. lld-link, ld64.lld and
wasm-ld make a program for Windows, a library for macOS and a module of WebAssembly, which have to be those that they make with llvm-ar's
archives. At last each linker gets an archive of each kind, and takes those that docs/FORMATS.md says it takes.

A member that nobody needs calls a function that isn't anywhere. A linker that takes it says so.

npkld comes from its public repository, at the commit in tests/tools.toml, and is built with the compiler that builds npkar; it stays in
build/tools. With words, only programs whose names have one of them in it.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
LLVM_BIN = pathlib.Path(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"))
TOOLS = ROOT / "build/tools"

MAIN = "#include <stdio.h>\n"
NOBODY = "int nowhere(void); int nobody(void) { return nowhere(); }"  # to take this is an error


class Wrong(Exception):
    pass


class Place:
    """A directory with the sources of a program."""

    def __init__(self, folder, sources):
        self.folder = folder
        for name, text in sources.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def run(self, *words, inside=".", expect=None):
        words = [str(word) for word in words]
        ran = subprocess.run(words, cwd=self.folder / inside, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=300)
        if ran.returncode or expect is not None and ran.stdout != expect:
            raise Wrong(f"$ {' '.join(words)}\n  exits {ran.returncode}, prints {ran.stdout[:500]!r}{'' if expect is None else f' and not {expect!r}'}, and says {ran.stderr[:1500]}")
        return ran.stdout

    def compile(self, *options, compiler="gcc"):
        """An object beside each source."""
        for path in sorted(self.folder.rglob("*.c")):
            self.run(compiler, "-O1", "-c", *options, path, "-o", path.with_suffix(".o"))

    def ar(self, *words, **how):
        return self.run(NPKAR, *words, **how)


# --- the programs ----------------------------------------------------------------------------------------------------------
# Each gives the words behind the compiler that link it, and what it prints.


def kinds_of_symbols(p):
    """A member is taken for a function, for a variable without a value, which is common, and for a weak definition, but not for a weak reference."""
    p.compile("-fcommon")
    p.ar("rc", "libparts.a", "nobody.o", "strong.o", "common.o", "weak.o", "asked_weakly.o")
    return ["main.o", "libparts.a"], "1 0 3 none\n"


kinds_of_symbols.sources = {
    "main.c": MAIN + "int strong(void); extern int shared[4]; int weak(void); __attribute__((weak)) int asked_weakly(void);"
    "int main(void) { printf(\"%d %d %d %s\\n\", strong(), shared[2], weak(), asked_weakly ? \"there\" : \"none\"); return 0; }",
    "strong.c": "int strong(void) { return 1; }", "common.c": "int shared[4];", "weak.c": "__attribute__((weak)) int weak(void) { return 3; }",
    "asked_weakly.c": "int asked_weakly(void) { return 9; }", "nobody.c": NOBODY}


def libraries_that_need_each_other(p):
    """Two libraries whose members call each other, each found by -l."""
    p.compile()
    p.ar("rc", "libone.a", "nobody.o", "one.o", "three.o")
    p.ar("rc", "libtwo.a", "two.o", "four.o")
    return ["main.o", "-L.", "-Wl,--start-group", "-lone", "-ltwo", "-Wl,--end-group"], "4321\n"


libraries_that_need_each_other.sources = {
    "main.c": MAIN + "int one(void); int main(void) { printf(\"%d\\n\", one()); return 0; }", "one.c": "int two(void); int one(void) { return 1 + two(); }",
    "two.c": "int three(void); int two(void) { return 20 + three(); }", "three.c": "int four(void); int three(void) { return 300 + four(); }", "four.c": "int four(void) { return 4000; }",
    "nobody.c": NOBODY}


def thin_archives(p):
    """A thin archive of files in other directories, made from one of them, which names the members of another thin archive too."""
    p.compile()
    p.ar("rcT", "../lib/inner.a", "deep/two.o", inside="objects")
    p.ar("rcT", "../../lib/libthin.a", "../one.o", "../nobody.o", "../../lib/inner.a", inside="objects/deep")
    return ["main.o", "lib/libthin.a"], "21\n"


thin_archives.sources = {
    "main.c": MAIN + "int one(void); int main(void) { printf(\"%d\\n\", one()); return 0; }", "objects/one.c": "int two(void); int one(void) { return 1 + two(); }",
    "objects/deep/two.c": "int two(void) { return 20; }", "objects/nobody.c": NOBODY, "lib/README": ""}


def a_changed_archive(p):
    """An archive that has been through every operation. Its index has to say where everything is now."""
    p.compile()
    for name in ("one", "two", "three"):  # first members that say something else
        shutil.copy(p.folder / f"{name}.o", p.folder / f"{name}.right")
        p.run("gcc", "-c", "wrong.c", f"-Dwrong={name}", "-o", f"{name}.o")
    p.ar("rc", "libparts.a", "nobody.o", "one.o", "a_long_name_for_a_text.c", "two.o")
    p.ar("rb", "one.o", "libparts.a", "three.o")
    for name in ("one", "two", "three"):
        shutil.move(p.folder / f"{name}.right", p.folder / f"{name}.o")
    p.ar("r", "libparts.a", "two.o", "one.o", "three.o")
    p.ar("m", "libparts.a", "nobody.o")
    p.ar("d", "libparts.a", "a_long_name_for_a_text.c")
    p.ar("qcS", "libparts.a", "another.o")
    p.ar("s", "libparts.a")
    return ["main.o", "libparts.a"], "1 2 3 4\n"


a_changed_archive.sources = {
    "main.c": MAIN + "int one(void); int two(void); int three(void); int another(void);"
    "int main(void) { printf(\"%d %d %d %d\\n\", one(), two(), three(), another()); return 0; }",
    "one.c": "int one(void) { return 1; }", "two.c": "int two(void) { return 2; }", "three.c": "int three(void) { return 3; }", "another.c": "int another(void) { return 4; }",
    "wrong.c": "int wrong(void) { return -1; }", "nobody.c": NOBODY, "a_long_name_for_a_text.c": "int text;"}


def many_members(p):
    """A library of 3,000 members, of which the program needs one in ten."""
    names = []
    for i in range(3000):
        needs = f".quad function_{i + 10}" if i % 10 == 0 and i < 2990 else ".quad nowhere" if i % 10 else ""
        (p.folder / f"m{i}.s").write_text(f".globl function_{i}\n.text\nfunction_{i}: mov ${i}, %eax\nret\n.data\n{needs}\n.section .note.GNU-stack,\"\",@progbits\n")
        names.append(f"m{i}")
    for at in range(0, 3000, 500):
        p.run("gcc", "-c", *(f"{name}.s" for name in names[at:at + 500]))
    p.compile()
    (p.folder / "words").write_text("\n".join(f"{name}.o" for name in reversed(names)))
    p.ar("rc", "libmany.a", "@words")
    return ["-no-pie", "main.o", "libmany.a"], "2990\n"


many_members.sources = {"main.c": MAIN + "int function_0(void); int function_2990(void); int main(void) { printf(\"%d\\n\", function_0() + function_2990()); return 0; }"}


def code_of_gcc(p):
    """GCC's own code, for optimization at the time of linking. The machine's code isn't in the objects, so the index has to be from GCC's list."""
    p.compile("-flto", "-fno-fat-lto-objects")
    p.ar("rc", "libparts.a", "nobody.o", "one.o", "two.o")
    return ["-flto", "main.o", "libparts.a"], "42\n"


code_of_gcc.sources = {"main.c": MAIN + "int one(int); int main(int count, char **words) { printf(\"%d\\n\", one(count)); return 0; }",
                       "one.c": "int two(int); int one(int n) { return two(n) + 1; }", "two.c": "int two(int n) { return 40 + n; }", "nobody.c": NOBODY}
code_of_gcc.linkers = ["GNU ld", "npkld"]  # ld.lld reads LLVM's only


def code_of_llvm(p):
    """The same with LLVM's own code."""
    p.compile("-flto", compiler=LLVM_BIN / "clang")
    p.ar("rc", "libparts.a", "nobody.o", "one.o", "two.o")
    return ["main.o", "libparts.a"], "42\n"


code_of_llvm.sources = code_of_gcc.sources
code_of_llvm.linkers = ["ld.lld"]

PROGRAMS = [kinds_of_symbols, libraries_that_need_each_other, thin_archives, a_changed_archive, many_members, code_of_gcc, code_of_llvm]


# --- other systems ----------------------------------------------------------------------------------------------------------


def of_windows(p):
    """lld-link makes the program with npkar's library that it makes with llvm-ar's, which has two indexes."""
    p.compile("-target", "x86_64-pc-windows-msvc", compiler=LLVM_BIN / "clang")
    made = []
    for tool in (NPKAR, LLVM_BIN / "llvm-ar"):
        (p.folder / "parts.lib").unlink(missing_ok=True)
        p.run(tool, "--format=coff", "rc", "parts.lib", "nobody.o", "one.o", "two.o")
        p.run(LLVM_BIN / "lld-link", "/entry:main", "/subsystem:console", "/nodefaultlib", "/brepro", "/out:program.exe", "main.o", "parts.lib")
        made.append((p.folder / "program.exe").read_bytes())
    return made


def of_macos(p):
    """ld64.lld makes the library with npkar's archive that it makes with llvm-ar's."""
    p.compile("-target", "arm64-apple-macos13", compiler=LLVM_BIN / "clang")
    made = []
    for tool in (NPKAR, LLVM_BIN / "llvm-ar"):
        (p.folder / "libparts.a").unlink(missing_ok=True)
        p.run(tool, "rc", "libparts.a", "nobody.o", "one.o", "two.o")
        p.run(LLVM_BIN / "ld64.lld", "-dylib", "-arch", "arm64", "-platform_version", "macos", "13", "13", "-o", "library.dylib", "main.o", "libparts.a")
        made.append((p.folder / "library.dylib").read_bytes())
    return made


def of_webassembly(p):
    """wasm-ld makes the program with npkar's library that it makes with llvm-ar's, though npkar's has no index: like GNU ar, npkar doesn't read these
    objects, and wasm-ld looks into the members itself then."""
    p.compile("-target", "wasm32-unknown-unknown", compiler=LLVM_BIN / "clang")
    made = []
    for tool in (NPKAR, LLVM_BIN / "llvm-ar"):
        (p.folder / "libparts.a").unlink(missing_ok=True)
        p.run(tool, "rc", "libparts.a", "nobody.o", "one.o", "two.o")
        p.run(LLVM_BIN / "wasm-ld", "--no-entry", "--export=main", "-o", "program.wasm", "main.o", "libparts.a")
        made.append((p.folder / "program.wasm").read_bytes())
    return made


OTHERS = [of_windows, of_macos, of_webassembly]
BARE = {"main.c": "int one(int); int main(void) { return one(1); }", **{name: text for name, text in code_of_gcc.sources.items() if name != "main.c"}}

# Which linker takes which kind of archive, as docs/FORMATS.md has it
KINDS = ["gnu", "thin", "bsd", "darwin", "coff"]
TAKES = {"GNU ld": ["gnu", "thin", "coff"], "ld.lld": KINDS, "npkld": ["gnu", "thin"], "lld-link": KINDS, "ld64.lld": KINDS}


def take_kinds(folder, ways):
    """Tries each linker with a library of each kind. Gives what comes out otherwise than in TAKES."""
    wrong = []
    systems = {"linux": ["gcc"], "windows": [LLVM_BIN / "clang", "-target", "x86_64-pc-windows-msvc"], "macos": [LLVM_BIN / "clang", "-target", "arm64-apple-macos13"]}
    links = {name: ("linux", lambda library, options=options: ["gcc", *options, "-o", "out", "main.o", library]) for name, options in ways.items()}
    links["lld-link"] = "windows", lambda library: [LLVM_BIN / "lld-link", "/entry:main", "/subsystem:console", "/nodefaultlib", "/out:out", "main.o", library]
    links["ld64.lld"] = "macos", lambda library: [LLVM_BIN / "ld64.lld", "-dylib", "-arch", "arm64", "-platform_version", "macos", "13", "13", "-o", "out", "main.o", library]
    places = {}
    for system, compiler in systems.items():
        (folder / system).mkdir()
        p = places[system] = Place(folder / system, BARE)
        p.compile(*compiler[1:], compiler=compiler[0])
        for kind in KINDS:
            p.ar("rcT" if kind == "thin" else "rc", *([] if kind == "thin" else [f"--format={kind}"]), f"lib{kind}.a", "nobody.o", "one.o", "two.o")
    for linker, (system, command) in links.items():
        for kind in KINDS:
            try:
                places[system].run(*command(f"lib{kind}.a"))
                taken = True
            except Wrong as why:
                taken, reason = False, str(why)
            if taken != (kind in TAKES[linker]):
                wrong.append(f"{linker} {'takes' if taken else 'refuses'} the kind {kind}, and docs/FORMATS.md says otherwise{'' if taken else ': ' + reason}")
    return wrong, len(links) * len(KINDS)


# --- the linkers --------------------------------------------------------------------------------------------------------------


def npkld():
    """The directory in which npkld is, built if it isn't there."""
    pin = tomllib.loads((ROOT / "tests/tools.toml").read_text())["npkld"]
    place = TOOLS / f"npkld-{pin['commit'][:12]}"
    program = place / "build/npkld"
    if program.exists():
        return place / "build/as"
    shutil.rmtree(place, ignore_errors=True)
    place.mkdir(parents=True)
    for words in (["init", "-q"], ["fetch", "-q", "--depth", "1", pin["repo"], pin["commit"]], ["checkout", "-q", "FETCH_HEAD"]):
        subprocess.run(["git", "-C", str(place), *words], check=True)
    (place / ".nitpick").symlink_to(ROOT / ".nitpick")
    built = subprocess.run(["scripts/build.sh", "-O0", "src/npkld.npk", "build/new"], cwd=place, env=os.environ | {"LLVM_BIN": str(LLVM_BIN)}, capture_output=True, text=True)
    if built.returncode:
        raise Wrong(f"npkld can't be built: {(built.stdout + built.stderr)[-1500:]}")
    (place / "build/as").mkdir(exist_ok=True)
    (place / "build/as/ld").symlink_to("../npkld")
    (place / "build/new").rename(program)
    return place / "build/as"


def linkers(folder, with_npkld):
    """{name: options for gcc}"""
    lld = folder / "lld"
    lld.mkdir()
    (lld / "ld").symlink_to(LLVM_BIN / "ld.lld")
    return {"GNU ld": [], "ld.lld": [f"-B{lld}"], **({"npkld": [f"-B{npkld()}"]} if with_npkld else {})}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--without-npkld", action="store_true")
    parser.add_argument("words", nargs="*")
    a = parser.parse_args()
    wrong, done = [], 0
    with tempfile.TemporaryDirectory(prefix="npkar-links-") as name:
        folder = pathlib.Path(name)
        ways = linkers(folder, not a.without_npkld)
        for program in PROGRAMS + OTHERS:
            title = program.__name__.replace("_", " ")
            if a.words and not any(word in title for word in a.words):
                continue
            place = folder / program.__name__
            place.mkdir()
            try:
                if program in OTHERS:
                    mine, theirs = program(Place(place, BARE))
                    if mine != theirs:
                        raise Wrong(f"the linker makes something else of llvm-ar's archive: {len(mine)} and {len(theirs)} bytes")
                    done += 1
                    continue
                p = Place(place, program.sources)
                words, prints = program(p)
            except Wrong as why:
                wrong.append(f"{title}: {why}")
                continue
            for linker, options in ways.items():
                if linker not in getattr(program, "linkers", ways):
                    continue
                try:
                    p.run("gcc", *options, "-o", "program", *words)
                    p.run("./program", expect=prints)
                    done += 1
                except Wrong as why:
                    wrong.append(f"{title}, {linker}: {why}")
        tried = 0
        if not a.words:
            (folder / "kinds").mkdir()
            more, tried = take_kinds(folder / "kinds", ways)
            wrong += more
    if wrong:
        print("\n".join(wrong))
    print(f"{done} programs and libraries are linked from npkar's archives by {', '.join([*ways, 'lld-link', 'ld64.lld and wasm-ld'])}, {tried} times one was tried with an archive of some kind, "
          f"and {len(wrong)} go wrong")
    return 1 if wrong or not done else 0


if __name__ == "__main__":
    sys.exit(main())
