# 06 — Work Package Cards

One card for each package of [doc 05 §3](./05-MASTER-PARALLEL-EXECUTION-PLAN.md). The routine that all of them follow is doc 05 §5, and isn't repeated here.

- **Read**: what to know before you begin. `../npkld` and the like are the sister repositories; take code from them as doc README §3 says.
- **Do**: the steps, in order. Each is a commit or a few.
- **Done when**: what has to hold beyond doc 05 §5.4.
- **As built**: written at the end. What's other than planned, and what the next one should know.

---

## Stage 0

### WP-00 — The plan, the tools, the cases

**Do.** The documents; pins and scripts; the seed; the cases with GNU `ar` and `llvm-ar`; CI and its red proof; the description on GitHub.

**Done when** all gates of Stage 0 are green on GitHub, and each was red for a planted fault.

**As built.** The sisters' plans were written from memory and corrected later. Here every statement on the reference tools was tried first, and 377 cases keep it. That changed the plan in some thirty places: `ra` adds in the opposite order, scripts add at the front, `q` heeds `a` and `b` though its manual denies it, a thin archive looks through links. `run.py` once died of a file name that's no UTF-8 and so hid what came behind it; `self_test.py` found that, and now insists that the last line is there. An agent that hadn't seen the plan's making then read all of it with both tools at hand, and found 25 faults, among them how names are compared, when an archive is written, and a step of doc 02 §6 that no system call can do. Let one read each stage.

---

## Stage 1 — Contracts and the thin path

### WP-01 — Contracts

**Read.** Doc 00 §3, §4; doc 01 all; doc 02 §10. `../npkld/src/contracts/` for the style, above all `elf64_spec.npk`, `diag_catalog.npk` and `session.npk`. `tests/seed/seed.npk`.

**Do.**
1. `handles.npk`: `MemberId`, `EntryId`, `SourceId`, `NameId`, `DiagId`, each `{ int64:i; }`, with a constant for none (0).
2. `ar_spec.npk` (`PORT-01`): move the seed's functions here and let the seed `use` them. Add the enum `ArchiveKind` (`Gnu`, `GnuThin`, `Bsd`, `Darwin`, `Coff`), the widths and limits of all fields, `align_up`, and `place_after(place, stored_len)`. Each has `requires` for its domain and `ensures` for what doc 04 §8 lists.
3. `formats.npk`: the magic numbers, the special names of doc 01 §7, and the constants of ELF, COFF, Mach-O and bitcode that doc 03 names.
4. `rows.npk`: `Source`, `Member`, `Entry`, `Place` with the fields of doc 00 §4.
5. `diag_catalog.npk`: one row for each code of doc 02 §10, with severity and text.
6. `session.npk` (`PORT-02`): `Options` with a field for everything in doc 02 §1.2, and `Session` with the tables.
7. `tests/contracts/`: a program that tries the arithmetic at its limits and prints the catalog, and `check.py`, which compares the constants with `/usr/include/ar.h` and `/usr/include/elf.h`, the printed catalog with doc 02 §10, and the names of kinds and severities with the schema. Gate `contracts`.

**Done when** the seed prints the same line as before and NIKOS still finds nothing.

**As built.** All numbers from files are `int64`, also those of 64 bits: one beyond 2^63 comes out negative, and the test of its range refuses it. `digits_of` and `power_of_ten` are chains of comparisons, not loops, for Z3's sake (`WP-04`). `Source` has the owner and mode of the file too, since `U` stores them. A string constant can't have bytes above 7F: `"\xC7"` is a letter of two bytes, so the class ID of `/bigobj` is four numbers. The gate `nikos` was blind: the compiler guards each overflow itself, so NIKOS saw a program that stops, and called it safe, with each of five planted faults. It counts the traps now that can be reached, for numbers that it knows nothing about, and finds eight of eight. NIKOS 2.5.2 forgets the bounds of a loop's index if the loop also hands that index to a call or divides by it, and then warns of every place that it's used for. Eleven variants of one loop showed that. So digits are written by a loop that divides the number down, and `emit/header.npk` should do the same. The gate builds the program 26 times for its planted faults, in ten seconds.

### WP-02 — Files, bytes, names

**Read.** Doc 00 §5. `../npkld/src/io/region.npk`, `cursor.npk`, `paths.npk`, `text_buf.npk`, and `../npkld/src/resolve/intern.npk`; `../npkmake/src/sys/sys_ext.npk` for `statx`. In `.nitpick/lib`: `nsys.npk`, `nio.npk`.

