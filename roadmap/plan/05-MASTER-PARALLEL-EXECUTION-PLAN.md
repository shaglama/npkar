# 05 — `npkar` Work Plan (36 Work Packages, 7 Stages, 23 Gates, 8 Checkpoints)

> **Whoever builds starts here.** Find the first package in §3 whose state is `open` and whose *After* column is all `done`, read its card in [doc 06](./06-WORK-PACKAGE-CARDS.md), and follow §5. One package is one branch, one pull request and one merge.

## 1. Stages

- **Stage 0 (`WP-00`)**: the plan, the pinned tools, CI, and the cases with what the reference tools do. All of it is there before any program is.
- **Stage 1 (`WP-01`..`WP-04`)**: contracts, reading files, and **the thin path**: `src/npkar.npk` makes an archive of ELF objects and text with short names, with an index, and lists and prints it. A linker takes a member from it. Proofs and planted faults begin.
- **Stage 2 (`WP-05`..`WP-10`)**: the whole command line, reading every kind of archive, listing, printing, extracting; the separate reader and damaged archives.
- **Stage 3 (`WP-11`..`WP-16`)**: the symbols of every kind of object.
- **Stage 4 (`WP-17`..`WP-23`)**: writing and changing the usual kind, safely; `ranlib`; stops, full disks and random jobs. From here on `npkar` can stand in for `ar` in ordinary builds.
- **Stage 5 (`WP-24`..`WP-28`)**: thin archives, the other kinds, and scripts. All cases pass.
- **Stage 6 (`WP-29`..`WP-32`)**: the list as JSON, `--check`, speed, real archives and links, and the user's documents.
- **Stage 7 (`WP-33`..`WP-35`)**: the ladder, and version 0.1.0.

## 2. Checkpoints

A checkpoint is where work can stop for any length of time: `main` has everything, CI is green on it, the documents describe what there is, and the next one to work needs nothing but this repository. §5.5 says what's done at each.

| | After | What there is then | State |
| :---: | :--- | :--- | :---: |
| **CP-0** | `WP-00` | the plan, CI, 329 cases that hold for both reference tools | `done` |
| **CP-1** | `WP-04` | the thin path: a first archive, the same as GNU `ar`'s, that links | `done` |
| **CP-2** | `WP-10` | every archive can be read, listed, printed and extracted | `done` |
| **CP-3** | `WP-16` | the symbols of every kind of object | `done` |
| **CP-4** | `WP-23` | `npkar` replaces `ar` and `ranlib` in ordinary builds; tag `v0.0.4` | `done` |
| **CP-5** | `WP-28` | every case passes; tag `v0.0.5` | `done` |
| **CP-6** | `WP-32` | measured, tried on real archives, and documented | `open` |
| **CP-7** | `WP-35` | the ladder; version 0.1.0 | `open` |

## 3. Work packages

Each file belongs to one package. Another package may change it as far as its own card needs, but not its port. State is `open` or `done`, and changes in the pull request of the package itself. *After* names the packages that have to be `done` before.

