# `npkar` — Clean-Room Archiver for Static Libraries Written in Nitpick (`Master Blueprint`)

**`npkar`** makes, changes and reads the archives that static libraries are. It is `ar` and `ranlib` in one static program without libc, written **100% in `--extra-picky=no-wildx` Nitpick (`.npk`)**, and the fifth tool of the C suite beside [npkcee](https://github.com/shaglama/npkcee), [npkasm](https://github.com/shaglama/npkasm), [npkld](https://github.com/shaglama/npkld) and [npkmake](https://github.com/shaglama/npkmake).

1. **It takes the place of GNU `ar` and `ranlib` 2.46**: the same command line, the same archives byte for byte, the same standard output, and success or failure in the same cases. A difference stays only for one of the reasons in doc 00 §2, and each has a case that shows it.
2. **It knows the other kinds of archives too**: those of the BSDs, of macOS and of Windows, as `llvm-ar` 20.1.8 writes them, with an index of ELF, COFF and Mach-O objects and of GCC's and LLVM's own code.
3. **It never damages what it works on.** An archive is replaced in one step when the new one is complete. A full disk or a kill leaves the old one, where GNU `ar` leaves half of a new one.
4. **It stays quick with many members.** GNU `ar` 2.46 takes 18.9 seconds to make an archive of 10,000 small objects here, and `llvm-ar` 0.17.

## 1. Blueprint Manifest & Reading Order

| File | Scope & Engineering Purpose |
| :--- | :--- |
| [`00-ARCHITECTURE-AND-NITPICK-STRESS-MATRIX.md`](./00-ARCHITECTURE-AND-NITPICK-STRESS-MATRIX.md) | What the program is for, the rule for differences, the pipeline, the **8 ports**, memory, exit codes, what this asks of Nitpick, known traps. |
| [`01-ARCHIVE-FORMATS-SPEC.md`](./01-ARCHIVE-FORMATS-SPEC.md) | Every kind of archive, down to single bytes, and how damaged ones are read. |
| [`02-COMMAND-LINE-AND-OPERATIONS-SPEC.md`](./02-COMMAND-LINE-AND-OPERATIONS-SPEC.md) | The command line, each operation with its modifiers and output, how a file is written, scripts, `ranlib`, messages, **the list of differences**. |
| [`03-OBJECT-SYMBOLS-AND-INDEX-SPEC.md`](./03-OBJECT-SYMBOLS-AND-INDEX-SPEC.md) | Which symbols of which kinds of objects are in an index, and in what order. |
| [`04-VERIFICATION-ORACLES-AND-TARGET-LADDER.md`](./04-VERIFICATION-ORACLES-AND-TARGET-LADDER.md) | The cases, the separate reader, random and damaged inputs, kills and full disks, proofs, planted faults, and the **6-rung ladder**. |
| [`05-MASTER-PARALLEL-EXECUTION-PLAN.md`](./05-MASTER-PARALLEL-EXECUTION-PLAN.md) | Stages, **36 work packages**, 23 gates, **8 checkpoints** to merge at, and the routine for each package. **Whoever builds starts here.** |
| [`06-WORK-PACKAGE-CARDS.md`](./06-WORK-PACKAGE-CARDS.md) | One card for each package: what to read, the steps, the tests, and when it's done. |
| [`npkar-contracts.schema.json`](./npkar-contracts.schema.json) | JSON Schema (2020-12) with three entry points: `DiagnosticReportV1`, `ArchiveListingV1` and `WorkspaceConfigV1`. |
| [`npkar-workspace.toml`](./npkar-workspace.toml) | An example of a `WorkspaceConfigV1`. Nothing reads it; the versions that count are in `tests/tools.toml`. |

## 2. Status

The program was built by this plan, package by package, and whatever changes in it changes here too. Doc 05 §2 has the state of each checkpoint and §3 that of each package; what a package found out stands on its card in doc 06, under *As built*.

What these documents say of GNU `ar` and `llvm-ar` was tried, not remembered. `tests/cases` has it as small jobs with a known result, and CI runs them with both tools on every change. A text such as `case:replaced_member_keeps_its_place` names the job that shows what is said there. What no small job can show, such as times and archives of more than 4 GB, is in [research/](../../research/2026-12-30-reference-tools.md). What nobody has tried yet is listed in doc 05 §7.

## 3. Clean room

`npkar` is written from public descriptions, and from what the reference programs do when they're run. Nobody who works on it reads the source of binutils, LLVM or another archiver, and no agent that does so may write for it. Code of the four sister projects may be taken: they have the same author and licence. A file that comes from one says from which commit.

The descriptions: `ar(5)` of FreeBSD and `ar.h` of glibc for the formats, the System V ABI and `elf.h`, Microsoft's *PE Format*, Apple's `<mach-o/loader.h>`, `<mach-o/nlist.h>` and `<mach-o/ranlib.h>`, GCC's [plugin interface](https://gcc.gnu.org/wiki/whopr/driver), LLVM's *Bitcode File Format*, the manuals `ar(1)` and `ranlib(1)`, and POSIX.1-2024 on `ar`.