**Do.**
1. `calls.npk`: a typed wrapper for each system call that isn't in the library: `pread64`, `statx`, `copy_file_range`, `sendfile`, `fchown`, `fchmod`, `utimensat`, `faccessat2`, `linkat`, `rename`, `unlink`, `readlink`, `flistxattr`, `openat` with `O_TMPFILE`. An interrupted call is made again. Each says which of the kernel's errors it met, in words.
2. `source.npk` (`PORT-03`): open, size and stamp; `src_read(source, at, length, buffer)`, which gives all or an error; a buffer that's used again.
3. `bytes.npk`: numbers of 16, 32 and 64 bits in either order from a buffer, with the range checked once; find a 0; compare.
4. `names.npk`: names of any bytes in one growing buffer, each a `NameId`; the last part of a path; the first 15 bytes. Equal names needn't be one.
5. `text.npk`: a buffer for output that's written in large pieces, and stops with an error when it can't be, or without a word if nobody reads it (`EPIPE`; the runtime catches the signal).
6. `paths.npk`: the directory of a path, joining, following links to the end, and the way from one directory to another (doc 01 §5).
7. `tests/units/`: small programs that call these with tables of inputs and answers, and a runner that builds them at both levels. Gate `units`.

**Done when** a file of 5 GB (a sparse one) is read at its end, a file cut short while it's open gives an error and no signal, and `paths` passes 60 pairs that Python's `os.path.relpath` and `realpath` agree with.

**As built.** One more file, `region.npk`, from npkld: memory that grows without moving. A `List` moves when it grows, and views of the names in it would point nowhere, so names and buffers live in regions. `name_text` is such a view; `text_of` is a copy. Nothing writes with `pwrite`: an archive is written from its beginning to its end, which also suits a pipe. Every call gives an `Answer` with the kernel's number, and `error_words` has the C library's words for it. What goes wrong with a source beside that is negative (`SRC_CHANGED`, `SRC_TOO_SHORT`). All sources share one window of 64 KiB or as much as was asked for, so what `src_load` gives holds until the next `src_load`. One driver tries all of `src/io`; a job there is a few words on the command line. Its planted faults showed four holes in the tests, among them that no two loads came from one open file.

### WP-03 — The thin path

**Read.** Doc 01 §1, §2 with its example. Doc 03 §2. `../npkld/src/npkld.npk` for `main` and `failsafe`.

**Do.**
1. `src/npkar.npk`: `main`, `failsafe` with every arm, exit codes of doc 00 §3.
2. The shortest way through for `rc`, `t` and `p`, all in this file or in small first versions of the files that later packages own: names of any length, ELF of 64 bits, an index of 32, and only new archives. Everything else is refused by name with `NPKAR-CLI-003`.
3. Write to a file beside the archive and rename it. The rest of doc 02 §6 comes with `WP-18`.
4. `scripts/verify_all.sh`: build `build/npkar` and `build/npkar-O0` first, side by side, as `../npkld/scripts/verify_all.sh` does.
5. `tests/thin/`: gate `thin`.
6. `run.py --pending FILE`: cases in the file have to fail, all others to pass. Write `tests/cases/pending.txt` with all that fail now, one name a line, under a comment (`#`) with the package that will make them pass. Let `self_test.py` check that a passing case on the list is a failure. Gates `cases` and `cases-O0`.

**Done when** `ld.lld` links a C program from the archive, and `npkar rc` for the two example archives gives GNU `ar`'s bytes.

**As built.** Long names are in already, since the example of doc 01 has one. Small first versions stand in the files that later packages own; the head of each says so. An existing archive isn't changed yet, and asking for it is refused. 49 of the 377 cases passed at once. `pending.txt` groups the rest by package, and `plan` fails if a package is `done` while a case of its is still there: so taking the cases off is part of ending a package. Of an object, `elf.npk` first notes where the names of the symbols are and then reads the names, since both tables go through the one window.

### WP-04 — Proofs and planted faults

**Read.** Doc 04 §8. `../npkmake/tests/proofs.py` and `planted.py`, `../npkasm/tests/proofs.py`. `npkc --obligations` in `.nitpick/meta/specs/VERIFICATION_REFERENCE.md`.

**Do.**
1. `tests/proofs/`: let the compiler write down what has to hold in `ar_spec.npk`, let Z3 decide it, and count what was decided, so that nothing goes missing. Then change each contract, and one line of each function, and see the proof fail. Z3 goes into `.github/ci/requirements.txt` with its checksum. Gate `proofs`.
2. `tests/planted.py`: copies the source, puts one change in, runs the gate that should find it. At least 20 for Stage 1. In CI some twenty of the list run.
3. `docs/FINDINGS.md`: what was learned about the compiler so far, or that there's nothing yet.

**Done when** both gates have been red for a contract that was weakened by hand.

**As built.** 165 statements about 13 functions are proved, and 32 changes refused. In a promise, a parameter is written `old(n)`, and no function is called: see `docs/FINDINGS.md`. Two functions of which one calls the other are never changed at once: the weakened promise of the one contradicted itself, and then everything was proved about the other. Of the first 30 planted faults 22 were found. That showed two checks in `read/archive.npk` that did nothing, and that no case looked at which error npkar gives: `t.refused(…, code="ARC-004")` does now. Two faults wait for a gate that can find them: leaving a file behind (`WP-22`), and a table beyond the end of an object that's inside an archive (`WP-11`).

**Checkpoint CP-1.** Follow doc 05 §5.5.

---

## Stage 2 — Reading

### WP-05 — The command line and messages

**Read.** Doc 02 §1, §2, §10. `../npkld/src/driver/cli.npk`, `../npkld/src/io/diag_json.npk`.

