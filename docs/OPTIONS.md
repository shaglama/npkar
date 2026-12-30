# Operations and options

npkar takes the command line of GNU `ar` 2.46, and does the same with it. This page has all of it. Where npkar does something else, [DIFFERENCES.md](DIFFERENCES.md) says what, and why.

`tests/check_docs.py` runs each example on this page and compares what it prints. It also compares the tables with what npkar knows, so neither has an option that the other lacks.

- [How a command is written](#how-a-command-is-written)
- [Operations](#operations)
- [Modifiers and options](#modifiers-and-options)
- [Names](#names)
- [Adding and replacing](#adding-and-replacing)
- [Deleting and moving](#deleting-and-moving)
- [Looking into an archive](#looking-into-an-archive)
- [Extracting](#extracting)
- [The index](#the-index)
- [Thin archives](#thin-archives)
- [Checking](#checking)
- [Scripts](#scripts)
- [npkar-ranlib](#npkar-ranlib)
- [Variables of the environment](#variables-of-the-environment)

## How a command is written

```
npkar [-]OPERATION[MODIFIERS] [PLACE] [NUMBER] ARCHIVE [NAME...]
npkar -M < SCRIPT
npkar-ranlib [OPTIONS] ARCHIVE...
```

- The operation and its modifiers are one word of letters in any order, with or without a dash: `rcs`, `-crs` and `r -c -s` are the same.
- Exactly one operation has to be there. `s` is one if there's no other, and else a modifier.
- Options may stand anywhere. After `--`, everything is a name.
- A long option may be cut as long as it's clear which one is meant: `--out DIR`.
- `@FILE` stands for the words in FILE. Blanks and new lines part them, and quotes and backslashes work as in a shell. The file may name others.

`npkar` is `ar`. Called by a name with `ranlib` in it, it's `ranlib`. So links are all it takes to put it in the place of both, and the [README](../README.md#quick-start) shows how.

## Operations

| Letter | What it does |
| :---: | :--- |
| `r` | [Add files, or replace the members of their names.](#adding-and-replacing) |
| `q` | [Add files at the end](#adding-and-replacing), whatever is there. |
| `d` | [Delete members.](#deleting-and-moving) |
| `m` | [Move members](#deleting-and-moving) to the end, or to a place. |
| `t` | [List members.](#looking-into-an-archive) |
| `p` | [Print what members hold.](#looking-into-an-archive) |
| `x` | [Write members to files.](#extracting) |
| `s` | [Make the index anew](#the-index), as `ranlib` does. |
| `M` | [Do a script](#scripts) from standard input. |
| `--check` | [Look for faults](#checking) in archives. |

## Modifiers and options

| Option | With | Effect |
| :--- | :--- | :--- |
| `a`, `b`, `i` | `r`, `q`, `m` | Put members after the member PLACE (`a`), or before it (`b` and `i`). On the command line, PLACE stands before the archive. |
| `c` | `r`, `q` | Say nothing when the archive is new. |
| `D` | all that write | Store no dates, owners and modes of files, so that the same objects always make the same archive. This is the default. |
| `U` | all that write | Store them, and give the index the date of now. |
| `f` | all | Cut names to 15 bytes, for programs that can't read long ones. |
| `L` | `q` | Add the members of the archives that are named, and not the archives. |
| `N` | `d`, `x` | Take the NUMBERth member of a name, counted from 1. On the command line, NUMBER stands before the archive. |
| `o` | `x` | Give files the dates of their members. |
| `O` | `t` | Show where the contents of each member begin. |
| `P` | all | Store and compare whole paths, and not only their last parts. |
| `s` | all that write | Make an index. This is the default. |
| `S` | all that write | Make none, and drop one that's there. |
| `T`, `--thin` | all that write | [An archive that only names its members.](#thin-archives) |
| `u` | `r` | Replace members by newer files only. Without `U` members have no dates, and any file is newer; a warning says so. |
| `v` | all | Say what's done. |
| `l TEXT`, `--record-libdeps TEXT` | `r`, `q` | Store TEXT, the options that a linker needs for this library, as the member `__.LIBDEP`. |
| `--output DIR` | `x` | Write files to this directory. It has to be there. |
| `--format KIND` | all that write | [The kind of archive](FORMATS.md): `gnu`, `bsd`, `darwin`, `coff`, or `default`, which says nothing. |
| `--json` | `t` | List members and index as [JSON](#as-json). |
| `--json-diag`, `--json-diag=FILE` | all | Write messages as [JSON](DIAGNOSTICS.md#the-json-report), to standard error or to a file. A file that's there is only written over if it's empty or an earlier report. |
| `--plugin NAME` | all | No effect. npkar needs no plugin for the code of GCC and LLVM. |
| `--target NAME` | all | No effect. npkar knows all kinds of objects anyway. |
| `V`, `--version` | | Print the version, and end. |
| `h`, `--help` | | Print all of this in short, and end. |

An unknown letter or option is an error, and so are `N`, `L`, `u` and `--json` with an operation that they don't go with, and any modifier but `v` with `--check`. Other modifiers that don't fit have no effect, as with GNU `ar`.

## Names

A member has the last part of its file's path as its name. With `P` it has the whole path.

If an archive has several members of one name, a word on the command line means the first of them that this command hasn't dealt with yet. So `d` with one name twice deletes two:

```console
$ npkar qc libwork.a one.o two.o one.o
$ npkar d libwork.a one.o
$ npkar t libwork.a
two.o
one.o
```

With `N` it's the one with this number:

```console
$ npkar q libwork.a two.o
$ npkar dN 2 libwork.a two.o
$ npkar t libwork.a
two.o
one.o
```

A name that isn't there is worth a warning from `t`, `p` and `x`, nothing from `d` without `v`, and an error from `m`.

## Adding and replacing

`r` replaces the member of the same name, which keeps its place, and adds what's new at the end:

```console
$ npkar rcv libwork.a one.o two.o
a - one.o
a - two.o
$ npkar rv libwork.a one.o three.o
r - one.o
a - three.o
```

The archive is made if it isn't there, with a message unless `c` is given:

```console
$ npkar r libother.a notes.txt
npkar: NPKAR-FILE-006 [Note] creating libother.a
```

With PLACE, new members and replaced ones go there:

```console
$ npkar rb two.o libwork.a notes.txt
$ npkar t libwork.a
one.o
notes.txt
two.o
three.o
```

Of several files, `rb PLACE` keeps the order. `ra PLACE` puts each right after PLACE, so they end up in the opposite order, as with GNU `ar`. If there's no member called PLACE, they go to the end, without a word about it.

`q` replaces nothing. With `L`, archives stand for their members, which is how one library is made of several:

```console
$ npkar qcL libboth.a libwork.a libother.a
$ npkar t libboth.a
one.o
notes.txt
two.o
three.o
notes.txt
```

If a file can't be read, the archive stays as it was. It's never seen half written: the new one takes the place of the old one in one step. [ARCHITECTURE.md](ARCHITECTURE.md#putting-it-in-place) says where that isn't possible.

## Deleting and moving

```console
$ npkar rc libwork.a one.o two.o three.o
$ npkar dv libwork.a one.o four.o
d - one.o
No member named `four.o'
$ npkar mv libwork.a two.o
m - two.o
$ npkar mb three.o libwork.a two.o
$ npkar t libwork.a
two.o
three.o
```

## Looking into an archive

`t` prints the names, one a line. With `v` there are the mode, the owner, the size and the date, and with `O` the place where the contents begin:

```console
$ npkar rcU libwork.a one.o notes.txt
$ TZ=UTC npkar tv libwork.a
rw-r--r-- 1000/1000    488 Sep  9 01:46 2001 one.o
rw-r--r-- 1000/1000     11 Sep  9 01:46 2001 notes.txt
$ npkar tO libwork.a one.o
one.o 0x8c
```

Dates are those of the local time zone. `p` prints contents, and with `v` the names too:

```console
$ npkar p libwork.a notes.txt
some notes
$ npkar pv libwork.a notes.txt

<notes.txt>

some notes
```

### As JSON

`t --json` prints all there is to know about an archive: each member with its fields and places, and the index. With names, it's about these members only.

```console
$ npkar rc libsmall.a two.o
$ npkar t --json libsmall.a
{"archive": "libsmall.a", "kind": "Gnu", "size": 628,
 "members": [
  {"name": "two.o", "header": 80, "contents": 140, "size": 488, "date": 0, "owner": 0, "group": 0, "mode": "644"}],
 "index": {"bits": 32, "symbols": [
  {"name": "two", "member": 0}]}}
```

| Field | What it is |
| :--- | :--- |
| `archive`, `size` | the path as it was given, and how many bytes the file has |
| `kind` | `Gnu`, `GnuThin`, `Bsd`, `Darwin` or `Coff` ([FORMATS.md](FORMATS.md)) |
| `name` | the member's name. Bytes that are no UTF-8 stand as `\udc80` to `\udcff`, as Python has them |
| `header`, `contents` | where the member's header is in the file, and what it holds. A thin archive has no contents |
| `path`, `inside` | in a thin archive: the path of the file from here, and if that's an archive, where the member's header is in it |
| `size`, `date`, `owner`, `group`, `mode` | the fields of the header, the mode in octal |
| `index` | `null` if there's none, or how many bits its numbers have, and its symbols with the number of their member in this list, from 0. An archive of Windows with code for ARM64EC has a list `ecSymbols` as well |

The schema is `ArchiveListingV1` in [npkar-contracts.schema.json](../roadmap/plan/npkar-contracts.schema.json).

## Extracting

Each member becomes a file of its name in the current directory, or in that of `--output`. Without names, all are written. Files that are there are written over.

```console
$ npkar rc libwork.a one.o two.o notes.txt
$ mkdir out
$ npkar xv --output out libwork.a two.o notes.txt
x - out/two.o
x - out/notes.txt
$ ls out
notes.txt
two.o
```

If a member's name has directories in it, as after `P`, these have to be there. A member can't lead out of the directory: of `/etc/passwd` or `../../x` only the last part is taken, with a warning. If writing fails half way, no half of a file is left.

## The index

The index is what a linker goes by: it says which member has which symbol. Whatever changes an archive makes it anew, so `ranlib` isn't needed after `npkar`. It does no harm either.

```console
$ npkar rcS libwork.a one.o two.o
$ npkar --check libwork.a
npkar: NPKAR-ARC-016 [Error] libwork.a: --check found a fault: there's no index, though members have symbols: 2
$ npkar s libwork.a
$ npkar --check libwork.a
```

npkar finds the symbols in objects of Linux and the BSDs (ELF), Windows (COFF, also `/bigobj` and import libraries) and macOS (Mach-O), for any processor, and in what GCC and Clang write for link-time optimization. Members that are no objects aren't in it.

## Thin archives

A thin archive has the paths of its members in it and not their contents. It's small and quick to make, and of use as long as the files stay where they are. The kernel of Linux is built with such archives.

```console
$ npkar rcT libthin.a one.o notes.txt
$ npkar p libthin.a notes.txt
some notes
$ npkar r libthin.a two.o
npkar: NPKAR-ARC-007 [Error] libthin.a: can't change between thin and ordinary: it's thin, and only T adds files to it
```

`T` has to be given with each change that adds files. Paths count from the archive. If a library is added to a thin archive, its members are named one by one. `x` is refused, since the files are there already.

To make an ordinary archive of a thin one: `npkar qcL libfull.a libthin.a`.

## Checking

`--check` reads all of each archive and says what's wrong with it. It writes nothing. The exit code is 0 if there's nothing to say, 1 if there is, and 2 if an archive can't be read at all.

```console
$ npkar rc libwork.a one.o two.o
$ npkar --check libwork.a
$ npkar rcT libthin.a one.o two.o
$ rm two.o
$ npkar --check libwork.a libthin.a
npkar: NPKAR-ARC-016 [Error] libthin.a: two.o: member at 222: --check found a fault: its file can't be read: No such file or directory
```

It finds fields that are no numbers, padding of other bytes, names that a reader could take for something else, an index that isn't the one that `s` would make, and files that a thin archive misses or whose size has changed. [The plan](../roadmap/plan/02-COMMAND-LINE-AND-OPERATIONS-SPEC.md#83---check) has the whole list, and what's no fault since some archiver writes it on purpose.

## Scripts

`-M` reads commands in the language of the MRI librarian, one on each line. This joins two libraries into one:

```console
$ npkar rc libone.a one.o
$ npkar rc libtwo.a two.o three.o
$ printf 'create libboth.a\naddlib libone.a\naddlib libtwo.a\nsave\nend\n' | npkar -M
$ npkar t libboth.a
three.o
two.o
one.o
```

| Command | What it does |
| :--- | :--- |
| `CREATE FILE` | Begin a new archive, which replaces whatever is there when it's saved. |
| `CREATETHIN FILE` | The same, thin. |
| `OPEN FILE` | Begin with an archive that's there. |
| `ADDMOD FILE, …` | Add files at the front, in their order. |
| `ADDLIB FILE` | Add all members of an archive, each at the front, so in the opposite order. |
| `ADDLIB FILE (NAME, …)` | Add these members at the front, in the order of the list. |
| `DELETE NAME, …` | Delete all members of these names. |
| `REPLACE FILE, …` | Replace all members of these names. |
| `EXTRACT NAME, …` | Write members to the current directory. |
| `LIST` | Print the name of the archive and its members. |
| `DIRECTORY FILE [(NAME, …)] [OUTPUT]` | Print the table of an archive, or write it to a file. That can't be an archive or an object. |
| `VERBOSE` | Longer tables from here on, or shorter ones again. |
| `CLEAR` | Throw away all members. |
| `SAVE` | Write the archive, and close it. |
| `END` | The end. What isn't saved is lost. |

Large and small letters are the same. Spaces and commas part names. `*` or `;` begins a comment, and a `+` at the end of a line takes the next one in. The first mistake ends the script with an error and the number of its line, and nothing is saved from there on.

## npkar-ranlib

`ranlib ARCHIVE...` makes the index of each archive, as `npkar s ARCHIVE` does.

| Option | Effect |
| :--- | :--- |
| `-D` | Give the index the date 0. This is the default. |
| `-U` | Give it the date of now. |
| `-t` | Only give the archive the date of now. |
| `--json-diag`, `--json-diag=FILE` | Write messages as JSON. |
| `--plugin NAME` | No effect. |
| `-v`, `-V`, `--version` | Print the version, and end. |
| `-h`, `-H`, `--help` | Print the options, and end. |

## Variables of the environment

| Variable | Effect |
| :--- | :--- |
| `SOURCE_DATE_EPOCH` | With `U`: new members get this date, in seconds since 1970, and not the one that their file has. |
| `TZ`, `TZDIR` | The time zone in which `tv` shows dates, and where the files of zones are. |
| `POSIXLY_CORRECT` | If it's there, the first word that's no option ends the options. |
| `SYM64_THRESHOLD` | For tests: from this place in an archive on, its index gets numbers of 64 bits. Without it that's 4 GiB. |
