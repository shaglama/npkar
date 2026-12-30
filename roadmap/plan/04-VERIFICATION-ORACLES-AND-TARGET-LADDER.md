# 04 — How `npkar` Is Checked, & the Target Ladder

[docs/TESTING.md](../../docs/TESTING.md) says how to run the tests and how to write one. This document says what they have to show. `AT-01` to `AT-22` are the gates of doc 05 §4.

## 1. Principles

- **The answer comes from somewhere else.** From a reference tool, from a second program that shares no code with `npkar`, or from thinking, written down before the program runs. What `npkar` printed once is never an expected result.
- **Tests come before code.** The cases were there first. A package begins by making its tests fail and ends when they pass.
- **Every fault that's found stays found.** A repair comes with a case that fails without it (doc 05 §5.3). Random tests are numbered, so a number that failed becomes a case.
- **Each test is tested.** A gate counts only after it has been red for a planted fault (§8).
- **Missing isn't passed.** Without its tool a gate fails; one that's left out is named in the last line.
- **Pinned.** `tests/tools.toml` names every tool with its version. Another version is refused, not tried.

## 2. The cases (`tests/cases`, `AT-03`, `AT-10`)

Small jobs, each for one question, with an answer that's known. They run with four programs: `npkar` built at `-O2` and at `-O0`, GNU `ar` and `llvm-ar`. If a reference does something else, the case says so in `differs`, with a reason, and it **has to** fail there. So no case can expect what only `npkar` does without anybody noticing, and no reason stays when it has gone.

`tests/model.py` makes the expected archives and `tests/objects.py` the objects. Neither uses a compiler or an archiver. `tests/cases/self_test.py` puts faulty archivers in `npkar`'s place, and the cases have to notice each.

## 3. The separate reader (`tests/ar_audit.py`, `AT-11`)

A Python program that reads any kind of archive by doc 01 and writes an `ArchiveListingV1`. It shares nothing with `tests/model.py` but the document.

| Check | What must hold |
| :--- | :--- |
| `Headers` | each begins where the last one ended, with its padding; every field has its form; nothing behind the last |
| `Names` | every name is found, no row of the table is unused, and none is there that its kind doesn't have |
| `Index` | each place in it is that of a header; the names of each member are what `llvm-nm` finds in it, in the order of doc 03; the second index of Windows is sorted and agrees with the first |
| `Contents` | those of the files that went in, byte for byte |
| `Kind` | alignment and padding by the rules of the kind |

It looks at every archive that a case, a random test or a rung makes. It's tested itself: it passes archives of both reference tools in all kinds, and finds each planted fault with the check that's named for it.

**What `npkar` says about an archive** (`tests/reports.py`, `AT-19`) is held against the audit in turn. `t --json` has to be the listing of the audit, and fit the schema. `--check` has to find something where the audit does, and nothing where it doesn't: in archives of both reference tools, in those with the audit's planted faults, and in 2,000 numbered ones, most of them damaged. The audit takes nothing but what a reference tool writes, so it alone finds some things, and `--check` alone looks at the files of thin archives. Both lists stand at the head of `tests/reports.py`, each with its reason. In the libraries of the system, `--check` finds nothing but that one has no index.

## 4. Random jobs (`tests/diff_ar.py`, `AT-16`)

Numbered sequences of 1 to 12 commands on one directory: files of random sizes (0, 1, odd, even), dates and names (1, 15, 16, 200 bytes, equal ones), objects of all formats, any operation with any modifiers that go together, scripts, thin and ordinary archives. After each command, `npkar` and GNU `ar` must have the same archive, the same standard output, the same files, and both succeed or both fail. For the other kinds `llvm-ar` takes GNU `ar`'s place.

What doc 02 §9 lists isn't generated: the cases have it. In CI 3,000 jobs run, and before a checkpoint 50,000. A job that comes out otherwise is made shorter, by leaving out commands, names and letters as long as it still does, before it's shown.

## 5. Damaged input (`tests/malformed.py`, `AT-12`)

100,000 numbered inputs, 10,000 in CI: good archives of every kind, objects of every format, scripts and files of words, damaged by changed, missing, doubled and swapped bytes, by fields at their limits, and by lengths that point back. Each is listed, printed, extracted, checked, indexed and changed.

| What `npkar` does | Verdict |
| :--- | :--- |
| exit 0 | what it wrote passes the audit |
| exit 1 or 2 | there's a message with a code, and no file is changed or new |
| exit 3, a signal, more than 2 seconds or 256 MiB, a file outside the directory | failure |

## 6. Stops and full disks (`tests/stopping.py`, `AT-15`)

- **Killed anywhere.** `ptrace` stops `npkar` at each system call of an `r`, `d`, `s` and `x`, before and after, and kills it. The archive must be the old one or the new one, whole. Beside it there may be one `.npkar-PID-N`, and only where doc 02 §6 step 7 says so. Where step 6 fills the old file, that copy must be there and whole from before the old one is emptied.
- **Every reason to fill the old file**: a second name, an attribute or an owner that can't be kept, a file that's mounted by itself.
- **Many at once**: 60 files, added by 12 `npkar`s at a time to one archive. All succeed, and all are in it.
- **A full disk** at every 4 KiB: a small file system in a user's namespace. The old archive stays, the exit code is 2, nothing is left behind.
- **Failing calls.** Each call fails once with each error that it can have (`EIO`, `ENOSPC`, `EINTR`, `EACCES`, short reads and writes).
- **A file that changes** between the two reads of doc 00 §5, or is cut short while it's copied.