| WP | Stage | State | Owned Paths | Ports (`Consumed -> Provided`) | After | Gates |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| `WP-00` | 0 | `done` | `scripts/pins.sh`, `scripts/toolchain.sh`, `scripts/build.sh`, `scripts/verify_all.sh`, `tests/tools.toml`, `tests/seed/`, `tests/at01_seed.sh`, `tests/at02_nikos.py`, `tests/cases/`, `tests/model.py`, `tests/objects.py`, `tests/check_plan.py`, `docs/TESTING.md`, `.github/` | `NONE -> NONE` | none | `AT-01`, `AT-02`, `AT-03`, `AT-04` |
| `WP-01` | 1 | `done` | `src/contracts/handles.npk`, `src/contracts/ar_spec.npk`, `src/contracts/formats.npk`, `src/contracts/diag_catalog.npk`, `src/contracts/session.npk`, `src/contracts/rows.npk`, `tests/contracts/` | `NONE -> PORT-01, PORT-02` | `WP-00` | `AT-01`, `AT-02`, `AT-05` |
| `WP-02` | 1 | `done` | `src/io/region.npk`, `src/io/calls.npk`, `src/io/source.npk`, `src/io/bytes.npk`, `src/io/names.npk`, `src/io/text.npk`, `src/io/paths.npk`, `tests/units/` | `PORT-01, PORT-02 -> PORT-03` | `WP-01` | `AT-06` |
| `WP-03` | 1 | `done` | `src/npkar.npk`, `tests/thin/` | `PORT-01, PORT-02, PORT-03 -> NONE` | `WP-02` | `AT-07`, `AT-10` |
| `WP-04` | 1 | `done` | `tests/proofs/`, `tests/planted.py`, `docs/FINDINGS.md` | `PORT-01 -> NONE` | `WP-03` | `AT-08`, `AT-09` |
| `WP-05` | 2 | `done` | `src/io/json.npk`, `src/driver/cli.npk`, `src/driver/words_file.npk`, `src/driver/usage.npk`, `src/driver/messages.npk` | `PORT-02, PORT-03 -> NONE` | `WP-03` | `AT-10` |
| `WP-06` | 2 | `done` | `src/read/archive.npk`, `src/read/found.npk`, `src/read/head.npk`, `src/read/number.npk`, `src/read/kind.npk`, `src/read/names_gnu.npk`, `src/read/names_bsd.npk`, `src/read/thin.npk` | `PORT-01, PORT-02, PORT-03 -> PORT-04` | `WP-05` | `AT-10` |
| `WP-07` | 2 | `done` | `src/list/table.npk`, `src/list/contents.npk`, `src/edit/select.npk`, `src/edit/by_name.npk` | `PORT-04 -> NONE` | `WP-06` | `AT-10` |
| `WP-08` | 2 | `done` | `src/list/clock.npk`, `src/io/environment.npk`, `tests/zones.py` | `PORT-03 -> NONE` | `WP-07` | `AT-10`, `AT-13` |
| `WP-09` | 2 | `done` | `src/list/extract.npk`, `src/emit/copy.npk` | `PORT-04 -> NONE` | `WP-07` | `AT-10` |
| `WP-10` | 2 | `done` | `tests/ar_audit.py`, `tests/malformed.py` | `PORT-04 -> NONE` | `WP-09` | `AT-11`, `AT-12` |
| `WP-11` | 3 | `done` | `src/objects/symbols_of.npk`, `src/objects/elf.npk`, `tests/drive/` | `PORT-01, PORT-03 -> PORT-05` | `WP-03` | `AT-06` |
| `WP-12` | 3 | `done` | `src/objects/coff.npk` | `PORT-03, PORT-05 -> NONE` | `WP-11` | `AT-06` |
| `WP-13` | 3 | `done` | `src/objects/macho.npk` | `PORT-03, PORT-05 -> NONE` | `WP-11` | `AT-06` |
| `WP-14` | 3 | `done` | `src/objects/gcc.npk` | `PORT-03, PORT-05 -> NONE` | `WP-11` | `AT-06` |
| `WP-15` | 3 | `done` | `src/objects/bit_stream.npk`, `src/objects/bitcode.npk`, `src/objects/assembly.npk` | `PORT-03, PORT-05 -> NONE` | `WP-11` | `AT-06` |
| `WP-16` | 3 | `done` | `tests/symbols.py` | `PORT-05 -> NONE` | `WP-10`, `WP-12`, `WP-13`, `WP-14`, `WP-15` | `AT-12`, `AT-14` |
| `WP-17` | 4 | `done` | `src/layout/traits.npk`, `src/layout/sizes.npk`, `src/layout/name_places.npk`, `src/layout/index.npk`, `src/layout/places.npk` | `PORT-01, PORT-04, PORT-05 -> PORT-07` | `WP-10`, `WP-16` | `AT-06`, `AT-08` |
| `WP-18` | 4 | `done` | `src/emit/header.npk`, `src/emit/writer.npk`, `src/emit/commit.npk` | `PORT-03, PORT-07 -> PORT-08` | `WP-17` | `AT-06`, `AT-10` |
| `WP-19` | 4 | `done` | `src/edit/plan.npk`, `src/edit/add.npk`, `src/edit/change.npk` | `PORT-04, PORT-07, PORT-08 -> PORT-06` | `WP-18` | `AT-10` |
| `WP-20` | 4 | `done` | `src/edit/remove.npk`, `src/edit/moving.npk` | `PORT-06 -> NONE` | `WP-19` | `AT-10` |
| `WP-21` | 4 | `done` | `src/driver/ranlib.npk`, `src/edit/reindex.npk` | `PORT-06, PORT-08 -> NONE` | `WP-20` | `AT-10` |
| `WP-22` | 4 | `done` | `tests/stopping.py` | `PORT-08 -> NONE` | `WP-21` | `AT-15` |
| `WP-23` | 4 | `done` | `tests/diff_ar.py`, `tests/repeat.py` | `PORT-06 -> NONE` | `WP-22` | `AT-16`, `AT-17` |
| `WP-24` | 5 | `done` | `src/layout/thin_names.npk` | `PORT-06, PORT-07 -> NONE` | `WP-23` | `AT-10`, `AT-16` |
| `WP-25` | 5 | `done` | `src/edit/kinds.npk` | `PORT-07 -> NONE` | `WP-23` | `AT-10`, `AT-16` |
| `WP-26` | 5 | `done` | `src/layout/second_index.npk` | `PORT-07 -> NONE` | `WP-23` | `AT-10`, `AT-16` |
| `WP-27` | 5 | `done` | `src/edit/libraries.npk` | `PORT-06 -> NONE` | `WP-24`, `WP-25`, `WP-26` | `AT-10`, `AT-16` |
| `WP-28` | 5 | `done` | `src/driver/script.npk`, `src/driver/script_words.npk` | `PORT-06, PORT-08 -> NONE` | `WP-27` | `AT-10`, `AT-12`, `AT-16` |
| `WP-29` | 6 | `done` | `src/list/listing.npk`, `src/check/check.npk`, `src/check/check_index.npk`, `src/read/symbols_listed.npk`, `tests/reports.py` | `PORT-04, PORT-05 -> NONE` | `WP-28` | `AT-10`, `AT-12`, `AT-19` |
| `WP-30` | 6 | `done` | `tests/speed.py`, `docs/PERFORMANCE.md` | `PORT-08 -> NONE` | `WP-28` | `AT-20` |
| `WP-31` | 6 | `done` | `tests/real.py`, `tests/links.py` | `PORT-08 -> NONE` | `WP-29` | `AT-18`, `AT-21` |
| `WP-32` | 6 | `done` | `docs/OPTIONS.md`, `docs/DIFFERENCES.md`, `docs/DIAGNOSTICS.md`, `docs/FORMATS.md`, `docs/ARCHITECTURE.md`, `tests/check_docs.py` | `NONE -> NONE` | `WP-30`, `WP-31` | `AT-04` |
| `WP-33` | 7 | `done` | `tests/trophies/tools.py`, `tests/trophies/rung1_itself.py`, `tests/trophies/rung2_libraries.py`, `tests/trophies/rung3_system.py`, `tests/trophies/pins.toml` | `NONE -> NONE` | `WP-32` | `AT-22` |
| `WP-34` | 7 | `open` | `tests/trophies/rung4_kernel.py`, `tests/trophies/rung5_other_systems.py`, `tests/trophies/rung6_suite.py` | `NONE -> NONE` | `WP-33` | `AT-23` |
| `WP-35` | 7 | `open` | `CHANGELOG.md` | `NONE -> NONE` | `WP-34` | all |