**Do.**
1. `messages.npk`: record, sort into Warning, Error and Fatal, print as text or as JSON, give the exit code. Standard output is flushed before standard error is written.
2. `words_file.npk`: `@FILE`.
3. `cli.npk`: the letters, the long options with `=` and with a word of their own, `--`, PLACE and NUMBER; then what doesn't go together.
4. `usage.npk`: `--help` from one table that `cli.npk` uses too, so that no option is forgotten in either. `--version`.
5. `npkar.npk`: the thin path goes through these. What isn't there yet is refused by name.

**Done when** the cases of `cases_command.py` pass that need no other operation than the thin path has.

**As built.** The table in `usage.npk` has a row for each operation and option, and both the parser and `--help` go by it. Texts for JSON are in `io/json.npk`. GNU `ar` was asked how it reads quotes in a file of words, and that long options may be cut: both are cases. `missing_yet` in `npkar.npk` says what isn't there yet, and shrinks with each package. A case may pass by luck, when npkar ignores what it should refuse: one did, and is pending again.

### WP-06 — Reading every kind of archive

**Read.** Doc 01 all, above all §7. `../npkld/src/input/archive.npk`.

**Do.**
1. `kind.npk`: magic, and which special names there are.
2. `archive.npk` (`PORT-04`): walk over the headers; a `Member` for each; where index and table are. Fields by their width; empty ones; ones that are no number.
3. `names_gnu.npk`: names in the header and the table, with `/` and newline or with a 0 at their ends, and `/ROW:PLACE`.
4. `names_bsd.npk`: `#1/N`.
5. `thin.npk`: where members of a thin archive are; nested ones, one level deep; an archive in itself.
6. Every refusal of doc 01 §7, each with its place.

**Done when** the archives that `tests/model.py` can write in all kinds are read by a unit test to the members that went in, with every field, and those of `cases_read.py` that use nothing but `t` pass.

**As built.** `open_archive` gives a `Found`: the source, the place of the first index, and what each member is called from here. `head.npk` reads one header, for the archive itself and for the ones that a thin archive leads into. Whoever wants a member's contents asks `contents_of` in `thin.npk`, which opens the file or the other archive. `tests/units/try_read.npk` reads 691 archives, and may have no more than 12 files open at once. 375 archives of this machine list the same as with GNU `ar`. Trying GNU `ar` again showed that it reads a number with spaces in front, so npkar does now, and that everybody waits for ever if a named pipe is in the place of a file.

### WP-07 — Listing and printing

**Read.** Doc 02 §2, §4.

**Do.**
1. `select.npk`: from names to members, by the rules of doc 02 §2. `d`, `m` and `x` use it too.
2. `table.npk`: `t`, `tv`, `tO`; the mode; numbers in columns. The date is in UTC for now.
3. `contents.npk`: `p` and `pv`, copied by the kernel where it can (a pipe takes `sendfile` or `splice`, a terminal `write`).

**Done when** `cases_list.py` and what only reads in `cases_read.py` pass, but for `table_in_local_time` and what needs `x` or `r`, and `npkar p` of 2 GB takes less than 16 MiB.

**As built.** `by_name.npk` is a table of its own, since `plan.npk` (`WP-19`) wants one too. 10,000 names among 10,000 members take 0.04 s, where GNU `ar` takes 7 s, and `p` of 2 GB has 0.4 MiB in memory. `sendfile` does all kinds of output but files that are appended to; those get reads and writes. 500 random archives and 4,000 commands gave the same as GNU `ar`. That found one rule nobody had written down: with `f`, a thin archive's names are cut as well as the words. `N` counts only members that no word has had yet.

### WP-08 — Local time

**Read.** Doc 02 §4.1. `../npkcee/src/source/clock.npk` and `../npkcee/tests/clock.py`.

**Do.**
1. `clock.npk` from `npkcee`'s, with a note of the commit: files of zones in versions 1 to 4, rules, `/etc/localtime`, UTC when nothing helps. Years before 1970 and far ahead.
2. `tests/zones.py`: gate `zones`.

**Done when** no zone and no date of doc 04 §7 differs from GNU `ar`.

**As built.** 465,546 dates in 1,198 zones and by 2,547 rules and other files are GNU `ar`'s, those included that lie on a second put in between two others. A broken file may give another time than the C library makes of it, and nothing worse. `io/environment.npk` reads variables; `SOURCE_DATE_EPOCH` and `SYM64_THRESHOLD` will want it too.

### WP-09 — Extracting

**Read.** Doc 02 §5.

**Do.**
1. The name of the file, with every way that a name can lead out.
2. Write, set mode and date; `--output`; `v`; `N`; `o`.
3. An error half way.

**Done when** all of `cases_extract.py` pass, and 1,000 made-up evil names (`tests/malformed.py` takes them over later) write nothing outside the directory.

**As built.** `emit/copy.npk` came along: contents go from file to file by `copy_file_range`, and by reads and writes where that isn't possible or something is wrong, so that it's clear what. A file belongs to its owner alone until all of it is written. Trying GNU `ar` with a member that has the archive's own name showed that it puts the member in the archive's place: npkar refuses that, one more difference.

