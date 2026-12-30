#!/usr/bin/env python3
"""Gate `docs` (AT-04, plan doc 05 §4): the documents for users say what npkar does.

    check_docs.py [--self-test] [--no-builds]

 - Every example is run: what stands behind a `$ ` in a block of `console`, in README.md and docs/, has to print what stands below it. The examples
   of a section share a directory that has the objects one.o, two.o and three.o and the file notes.txt.
 - The quick start of README.md is followed: npkar is installed as it says, and a small library is built with make, CMake, Autotools, Meson and Cargo.
   What isn't on the machine is left out and named; on GitHub all but Cargo have to be there.
 - docs/OPTIONS.md has every operation, option and command of a script that npkar knows, and no other.
 - docs/DIAGNOSTICS.md has the codes, severities and texts of src/contracts/diag_catalog.npk.
 - docs/DIFFERENCES.md has every case in which GNU ar loses, ignores or misreads something, by doc 02 §9 of the plan.
 - docs/ARCHITECTURE.md has every source file, in its folder.

The gate `plan` looks after links, paths and numbers of cases. --self-test plants faults in the documents, and each has to be found.
"""
import argparse
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import objects  # noqa: E402

NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
RULES = "roadmap/plan/02-COMMAND-LINE-AND-OPERATIONS-SPEC.md"
USERS = ["README.md", *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "docs").glob("*.md"))]
DATE = 1_000_000_000
changed = {}  # by --self-test


def read(name):
    return changed.get(name) or (ROOT / name).read_text()


def blocks(text, language):
    """(heading of the second level, contents) of the fenced blocks of a language."""
    under, found, inside = "", [], None
    for line in text.splitlines():
        if inside is None and line.startswith("## "):
            under = line[3:]
        elif inside is None and line.startswith("```"):
            inside, lines = line[3:], []
        elif inside is not None and line == "```":
            if inside == language:
                found.append((under, "\n".join(lines) + "\n"))
            inside = None
        elif inside is not None:
            lines.append(line)
    return found


def tables(text, heading):
    """The cells of all rows of tables below a heading, up to the next of its level or above."""
    level = re.search(rf"^(#+) {re.escape(heading)}$", text, re.M)
    if not level:
        return []
    rest = re.split(rf"^#{{1,{len(level[1])}}} ", text[level.end():], maxsplit=1, flags=re.M)[0]
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in rest.splitlines() if line.startswith("|")]
    return [row for i, row in enumerate(rows) if not set("".join(row)) <= set(":- ") and not (i + 1 < len(rows) and set("".join(rows[i + 1])) <= set(":- "))]


def quoted(cell):
    return re.findall(r"`([^`]+)`", cell)


# --- the examples ------------------------------------------------------------------------------------------------------


def installed(folder):
    """The home of somebody who has installed npkar as README.md says, or None if it doesn't say how."""
    install = next((block for heading, block in blocks(read("README.md"), "bash") if heading == "Quick start" and "ln -s" in block), None)
    home, here = folder / "home", folder / "npkar"
    home.mkdir()
    (here / "build").mkdir(parents=True)
    shutil.copy(NPKAR, here / "build/npkar")
    if not install or subprocess.run(["bash", "-ec", install], cwd=here, env=os.environ | {"HOME": str(home)}, capture_output=True).returncode:
        return None
    return home


def bench(folder, home):
    """A directory with what the examples use, and the environment that they run in."""
    place = folder / "work"
    place.mkdir()
    for name in ("one", "two", "three"):
        (place / f"{name}.o").write_bytes(objects.elf(name))
    (place / "notes.txt").write_text("some notes\n")
    for path in place.iterdir():
        path.chmod(0o644)
        os.utime(path, (DATE, DATE))
    settings = {k: v for k, v in os.environ.items() if k not in ("TZ", "SOURCE_DATE_EPOCH", "POSIXLY_CORRECT")}
    return place, settings | {"PATH": f"{home / 'npkar'}:{os.environ['PATH']}", "LC_ALL": "C.UTF-8"}