**What can go side by side.** After CP-1: Stage 2 (`WP-05`..`WP-10`) and Stage 3 (`WP-11`..`WP-15`). Both add lines to `src/npkar.npk`, `scripts/verify_all.sh`, `tests/planted.py` and the tables here, and share no other file; who merges second brings these together. In Stage 3, `WP-12` to `WP-15` are independent of each other. In Stage 5, `WP-24`, `WP-25` and `WP-26` are. All else is a chain. Who works alone goes by the numbers.

## 4. Gates

*Name* is what `scripts/verify_all.sh` calls it. *From* is the package that adds it.

| Gate | Name | From | Passes when | Where the answer comes from |
| :--- | :--- | :---: | :--- | :--- |
| `AT-01` | `seed` | `WP-00` | the seed, built at `-O0` and `-O2` with the pinned tools, prints its line and exits 0 | the text in the fixture |
| `AT-02` | `nikos` | `WP-00` | NIKOS shows that no number stops the arithmetic of the formats, and finds eight planted faults. Not in CI | its own reasoning |
| `AT-03` | `cases-gnu`, `cases-llvm`, `self-test` | `WP-00` | each case holds for the reference tools, but where it says otherwise; the cases find six faulty archivers | GNU `ar`, `llvm-ar`, thinking |
| `AT-04` | `plan`, `docs` | `WP-00`, `WP-32` | documents, cases and scripts agree: packages, paths, ports, gates, cards, differences, links. `docs`: every example of the documents for users prints what it says, the quick start works, and they have all options, codes and source files | each other |
| `AT-05` | `contracts` | `WP-01` | the constants are those of the system's `ar.h` and `elf.h`; every row and enum is as the plan says | the headers |
| `AT-06` | `units` | `WP-02` | the parts of the program that can be called alone do what their tables say, at `-O0` and `-O2` | by hand |
| `AT-07` | `thin` | `WP-03` | the archive of doc 01 §2's example, and one of a C program's parts, are those of GNU `ar`; `ld.lld` links from it, and the program exits 7 | GNU `ar`; by hand |
| `AT-08` | `proofs` | `WP-04` | Z3 decides the contracts of doc 04 §8, and each changed one fails | Z3 |
| `AT-09` | `planted` | `WP-04` | a gate finds each planted fault. The gate takes some twenty of them, `tests/planted.py` alone all | the list |
| `AT-10` | `cases`, `cases-O0` | `WP-03` | the cases hold for `npkar` | doc 04 §2 |
| `AT-11` | `audit` | `WP-10` | doc 04 §3, with 67 planted faults | doc 01 |
| `AT-12` | `malformed` | `WP-10` | doc 04 §5 | the rules there |
| `AT-13` | `zones` | `WP-08` | doc 04 §7 | GNU `ar` |
| `AT-14` | `symbols` | `WP-16` | doc 04 §7 | `nm`, `llvm-nm` |
| `AT-15` | `stopping` | `WP-22` | doc 04 §6 | the old and the new archive |
| `AT-16` | `diff` | `WP-23` | doc 04 §4 | GNU `ar`, `llvm-ar` |
| `AT-17` | `repeat` | `WP-23` | doc 04 §7 | itself |
| `AT-18` | `links` | `WP-31` | doc 04 §7 | the programs' output |
| `AT-19` | `reports` | `WP-29` | doc 04 §3: the JSON fits the schema and says what `tests/ar_audit.py` says; `--check` finds what the audit finds, and nothing in the libraries of the system | the audit |
| `AT-20` | `speed` | `WP-30` | doc 04 §7. Alone, so that nothing disturbs the clock | the limits there |
| `AT-21` | `real` | `WP-31` | doc 04 §7 | GNU `ar` |
| `AT-22` | `rung1`, `rung2`, `rung3` | `WP-33` | doc 04 §9. In CI, in a job of their own | GNU `ar`, `nm`, the projects' own tests |
| `AT-23` | `rung4`, `rung5`, `rung6` | `WP-34` | doc 04 §9. Rung 4 not in CI | GNU `ar`, `llvm-ar`, the programs that come out |

