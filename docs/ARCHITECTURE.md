# How npkar is built

This page is for people who want to change npkar, or to find out why it does what it does. What an archiver has to do, down to single bytes, is in [the plan](../roadmap/plan/README.md), and comments in the code name its documents: "plan doc 02 §6".

- [The way of a command](#the-way-of-a-command)
- [One session, flat tables](#one-session-flat-tables)
- [Reading](#reading)
- [Changing](#changing)
- [The layout](#the-layout)
- [Putting it in place](#putting-it-in-place)
- [Symbols](#symbols)
- [Memory](#memory)
- [Messages](#messages)
- [Rules the code keeps](#rules-the-code-keeps)
- [The source files](#the-source-files)
- [How to add something](#how-to-add-something)

## The way of a command

```
the command line, files of words, scripts         driver/cli, words_file, script
  │
  ▼  what's there: the kind, the members,         read/archive, head, names_*, thin
  │  the long names. Nothing is believed
  │
  ├─ t, p, x, --check end here                    list/*, check/*
  │
  ▼  what is wanted: a list of entries, each a    edit/plan, and add, remove, moving
  │  member that was there or a file
  ▼  the symbols of each object                   objects/symbols_of and the five formats
  ▼  where each name, header and index goes       layout/places, index, name_places
  ▼  a new file beside the old one                emit/writer, header, copy
  ▼  one step puts it in place                    emit/commit
```

`run` in [`src/npkar.npk`](../src/npkar.npk) is the whole of it. Two rules shape it:

- **Decide before writing.** Everything that can fail because of an input fails before the new file is begun: a missing file, a damaged archive, a number that doesn't fit into its field. After that only the disk can fail, and the old archive is still there then.
- **Never hold contents.** npkar reads headers, names and symbols. Contents go from file to file in the kernel. So its memory depends on the number of members and not on their size.

## One session, flat tables

There's one `Session` ([`contracts/session.npk`](../src/contracts/session.npk)), with the options and a few tables: names, sources, members, entries, symbols, places, messages. Rows refer to each other by numbers with a type of their own, `NameId` or `MemberId`, of which 0 means none ([`contracts/handles.npk`](../src/contracts/handles.npk)). So nothing points into a table that may move, and a number for one table can't be used for another by mistake.

| Row | What it is |
| :--- | :--- |
| `Source` | a file that's read: its path, its descriptor while it's open, and its stamp, by which a change is noticed |
| `Member` | a member of the archive that's there: its name, its fields, and where header and contents are |
| `Entry` | a member of the new archive, which comes from a `Member`, from a file, or from the text of `l` |
| `Place` | where an entry's header and contents are going to be |

## Reading

`open_archive` ([`read/archive.npk`](../src/read/archive.npk)) walks from header to header and makes a row for each member. Every size is held against what's left of the file before it's used, and each step is 60 bytes at least, so the walk ends whatever is in the file. An archive is read as a whole or not at all: nothing of it is listed when it's damaged further on.

The kind is found out on the way: the first thing that only one kind has decides ([`read/kind.npk`](../src/read/kind.npk)). The index is passed over. Whatever changes the archive makes a new one, so an index that's wrong does no harm; only `t --json` and `--check` look into it.

A thin archive has no contents. [`read/thin.npk`](../src/read/thin.npk) finds the file of a member when somebody asks for it, and if that's in another archive, its header there.

## Changing

`plan_for` ([`edit/plan.npk`](../src/edit/plan.npk)) makes a chain of the members that are there. `r`, `q`, `d` and `m`, and each command of a script, take some out, put some in or move them. At the end the chain is the list of entries. If nothing has changed, nothing is written.

Which member a word on the command line means is decided in one place ([`edit/select.npk`](../src/edit/select.npk)), by a hash table.

## The layout

The index stands in front of the members and says where they are, so its length has to be known before any place is. It follows from the number of symbols and the length of their names. `lay_out` ([`layout/places.npk`](../src/layout/places.npk)) works it out first, then the places. If the last one needs 64 bits, the index gets wider numbers and everything is worked out once more; since places only grow by that, twice is enough.

What the five kinds have of their own is a row of properties for each ([`layout/traits.npk`](../src/layout/traits.npk)): which index, where names stand, how much is filled up. All else in the layout and the writer is the same for them.

The arithmetic in [`contracts/ar_spec.npk`](../src/contracts/ar_spec.npk) and [`layout/sizes.npk`](../src/layout/sizes.npk) has `requires` and `ensures`, which Z3 decides for every number there is, and NIKOS shows that none of its checks can stop the program.

## Putting it in place

The new archive is written to a file without a name (`O_TMPFILE`) in the same directory. When it's whole, it gets the old one's owner, mode and attributes, a name beside it, and is moved over it with `rename`. Whoever looks sees the old archive or the new one. If npkar is stopped before that, nothing is left of the new one, but for one case: between getting its name and being moved, a kill leaves a file `.npkar-PID-N` beside the archive. The old archive is whole then, and the file can be deleted. Where the file system has no files without a name, that holds for the whole time of writing.

An archive that has a second name, or an owner or attributes that can't be given to another file, is filled anew from the finished copy, as GNU `ar` does with all. If that fails half way, the copy stays, and a message says where.

If the archive has changed since it was read, that's an error, and the other program's version stays. Several npkars take turns by a lock on the file ([`edit/turns.npk`](../src/edit/turns.npk)). They wait for half a minute at most, and go on with a warning then.

[`emit/commit.npk`](../src/emit/commit.npk) has all of this, and [`tests/stopping.py`](../tests/stopping.py) stops it at each system call.

## Symbols

`symbols_of` ([`objects/symbols_of.npk`](../src/objects/symbols_of.npk)) takes a range of a file and says whether it's an object, and which names it offers to a linker. It has five readers: ELF, COFF, Mach-O, the list in GCC's own code, and LLVM's bitcode. What begins like an object but can't be read to its end is a file like any other.

The order of names is that of the object's own table, as with GNU `ar`, so the index has the same bytes.

## Memory

Names, the window through which files are read, and what's to be written each have a range of addresses of their own ([`io/region.npk`](../src/io/region.npk)). It's reserved in one piece and gets memory as it's needed. So nothing in it ever moves, and a view of a name stays good. Files are read with `pread` and not mapped: if somebody cuts a mapped file short, that kills the reader.

## Messages

Each is a row with a number from [`contracts/diag_catalog.npk`](../src/contracts/diag_catalog.npk), which has its severity and text. They're kept until the end, so they come after what goes to standard output, and the worst of them gives the exit code. `failsafe` in `npkar.npk` turns each stop of the runtime into the exit code 3.

## Rules the code keeps

- A function that can go wrong says so in its result, and its caller deals with it.
- A length from a file is held against what's left before anything is added to it.
- What GNU `ar` does is found out by trying it, and the case that shows it comes first. Its source is never read.
- Where npkar does something else, there's a letter for the reason, a case, and a row in the plan.
- A module is called like its file.

## The source files

| Folder | File | What's in it |
| :--- | :--- | :--- |
| `src` | `npkar.npk` | the way of a command, exit codes, what happens when the runtime stops |
| `contracts` | `ar_spec.npk` | the arithmetic of fields, padding and places, with its proofs |
| | `formats.npk` | the constants of all formats |
| | `handles.npk`, `rows.npk`, `session.npk` | the numbers, the rows and the tables |
| | `diag_catalog.npk` | every message |
| `driver` | `cli.npk`, `usage.npk`, `words_file.npk` | the command line, the table of options that it and `--help` go by, `@FILE` |
| | `ranlib.npk` | the options of `ranlib` |
| | `script.npk`, `script_words.npk` | `-M`: the commands, and the lines and words |
| | `messages.npk` | messages as text and as JSON |
| `io` | `calls.npk`, `environment.npk` | system calls and variables |
| | `region.npk`, `bytes.npk` | memory that doesn't move, numbers of either byte order |
| | `source.npk`, `text.npk`, `json.npk` | files that are read, output, JSON |
| | `names.npk`, `by_name.npk`, `paths.npk`, `attributes.npk` | names, a table that finds things by them, paths, extended attributes |
| `read` | `archive.npk`, `head.npk`, `number.npk`, `found.npk` | from a file to its members |
| | `kind.npk`, `names_gnu.npk`, `names_bsd.npk` | the kinds, and how each stores names |
| | `thin.npk` | members that are elsewhere |
| | `symbols_listed.npk` | what an index says |
| `list` | `table.npk`, `clock.npk`, `listing.npk` | `t`, local time, `t --json` |
| | `contents.npk`, `extract.npk` | `p` and `x` |
| `check` | `check.npk`, `check_index.npk` | `--check` |
| `edit` | `plan.npk`, `change.npk` | the members of the new archive, and the way from there to a file |
| | `add.npk`, `remove.npk`, `moving.npk`, `reindex.npk` | `r` and `q`, `d`, `m`, `s` |
| | `select.npk` | which member a word means |
| | `kinds.npk`, `libraries.npk` | the kind of the new archive, archives whose members are added |
| | `turns.npk` | several npkars at one archive |
| `objects` | `symbols_of.npk` | which reader to ask |
| | `elf.npk`, `coff.npk`, `macho.npk` | objects of Linux and the BSDs, of Windows, of macOS |
| | `gcc.npk`, `bitcode.npk`, `bit_stream.npk`, `assembly.npk`, `arguments.npk` | the code of GCC and of LLVM, assembly in it, and functions whose names say how they're called |
| `layout` | `places.npk`, `sizes.npk`, `traits.npk` | where everything goes |
| | `index.npk`, `second_index.npk`, `third_index.npk` | the index, and the two that only Windows has |
| | `name_places.npk`, `thin_names.npk` | names in headers and tables, and the way to a file |
| `emit` | `writer.npk`, `header.npk`, `copy.npk` | the bytes of the new archive |
| | `commit.npk` | the one step |

## How to add something

**An option**: a row in `driver/usage.npk`, a field in `Options`, and a line in `do_option` of `driver/cli.npk`. `--help` shows it then, and `tests/check_docs.py` asks for it in [OPTIONS.md](OPTIONS.md).

**A format of objects**: a reader in `objects/` that adds names to `s.symbols` and says whether it could, and a branch in `symbols_of.npk`. `tests/objects.py` makes objects for it, and `tests/units` and `tests/malformed.py` try them, good and damaged.

**A kind of archive**: a row in `layout/traits.npk`, its index in `layout/index.npk`, its names in `read/`, and in `read/kind.npk` how to tell it. `tests/model.py` writes one for the tests, and `tests/ar_audit.py` reads it.

In each case, [TESTING.md](TESTING.md) says how to write the test that comes first.