def examples():
    faults, count = [], 0
    with tempfile.TemporaryDirectory(prefix="npkar-docs-") as name:
        home = installed(pathlib.Path(name))
        if not home:
            return ["README.md: the quick start doesn't say how npkar is installed, or it doesn't work"], 0
        for document in USERS:
            sections = {}
            for heading, text in blocks(read(document), "console"):
                sections.setdefault(heading, []).append(text)
            for heading, texts in sections.items():
                with tempfile.TemporaryDirectory(prefix="npkar-docs-") as folder:
                    place, settings = bench(pathlib.Path(folder), home)
                    for text in texts:
                        for command, wanted in re.findall(r"^\$ (.*)\n((?:(?!\$ ).*\n)*)", text, re.M):
                            ran = subprocess.run(["bash", "-c", command], cwd=place, env=settings, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
                            wanted = wanted.replace("1000/1000", f"{os.getuid()}/{os.getgid()}")
                            count += 1
                            if ran.stdout != wanted:
                                faults.append(f"{document}, {heading}: $ {command}\n  prints\n{ran.stdout}  and not\n{wanted}")
    return faults, count


# --- the quick start -----------------------------------------------------------------------------------------------------

C = {"one.c": "int one(void) { return 1; }\n", "two.c": "int one(void);\nint two(void) { return one() + 1; }\n",
     "main.c": "#include <stdio.h>\nint two(void);\nint main(void) { printf(\"%d\\n\", two()); return 0; }\n"}
PROJECTS = {  # the words in bold in README.md: files, what has to be on the machine, and what's done before
    "With make": ({"Makefile": "RANLIB = ranlib\nprogram: main.o libwork.a\n\t$(CC) -o $@ $^\nlibwork.a: one.o two.o\n\t$(AR) $(ARFLAGS) $@ $^\n\t$(RANLIB) $@\n"}, ["make"], []),
    "With CMake": ({"CMakeLists.txt": "cmake_minimum_required(VERSION 3.20)\nproject(tried C)\nadd_library(work STATIC one.c two.c)\nadd_executable(program main.c)\n"
                    "target_link_libraries(program work)\n"}, ["cmake"], []),
    "With Autotools": ({"configure.ac": "AC_INIT([tried], [1])\nAM_INIT_AUTOMAKE([foreign])\nAC_PROG_CC\nAM_PROG_AR\nLT_INIT([disable-shared])\nAC_CONFIG_FILES([Makefile])\nAC_OUTPUT\n",
                        "Makefile.am": "lib_LTLIBRARIES = libwork.la\nlibwork_la_SOURCES = one.c two.c\nbin_PROGRAMS = program\nprogram_SOURCES = main.c\nprogram_LDADD = libwork.la\n"},
                       ["autoreconf", "libtoolize", "automake"], ["autoreconf", "-i"]),
    "With Meson": ({"meson.build": "project('tried', 'c')\nwork = static_library('work', 'one.c', 'two.c')\nexecutable('program', 'main.c', link_with: work)\n"}, ["meson", "ninja"], []),
    "With Cargo": ({"Cargo.toml": '[package]\nname = "program"\nversion = "0.1.0"\nedition = "2021"\n[build-dependencies]\ncc = "1"\n',
                    "build.rs": 'fn main() { cc::Build::new().file("one.c").file("two.c").compile("work"); }\n',
                    "src/main.rs": 'extern "C" { fn two() -> i32; }\nfn main() { println!("{}", unsafe { two() }); }\n'}, ["cargo"], ["cargo", "fetch", "-q"]),
}
BY_PATH, WITH_LTO = "For what you start in this shell", "With CMake and link-time optimization"
PROJECTS |= {BY_PATH: PROJECTS["With make"], WITH_LTO: PROJECTS["With CMake"]}
IN_CI = ["With make", "With CMake", "With Autotools", "With Meson", BY_PATH, WITH_LTO]


def quick_start():
    """Follows README.md from the installation on. The faults, and what isn't on this machine."""
    text, faults, missing = read("README.md"), [], []
    steps = dict(re.findall(r"^\*\*([^*:,]+?)(?:[,:][^\n]*)?\*\*[^\n]*\n\n```bash\n(.*?)^```$", text, re.M | re.S))
    with tempfile.TemporaryDirectory(prefix="npkar-start-") as name:
        folder = pathlib.Path(name)
        home, here = installed(folder), folder / "npkar"
        if not home:
            return ["README.md: the quick start doesn't say how npkar is installed, or it doesn't work"], []
        settings = {**os.environ, "HOME": str(home), "CARGO_HOME": os.environ.get("CARGO_HOME", os.path.expanduser("~/.cargo")), "RUSTUP_HOME": os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup"))}

        def shell(script, place, **how):
            return subprocess.run(["bash", "-ec", script], cwd=place, env=settings | how, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=600)

        for tool in ("ar", "ranlib", "npkar", "npkar-ranlib"):
            says = shell(f'"$HOME/npkar/{tool}" --version', here).stdout
            if not says.startswith("npkar"):
                return [f"README.md: installed like this, {tool} --version says {says[:200]!r}"], []
        # From here on, whoever calls it is noted
        for tool in ("ar", "ranlib"):
            (home / "npkar" / tool).unlink()
            (home / "npkar" / tool).write_text(f'#!/bin/bash\necho "{tool} $*" >> "{folder}/calls"\nexec -a {tool} "{here}/build/npkar" "$@"\n')
            (home / "npkar" / tool).chmod(0o755)
        # Two ways that build on others: PATH alone, and what CMake wants for link-time optimization
        steps[BY_PATH] = steps.get(BY_PATH, "false") + "make\n"
        more = re.search(r"`(-DCMAKE_C_COMPILER_AR=\S+ -DCMAKE_C_COMPILER_RANLIB=[^`]+)`", text)
        steps[WITH_LTO] = steps.get("With CMake", "false").replace("cmake -B build", f"cmake -B build -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON {more[1] if more else ''}")
        for title, (files, tools, first) in PROJECTS.items():
            if title not in steps:
                faults.append(f"README.md: there's nothing about \"{title}\"")
                continue
            lacking = [tool for tool in tools if not shutil.which(tool)]
            place = folder / title.replace(" ", "-")
            for file, contents in {**C, **files}.items():
                (place / file).parent.mkdir(parents=True, exist_ok=True)
                (place / file).write_text(contents)
            if not lacking and first and subprocess.run(first, cwd=place, env=settings, capture_output=True, timeout=300).returncode:
                lacking = [" ".join(first)]
            if lacking:
                missing.append(f"{title.removeprefix('With ')} ({', '.join(lacking)})")
                if os.environ.get("CI") and title in IN_CI:
                    faults.append(f"{title}: {', '.join(lacking)} isn't there, and on GitHub it has to be")
                continue
            (folder / "calls").write_text("")
            ran = shell(steps[title], place)
            calls = (folder / "calls").read_text()
            programs = [path for path in place.rglob("program") if path.is_file() and os.access(path, os.X_OK)]
            prints = subprocess.run([programs[0]], capture_output=True, text=True).stdout if programs else ""
            if ran.returncode or not re.search(r"^ar .*lib\w+\.a", calls, re.M) or prints != "2\n":
                faults.append(f"README.md, {title}: exits {ran.returncode}, npkar was called with {calls[:300]!r}, the program prints {prints!r}\n{ran.stdout[-1500:]}")
    return faults, missing


# --- tables --------------------------------------------------------------------------------------------------------------------


def options_of_help(program):
    """The letters and long options that --help names."""
    said = subprocess.run([program, "--help"], capture_output=True, text=True, check=True).stdout
    found = set()
    for line in said.splitlines():
        if re.match(r"  \S", line):
            words = re.split(r"\s{2,}", line.strip())[0]
            found |= {word.split("[=")[0].strip("[]") for word in re.split(r",? ", words) if re.match(r"\[?[a-zA-Z]\]?$|\[?--?\w", word) and word not in ("KIND", "DIR", "FILE", "NAME", "TEXT")}
            found |= set(re.findall(r"; (\w) is the same", line))
    return found


def option_tables():
    text, faults = read("docs/OPTIONS.md"), []
    with tempfile.TemporaryDirectory(prefix="npkar-docs-") as folder:
        ranlib = pathlib.Path(folder, "npkar-ranlib")
        ranlib.symlink_to(NPKAR)
        for program, headings in ((NPKAR, ["Operations", "Modifiers and options"]), (str(ranlib), ["npkar-ranlib"])):
            there = {re.split(r"[ =]", span)[0] for heading in headings for row in tables(text, heading) for span in quoted(row[0])}
            known = options_of_help(program)
            faults += [f"docs/OPTIONS.md, {headings[-1]}: {what} is {'missing' if what in known else 'nothing that npkar knows'}" for what in sorted(there ^ known)]
    there = {span.split()[0].lower() for row in tables(text, "Scripts") for span in quoted(row[0])}
    known = set(re.findall(r'is_command\([^"]*, "(\w+)"\)', read("src/driver/script.npk")))
    faults += [f"docs/OPTIONS.md, Scripts: {what.upper()} is {'missing' if what in known else 'no command'}" for what in sorted(there ^ known)]
    known = set(re.findall(r'raw variable\("(\w+)"\)', "".join(read(str(p.relative_to(ROOT))) for p in (ROOT / "src").rglob("*.npk"))))
    there = {span for row in tables(text, "Variables of the environment") for span in quoted(row[0])}
    return faults + [f"docs/OPTIONS.md: the variable {what} is {'missing' if what in known else 'never asked for'}" for what in sorted(there ^ known)]


def codes():
    catalog, text = read("src/contracts/diag_catalog.npk"), read("docs/DIAGNOSTICS.md")
    subjects = {name: int(number) for name, number in re.findall(r"^pub fixed int64:([A-Z]+)\s*= (\d+)i64;", catalog, re.M)}
    numbers = {name: (subject, int(n)) for name, subject, n in re.findall(r"^pub fixed int64:(\w+)\s*= ([A-Z]+) \+ (\d+)i64;", catalog, re.M)}
    texts = dict(re.findall(r'if \(code == (\w+)\)\s*\{ pass "((?:[^"\\]|\\.)*)"; \}', catalog))
    severity = catalog[catalog.index("pub func:diag_severity"):]
    notes, warnings = (set(re.findall(r"code == (\w+)", part)) for part in (severity.split("pass Severity.Note")[0], severity.split("pass Severity.Note")[1].split("pass Severity.Warning")[0]))
    known = {}
    for name, (subject, number) in numbers.items():
        how = "Note" if name in notes else "Warning" if name in warnings else "Error" if subjects[subject] >= subjects["ARC"] else "Fatal"
        known[f"NPKAR-{subject}-{number:03}"] = (how, texts[name])
    faults, there = [], {}
    for row in re.findall(r"^\| `(NPKAR-\w+-\d+)` \| (\w+) \| (.*?) \| (.*?)\|$", text, re.M):
        there[row[0]] = (row[1], row[2])
        if not row[3].strip() and "a name" not in row[2]:
            faults.append(f"docs/DIAGNOSTICS.md: {row[0]} has nothing that helps")
    for code in sorted(known | there):
        if known.get(code) != there.get(code):
            faults.append(f"docs/DIAGNOSTICS.md: {code} is {known.get(code)}, and it says {there.get(code)}")
    return faults


def differences():
    listed = set(re.findall(r"`(\w+)`", "".join(row[-1] for heading in ("What GNU ar loses", "What GNU ar calls a success", "What GNU ar misreads")
                                                for row in tables(read("docs/DIFFERENCES.md"), heading))))
    wanted = {case for case, letter in re.findall(r"^\| `case:(\w+)` \| ([ABCD]) \|", read(RULES), re.M) if letter != "D"}
    gates = set(re.findall(r'^    "([\w-]+)\|', read("scripts/verify_all.sh"), re.M))
    return ([f"docs/DIFFERENCES.md: the case {case} is missing" for case in sorted(wanted - listed)]
            + [f"docs/DIFFERENCES.md: {case} is neither a case with the reason A, B or C nor a gate" for case in sorted(listed - wanted - gates)])


def source_files():
    folder, there = "", set()
    for row in tables(read("docs/ARCHITECTURE.md"), "The source files"):
        folder = (quoted(row[0]) or [folder])[0]
        there |= {f"src/{name}" if folder == "src" else f"src/{folder}/{name}" for name in quoted(row[1])}
    known = {str(p.relative_to(ROOT)) for p in (ROOT / "src").rglob("*.npk")}
    return [f"docs/ARCHITECTURE.md: {name} is {'missing' if name in known else 'not there'}" for name in sorted(there ^ known)]


# --- all of it -------------------------------------------------------------------------------------------------------------------

# A document, what's there, what's put in its place, and a word that has to be said about it
PLANTED = [
    ("docs/OPTIONS.md", "a - three.o\n", "a - two.o\n", "npkar rv libwork.a one.o three.o"),
    ("docs/OPTIONS.md", "one.o 0x8c", "one.o 0x8d", "npkar tO"),
    ("docs/OPTIONS.md", "| `--output DIR` |", "| `--outdir DIR` |", "--output is missing"),
    ("docs/OPTIONS.md", "| `a`, `b`, `i` |", "| `a`, `b` |", "i is missing"),
    ("docs/OPTIONS.md", "| `-t` | Only give", "| `-T` | Only give", "-T is nothing"),
    ("docs/OPTIONS.md", "| `CLEAR` |", "| `CLEAN` |", "CLEAR is missing"),
    ("docs/OPTIONS.md", "| `TZ`, `TZDIR` |", "| `TZ` |", "TZDIR is missing"),
    ("docs/DIAGNOSTICS.md", "| `NPKAR-ARC-005` | Warning |", "| `NPKAR-ARC-005` | Error |", "NPKAR-ARC-005"),
    ("docs/DIAGNOSTICS.md", "| Fatal | can't be written |", "| Fatal | can't be read |", "NPKAR-FILE-002"),
    ("docs/DIAGNOSTICS.md", "libodd.a: is no archive", "libodd.a: isn't an archive", "npkar t libodd.a"),
    ("docs/DIFFERENCES.md", "`long_name_with_a_newline`", "`long_name_with_a_blank`", "long_name_with_a_newline is missing"),
    ("docs/FORMATS.md", '"kind": "Bsd"', '"kind": "Gnu"', "head -n 1"),
    ("docs/ARCHITECTURE.md", "`turns.npk` |", "`locks.npk` |", "src/edit/turns.npk is missing"),
    ("README.md", "$ npkar t libwork.a\none.o\n", "$ npkar t libwork.a\n", "npkar t libwork.a"),
    ("README.md", "for name in ar ranlib npkar npkar-ranlib", "for name in ar ranlib", "npkar: command not found"),
]
BUILDS = [("README.md", "for name in ar ranlib npkar npkar-ranlib", "for name in ar npkar npkar-ranlib", "ranlib --version"),
          ("README.md", "export PATH=$HOME/npkar:$PATH", "export PATH=$PATH:$HOME/npkar", "For what you start"),
          ("README.md", "-DCMAKE_C_COMPILER_AR=$HOME", "-DCMAKE_C_COMPILER_ARCHIVER=$HOME", "link-time optimization"),
          ("README.md", "make AR=$HOME/npkar/ar RANLIB", "make ARCHIVER=$HOME/npkar/ar RANLIB", "With make")]


def everything(builds):
    faults, count = examples()
    faults += option_tables() + codes() + differences() + source_files()
    more, missing = quick_start() if builds else ([], [])
    return faults + more, count, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--no-builds", action="store_true", help="leave out the quick start")
    a = parser.parse_args()
    faults, count, missing = everything(not a.no_builds)
    if faults:
        print("\n".join(faults))
        print(f"{len(faults)} faults in the documents")
        return 1
    print(f"{count} examples print what the documents say, and the tables have all that npkar knows"
          + ("" if a.no_builds else f"; {len(PROJECTS) - len(missing)} ways to build with it work" + (f", and these weren't tried: {', '.join(missing)}" if missing else "")))
    if a.self_test:
        lost = []
        planted = PLANTED + ([] if a.no_builds else BUILDS)
        for name, there, instead, about in planted:
            text = (ROOT / name).read_text()
            if there not in text:
                lost.append(f"{name} doesn't have {there!r}")
                continue
            changed[name] = text.replace(there, instead, 1)
            found = quick_start()[0] if (name, there, instead, about) in BUILDS else everything(False)[0]
            if not any(about in fault for fault in found):
                lost.append(f"{name}: {there!r} -> {instead!r} isn't found")
            changed.clear()
        print("\n".join(lost) or f"each of {len(planted)} planted faults is found")
        return 1 if lost else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
