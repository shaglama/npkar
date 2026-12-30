# Testing npkar

npkar's tests came before the program. They say what it has to do, and are proved right about the two archivers that it's measured by. What they'll grow into is in [doc 04 of the plan](../roadmap/plan/04-VERIFICATION-ORACLES-AND-TARGET-LADDER.md).

- [Running the tests](#running-the-tests)
- [What the tests need](#what-the-tests-need)
- [The gates](#the-gates)
- [The cases](#the-cases)
- [Writing a case](#writing-a-case)
- [On GitHub](#on-github)
- [When something fails](#when-something-fails)

## Running the tests

```bash
scripts/verify_all.sh --quick     # before each push
scripts/verify_all.sh             # everything
```

The first run gets the Nitpick compiler into `.nitpick/` and builds it, which takes a minute and a half. Then npkar is built twice, as `build/npkar` and without optimization as `build/npkar-O0`, and the *gates* run side by side, and a table says which of them passed. What a gate printed is in `build/verify/GATE.log`.

| Command | What it does |
| :--- | :--- |
| `scripts/verify_all.sh plan seed` | runs only these gates, at the same time. A second call in the same directory is refused until the first one ends |
| `scripts/verify_all.sh --skip nikos` | runs all others |
| `scripts/verify_all.sh --list` | names the gates |
| `python3 tests/cases/run.py --tool gnu thin` | runs the cases with "thin" in their name, with GNU `ar` |
| `python3 tests/cases/run.py -l` | names all cases, with what each says and who does otherwise |

## What the tests need

Linux on x86-64 with the tools of [`tests/tools.toml`](../tests/tools.toml). Ubuntu 26.04 and what's built on it have all but NIKOS in these versions; others won't do, because the answers are those of these versions.

| What | Needed for | Where it's looked for |
| :--- | :--- | :--- |
| LLVM 20.1.8: `llc`, `opt`, `ld.lld`, `llvm-as`, `llvm-ar`, `llvm-ranlib`, `clang` | the compiler, `cases-llvm`, `audit`, `thin`, objects of other systems and with LLVM's own code | `LLVM_BIN`, else `/usr/lib/llvm-20/bin` |
| GNU `ar` and `ranlib` 2.46 with the plugins of GCC and LLVM (`binutils`, `gcc-15`, `llvm-20-linker-tools`) | `cases-gnu`, `self-test`, `zones`, `audit`, `thin` | `PATH` |
| GCC 15.2 | objects with GCC's own code | `PATH` |
| NASM 3.01 | objects of Windows and macOS | `PATH` |
| Python 3.12 or later | all | `PATH` |
| `unshare` with the right to make a user's namespace | `units`, `stopping` and `repeat`, for another user, a file that's mounted, a small disk, and a system without `/proc` | `PATH` |
| CMake, Autotools with libtool, Meson, Cargo | parts of `docs`, which names what it left out | `PATH` |
| `python3-jsonschema` | a part of `plan`, which says so if it's missing | |
| `strace`; `flex`, `bison`, `bc`, `cpio` and `qemu-system-x86_64` | `rung6`; `rung4` | `PATH` |
| Z3 4.16.0 | `proofs` | `Z3`, else `build/venv/bin/z3` (see below) |
| NIKOS 2.5.2 | `nikos` | `NIKOS_BIN`, else `~/.local/nikos/bin` |

Z3 comes with `python3 -m venv build/venv && build/venv/bin/pip install --no-deps --require-hashes -r .github/ci/requirements.txt`.

`NITPICK_REPO=../nitpick` takes the compiler from a clone beside this repository instead of the net. `links` fetches the sister linker [npkld](https://github.com/shaglama/npkld) once, at the commit in `tests/tools.toml`, and builds it in `build/tools`; `python3 tests/links.py --without-npkld` does without.

## The gates

The numbers are those of [the plan](../roadmap/plan/05-MASTER-PARALLEL-EXECUTION-PLAN.md#4-gates).

| Gate | | What it checks |
| :--- | :--- | :--- |
| `seed` | AT-01 | The pinned compiler, LLVM and runtime make a program that works, at `-O0` and at `-O2`. |
| `nikos` | AT-02 | No number within its range makes the arithmetic of the formats overflow, divide by zero, shift too far or break a `requires`: none of the traps that the compiler puts there can be reached. |
| `cases-gnu` | AT-03 | Each case holds for GNU `ar`, or says why it doesn't, and then it mustn't. |
| `cases-llvm` | AT-03 | The same for `llvm-ar`. |
| `self-test` | AT-03 | The cases find six archivers that do something wrong. |
| `plan` | AT-04 | The plan, the cases, the scripts and all documents agree with each other. |
| `docs` | AT-04 | Every example in README.md and `docs/` prints what stands below it, npkar gets installed as the README says and builds a library with make, CMake, Autotools, Meson and Cargo, as far as these are there, and the tables have all options, codes and source files that there are. |
| `cases`, `cases-O0` | AT-10 | npkar does what the cases say, built for use and without optimization. |
| `audit` | AT-11 | `tests/ar_audit.py` reads archives of every kind, and was written from the plan's document alone. It passes those of GNU `ar` and `llvm-ar` and finds 67 planted faults. The cases let it look at each archive that npkar writes. |
| `reports` | AT-19 | `t --json` lists what `ar_audit.py` lists, and `--check` finds faults where that does: in archives of the reference tools, with the audit's planted faults, and in 2,000 numbered archives, most of them damaged. In the libraries of the system it finds none. `python3 tests/reports.py 1 --from N` tries number N again. |
| `symbols` | AT-14 | npkar finds in objects what GNU `ar`, or `llvm-ar` where that can't read them, has in its index, in the same order: some 390 objects that GCC, Clang and NASM make for 20 systems, with and without link-time optimization, and 4,000 random ones. In 1,000 random texts of assembly for twelve targets and in 6,250 random functions that are called in odd ways it finds the names that `llvm-nm` finds. |
| `malformed` | AT-12 | 10,000 damaged inputs do no harm: archives, thin ones too, are listed, printed, extracted, checked and changed without a crash, a hang, or a byte outside the directory. What npkar makes of them, and of damaged objects, is an archive that `ar_audit.py` finds right. `python3 tests/malformed.py 100000` tries more. |
| `diff` | AT-16 | 3,000 random jobs come out the same as with GNU `ar`: one to twelve commands on one directory, with files of odd sizes, dates and names, objects of all kinds that GNU `ar` can read, and any modifiers that go together. After each command both have the same archive, output and files, and both have succeeded or failed. If not, the gate shows the shortest job that shows it. `python3 tests/diff_ar.py 1 --from N -v` shows what job N does. |
| `repeat` | AT-17 | The same command makes the same archive in another directory, for another user, with another umask, environment and limit of memory, from files with other dates, modes and owners, and with npkar built without optimization: 300 of the random jobs of `diff`, each done twice. |
| `stopping` | AT-15 | Whatever stops npkar, the archive is the old one or the new one. `tests/stopping.py` runs it under `ptrace` in twelve scenes, some 4,000 times: it kills it at every system call, lets each call fail with four errors or do half its work, changes the files meanwhile as another program might, and begins another npkar at the same archive. Then 60 files are added by twelve npkars at a time, and at the end come 100 disks that are too small. |
| `zones` | AT-13 | `tv` shows the dates that GNU `ar` shows: in all time zones of the machine, by as many random rules and made-up files, from 1900 to 2400 and around each change of the clocks. Broken files do no harm. |
| `thin` | AT-07 | Archives that npkar makes are GNU `ar`'s, and `ld.lld` links a program from one that runs. |
| `proofs` | AT-08 | What the arithmetic of `src/contracts/ar_spec.npk` and `src/layout/sizes.npk` promises holds for every number there is: Z3 decides it. Then each promise and each step is changed, and the proof has to fail. |
| `planted` | AT-09 | Mistakes that somebody could make in npkar, put into a copy one at a time, are found by the gate that should find them. The gate takes some twenty of the list; `python3 tests/planted.py` takes all. |
| `real` | AT-21 | The libraries below `/usr/lib` and `/usr/local/lib`, 200 MB of them, come out the same as with GNU `ar`: listed, printed, with a new index, taken apart and put together again, and with a member more, another and one less. `python3 tests/real.py --all` takes every one. |
| `links` | AT-18 | GNU `ld`, `ld.lld` and the sister linker npkld make programs with npkar's libraries, and these say what they should: with members for strong, common and weak symbols, libraries that need each other, thin archives, 3,000 members, and GCC's and LLVM's own code. `lld-link`, `ld64.lld` and `wasm-ld` make of npkar's archives what they make of `llvm-ar`'s, and each linker takes the kinds of archives that [FORMATS.md](FORMATS.md#which-linker-takes-which) says. |
| `rung1`, `rung2`, `rung3`, `rung4`, `rung5`, `rung6` | AT-22, AT-23 | [The ladder](#the-ladder): real projects, built with npkar. |
| `speed` | AT-20 | With 10,000 members npkar takes at most twice the time of `llvm-ar`, 100,000 take in proportion, and its memory depends on the number of members and not on their size. It runs when all others are done. [Performance](PERFORMANCE.md) has the results. |
| `units` | AT-06 | The parts of npkar that can be called alone do what Python works out: paths through links, numbers of either byte order, files that are cut short or changed while they're read, output that nobody takes; archives of every kind, thin and damaged ones, with each field of each member; the symbols of random objects; archives of every kind made from lists of members; how a new archive takes the place of an old one. |
| `contracts` | AT-05 | The arithmetic in `src/contracts` holds at its limits. Its constants are those of the system's `ar.h` and `elf.h`, and its messages those of the plan. |

## The cases

A case is a small job whose result is known: 377 cases in `tests/cases/cases_*.py`. They're what npkar has to do, and the record of what the reference tools do. Doc 02 says `case:replaced_member_keeps_its_place` where it relies on one.

Where one of the two tools does something else than the case says, the case names it in `differs`, with a reason. It then **has to** fail with that tool. So a reason can't stay when it no longer holds, and npkar can't be given an expectation that nobody else shares without a word about it.

Two modules help. Neither uses an archiver or a compiler:

- `tests/model.py` writes archives of every kind, from a list of members.
- `tests/objects.py` writes ELF, COFF and Mach-O objects with the symbols that you name.

## Writing a case

```python
@case(differs={"llvm": "keeps the order of the archive"})
def table_of_some_members(t):
    """With names, only these are listed, in the order of the command, and of equal ones the first."""
    t.file("x.a", model.gnu([Member("a", b"1"), Member("b", b"2"), Member("a", b"3"), Member("c", b"4")]))
    t.says("t", "x.a", "a", out="a\n")
    t.says("t", "x.a", "c", "b", out="c\nb\n")
```

`t` is a directory of its own with the tool under test. The first line of the docstring says what's right. A case asks one question; its name says which.

| To do this | write |
| :--- | :--- |
| make files | `t.file("a.txt", "text", mode=0o600, date=OLD)`, `t.files("abc")` |
| make an object | `t.file("o.o", objects.elf("foo", ("local", LOCAL)))`, `t.compiled("gcc", "o.o", "-flto")` |
| run it, and have it succeed without a message | `t.good("rc", "x.a", "a.txt")` |
| compare what it prints | `t.says("t", "x.a", out="a.txt\n")` |
| compare the members | `t.names("x.a", "a.txt")` |
| compare every byte | `t.is_archive("x.a", model.gnu([Member("a.txt", b"text")]))` |
| have it fail, with a message that names something, and for npkar with this code | `t.refused("r", "x.a", "missing", about="missing", code="FILE-001")` |
| see what it does, whatever that is | `ran = t.ar("t", "x.a")`, then `ran.code`, `ran.out`, `ran.err` |

Then run it with both tools. If one of them does otherwise, find out whether the case is wrong before you write `differs`: npkar follows GNU `ar` unless [doc 00 §2](../roadmap/plan/00-ARCHITECTURE-AND-NITPICK-STRESS-MATRIX.md#2-the-rule-for-differences) gives a reason. A difference from GNU `ar` also needs a row in doc 02 §9, and the gate `plan` asks for it.

**Every repair comes with a case that fails without it.** That's how npkar's regression tests grow.

## The ladder

Each rung in [`tests/trophies`](../tests/trophies) builds something real with npkar as the only archiver. In front of `PATH` stand programs called `ar`, `ranlib`, `gcc-ar`, `llvm-ar` and so on, which fail and leave a note.

| Rung | What it builds | What has to come out |
| :---: | :--- | :--- |
| 1 | npkar itself, from archives that it has made | the same program, byte for byte, which makes the same archives |
| 2 | zlib, Lua, LZ4, xxHash, LibTomMath, libpng and SQLite | the libraries that GNU `ar` makes, byte for byte, and each project's own tests pass |
| 3 | nothing: it takes all libraries that Ubuntu installs for C, C++ and LLVM | what `real` asks for, whatever their size. On GitHub those of LLVM are held to 3 MB each |
| 4 | the Linux kernel 6.18, a small configuration for 32 bits, twice | 467 archives, a hundred of them thin, `vmlinux` and the image: all the same as with GNU `ar`. The kernel starts in QEMU |
| 5 | zlib for Windows, macOS and Linux | the archives and the linked programs that come out with `llvm-ar`. The one for Linux runs |
| 6 | zlib and a program, with npkmake, npkcee, npkasm, npkar and npkld | the program runs, and `strace` has seen nobody else but the shell, and LLVM's `opt` and `llc` as npkcee's back end |

The projects are pinned in [`pins.toml`](../tests/trophies/pins.toml), by their commit or the checksum of what's downloaded, and by one over all files that came out of it. They're fetched once into `build/tools/sources`; the kernel takes 1.6 GB there. The sisters are built once into `build/tools`. `python3 tests/trophies/rung2_libraries.py zlib` builds only one project.

## On GitHub

Every pull request goes through the gates on one of GitHub's machines and up the ladder on another, and so does what gets into `main`. [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs `scripts/verify_all.sh` as you do here, on Ubuntu 26.04. [`setup-tools.sh`](../.github/ci/setup-tools.sh) gets the tools, and stops if one doesn't have the version or the checksum that's in `tests/tools.toml` or [`pins.env`](../.github/ci/pins.env).

`nikos` is left out there, because GitHub's machines don't have NIKOS, and `rung4`, because it takes long. Run `nikos` here before you merge a change to the arithmetic, and both at every checkpoint.

## When something fails

- The table names the gate, and the end of what it printed stands below. A case prints all commands that it ran, with their output.
- `python3 tests/units/run.py` prints each job that went wrong, and `--self-test elf` behind it tries the faults planted in files of that name. `scripts/build.sh tests/units/try_io.npk build/try_io` builds one of the drivers, whose head says which jobs it takes.
- `python3 tests/cases/run.py --tool gnu --keep NAME` leaves the directory of the case and prints where it is.
- `NPKAR=PROGRAM python3 tests/cases/run.py` tries any other archiver in npkar's place.
- If a case fails with a reference tool on another machine only, look at the version first, then at the file system and at who runs it: some cases need a user who isn't root.