### WP-10 — The separate reader, and damaged archives

**Read.** Doc 04 §3, §5; doc 01, and **not** `src/`. `../npkld/tests/elf_audit.py`, `malformed_elf.py`.

**Do.**
1. `tests/ar_audit.py`, from doc 01 alone. If two people or two agents are at hand, let one who hasn't written the reader write this.
2. Its self-test with 40 planted faults. Gate `audit`.
3. The cases let it look at every archive that `npkar` writes.
4. `tests/malformed.py` for archives: `t`, `tv`, `p`, `x`. Gate `malformed`.

**Done when** 100,000 damaged archives have gone through here, and each that failed has become a case.

**As built.** An agent that had never seen this repository wrote `ar_audit.py`, from doc 01, doc 03 and doc 04 §3 and by trying the reference tools. It knows 51 archives of theirs to be right, and finds 67 planted faults. On the way it found places where doc 01 was wrong or said nothing; they're repaired there or in the package that needs them. 110,000 damaged archives went through `malformed.py`, and none did any harm.

**Checkpoint CP-2.** Follow doc 05 §5.5.

---

## Stage 3 — Symbols

### WP-11 — The port, and ELF

**Read.** Doc 03 §1, §2, §8. `../npkld/src/input/elf_validate.npk` and `defined_names` in `elf_reader.npk`.

**Do.**
1. `symbols_of.npk` (`PORT-05`): what kind a range is, and one function for all of them that appends names to a list and says whether it's an object.
2. `elf.npk`: both widths and both orders by one function that's told how to read a number.
3. `tests/drive/symbols.npk`: a program that prints the kind and names of a file, for the unit tests and for `WP-16`.
4. The thin path uses it.

**Done when** the driver prints for every kind of `tests/objects.py`'s ELF objects what the cases expect.

**As built.** `symbols_of` gives the kind of object, and a file when there's none. 200 random objects of both widths and orders and one with 70,000 symbols give their names, alone and as members; cut in half as members they're files, though the bytes of the next member stand where their tables should be. GNU `ar` was asked about headers that are odd in one place each, and doc 03 §2 says now which of them matter.

### WP-12 — COFF

**Read.** Doc 03 §7. Microsoft's *PE Format*, "COFF File Header", "COFF Symbol Table", "Import Library Format".

**Do.** The usual form with its strict test of the header; `/bigobj`; short import objects with the types of names; which symbols count for which kind of archive. `tests/objects.py` gets `/bigobj` and the other types of names, each held against both reference tools in a case.

`tests/tools.toml` and `.github/ci/pins.env` get NASM 3.01, as `../npkasm/.github/ci/pins.env` has it; `WP-13` and `WP-16` need it too.

**Done when** objects of Clang for Windows, of NASM's `win64` and `win32` and all members of an import library of `llvm-dlltool` give what `llvm-nm` shows, and 10,000 random text files aren't taken for COFF.

**As built.** 62 objects of Clang for five processors and of NASM, and 50 members of import libraries of `llvm-dlltool`, give the names that GNU `ar` or `llvm-ar` have in their indexes. ARM64EC needed two rules that weren't in the plan. GNU `ar` counts a weak symbol with a value and no section, and doc 03 §7 says so now. NASM is pinned as in npkasm.

### WP-13 — Mach-O

**Read.** Doc 03 §6. `<mach-o/loader.h>` and `<mach-o/nlist.h>` as Apple publishes them.

**Do.** Both widths and orders; `LC_SYMTAB`; which symbols count.

**Done when** objects of Clang for macOS on x86-64 and arm64 and of NASM give what `llvm-ar` has in its index.

**As built.** 52 objects do, those for 32-bit processors and the ones of watches among them. No compiler here writes the highest byte first any more, so `tests/objects.py` does.

### WP-14 — GCC's own code

**Read.** Doc 03 §3, §4. `../npkld/src/input/gcc_code.npk`.

**Do.** The lists; which of their symbols count; the order when there's a table too.

**Done when** both cases for GCC's code pass in the driver, and objects of `gcc` and `g++` with `-flto`, `-fcommon`, `-ffat-lto-objects` and `-O0` to `-O3` give GNU `ar`'s index.

**As built.** 49 objects do, 32-bit ones, packed ones and one of `ld -r` among them. `elf.npk` goes over the headers of all sections once and looks at the names of those that could be a list, so an object with 10,000 sections costs two reads.

### WP-15 — LLVM's bitcode

**Read.** Doc 03 §5. *LLVM Bitcode File Format* at llvm.org/docs/BitCodeFormat.html: "Bitstream Format", "MODULE_BLOCK Contents", "STRTAB_BLOCK Contents". `../npkld/src/io/inflate.npk` for reading bits.

**Do.**
1. `bit_stream.npk`: fixed, VBR and char6 fields, abbreviations with arrays and blobs, `BLOCKINFO`, blocks that are skipped. Each step checks what's left.
2. `bitcode.npk`: the wrapper, module blocks, the records that count, the table of strings, the prefix.
3. `assembly.npk`: labels that are global, and when to warn.
4. Sections `.llvm.lto` in ELF.