## 5. The routine

### 5.1 Begin

1. `git switch main && git pull`, then `scripts/verify_all.sh --quick`. It has to be green before anything is changed. If it isn't, that's the first thing to repair.
2. Pick the package (top of this page) and read its card, then all that the card says to read.
3. `git switch -c wp-NN-words`, with the number and two or three words.

### 5.2 Build

1. **Tests first.** Write or name the tests of the card, and see each fail for the reason that you expect.
2. Write the smallest thing that makes them pass, then the next. Commit when a step of the card works. The subject says what's different for a user or a reader, not which file.
3. Follow the rules of [AGENTS.md](../../AGENTS.md) for the language.
4. While working: the one gate, or `python3 tests/cases/run.py WORD`. Before each push: `scripts/verify_all.sh --quick`.

### 5.3 Repair

A fault that turns up, wherever it comes from, gets a **case that fails** before it gets a repair. The case goes to `tests/cases` if a user could see it, else to the gate that should have found it. The message of the commit names the case. If the fault is in a package that's `done`, it gets a pull request of its own, before the package at hand goes on.

A fault of the compiler goes to `docs/FINDINGS.md` with the smallest program that shows it. Work around it, with a comment that names the entry.

### 5.4 End

A package is done when all of these hold. Copy the list into the pull request and tick it.

- [ ] Every *Done when* of the card holds.
- [ ] `scripts/verify_all.sh` is green here, with `nikos`; what was left out is named.
- [ ] A new gate is in `scripts/verify_all.sh`, in §4, in docs/TESTING.md, and in the workflow unless it can't run there. It has been red on GitHub for a planted fault, on a draft that's closed, and the pull request links that run.
- [ ] At least five planted faults for new code are in `tests/planted.py`, and each is found. (From `WP-04`.)
- [ ] The documents say what is, not what was: the specification if a byte or a rule is other than planned, README.md, docs/.
- [ ] The state in §3 is `done`, and what the next one should know is on the card under *As built*.

