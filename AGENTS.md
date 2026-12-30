# Working on npkar

An archiver (`ar` and `ranlib`) in Nitpick. The plan is the source of truth: **[roadmap/plan/05](roadmap/plan/05-MASTER-PARALLEL-EXECUTION-PLAN.md) says what comes next and how a package is begun, built, ended and merged.** Start there, whatever you're about to do.

| When you | read |
| :--- | :--- |
| begin or end a package, or repair a fault | doc 05 §5, and the package's card in [doc 06](roadmap/plan/06-WORK-PACKAGE-CARDS.md) |
| wonder what npkar should do in some case | [doc 00 §2](roadmap/plan/00-ARCHITECTURE-AND-NITPICK-STRESS-MATRIX.md), then try it: `tests/cases/run.py --tool gnu` |
| write or change a test | [docs/TESTING.md](docs/TESTING.md) |
| want to change a port, a pin, a difference, or anything outside this repository | doc 05 §5.6: ask first |

```bash
export LLVM_BIN=/usr/lib/llvm-20/bin NIKOS_BIN=~/.local/nikos/bin
scripts/verify_all.sh --quick                 # before each push
python3 tests/cases/run.py --tool gnu WORD    # what GNU ar does
```

## Clean room

Run the reference programs as often as you like; leave the source of binutils, LLVM and other archivers closed. If you have read it, say so and let somebody else write that part. The sister repositories `../npkld`, `../npkcee`, `../npkasm` and `../npkmake` are read, copied from with the commit named, and never written to.

## Nitpick

The language: `.nitpick/meta/specs/`, and the [guides](https://github.com/alternative-intelligence-cp/nitpick-docs), above all the cheat sheet. The code of `../npkld/src` shows the style. What's known to cost time:

- `"…\n"` is a newline. In a template, `` `…\n` ``, it's a backslash and an n: write `` `…` + "\n" ``.
- A call of a function that `never fails` has `raw`, `drop` or `discard` in front.
- `is (c) : a : b` needs brackets after an operator and in the range of a `for`.
- Every `while` has `decreases` or `unbounded`; with the latter, a comment says why it ends.
- In an `ensures`, write `old(n)` for a parameter, or a caller's proof learns nothing from it. [docs/FINDINGS.md](docs/FINDINGS.md) has more of this kind.
- Numbers trap when they overflow. Check a length from a file against what's left (`len > end - at`) before you add to it.
- `failsafe` names every error that can reach it. The compiler lists what's missing.
- `error`, `end`, `with` and other keywords can't be names, not even of a field: `.nitpick/meta/specs/LEXICAL_REFERENCE.md` has them all. `"\xC7"` is a letter of two bytes, not a byte.
- A file's module is called like the file. A view into a `List` dies when the list grows; `io/region.npk` doesn't move.
- `scripts/build.sh` is the only build; `npkg` can't build a project outside Nitpick's own tree.

## Code and text

- A file begins with what it's for and which document describes it (`plan doc 01 §3, WP-17`).
- Comments say why, or what a reader can't see. Names are words.
- A function that can go wrong says so in its result, and its caller deals with it.
- Text for people is plain and short, and says what is. A document changes in the same commit as what it describes.
- Commit subjects say what's different now: "Keep a member's place when it's replaced", not "update add.npk".