**Done when** 200 C and C++ sources of the sisters' tests, compiled by Clang 20 with `-flto` and `-flto=thin`, give the index of `llvm-ar`, in its order.

**As built.** The record of an ifunc has the number 18, and not 15 as this plan had it. `tests/objects.py` writes bitcode of its own, plain and with forms, and `llvm-bcanalyzer` reads it. Each step in `bit_stream.npk` stops at the end by itself, so `bitcode.npk` needs no checks but for what it takes from a record. Several symbols of assembly stand in another order than with LLVM: doc 05 §7, point 4.

### WP-16 — Compared with `nm`

**Read.** Doc 04 §5, §7.

**Do.**
1. `tests/symbols.py`: gate `symbols`.
2. `tests/malformed.py` takes objects of every kind, through the driver.

**Done when** 100,000 damaged objects have gone through here.

**As built.** `tests/symbols.py` compares with the index that the reference archiver makes, and not with `nm`, since that's what counts, order included. 390 compiled objects and 4,000 random ones have the same names in the same order. Asking GNU `ar` about each binding and section showed that it counts a common symbol whatever its binding; asking `llvm-ar` about weak symbols of Windows, that the record behind one decides. Damaged bitcode had names with a 0 in them, which shifted all names behind them in the index: such code is a file now.

**Checkpoint CP-3.** Follow doc 05 §5.5.

---

## Stage 4 — Writing

### WP-17 — Names, index, places

**Read.** Doc 01 §2, §3, §4; doc 03 §8; doc 04 §8. The open point of doc 05 §7.

**Do.**
1. `names.npk`: what goes into the header and what into the table, for the usual kind; `f`.
2. `index.npk`: symbols of all entries, sizes, then the bytes once places are known; 64 bits; `SYM64_THRESHOLD`.
3. `places.npk` (`PORT-07`): one function that lays out any kind, with what's special to a kind in a small table (padding, names in front, which indexes). `WP-24` to `WP-26` add rows and not branches.
4. Every number is held against its field before anything is written.
5. Contracts for these, and proofs for them.
6. Settle the open point with an archive on a disk that has room; write down what was seen.

**Done when** a unit test lays out what `tests/model.py` lays out, for 2,000 random lists of members, and with limits at 2^32 exactly.

**As built.** `traits.npk` is the small table, and layout and writer go by it for all kinds, so `WP-24` to `WP-26` begin with archives that are right already. `tests/drive/layout.npk` writes archives from lists of members: 2,000 random ones have the bytes of the model, and 400 of the model's have those of `llvm-ar`, each with and without an index and with 32 and 64 bits. That showed four rules of `llvm-ar` for Windows that doc 01 §6.3 didn't have. For macOS it gives members of one name dates of 1, 2 and so on, which `WP-25` has to do. Z3 proves what `sizes.npk` promises.

### WP-18 — The writer

**Read.** Doc 02 §6; doc 00 §5.

**Do.**
1. `header.npk`: 60 bytes from a row; owners that don't fit.
2. `copy.npk`: the ways to copy, in turn; short counts; the end that comes too early; the stamp that has changed.
3. `writer.npk`: magic, tables, headers, contents, padding; small pieces are gathered, so that 10,000 members don't take 30,000 writes.
4. `commit.npk` (`PORT-08`): the steps of doc 02 §6. Every way out, `failsafe` but not a kill included, leaves nothing behind.

**Done when** a unit test that replaces an archive by a given list of members shows each step: a link, a second name, an extended attribute, a file mounted by itself, no `O_TMPFILE`, a directory and an archive that may not be written; and `strace` shows that the old archive isn't opened for writing where it's replaced. The cases for these need `d` and pass with `WP-20`.

**As built.** `commit.npk` writes to a file without a name; with no `/proc`, by which such a file gets one, or no `O_TMPFILE`, it has a name from the beginning. If the archive was changed since it was read, nothing is written (`NPKAR-FILE-004`). `tests/drive/layout.npk --at` commits a list of members, and the units try eighteen situations with it, the mounted file and the missing `/proc` in a user's namespace. What takes a small file system, a second owner or a stop at a certain call comes with `WP-22`. Members of more than 64 KiB are copied by the kernel, smaller ones gathered with the headers.

### WP-19 — Adding: `r` and `q`

**Read.** Doc 02 §2, §3.1, §3.2.

**Do.**
1. `plan.npk` (`PORT-06`): the list of entries, begun with the old members; insert behind and before a place, replace, take away, all without walking over the list for each name: 10,000 names have to take milliseconds. A table of names by hash, and links between entries.
2. `add.npk`: `r` with `a`, `b`, `i`, `u`, `v`, `c`, `P`, `D`, `U`; `q`; `qs`.
3. The archive among its own files.

**Done when** the cases that use nothing but `r`, `q` and reading pass, and 10,000 files are added in less than half a second.

