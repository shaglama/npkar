#!/usr/bin/env python3
"""Runs the cases: small jobs for an archiver whose result is known.

    run.py [--tool npkar|gnu|llvm] [--pending FILE] [--keep] [-l] [-j N] [WORD...]

With words, only the cases whose name has one of them in it. `--tool gnu` and `--tool llvm` run the
pinned GNU ar and llvm-ar instead of npkar: they have to do what a case says, unless it names
them in `differs`, and then they mustn't. So no case can expect what only npkar does without saying so.

`--pending FILE` names the cases that npkar can't do yet, one a line, each below the package that will
do it. These have to fail: one that passes has to come off the list.

NPKAR is the program that is tested, by default build/npkar.
"""
import argparse
import concurrent.futures
import os
import sys
import tomllib
import traceback

import harness
import cases_command, cases_edit, cases_extract, cases_format, cases_index, cases_kinds, cases_list, cases_read, cases_script, cases_thin, cases_windows  # noqa: E401, F401


def run(name, which, keep):
    """None if the case went as it should, or what is wrong."""
    function, differs = harness.CASES[name]
    place = harness.Dir(which, keep)
    if which in differs or "NPKAR_HAS_NO_CODES" in os.environ:  # there it may be that it never ends
        place.patience = harness.KNOWN_SECONDS
    try:
        function(place)
        wrong = None
    except harness.Wrong as why:
        wrong = str(why)
    except Exception:
        wrong = traceback.format_exc()
    finally:
        place.close()
    if which in differs:
        return None if wrong else f"{which} does this now, but the case says that it differs: {differs[which]}"
    return wrong and f"{wrong}\n  -- the commands so far:\n  " + "\n".join(place.log).replace("\n", "\n  ")


def read_pending(path):
    """The names in a list of pending cases. A `#` begins a comment."""
    names = [line.split("#")[0].strip() for line in open(path)]
    names = [name for name in names if name]
    strange = [name for name in names if name not in harness.CASES] + [name for name in set(names) if names.count(name) > 1]
    if strange:
        sys.exit(f"{path}: no case has this name, or it's there twice: {', '.join(sorted(strange))}")
    return set(names)


def main():
    sys.stdout.reconfigure(errors="backslashreplace")  # names of files may be no UTF-8
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool", choices=["npkar", "gnu", "llvm"], default="npkar")
    parser.add_argument("--pending", metavar="FILE", help="the cases that have to fail still")
    parser.add_argument("--keep", action="store_true", help="keep the directory of each case")
    parser.add_argument("-l", "--list", action="store_true", help="name the cases, and who does them otherwise")
    parser.add_argument("-j", type=int, default=os.cpu_count() or 2)
    parser.add_argument("words", nargs="*")
    a = parser.parse_args()
    if a.pending and a.tool != "npkar":
        parser.error("--pending is about npkar")
    pending = read_pending(a.pending) if a.pending else set()
    chosen = [n for n in harness.CASES if not a.words or any(w in n for w in a.words)]
    if not chosen:
        parser.error("no case has such a name")
    if a.list:
        for name in chosen:
            function, differs = harness.CASES[name]
            print(f"{name}\n    {function.__doc__.splitlines()[0]}")
            for tool, why in differs.items():
                print(f"    {tool}: {why}")
        return 0
    if a.tool != "npkar":
        pins = tomllib.loads((harness.ROOT / "tests/tools.toml").read_text())
        want = pins["gnu_ar" if a.tool == "gnu" else "llvm"]["version"]
        got = [harness.version(command) for command in harness.tools(a.tool)]
        if got != [want, want]:
            print(f"the {a.tool} tools are of version {' and '.join(got)}, and the cases were written with {want}", file=sys.stderr)
            return 1
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(a.j) as pool:
        for name, wrong in zip(chosen, pool.map(lambda n: run(n, a.tool, a.keep), chosen)):
            if name in pending:
                wrong = "" if wrong else f"it passes now: take it off {a.pending}"
            if wrong:
                failed += 1
                print(f"FAIL {name}: {harness.CASES[name][0].__doc__.splitlines()[0]}\n  " + wrong.replace("\n", "\n  "))
    other = sum(a.tool in harness.CASES[n][1] for n in chosen)
    print(f"{a.tool}: {len(chosen) - failed} of {len(chosen)} cases as they should be"
          + (f", {other} of them because {a.tool} is known to differ" if a.tool != "npkar" else "")
          + (f", {len(pending.intersection(chosen))} of them because npkar can't do them yet" if pending else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