## 7. Real work

**Real archives** (`tests/real.py`, `AT-21`). Every `*.a` of the machine, among them `libc.a` with some 2,000 members and `libstdc++.a`: it's listed and printed as by GNU `ar`, its index is made anew to the same bytes, it's taken apart to the same files and put together from them to the same archive, and a file more, another member and one less make the same. As a gate it takes 200 MB of them, the small ones first, and at a checkpoint all.

**Links** (`tests/links.py`, `AT-18`). Programs whose parts come from archives that `npkar` made, linked with GNU `ld`, `ld.lld` and `npkld`: members taken for a strong, a common and a weak symbol, libraries that need each other, thin archives from other directories, GCC's and LLVM's own code. `lld-link` and `ld64.lld` take the kinds of Windows and macOS; the Windows program runs under Wine if it's there.

**Zones** (`tests/zones.py`, `AT-13`). `tv` against GNU `ar` for all zones of `/usr/share/zoneinfo`, as many rules and made-up files, and dates at each change of the clock from 1900 to 2400.

**Symbols** (`tests/symbols.py`, `AT-14`). For some 390 objects of GCC, Clang and NASM in all formats, and 4,000 random ones of `tests/objects.py`, npkar finds the names that GNU `ar`, or `llvm-ar` where that can't read them, has in its index.

**The same bytes** (`tests/repeat.py`, `AT-17`). The same command in another directory, with another environment, umask and user, and with files of other dates and modes, gives the same archive. `-O0` and `-O2` give the same too.

**Speed and memory** (`tests/speed.py`, `AT-20`). 10,000 objects of 1 KB: `rc`, `r` of all and `x` in at most twice the time of `llvm-ar`; `t` in 50 ms; `r` of one, `d` of one, `s`, `t --json` and `--check` in 0.2 s. At most 48 MiB for these, and at most 16 MiB for one member of 2 GB. 100,000 members take at most 12 times as long as 10,000. What counts is the time of the processor in the program and in the kernel for it, the least of three rounds. On GitHub three times as much is allowed.

## 8. Proofs and planted faults

**Proofs.** `AT-02`: NIKOS shows that no number within its range reaches one of the traps in the arithmetic of `ar_spec`: for an overflow, a shift too far, a division by zero, or a `requires` that doesn't hold. It has to be asked for the traps. Since the compiler guards every such place itself, a program that overflows just stops, and for NIKOS that's no fault. `AT-08`: Z3 decides the contracts there for every input: how many digits a number has, decimal and octal; that a number which fits is read as it was written; `padded_len` is even and at most one more; places never go down; one round is enough after the index has become wide (doc 01 §3). Each contract is then changed, one at a time, and the proof has to fail.

**Planted faults** (`tests/planted.py`, `AT-09`). A list of small changes to the source, each with the gate that finds it. Every package adds at least five for what it wrote. All are tried before a checkpoint, on one's own machine.

**In CI** each gate is red once when it's added: a branch with a planted fault for each, as a draft that's closed afterwards (doc 05 §5.4).

## 9. The ladder (`AT-22`, `AT-23`)

Each rung uses `npkar` alone. A directory in front of `PATH` has programs `ar`, `ranlib`, `llvm-ar`, `llvm-ranlib`, `gcc-ar` and `gcc-ranlib` that fail and leave a note when they're called.

| Rung | Target | Passes when |
| :---: | :--- | :--- |
| **1** | Nitpick's own objects | `npkrt.o` and a program's object go into an archive, a linker takes them from there, and the program runs. `npkar` itself, linked this way, makes the same archive again, and is the same program byte for byte |
| **2** | Real C libraries | zlib, Lua, LZ4, xxHash and LibTomMath at the commits that `npkmake` pins, libpng and SQLite, built with `AR=npkar` by GNU Make: their libraries are those of GNU `ar`, and their own tests pass |
| **3** | The archives of the system | `AT-21` over everything that Ubuntu's `libc6-dev`, `libstdc++-15-dev` and LLVM install |
| **4** | The Linux kernel's way | a small configuration of a pinned kernel, for 32 bits, builds with `AR=npkar`: all its archives, `vmlinux` and the image are those that come out with GNU `ar`, and it boots in QEMU |
| **5** | Other systems | zlib, compiled by Clang for Windows, links with `lld-link`, and for macOS with `ld64.lld`. Both have the bytes of `llvm-ar`'s |
| **6** | The whole suite | `npkmake` builds a C library with `npkcee` and an assembly part with `npkasm`, `npkar` archives them, `npkld` links a program with it, and the program runs. Beside these there's the shell for the recipes, and LLVM's `opt` and `llc`, which make machine code of what `npkcee` has compiled. No other compiler, assembler, archiver, linker or make is started |