**As built.** `change.npk` goes from the plan to the new archive for all operations: it reads the symbols of the members that stay, cuts the names, lays out and commits. 10,000 files are added, or replaced, in 0.2 seconds of work; GNU `ar`, which goes through all members for each file, takes 1.5 for 2,000. The first random jobs of `WP-23` ran here already, and 95 of 300 differed. They showed that `qS` is `r`, what `f` does to names that are stored already, how `u` works without `U`, how C reads `SOURCE_DATE_EPOCH`, that `ld -r` puts several of GCC's lists into an object, and three ways in which GNU `ar` loses the new file (doc 02 §9).

### WP-20 — Deleting and moving

**Read.** Doc 02 §3.3, §3.4.

**Do.** `d` with `N` and `v`; `m` with `a`, `b`, `i` and `v`; names that aren't there; no names at all.

**Done when** all of `cases_edit.py` pass but `dependencies_of_a_library`.

**As built.** `moving.npk`, since a module can't be called `move`. PLACE is looked up anew whenever the member that it was has moved or gone. `d` with `N` is `select.npk`'s, from `WP-07`.

### WP-21 — `s` and `ranlib`

**Read.** Doc 02 §8.1, §8.2.

**Do.**
1. `s` alone and as a modifier; `S`.
2. The program under a name with `ranlib`; its options; several archives.
3. An index that's right already: the file is written all the same.

**Done when** all of `cases_index.py` pass but those that need another kind.

**As built.** `reindex.npk` makes the index anew, or gives the file the date of now for `ranlib -t`. Of several archives, only one that's missing or empty doesn't keep `ranlib` from the next.

### WP-22 — Stops and full disks

**Read.** Doc 04 §6. `../npkmake/tests/hashes.py` for `ptrace` in Python; `../npkcee/tests/command.py` for a small file system in a user's namespace, and `../npkcee/.github/ci/setup-tools.sh` for what GitHub's runner needs for it.

**Do.** `tests/stopping.py` with the parts of doc 04 §6. Gate `stopping`. For `p` and `x` too: an archive that changes while it's read (`NPKAR-FILE-004`, which no case has yet), a read that fails in the middle, and a new file that others can read before it's done.

**Done when** each system call that an `r` makes was the last one once, and the gate finds a `commit.npk` that empties the old file first.

**As built.** Eleven scenes of `r`, `d`, `s`, `x` and `p`, in half a minute. Calls are named by what they are and how many of the kind came before, since the number of `mmap` differs from run to run. An owner that can't be kept is one of the user's other groups, with an `fchown` that always fails. The gate found two faults on its first day: an object that couldn't be read while its symbols were looked for was taken for a file, and the index lacked its names without a word; and an archive that somebody else had replaced by another file, as npkar itself does, was written over.

### WP-23 — Random jobs, and the same bytes

**Read.** Doc 04 §4, §7. `../npkld/tests/diff_lld.py`, `repeat.py`.

**Do.**
1. `tests/diff_ar.py`: the generator, and what it says about each command: works, fails, differs by which row of doc 02 §9. `--first N --count 1 --keep` for one job. Gate `diff`.
2. `tests/repeat.py`: gate `repeat`.
3. `tests/malformed.py` changes archives too.

**Done when** 50,000 jobs have gone through here without a difference that isn't in doc 02 §9.

**As built.** `diff_ar.py 1 --from N -v` shows one job, as with `malformed.py`. What GNU `ar` does wrong is left out by looking at the archive before each command, which takes a small reader. Most of what the jobs found is told on the card of `WP-19`; later they found that GNU `ar` counts a name of GCC's own code once as soon as there are two sections of symbols. Changing damaged archives showed that a name such as `#1/5` or `__.SYMDEF` in a header makes an archive that nobody can read, GNU `ar` included. Scripts and thin archives join the jobs with their packages.

**Checkpoint CP-4.** Follow doc 05 §5.5. Try it before: build zlib and Lua with `AR=build/npkar` and compare their archives with GNU `ar`'s.

**What the reader found.** Thirteen differences that doc 02 §9 didn't have, each with the commands that show it. The worst: Meson couldn't build large libraries, since it looks into the help for what an archiver can do; an archive got the access list that its directory gives to new files; two `npkar`s at one archive could lose a member; and an archive was made at paths that don't exist. Nine are repaired, and four are differences with a case and a row now. `diff` had left out other paths to the archive and `c` with operations that don't need it. zlib, Lua, LZ4, xxHash and LibTomMath have the same libraries with both archivers.

---

## Stage 5 — Other kinds and scripts

### WP-24 — Writing thin archives

**Read.** Doc 01 §5.

**Do.** Paths from the archive with links followed; a table with all names, neighbours sharing a row; archives that are opened, ordinary and thin; `T` when it's missing or too much; `d`, `m` and `r` with `P`; files that are gone.

**Done when** all of `cases_thin.py` pass, and `diff` makes thin archives in one job of four.

**As built.** `thin_names.npk` works out the way to a file, `libraries.npk` reads an archive whose members are to get in. That one is read as if it were the archive of the command line, with the members of the real one put aside meanwhile. An entry knows by which path its file was found (`known_as`), since that decides which neighbours share a row. GNU `ar` can't read a thin archive again that has the members of another one twice, so `diff` opens each archive once in a job.

