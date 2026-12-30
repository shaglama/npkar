# Messages and exit codes

Every message has a code that stays the same between versions, so scripts can rely on it. `tests/check_docs.py` compares this page with [`src/contracts/diag_catalog.npk`](../src/contracts/diag_catalog.npk), where all of them come from.

- [What a message looks like](#what-a-message-looks-like)
- [Exit codes](#exit-codes)
- [The JSON report](#the-json-report)
- [The command line](#the-command-line)
- [Files](#files)
- [Archives](#archives)
- [Objects](#objects)
- [Scripts](#scripts)
- [npkar itself](#npkar-itself)

## What a message looks like

```console
$ npkar t libmissing.a
npkar: NPKAR-FILE-005 [Fatal] libmissing.a: the archive isn't there
$ head -c 100 one.o > libodd.a
$ npkar t libodd.a
npkar: NPKAR-ARC-001 [Error] libodd.a: is no archive
```

The code and the severity come first, then the archive or file, the member or the place in the archive if it's about one, the text of the code, and details after a colon. Messages go to standard error, when everything is on standard output that belongs there.

| Severity | Meaning |
| :--- | :--- |
| Note | Something you may want to know. |
| Warning | The work is done, but maybe not as you meant it. |
| Error | Something is wrong with an archive, an object or a script. |
| Fatal | Something is wrong with the command line, or a file can't be read or written. |

If a command that changes an archive fails, the archive is what it was. There are two exceptions: `NPKAR-FILE-007` says where the new one is, and what a script has saved before its mistake stays.

## Exit codes

| Code | Meaning |
| :---: | :--- |
| 0 | Done, maybe with notes or warnings. |
| 1 | An error: an archive, an object or a script is wrong. |
| 2 | The command line, or a file that can't be read or written. If there's an error as well, the code is 1. |
| 3 | A defect of npkar, or no memory. |

GNU `ar` has 1 for nearly everything and 9 for some missing files.

## The JSON report

`--json-diag` writes one report to standard error in the place of the text. `--json-diag=FILE` writes it to a file and leaves the text where it is. If FILE is there already and is neither empty nor an earlier report, that's an error, so that a word in the wrong place costs nobody an archive.

```console
$ npkar --json-diag t libmissing.a
{"archiverVersion": "0.1.0-dev", "archive": "libmissing.a", "operation": "List", "exitCode": 2, "diagnostics": [{"code": "NPKAR-FILE-005", "severity": "Fatal", "message": "the archive isn't there", "file": "libmissing.a"}]}
```

| Field | What it is |
| :--- | :--- |
| `archiverVersion`, `archive`, `operation`, `exitCode` | npkar's version, what it was asked for, and how it ended |
| `diagnostics` | all messages in their order, or none |
| `code`, `severity`, `message` | as in the text, details included |
| `file`, `member`, `offset`, `line` | what it's about, as far as that's known: a file, a member of it, the place of a header in it, the line of a script |

There's a report also if all went well. The schema is `DiagnosticReportV1` in [npkar-contracts.schema.json](../roadmap/plan/npkar-contracts.schema.json).

## The command line

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-CLI-001` | Fatal | no operation given | One of `r`, `q`, `d`, `m`, `t`, `p`, `x`, `s`, `-M` or `--check` has to be there. `npkar --help` shows them. |
| `NPKAR-CLI-002` | Fatal | two operations given | Only `s` goes with another one. `mr`, for instance, are two. |
| `NPKAR-CLI-003` | Fatal | unknown option | The first word is the operation, if it has no dash too: a file can't stand there. A long option that's cut has to be clear. |
| `NPKAR-CLI-004` | Fatal | no archive given | The archive comes after the letters, and after PLACE and NUMBER if there are any. |
| `NPKAR-CLI-005` | Fatal | this modifier doesn't go with this operation | `N` goes with `d` and `x`, `u` with `r`, `L` with `q`, `--json` with `t` alone, `--check` with nothing but `v`, and `T` with the usual kind only, not with `--format bsd` and the like. |
| `NPKAR-CLI-006` | Fatal | a word is missing | `a`, `b` and `i` want the name of a member in front of the archive, `N` a number, and `--output`, `--format` and `l` a value. |
| `NPKAR-CLI-007` | Fatal | NUMBER must be a number from 1 | It counts members of one name, the first being 1. |
| `NPKAR-CLI-008` | Fatal | unknown kind of archive | There are `gnu`, `bsd`, `darwin`, `coff` and `default`. |
| `NPKAR-CLI-009` | Fatal | too many files of words, or one that names itself | An `@FILE` names a directory, or files that name each other without end. |
| `NPKAR-CLI-010` | Warning | `u' can't tell what's newer | Without `U`, members have no dates, so every file is newer. Give `U` each time, or leave out `u`. |

## Files

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-FILE-001` | Fatal | can't be read | The system's reason follows. Nothing was changed. |
| `NPKAR-FILE-002` | Fatal | can't be written | The same. For a new archive, the directory has to be writable. |
| `NPKAR-FILE-003` | Fatal | is a directory, or nothing that can be a member | Only files can be members, and devices as empty ones. |
| `NPKAR-FILE-004` | Fatal | was changed while it was read | Another program wrote to an object or to the archive meanwhile. In a build, a rule lacks a dependency. |
| `NPKAR-FILE-005` | Fatal | the archive isn't there | `r`, `q`, `d` and `m` make one, the others don't. |
| `NPKAR-FILE-006` | Note | creating | A new archive was made. `c` leaves this out. |
| `NPKAR-FILE-007` | Fatal | couldn't be filled anew; the finished copy is at | The archive has a second name or an owner that can't be kept, so it was filled anew, and that failed half way. The new archive is whole in the file that the message names: move it to its place. |
| `NPKAR-FILE-008` | Warning | was locked by another program for half a minute, and npkar went on without waiting for it | Another npkar works on a very large archive, or a program holds a lock and doesn't give it back. If the archive changes before npkar is done, that's an error and nothing is lost. |

## Archives

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-ARC-001` | Error | is no archive | The file begins with something else, or is empty. npkar doesn't write over it. |
| `NPKAR-ARC-002` | Error | is an archive of a kind that isn't supported | It's one of AIX. |
| `NPKAR-ARC-003` | Error | ends inside a member or its header | The file was cut off, by a full disk or an archiver that was stopped. Make it again. |
| `NPKAR-ARC-004` | Error | damaged header | The place in the file and what's wrong follow. Make the archive again. |
| `NPKAR-ARC-005` | Warning | no member of this name | Names are compared without their directory, unless `P` is given. |
| `NPKAR-ARC-006` | Error | no member of this name to move | The same. |
| `NPKAR-ARC-007` | Error | can't change between thin and ordinary | Which of the two it is follows. Give `T` to add files to a thin archive, and leave it out with an ordinary one. |
| `NPKAR-ARC-008` | Warning | a field of the header is no number | A date, owner or mode counts as 0. `--check` says which. |
| `NPKAR-ARC-009` | Error | contains itself | A thin archive names itself, so there's no end to it. |
| `NPKAR-ARC-010` | Error | a number doesn't fit into its field | A member has more than 9,999,999,999 bytes, or a date is far off. |
| `NPKAR-ARC-011` | Error | too many members for this kind | An archive of Windows can have 65,535. |
| `NPKAR-ARC-012` | Error | is thin and stays so, and --format names another kind | Thin archives are of the usual kind only. |
| `NPKAR-ARC-013` | Error | members of a thin archive can't be extracted | The files are there already. `t` shows where. |
| `NPKAR-ARC-014` | Warning | the name was cut to its last part | `x` found one that would have led out of the directory. Or a path has a newline after a slash, which no reader would find again. |
| `NPKAR-ARC-015` | Error | nothing is left of the member's name | It's `..`, or ends in a slash, and can't be the name of a file. `p` prints such a member. |
| `NPKAR-ARC-016` | Error | --check found a fault | What it is follows. [Checking](OPTIONS.md#checking) has more. |
| `NPKAR-ARC-017` | Warning | the owner or group doesn't fit into its field and is stored as 0 | It's above 999,999. Without `U` owners aren't stored at all. |
| `NPKAR-ARC-018` | Error | has no index | `ranlib -t` only changes the date. Leave out `-t` to make one. |
| `NPKAR-ARC-019` | Error | is called like an index, and would be taken for one if none is in front of it | The first member of an archive of the BSDs or macOS can't be called `__.SYMDEF` with `S`. Leave out `S`, or put another member first. |
| `NPKAR-ARC-020` | Warning | is a special member that only Microsoft's tools can make, and it's left out | `/<HYBRIDMAP>/` and `/<XFGHASHMAP>/` say something to Microsoft's linker. Change such a library with `lib.exe` if you need them. |

## Objects

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-OBJ-001` | Warning | holds assembly with macros or conditions, so the index may lack symbols, or have some that aren't there | It's LLVM's own code with assembly outside of functions. If the linker misses a symbol, compile this file without `-flto`. |

## Scripts

They have the number of the line.

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-SCR-001` | Error | unknown command | [Scripts](OPTIONS.md#scripts) has all of them. |
| `NPKAR-SCR-002` | Error | a name is missing, or a bracket | |
| `NPKAR-SCR-003` | Error | no archive is open | `CREATE` or `OPEN` comes first, and again after `SAVE`. |
| `NPKAR-SCR-004` | Error | no member of this name | `DELETE` wants one that's there. |
| `NPKAR-SCR-005` | Warning | not a member yet, and added | `REPLACE` found nothing to replace. |
| `NPKAR-SCR-006` | Error | a name too many, or a bracket | |

## npkar itself

| Code | Severity | Text | What helps |
| :--- | :--- | :--- | :--- |
| `NPKAR-GEN-001` | Fatal | a defect of npkar, or no memory | If there's enough memory, please [report it](https://github.com/shaglama/npkar/issues) with the command and the archive. |
