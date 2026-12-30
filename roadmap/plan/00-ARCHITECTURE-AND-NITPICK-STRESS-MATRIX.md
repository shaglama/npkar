# 00 — `npkar` Architecture, What It Asks of Nitpick, & Known Traps

## 1. Who calls an archiver

- **Builds**: `ar cr`, `ar rcs`, `ar qc`, then often `ranlib`. libtool, CMake, Meson, Cargo and Go pass these letters in various orders (`case:letters_that_builds_use`), often with the names of the members in a file (`@FILE`).
- **The Linux kernel**: thin archives with `cDPrST`, and moves in them with `mPiT`.
- **Scripts**: `ar x` to take a library apart, `ar -M` to join several, `ar t` and `ar p` to look into one.
- **The suite itself**: `npkmake` runs `$(AR) $(ARFLAGS)`, `npkld` reads the archives, and `npkcee` and `npkasm` make the objects in them. `npkld` reads the usual kind with an index of 32 or 64 bits and thin archives, and refuses an index of the BSDs (`NPKLD-ARC-003`).

All of these look at the archive, at standard output and at whether the command worked. Few look at the text of an error. That's the order of what has to be the same.

## 2. The rule for differences

**`npkar` does what GNU `ar` 2.46 does**: the same bytes, the same standard output, and success or failure in the same cases. That holds for odd behaviour too, such as the order in which `ra` adds (`case:adding_behind_a_member`). `npkar` differs only for one of these reasons:

| Letter | Reason |
| :---: | :--- |
| **A** | GNU `ar` loses or damages data, or writes an archive that can't be read. |
| **B** | It doesn't end, crashes, leaves files behind, or calls a failure a success. |
| **C** | It misreads an archive or an object that others can read. |
| **D** | It can't do something at all, and `npkar` doing it changes nothing that GNU `ar` accepts. |

What GNU `ar` can't do, `llvm-ar` 20.1.8 decides: `--format`, `L`, and the bytes of the other kinds. The words of a message are `npkar`'s own, with a code, and always name the archive or file.

Every difference has a case whose `differs` names it, and a row in doc 02 §9. `tests/check_plan.py` compares the two, and `cases-gnu` fails when GNU `ar` doesn't differ there any more. So the list can't go stale. **To add a difference, state its letter; without one, do as GNU `ar` does.**

## 3. The way through the program

```
command line, @FILE, script of -M                 driver/cli, words_file, script
  ▼
what's there: the kind of the archive, its        read/archive
  members, its long names; nothing is believed
  ▼
what is wanted: a list of entries, each a member  edit/plan
  of the old archive or a file
  ▼                         ╲
the symbols of each object   ╲                    objects/symbols_of -> elf, coff, macho, gcc, bitcode
  ▼                           ╲
layout: names, index, where    ╲ t p x end here   list/table, list/contents, list/extract
  each member begins                              layout/name_places, layout/index, layout/places
  ▼
a new file beside the old one: headers, tables,   emit/writer
  contents copied by the kernel
  ▼
one step puts it in place                         emit/commit
```

The state is one `Session` of flat tables, whose rows refer to each other by typed numbers (`MemberId`, `EntryId`, `SourceId`, `NameId`, `DiagId`). 0 stands for none.

Two rules shape everything:

- **Decide before writing.** Everything that can fail because of an input fails before the output is opened: a missing file, a damaged archive, a number that doesn't fit its field. After that only the disk can fail, and then the old archive is there still.
- **Never hold contents.** The program reads headers, names and symbols. Contents go from file to file in the kernel. So memory depends on the number of members and symbols, and not on their size.

### Exit codes

| Code | Meaning |
| :---: | :--- |
| 0 | Done. As with GNU `ar`, that also holds if a member to list, print, extract or delete isn't there. |
| 1 | Something is wrong with an archive, an object or a script, or a member to move isn't there. |
| 2 | Something is wrong with the command line, or a file can't be read or written, standard output included. |
| 3 | An invariant of `npkar` doesn't hold, or memory is used up (`failsafe`). |

GNU `ar` uses 1, and 9 for some missing files. Callers ask whether it's 0.

## 4. Catalog of the 8 ports (`PORT-01`..`PORT-08`)

A port is what one part of the program offers to the others. It's frozen when its package is merged: changing it later takes a package that changes everything that uses it.

| Port ID | Contract Module / Interface | Owner WP | Primary Path |
| :--- | :--- | :--- | :--- |
| `PORT-01` | `ArSpecV1`: handles, `ArchiveKind`, limits of fields, arithmetic of padding and places, constants of the formats | `WP-01` | `src/contracts/ar_spec.npk` |
| `PORT-02` | `SessionAndDiagV1`: options, the single `Session`, the catalog of `NPKAR-*` codes | `WP-01` | `src/contracts/session.npk` |
| `PORT-03` | `ByteSourceV1`: an open file, its size and stamp, reads that check their range, numbers of either byte order | `WP-02` | `src/io/source.npk` |
| `PORT-04` | `MembersV1`: from a file to its kind and its table of `Member` rows, thin ones included | `WP-06` | `src/read/archive.npk` |
| `PORT-05` | `SymbolsOfV1`: from a range of a source to whether it's an object, and the names for the index | `WP-11` | `src/objects/symbols_of.npk` |
| `PORT-06` | `EditPlanV1`: from the operation to the list of `Entry` rows that the new archive has | `WP-19` | `src/edit/plan.npk` |
| `PORT-07` | `LayoutV1`: from the entries to names, index and the place of each header, for every kind | `WP-17` | `src/layout/places.npk` |
| `PORT-08` | `CommitV1`: a new file that takes the place of another in one step, or leaves nothing | `WP-18` | `src/emit/commit.npk` |

