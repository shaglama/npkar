#!/usr/bin/env python3
"""Gate `speed` (AT-20, plan doc 04 §7): npkar's time and memory with many members, and with a large one.

    speed.py [--table] [--rounds N]

Makes 10,000 objects of 1 KB with three symbols each, 100,000 smaller ones and a file of 2 GB, and measures what npkar takes for the usual
commands. It has to keep the limits of the plan. With --table it prints the table of docs/PERFORMANCE.md, which has GNU ar as well; that
takes a few minutes.

What counts is the time of the processor, for the program and for the kernel on its behalf: other programs disturb that least. The tools
take turns, and the shortest of the rounds counts, for the same reason. SPEED_SLACK=3 allows three times as long, for a machine that
nobody knows.
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import objects  # noqa: E402

LLVM_AR = os.path.join(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"), "llvm-ar")
TOOLS = {"npkar": os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar")), "llvm-ar": LLVM_AR, "GNU ar": shutil.which("ar")}
MANY, MORE, LARGE = 10_000, 100_000, 2 << 30
NEW = "x.a"
# name, words behind the program, whether the archive of all is there before, and the limit in seconds, or None for twice what llvm-ar takes
JOBS = [("make it, `rc`", ["rc", NEW, "@all"], False, None), ("list it, `t`", ["t", NEW], True, 0.05), ("replace one, `r`", ["r", NEW, "part/00077.o"], True, 0.2),
        ("replace all, `r`", ["r", NEW, "@all"], True, None), ("delete one, `d`", ["d", NEW, "00077.o"], True, 0.2), ("make the index, `s`", ["s", NEW], True, 0.2),
        ("extract all, `x`", ["x", "../" + NEW], True, None), ("list it as JSON, `t --json`", ["t", "--json", NEW], True, 0.2), ("check it, `--check`", ["--check", NEW], True, 0.2)]


class Measured:
    def __init__(self, seconds, kilobytes):
        self.seconds, self.kilobytes = seconds, kilobytes

    def best(self, other):
        return Measured(min(self.seconds, other.seconds), max(self.kilobytes, other.kilobytes)) if other else self


# Starts a program and says what it took. Python can't find out by itself: a process counts the memory that it had before it became another
# program, and Python's is more than npkar's.
WATCH = r"""
#include <stdio.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int count, char **words) {
    struct rusage used;
    int status;
    pid_t child = fork();
    if (child == 0) { execv(words[1], words + 1); _exit(127); }
    if (wait4(child, &status, 0, &used) != child) return 1;
    fprintf(stderr, "\n%d %ld %ld\n", status, (used.ru_utime.tv_sec + used.ru_stime.tv_sec) * 1000000L + used.ru_utime.tv_usec + used.ru_stime.tv_usec, used.ru_maxrss);
    return 0;
}
"""


def run(folder, program, words):
    """What a command takes. It has to succeed."""
    done = subprocess.run([WATCHER, program, *words], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, check=True)
    said, last, _ = done.stderr.rsplit("\n", 2)
    status, microseconds, kilobytes = map(int, last.split())
    if status:
        sys.exit(f"{program} {' '.join(words)[:200]} failed: {said[:500]}")
    return Measured(microseconds / 1e6, kilobytes)


def make_objects(folder, count, size):
    """Objects of about `size` bytes with three symbols each, and a file with all their names."""
    (folder / "part").mkdir(parents=True)
    (folder / "out").mkdir()
    names = []
    for i in range(count):
        data = objects.elf(f"function_{i}", f"another_function_{i}", (f"table_{i}", objects.GLOBAL, objects.COMMON))
        if len(data) < size:
            data = objects.elf(f"function_{i}", f"another_function_{i}", (f"table_{i}", objects.GLOBAL, objects.COMMON), extra=bytes(size - len(data)))
        names.append(f"part/{i:05}.o")
        (folder / names[-1]).write_bytes(data)
    (folder / "all").write_text("\n".join(names))


def measure(folder, tools, rounds, jobs):
    """{(job, tool): Measured}, the best of the rounds."""
    found = {}
    whole = folder / "whole.a"
    run(folder, LLVM_AR, ["rc", whole.name, "@all"])
    for _ in range(rounds):
        for name, words, there, _ in jobs:
            for tool in tools if not any(word.startswith("--") for word in words) else ["npkar"]:
                (folder / NEW).unlink(missing_ok=True)
                if there:
                    shutil.copyfile(whole, folder / NEW)
                found[name, tool] = run(folder / ("out" if words[0] == "x" else "."), TOOLS[tool], words).best(found.get((name, tool)))
    return found


def table(found, tools, jobs):
    print("| 10,000 objects | " + " | ".join(tools) + " |\n| :--- |" + " ---: |" * len(tools))
    for name, *_ in jobs:
        print(f"| {name} | " + " | ".join(f"{found[name, tool].seconds:.3f} s, {found[name, tool].kilobytes / 1024:.0f} MB" if (name, tool) in found else "" for tool in tools) + " |")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", action="store_true")
    parser.add_argument("--rounds", type=int, default=3)
    a = parser.parse_args()
    slack = float(os.environ.get("SPEED_SLACK", "1"))
    wrong, tools = [], ["npkar", "llvm-ar"] + ["GNU ar"] * a.table

    def limit(what, value, most, unit):
        print(f"{'  ' if value <= most else '! '}{what}: {value:.3f} {unit}, and {most:.3f} are allowed")
        if value > most:
            wrong.append(what)

    with tempfile.TemporaryDirectory(prefix="npkar-speed-") as name:
        global WATCHER
        folder, WATCHER = pathlib.Path(name), name + "/watch"
        subprocess.run(["gcc", "-O1", "-x", "c", "-", "-o", WATCHER], input=WATCH, text=True, check=True)
        make_objects(folder / "many", MANY, 1024)
        found = measure(folder / "many", tools, a.rounds, JOBS)
        if a.table:
            table(found, tools, JOBS)
        for job, _, _, most in JOBS:
            mine = found[job, "npkar"]
            limit(job, mine.seconds, (2 * found[job, "llvm-ar"].seconds if most is None else most) * slack, "s")
            limit(f"{job}, memory", mine.kilobytes / 1024, 48, "MiB")
        shutil.rmtree(folder / "many")
        if wrong:  # with ten times as many it could take for ever
            print(f"npkar takes more than it may: {', '.join(wrong)}")
            return 1

        jobs = [JOBS[0], JOBS[1]]
        make_objects(folder / "more", MORE, 0)
        ten = measure(folder / "more", ["npkar"], a.rounds, jobs)
        for job, *_ in jobs:
            mine = ten[job, "npkar"]
            limit(f"{job} with 100,000 members, times that of 10,000", mine.seconds / max(found[job, "npkar"].seconds, 0.001), 12, "times")
            if a.table:
                print(f"{job} with 100,000 members: {mine.seconds:.3f} s, {mine.kilobytes / 1024:.0f} MB")
        shutil.rmtree(folder / "more")

        with open(folder / "large", "wb") as file:
            file.truncate(LARGE)
        for words in (["rc", "large.a", "large"], ["t", "large.a"], ["p", "large.a"], ["s", "large.a"], ["--check", "large.a"]):
            mine = run(folder, TOOLS["npkar"], words)
            limit(f"`{words[0]}` with a member of 2 GB, memory", mine.kilobytes / 1024, 16, "MiB")
            if a.table:
                print(f"`{words[0]}` with a member of 2 GB: {mine.seconds:.3f} s")
    print(f"npkar takes more than it may: {', '.join(wrong)}" if wrong else "npkar keeps its limits")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