Then: push, open the pull request, wait for CI. **Merge only when it's green**, with a merge commit, and delete the branch. After the merge, see CI green on `main` too.

### 5.5 At a checkpoint

In the pull request of its last package, or in one of its own right after it:

1. All of `scripts/verify_all.sh`, and `python3 tests/planted.py` for all faults.
2. At CP-2, CP-4, CP-6 and CP-7, let somebody read who hasn't built it, such as a fresh agent with nothing but this repository and the tools: where do program, cases, README.md, docs/ and plan disagree, and what does GNU `ar` do that none of them says? Try each finding before you believe it, make a case of it, and repair it.
3. Set the state in §2 to `done`.
4. After the merge: set the description and topics of the repository to what's true then (§6), and set the tag if §2 names one.
5. Stop, and tell the owner what there is, what was left out and what comes next. Go on when they say so.

### 5.6 When to stop and ask

Ask the owner before you: add a difference to doc 02 §9 under the letters A to D when it isn't clear that one fits; change a port that's `done`; change the expected result of a case other than to what a reference tool does; change a pin; leave out a gate; or make anything public beyond this repository's branches, pull requests, tags, description and topics. **The other repositories are only read.** What they should change is written down in §8.

## 6. Description and topics on GitHub

They say what there is, not what's planned.

| From | Description | Topics |
| :---: | :--- | :--- |
| CP-0 | Archiver (ar and ranlib) for static libraries, in Nitpick. In development: the plan, the tests and CI are there, the program isn't yet. | `ar`, `ranlib`, `archiver`, `static-library`, `binutils`, `nitpick`, `linux`, `x86-64` |
| CP-1 | Archiver (ar and ranlib) for static libraries, in Nitpick. In development: makes, lists and prints new archives, byte for byte GNU ar's, and can't change one yet. | the same |
| CP-2 | Archiver (ar and ranlib) for static libraries, in Nitpick. In development: reads, lists and extracts archives, doesn't change them yet. | the same |
| CP-4 | Archiver in Nitpick: takes the place of GNU ar and ranlib, with the same archives byte for byte, and never leaves half of one. In development. | and `elf`, `toolchain` |
| CP-5 | Archiver in Nitpick: takes the place of GNU ar and ranlib, with the same archives byte for byte, for ELF, COFF, Mach-O and LTO objects. | and `coff`, `mach-o` |
| CP-7 | the same | the same |

```bash
gh repo edit shaglama/npkar --description "…" --add-topic elf,toolchain
```

## 7. Open points

What nobody has tried or decided yet. Whoever settles one moves it to the specification, with a case.

| | Question | Settled by | Until then |
| :---: | :--- | :---: | :--- |
| 2 | Where's the source of a kernel pinned for rung 4, and is its build short enough for CI? | `WP-34` | not in CI |
| 3 | Should `npkar` read AIX's `<bigaf>`? | the owner, after 0.1.0 | refused by name |
| 4 | LLVM's code may hold assembly with several global symbols. GNU `ar` gets them from LLVM's plugin in the order of a hash table, which changes with LLVM's version. Should `npkar` imitate that of 20.1.8? No linker cares for the order. | the owner | the order of the text; that's the one place where an index may have other bytes than GNU `ar`'s without a row in doc 02 §9 |

## 8. For the sisters

Nothing here is done from this repository. It's a list for their own plans.

- **`npkmake`** refuses `lib.a(member.o)` by name. With `npkar`, and doc 01 for the date of a member, it could have it. Its rung 6 could build `npkar` as a fifth tool.
- **`npkld`** refuses an index of the BSDs and says "run ranlib". `npkar-ranlib` keeps the kind of an archive, so that advice needs another one: `npkar --format=gnu qcL new.a old.a`.
- **`npkld`**'s gate for NIKOS asks for overflow, division by zero and shifts, in code whose every such place the compiler has guarded. Ours was made after it, and let five of five planted faults pass, until each trap became an assertion that fails (`tests/at02_nikos.py`). It's worth trying whether the gates of the others find a planted fault.
- **`npkcee`** and **`npkasm`** have manuals whose examples use `ar`.
