#!/usr/bin/env python3
"""The cases find an archiver that does something wrong.

GNU ar takes npkar's place: once as it is, when just the cases must fail that name it in `differs`, and
then behind a script that spoils one thing each time, when the cases that are named here must fail.
Without this, a harness that lets everything pass would look like a good archiver.

A list of pending cases is tried too: with just the cases that GNU ar fails, all is well, and one more on it
is a failure.
"""
import concurrent.futures
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness  # noqa: E402
import run  # noqa: E402, F401

# What the script does with its arguments, and cases that have to notice.
FAULTS = {
    "it never makes an index": ('ar "$@"; code=$?; for f in "$@"; do case $f in *.a) [ -f "$f" ] && ar tS "$f" >/dev/null 2>&1 && '
                                'strip_index "$f";; esac; done; exit $code', ["index_of_two_objects", "index_left_out_with_S"]),
    "it always has real dates": ('case ${1#-} in r*|q*) set -- "$1U" "${@:2}";; esac; exec ar "$@"', ["headers_say_nothing_of_the_machine", "same_inputs_same_bytes"]),
    "it never fails": ('ar "$@"; exit 0', ["missing_file_changes_nothing", "wrong_command_lines", "file_that_is_no_archive"]),
    "it says too much": ('echo working; exec ar "$@"', ["table_of_members", "extracting_all"]),
    "it forgets the last file": ('case ${1#-} in rc) [ $# -gt 3 ] && set -- "${@:1:$#-1}";; esac; exec ar "$@"', ["odd_member_is_padded", "deleting"]),
    "it ignores what's to be deleted": ('case ${1#-} in d*) exit 0;; esac; exec ar "$@"', ["deleting", "deleting_all", "link_to_an_archive_stays_a_link"]),
}
# Takes the index away with nothing but the shell's tools: the first member goes if it's called `/`.
STRIP = r'''strip_index() {
    [ "$(head -c 24 "$1" | tail -c 16 | tr -d ' ')" = / ] || return 0
    size=$(head -c 66 "$1" | tail -c 10 | tr -d ' ')
    { head -c 8 "$1"; tail -c +$((69 + size + size % 2)) "$1"; } > "$1.new" && cat "$1.new" > "$1"; rm -f "$1.new"
}
'''


def failures(program, *more):
    r = subprocess.run([sys.executable, HERE / "run.py", "-j", "8", *more], env={**os.environ, "NPKAR": str(program), "NPKAR_HAS_NO_CODES": "1"}, capture_output=True, text=True)
    if "cases as they should be" not in r.stdout:
        sys.exit(f"run.py didn't get to its end:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
    return set(re.findall(r"^FAIL (\w+):", r.stdout, re.M)), r


def main():
    wrong = []
    with tempfile.TemporaryDirectory(prefix="npkar-self-") as folder:
        programs = {}
        for i, (what, (line, _)) in enumerate({"nothing is wrong": ('exec ar "$@"', []), **FAULTS}.items()):
            program = pathlib.Path(folder) / f"ar{i}"
            program.write_text("#!/bin/bash\ncase ${0##*/} in *ranlib*) exec ranlib \"$@\";; esac\n" + STRIP + line + "\n")
            program.chmod(0o755)
            programs[what] = program
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            # All cases once. For a fault, only those that have to notice it.
            jobs = [(program, *FAULTS.get(what, ("", []))[1]) for what, program in programs.items()]
            found = dict(zip(programs, pool.map(lambda job: failures(*job), jobs)))
        known = {name for name, (_, differs) in harness.CASES.items() if "gnu" in differs}
        pending = pathlib.Path(folder) / "pending.txt"
        some = ["table", "field"]  # words in names: enough cases of both sorts
        for more, want in ([], set()), (["table_of_members"], {"table_of_members"}):
            pending.write_text("# what GNU ar does otherwise\n" + "\n".join(sorted(known) + more) + "\n")
            got, r = failures(programs["nothing is wrong"], "--pending", str(pending), *some)
            if got != want or (r.returncode != 0) != bool(want):
                wrong.append(f"with a list of pending cases{' that has one too many' if more else ''}, these fail: {sorted(got)}, exit {r.returncode}")
    plain, r = found.pop("nothing is wrong")
    if plain != known:
        wrong.append(f"with GNU ar as it is, these fail or pass against their marks: {sorted(plain ^ known)}\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
    for what, (_, noticed) in FAULTS.items():
        missed = [name for name in noticed if name not in found[what][0]]
        if missed:
            wrong.append(f"{what}, and these cases don't notice: {missed}")
    print("\n".join(wrong) or f"the cases find each of {len(FAULTS)} faults")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
