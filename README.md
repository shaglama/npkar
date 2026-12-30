# npkar

[![CI](https://github.com/shaglama/npkar/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shaglama/npkar/actions/workflows/ci.yml)

An archiver for static libraries, `ar` and `ranlib` in one program, written in [Nitpick](https://github.com/alternative-intelligence-cp/nitpick).

> **Not ready for use.** npkar does the work of `ar` and `ranlib` on the usual archives: it makes them, adds, replaces, deletes and moves members, lists, prints and extracts, all as GNU `ar` does and with the same bytes. It makes thin ones as well, which only name their members, and with `--format` those of the BSDs, macOS and Windows, and it does the scripts of `ar -M`. It lists archives as JSON and finds faults in them. [The plan](roadmap/plan/05-MASTER-PARALLEL-EXECUTION-PLAN.md#2-checkpoints) says what's missing: above all, tests in large builds.

## What it's going to be

- **A stand-in for GNU `ar` and `ranlib` 2.46**: the same command line, the same output, and the same archives, byte for byte.
- **Safe**: a library is replaced in one step when the new one is complete, unless it has a second name or an owner that can't be kept. GNU `ar` empties the old one first, and a full disk or Ctrl-C leaves you with half of it. When `make -j` adds objects to one library side by side, npkar loses none of them.
- **Quick with many members**: a library of 10,000 objects takes a quarter of a second, as with `llvm-ar`, and GNU `ar` takes 40 seconds. [Performance](docs/PERFORMANCE.md) has the numbers.
- **At home with other systems**: archives of the BSDs, macOS and Windows as `llvm-ar` writes them, with an index of ELF, COFF and Mach-O objects and of GCC's and LLVM's own code for link-time optimization.
- **Good at explaining**: `t --json` lists members and index for other programs, `--check` finds what's wrong with an archive, and each message has a code.
- **One static file** without any library, written from public descriptions and from what other archivers do, without a look at their source.

It's the fifth of a family: the C compiler [npkcee](https://github.com/shaglama/npkcee), the assembler [npkasm](https://github.com/shaglama/npkasm), the linker [npkld](https://github.com/shaglama/npkld) and the build tool [npkmake](https://github.com/shaglama/npkmake). Together they build C programs without any other tool, and they put the Nitpick compiler to the test.

## What's here now

| | |
| :--- | :--- |
| [The plan](roadmap/plan/README.md) | what npkar does, down to single bytes, and 36 packages of work with 8 checkpoints |
| [The cases](docs/TESTING.md#the-cases) | 329 cases: small jobs with a known result, tried with GNU `ar` and `llvm-ar`. They found 100 places where npkar will differ from GNU `ar`, each [with its reason](roadmap/plan/02-COMMAND-LINE-AND-OPERATIONS-SPEC.md#9-where-npkar-differs-from-gnu-ar-246) |
| [The program](src/npkar.npk) | the command line, readers for all kinds of archives and objects, listing, extracting, and changing archives, in `src/` |
| [Performance](docs/PERFORMANCE.md) | time and memory, beside GNU `ar` and `llvm-ar` |
| [Testing](docs/TESTING.md) | how to run all of it, and how to write a case |
| [For agents](AGENTS.md) | the rules for whoever works on this, human or not |

## Try it

You need Linux on x86-64 with the tools of Ubuntu 26.04: LLVM 20.1.8, binutils 2.46, GCC 15.2, NASM 3.01, Python 3 and git.

```bash
scripts/build.sh src/npkar.npk          # makes build/npkar
build/npkar rc libwork.a one.o two.o
build/npkar t libwork.a

scripts/verify_all.sh --skip nikos      # all tests but one
```

The first build also builds the pinned Nitpick compiler, which takes a minute and a half. [What the tests need](docs/TESTING.md#what-the-tests-need) has the details.

## License

[Apache License 2.0](LICENSE)