### WP-25 — The BSDs and macOS

**Read.** Doc 01 §6.1, §6.2.

**Do.** Names in front, padding, `__.SYMDEF` in 32 and 64 bits, sizes that count padding; the kind that's kept; a first member of macOS; `--format`.

**Done when** `diff` compares both kinds with `llvm-ar` in 10,000 jobs, and `ld64.lld` takes a member.

**As built.** `WP-17` had laid these kinds out already, so there's no `bsd_kind.npk`. What's left is in `kinds.npk`: which kind a new archive gets, what `--format` makes of one that's there, and the dates of equal names for macOS. The plan wanted an error if `--format` names another kind than the archive has; `llvm-ar` makes that kind of it, and so does npkar. One job of five in `diff` is about these three kinds, against `llvm-ar`, with the letters that mean the same there. `ld64.lld` and `ld.lld` take members from both.

### WP-26 — Windows

**Read.** Doc 01 §6.3.

**Do.** The second index and its order; names that end in 0; the limit of members; the kind that's kept.

**Done when** `diff` compares it with `llvm-ar` in 10,000 jobs, and `lld-link` takes a member.

**As built.** Together with `WP-25`. The second index has a file of its own now, `second_index.npk`; `WP-17` had written it into `index.npk`. `lld-link` takes a member.

### WP-27 — `L`, `l` and what's left

**Read.** Doc 02 §1.2, §3.

**Do.** `L` for ordinary, thin and nested archives; `l` and `--record-libdeps`; each modifier with each operation once, in a table of cases against GNU `ar`.

**Done when** `pending.txt` has scripts only.

**As built.** `libraries.npk` opens archives for `L` as it does for thin ones since `WP-24`, and an entry can have its contents anywhere in a file now. `l` is a name more on the command line, as in GNU `ar`, and an entry whose contents are a text. What each modifier does with each operation is `diff`'s business, which puts them together at random.

### WP-28 — Scripts

**Read.** Doc 02 §7.

**Do.**
1. Lines, comments, continued lines, names.
2. The commands, each as a step on the plan of `WP-19`.
3. Errors with the number of the line; nothing left behind.
4. `diff` and `malformed` make scripts too.

**Done when** `pending.txt` is empty. Then `--pending` goes, and the file with it.

**As built.** `script_words.npk` reads all of standard input and gives one command after the other; `script.npk` changes the plan of `WP-19` with each and saves with `change.npk`. Everything is read before the first command is done, so there's no prompt on a terminal, unlike with GNU `ar`. What GNU `ar` does with equal names, orders and odd lines was tried with some 200 small scripts: `CLEAR` throws away what was there before too, `LIST` turns the tables of `DIRECTORY` to those with dates, and names are taken from the last to the first in some places.

**Checkpoint CP-5.** Follow doc 05 §5.5.

---

## Stage 6 — For users

### WP-29 — The list as JSON, and `--check`

**Read.** Doc 02 §4.3, §8.3; `npkar-contracts.schema.json`.

**Do.** `listing.npk`; `check.npk`; `tests/reports.py` with the schema, and the comparison of both with `tests/ar_audit.py`. Gate `reports`. A planted fault for `find_long` in `cli.npk`: `--json` is a whole option, though `--json-diag` begins like it.

**Done when** `--check` finds the planted faults of the audit, and nothing in the archives of the system.

**As built.** `read/symbols_listed.npk` reads the index of every kind, which nobody needed before, and both reports use it. `check/check.npk` walks over the headers once more and looks at each field as it stands there; `check/check_index.npk` holds the index against the objects. `--check` was tried with 1,482 archives of this machine. It found that TinyCC fills odd lengths with a 0 and that two libraries of LLVM for Windows on ARM have no index, and it raised false alarms about Microsoft's libraries and a signed package of Debian, which is why doc 02 §8.3 has a list of what's no fault. Of the 67 planted faults of the audit, 59 are found. Five of the others change contents or a name, which only the files that went in can show. The last three are an odd mode of the index, a name of the BSDs in its header, and a table whose padding isn't counted, and no reader stumbles over these. `reports` compares 2,000 damaged archives, and 40,000 were tried: that showed that a name with a slash and a newline in it was cut in an archive of Windows.

### WP-30 — Speed and memory

**Read.** Doc 04 §7. `../npkld/docs/PERFORMANCE.md`, `../npkld/tests/bench.py`.

**Do.** `tests/speed.py` with the limits; look where the time goes (`perf`, `strace -c`), and repair what's worth it; `docs/PERFORMANCE.md` with a table against both reference tools, how it was measured, and on what machine. Gate `speed`, with wider limits on GitHub.

**Done when** the limits of doc 04 §7 hold, or the owner has agreed to others.

**As built.** All limits held from the start, since `WP-07` and `WP-18` had been written for many members. `speed` measures the time of the processor and not that of the clock, so that it says the same on a busy machine, and it runs when all other gates are done. A small program in C starts each command, since Python's own memory would count otherwise. `perf` isn't allowed on this machine, so a sampler with `ptrace` showed where the time goes: npkar asked the kernel about the archive once for each member, and made a table that nobody needed for each object. Both are repaired. The planted faults of this gate are built at `-O2`, as what's measured is.

