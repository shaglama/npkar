# npkar

[![CI](https://github.com/shaglama/npkar/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shaglama/npkar/actions/workflows/ci.yml)

An archiver for static libraries, `ar` and `ranlib` in one program, written in [Nitpick](https://github.com/alternative-intelligence-cp/nitpick). It takes the place of GNU `ar` in builds and makes the same archives, byte for byte.

It's one static file of about half a megabyte, without any library. It was written from public descriptions and from what other archivers do, without a look at their source.

> **Status: 0.1.0.** Everything on this page is there and tested. The libraries of two machines, 2,300 of them, come out the same as with GNU `ar`, and so do zlib, Lua, SQLite, libpng and [others](docs/TESTING.md#the-ladder) and the 467 archives of a small Linux kernel, which boots. npkar is young, and so is the compiler that builds it, which calls itself experimental.

## Quick start

You need Linux on x86-64, Git, and `opt`, `llc`, `llvm-as` and `ld.lld` of LLVM 20.1.8. On Ubuntu 26.04 that's `sudo apt install git llvm-20 lld-20`. The [tests](docs/TESTING.md#what-the-tests-need) want more.

```bash
git clone https://github.com/shaglama/npkar && cd npkar
scripts/build.sh src/npkar.npk      # makes build/npkar
```

The first time, this also fetches the Nitpick compiler into `.nitpick` and builds it. That takes about two minutes and 290 MB. If you'd rather not build it, the [releases](https://github.com/shaglama/npkar/releases) have the program with its checksum. A build of the same version gives the same bytes.

npkar is `ar`, and called by a name with `ranlib` in it, it's `ranlib`. So links in a directory of their own are the installation. Two have the usual names, for builds, and two are for calling it by its own:

```bash
mkdir -p ~/npkar
for name in ar ranlib npkar npkar-ranlib; do ln -sf "$PWD/build/npkar" ~/npkar/$name; done
```

**For what you start in this shell**, if it looks for `ar` in `PATH`:

```bash
export PATH=$HOME/npkar:$PATH
```

Make, Meson and configure scripts do. CMake looks beside the compiler first, so it needs its own two lines below. `ar --version` says which one you have.

**With make**, if the makefile uses the usual variables:

```bash
make AR=$HOME/npkar/ar RANLIB=$HOME/npkar/ranlib
```

**With CMake**, when a build directory is made:

```bash
cmake -B build -DCMAKE_AR=$HOME/npkar/ar -DCMAKE_RANLIB=$HOME/npkar/ranlib
cmake --build build
```

With `CMAKE_INTERPROCEDURAL_OPTIMIZATION` CMake calls another archiver, `gcc-ar` or `llvm-ar`. Give these too then, and the same with `CXX` for C++: `-DCMAKE_C_COMPILER_AR=$HOME/npkar/ar -DCMAKE_C_COMPILER_RANLIB=$HOME/npkar/ranlib`.

**With Autotools:**

```bash
./configure AR=$HOME/npkar/ar RANLIB=$HOME/npkar/ranlib
make
```

**With Meson:**

```bash
AR=$HOME/npkar/ar meson setup build
meson compile -C build
```

**With Cargo**, for crates that compile C:

```bash
AR=$HOME/npkar/ar cargo build
```

npkar needs no plugin for `gcc -flto` and `clang -flto`, and so it takes the place of `gcc-ar` and `llvm-ar` as well.

**By itself**, with `~/npkar` in `PATH`:

```console
$ npkar rcs libwork.a one.o two.o
$ npkar t libwork.a
one.o
two.o
$ npkar --check libwork.a
```

## What it does

- **All that GNU `ar` and `ranlib` 2.46 do**, with the same letters, output and bytes: adding, replacing, deleting, moving, listing, printing and extracting, indexes, thin archives, files of words, and the scripts of `ar -M`. [Operations and options](docs/OPTIONS.md) has examples of everything.
- **It loses nothing.** A library is replaced in one step when the new one is complete. GNU `ar` copies the new one over the old one, and a full disk or Ctrl-C at that moment leaves you with half of it. When `make -j` adds objects to one library side by side, all of them are in it at the end.
- **It says when something is wrong.** GNU `ar` ignores the second half of a damaged archive and succeeds. [Here is every difference](docs/DIFFERENCES.md), each with a test that shows it.
- **Archives for other systems**: those of the BSDs, macOS and Windows as `llvm-ar` writes them, with an index of ELF, COFF and Mach-O objects for any processor, and of GCC's and LLVM's own code for link-time optimization. [Kinds of archives](docs/FORMATS.md) says which linker takes which.
- **It explains.** `t --json` lists members and index for other programs, `--check` finds what's wrong with an archive, and each [message](docs/DIAGNOSTICS.md) has a code.
- **It's quick.** A library of 10,000 objects:

| | npkar | llvm-ar | GNU ar |
| :--- | ---: | ---: | ---: |
| make it, `rc` | 0.21 s, 8 MB | 0.15 s, 79 MB | 17.2 s, 194 MB |
| replace one member, `r` | 0.06 s, 8 MB | 0.07 s, 79 MB | 2.2 s, 151 MB |
| list it, `t` | 0.02 s, 2 MB | 0.03 s, 72 MB | 0.09 s, 88 MB |

[Performance](docs/PERFORMANCE.md) says how that was measured.

## Documentation

| Page | What's in it |
| :--- | :--- |
| [Operations and options](docs/OPTIONS.md) | every letter, option and command of scripts, with examples |
| [Kinds of archives](docs/FORMATS.md) | which there are, which linker takes which, and how to change one into another |
| [Differences](docs/DIFFERENCES.md) | where npkar does something else than GNU `ar` or `llvm-ar`, and what it lacks |
| [Messages and exit codes](docs/DIAGNOSTICS.md) | what each means and what helps, and the JSON report |
| [Performance](docs/PERFORMANCE.md) | time and memory, and where they go |
| [How npkar is built](docs/ARCHITECTURE.md) | for whoever wants to change it |
| [Testing](docs/TESTING.md) | 377 cases, random jobs, damaged input, planted faults, and how to run all of it |
| [What npkar found out](docs/FINDINGS.md) | about Nitpick and the tools around it |
| [The plan](roadmap/plan/README.md) | what npkar does, down to single bytes, and the packages of work |
| [Changes](CHANGELOG.md) | what's in which version |
| [For agents](AGENTS.md) | the rules for whoever works on this, human or not |

## The family

npkar is the fifth of a family: the C compiler [npkcee](https://github.com/shaglama/npkcee), the assembler [npkasm](https://github.com/shaglama/npkasm), the linker [npkld](https://github.com/shaglama/npkld) and the build tool [npkmake](https://github.com/shaglama/npkmake). Together they build C programs without any other tool, and they put the Nitpick compiler to the test.

## License

[Apache License 2.0](LICENSE)