The rows that travel between them:

| Row | Fields |
| :--- | :--- |
| `Source` | path as given, descriptor or none, size, `stamp` (device, inode, size, date in nanoseconds), so that a change between two reads is noticed |
| `Member` | name, place of the header, place and length of the contents, date, owner, group, mode, `source` of the contents, place inside a nested archive or 0 |
| `Entry` | `origin` (`Old(MemberId)` or `File(SourceId)`), name to store, date, owner, group, mode, length, first symbol and how many, whether it's an object |
| `Place` | place of the header, and of the contents |

## 5. Memory and files

- A member's file is opened when its symbols are read, closed, and opened again when it's copied. So 100,000 members need three descriptors at a time. If its stamp has changed in between, that's an error (`NPKAR-FILE-004`), and not an archive whose index is about another file.
- Files are read with `pread` into buffers that are used again, not mapped. A mapped file that somebody cuts short kills the reader with a signal; a short read is an error with a name.
- Of an object, the header, the table of sections, the symbols and their names are read. 64 KiB are read at once, so one read gets most of them whole.
- Contents of more than 64 KiB are copied with `copy_file_range`, and if that doesn't work for these two files, like small ones, with `pread` and `write`. `p` sends them with `sendfile`. Each of these may copy less than was asked for, and each may give 0 at an unexpected end, which is an error.

## 6. What this asks of Nitpick

`npkar` is a test bed for the compiler, as its sisters are. This is what it uses that they use little or not at all:

| Subject | Where | What it shows |
| :--- | :--- | :--- |
| Numbers as text in fixed fields, decimal and octal, of up to 12 digits | `ar_spec`, `emit/header` | contracts on ranges, which Z3 and NIKOS decide |
| Both byte orders in one run, 16 to 64 bits | `io/bytes`, `objects/*` | casts that widen and cut, shifts within range |
| Values that come from outside and are used as places and lengths | every reader | bounds and overflow, checked when it matters |
| Five formats behind one port | `objects/symbols_of` | `pick` over an enum that has to name each case |
| Bits that don't end at bytes | `objects/bitcode` | shifts, 64-bit windows over the end of a word |
| Ownership of names that come from many files | `io/names` | the borrow checker with tables that grow while they're read |
| System calls that no library wraps: `copy_file_range`, `linkat`, `O_TMPFILE`, `utimensat`, `faccessat2` | `io/calls` | `sys` with typed errors |
| Files beyond 4 GiB | everything | no narrow number anywhere on the way |
| A stop at any moment | `emit/commit` | order of effects, `defer` on every way out |

What's learned about the compiler goes to `docs/FINDINGS.md`, as in [npkcee's](https://github.com/shaglama/npkcee/blob/main/FINDINGS.md): with a small program that shows it, and the way around it.

## 7. Known traps

| What goes wrong | How it shows in a naive archiver | What `npkar` does |
| :--- | :--- | :--- |
| **`\n` in a template string** stays two characters in Nitpick | Headers end in `` `\n `` as three bytes | Constants in `"…"`; the thin path compares bytes from the first day (`AT-07`). |
| **A name of 16 bytes** | Its slash is in the date's field | 15 bytes at most stand in a header (`case:names_up_to_15_bytes_stand_in_the_header`). |
| **Fields without a space between them** | An owner of 123456 is read together with the group | Each field is read by its own width (`case:fields_that_are_full`). |
| **The index is in front of what it points to** | Its size changes the places in it | Sizes first, then places. If the last place needs 64 bits, the index is made with 64 and the places are worked out again, once (doc 01 §3). |
| **Padding belongs to nobody** | An index made of a member's size counts it | `len` is what's in the header; `padded_len` is how far to go. |
| **macOS counts the padding** | An object has garbage at its end | Only there is the padding part of the size (doc 01 §6.2). |
| **`__.SYMDEF` in another kind of archive** | It's listed, replaced and extracted like a member | The reader knows all special names in all kinds (doc 01 §7). |
| **A thin archive names itself** | A walk without end | Nested archives are opened one level deep; an archive that contains itself is an error (`NPKAR-ARC-009`). |
| **Paths in a thin archive start at the archive** | They're right only if both are in one directory | Doc 01 §5 has the rule, with links and `..`. |
| **`ar r lib.a lib.a`** | The output is read while it's written | The new file is another one until all is copied. |
| **When an archive is written** | One that's written without need makes `make` build again; one that isn't written although a member was replaced by the same bytes does so too | It's written if a member was added, replaced, moved or deleted, and by `s` and `ranlib`, and else left alone (`case:archive_is_written_only_if_something_is_done`). |
| **Nitpick's runtime catches `SIGPIPE`** | `npkar t lib.a \| head` complains about its output | `EPIPE` on standard output ends the program without a message, with exit code 2 (`case:reader_that_goes_away`). |
| **The rights of the new file** | An archive for the group becomes private, or public | The new file gets owner, group and mode of the old one before it takes its place; where that isn't possible, the old file is filled anew (doc 02 §6). |
| **A plugin that isn't there** | GCC's slim objects have only `__gnu_lto_slim` in the index, and the link fails | GCC's and LLVM's own symbol lists are read directly (doc 03 §4, §5). |
