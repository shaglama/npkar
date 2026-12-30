# Kinds of archives

There are five kinds. In all of them each member has a header of 60 bytes, but they store long names and the index in different ways, and a linker for one system may not take the kind of another.

| Kind | `--format` | Made for | Long names | Index |
| :--- | :--- | :--- | :--- | :--- |
| `Gnu` | `gnu` | Linux, and most others | in a table | places and names |
| `GnuThin` | with `T` | Linux | in a table, as paths | the same |
| `Bsd` | `bsd` | FreeBSD, NetBSD and OpenBSD | in front of the contents | `__.SYMDEF` |
| `Darwin` | `darwin` | macOS and iOS | the same | the same, and contents begin and end at multiples of 8 |
| `Coff` | `coff` | Windows | in a table | two, one of them sorted by name, and a third one for ARM64EC |

`npkar t --json` says of which kind an archive is, as far as that shows: see [below](#which-one-you-get). `tests/check_docs.py` runs the examples on this page.

## Which one you get

- **A new archive** is of the usual kind, or of that of macOS if its first member is an object of macOS.
- **An archive that's there** keeps its kind when it's changed.
- **`--format`** chooses another, for a new one as well as for one that's there. Only a thin archive stays thin.

The objects may be for any system: `--format coff` with objects of Linux is an archive of Windows' kind all the same. But two kinds can only be told by what's in them:

- **`darwin` without any object of macOS** looks like `bsd`. npkar takes it for that, says so with `--json`, and writes that kind when it's changed.
- **`coff` with `S`**, so without its indexes, looks like `gnu`.

Give `--format` again when you change such an archive. `llvm-ar` takes them the same way.

## Which linker takes which

Each linker was given a library of each kind that npkar made, with objects for its own system. `tests/links.py` tries it again with each change.

| Linker | `Gnu` | `GnuThin` | `Bsd` | `Darwin` | `Coff` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| GNU `ld` 2.46 | yes | yes | no | no | yes |
| `ld.lld` 20 | yes | yes | yes | yes | yes |
| npkld 0.1.0 | yes | yes | no | no | no |
| `lld-link` 20 | yes | yes | yes | yes | yes |
| `ld64.lld` 20 | yes | yes | yes | yes | yes |

The linkers of Microsoft, Apple and the BSDs couldn't be tried here. By what's public about them, Microsoft's wants `coff`, Apple's `darwin`, and those of the BSDs, which are GNU's and LLVM's, take the usual kind too.

## From one kind to another

`s` with `--format` writes the archive again in the other kind, and leaves members and their order alone:

```console
$ npkar rc libwork.a one.o two.o
$ npkar t --json libwork.a | head -n 1
{"archive": "libwork.a", "kind": "Gnu", "size": 1184,
$ npkar s --format bsd libwork.a
$ npkar t --json libwork.a | head -n 1
{"archive": "libwork.a", "kind": "Bsd", "size": 1232,
```

A thin archive becomes an ordinary one with `L`, which adds the members of an archive to another:

```console
$ npkar rcT libthin.a one.o two.o
$ npkar qcL libfull.a libthin.a
$ npkar t libfull.a
one.o
two.o
```

## Archives without an index

A linker looks into the index and nowhere else, or says that there's none. `S` leaves it out on purpose, as the kernel of Linux does for archives that are linked as a whole. `npkar s` makes one, and `npkar --check` tells you if an archive lacks it.

## Large archives

If a member that has symbols begins beyond 4 GiB, the index gets numbers of 64 bits. That's called `/SYM64/`, or `__.SYMDEF_64` for macOS, and linkers of these systems read it. An archive of 4.4 GB was tried, and it's the one that GNU `ar` makes. One member can have 9,999,999,999 bytes.

What every byte means is in [the plan](../roadmap/plan/01-ARCHIVE-FORMATS-SPEC.md).