### WP-31 — Real archives, and links

**Read.** Doc 04 §7.

**Do.** `tests/real.py` and `tests/links.py`. Gates `real` and `links`. `npkld` is taken from its public repository at a pinned commit.

**Done when** no archive of this machine differs, or each difference is in doc 02 §9.

**As built.** None differs: 369 libraries here, 479 MB, in 3,658 comparisons, and 1,967 on a runner of GitHub, in 19,168, among them Android's for five kinds of processors, Swift's, Haskell's, Go's and those of three versions of LLVM. `--check` looked at 2,128 there and raised no false alarm. As a gate, `real` takes 200 MB of what a machine has. `links` builds npkld from its public repository, once, into `build/tools`, which GitHub keeps as it keeps the compiler.

### WP-32 — The user's documents

**Read.** The documents of `../npkld/docs`, for their shape. All of this plan.

**Do.**
1. `docs/OPTIONS.md`: every operation and option with an example.
2. `docs/DIFFERENCES.md`: doc 02 §9 for users, with what to do about each.
3. `docs/DIAGNOSTICS.md`: every code, what it means and what helps; the JSON.
4. `docs/FORMATS.md`: the kinds, which linker takes which, how to change one into another.
5. `docs/ARCHITECTURE.md`: how the program is built, and how to add to it.
6. README.md: quick start with CMake, Autotools, Meson, Cargo and plain make, each of them tried.
7. `tests/check_docs.py`: options, codes and files are those of the source, and every example does what it says. Gate `docs`.

**Done when** somebody who hasn't seen the project gets from README.md to a library made by `npkar` without a question. A fresh agent with nothing but the repository can be that somebody.

**As built.** The documents have 59 examples, and `docs` runs all of them. It also follows the quick start: it installs npkar as the README says and builds a small library with each of the five build systems, looking at whether they called it. Libexpat was built with its own `configure` and libtool, and passed its tests. Which linker takes which kind of archive was guessed at first; now `links` tries all 25 pairs, and `docs/FORMATS.md` has the answers. The options of `docs/OPTIONS.md` are held against `--help`, which is made from the table that the parser goes by.

**Checkpoint CP-6.** Follow doc 05 §5.5.

---

## Stage 7 — The ladder

### WP-33 — Rungs 1 to 3

**Read.** Doc 04 §9. `../npkmake/tests/corpus/pins.toml`, `../npkld/tests/trophies/`.

**Do.** `tools.py` with the directory of programs that mustn't be called; the three rungs; `pins.toml` with a commit and a checksum for each library. Gates `rung1`, `rung2`, `rung3`; which of them run in CI.

**Done when** each rung is green, and red when `npkar` leaves one symbol out of an index.

**As built.** `tools.py` has the sources, the guard on `PATH` and the way a rung ends. The guard showed that libpng's makefile has `AR` where an older one had `AR_RC`. Each project of rung 2 is built twice in one place, with npkar and with GNU `ar`, and the libraries are compared before its tests run; SQLite takes the longest, three minutes on a busy machine. A linker doesn't notice when one name of a thousand is missing, so rung 1 also asks `nm` what the index has to have. All three run in CI, in a job of their own.

### WP-34 — Rungs 4 to 6

**Read.** Doc 04 §9. `../npkld/tests/trophies/rung2_freestanding_qemu.py`, `../npkmake/tests/trophies/toolchain.py`.

**Do.** The three rungs. The sisters are built from pinned commits of their public repositories, not from the directories beside this one.

**Done when** they're green, and rung 6's list of started programs has nothing but the suite and the shell.

**As built.** All three were green the first time that they ran to their end. A kernel for 64 bits wants the headers of libelf, so rung 4 builds one for 32. It makes 467 archives, 103 of them thin, and moves members in the last one with `mPiT`; the two builds take four minutes, and the source is too large for CI. Rung 5 compiles zlib without a C library, by its own switch for that, and packs and unpacks a text. In rung 6 the program does the same, with its beginning and two functions from npkasm. `opt` and `llc` are started too, since npkcee has LLVM make its machine code. Then one source changes, npkar replaces one member, and the program does something else.

### WP-35 — Version 0.1.0

**Read.** Doc 05 §5.5.

**Do.**
1. `CHANGELOG.md`. The version in `--version`, README.md and here.
2. All gates and all planted faults, on a fresh clone.
3. A fresh reader, who has written nothing here, reviews the whole program and the documents. What's found is repaired by doc 05 §5.3.
4. After the merge: tag `v0.1.0`, and a release on GitHub with the program and its checksum, if the owner wants one.

**Done when** the owner has said so.

**As built.** The version and `CHANGELOG.md` are there. Five fresh readers looked at the program at this checkpoint, and each found something (#55, #57, #58); all gates and planted faults passed on a fresh clone. The owner said yes to the tag `v0.1.0` and to a release, which has the program and its checksum. The program comes out the same wherever it's built from the tag.

**Checkpoint CP-7.** Follow doc 05 §5.5.
