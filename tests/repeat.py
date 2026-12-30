#!/usr/bin/env python3
"""Gate `repeat` (AT-17, plan doc 04 §7): the same command makes the same archive, wherever and whenever it runs.

    repeat.py [COUNT] [--from N] [-j N]

Takes the random jobs of tests/diff_ar.py, 300 of them if it isn't said, and does each twice: with npkar as it's built for use, and with the
one that's built without optimization, in another directory, for another user, with another umask, environment and limit of memory, and with
files that have other dates, modes and owners. After each command the archives have to be the same, byte for byte. U isn't given: it asks for
what differs here.
"""
import argparse
import concurrent.futures
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import diff_ar  # noqa: E402

NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
NPKAR_O0 = os.path.abspath(os.environ.get("NPKAR_O0", ROOT / "build/npkar-O0"))
AT_ONCE = 10
# A user's namespace makes root of whoever runs this
OTHER = ["unshare", "-Ur", "sh", "-c", 'ulimit -v 8000000; umask 077; exec "$@"', "sh"]


class Quiet(diff_ar.Job):
    """A job without U."""

    def command(self):
        words, env = super().command()
        words[1] = words[1].replace("U", "") if words[0] == "ar" else words[1]
        return [word for word in words if word != "-U"], env


def one(number):
    """What's wrong with a job, or nothing."""
    with tempfile.TemporaryDirectory(prefix="npkar-repeat-") as name:
        here, there = pathlib.Path(name) / "a", pathlib.Path(name) / "another directory, with a much longer name/ü"
        job = Quiet(number)
        state = job.dice.getstate()
        for folder in (here, there):
            folder.mkdir(parents=True)
            job.dice.setstate(state)
            job.make(folder)
        for path in there.rglob("*"):
            if path.is_file():
                path.chmod(0o700)
                os.utime(path, (1_234_567_890, 1_234_567_890))
        ranlib = [pathlib.Path(name) / which / "npkar-ranlib" for which in ("a", "b")]
        ranlib[1].parent.mkdir()
        for link, program in zip(ranlib, (NPKAR, NPKAR_O0)):
            link.symlink_to(program)
        done = []
        for words, env in job.commands:
            done.append(" ".join(words))
            is_ar = words[0] == "ar"
            first = subprocess.run([NPKAR if is_ar else str(ranlib[0]), *words[1:]], cwd=here, capture_output=True, stdin=subprocess.DEVNULL, timeout=60, env={"TZ": "UTC"})
            second = subprocess.run([*OTHER, NPKAR_O0 if is_ar else str(ranlib[1]), *words[1:]], cwd=there, capture_output=True, stdin=subprocess.DEVNULL, timeout=60,
                                    env={"PATH": os.environ["PATH"], "TZ": "Asia/Tokyo", "LC_ALL": "de_DE.UTF-8", "HOME": "/nonexistent", "COLUMNS": "20", **env})
            if first.returncode != second.returncode:
                return f"job {number}, after {'; '.join(done)}: it ends with {first.returncode} here and with {second.returncode} there: {(first.stderr + second.stderr)[-300:]}"
            one_archive, other = ((folder / "x.a").read_bytes() if (folder / "x.a").exists() else b"" for folder in (here, there))
            if one_archive != other:
                at = next((i for i, (x, y) in enumerate(zip(one_archive, other)) if x != y), min(len(one_archive), len(other)))
                return f"job {number}, after {'; '.join(done)}: the archives differ from byte {at} on: {one_archive[at:at + 40]} here, {other[at:at + 40]} there"
    return ""


def some(first, count):
    return [line for line in (one(number) for number in range(first, first + count)) if line]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("count", nargs="?", type=int, default=300)
    parser.add_argument("--from", dest="first", type=int, default=0)
    parser.add_argument("-j", type=int, default=max(2, min(8, os.cpu_count() or 2)))
    a = parser.parse_args()
    firsts = range(a.first, a.first + a.count, AT_ONCE)
    with concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        wrong = [line for lines in pool.map(some, firsts, [min(AT_ONCE, a.first + a.count - f) for f in firsts]) for line in lines]
    print("\n".join(line[:1200] for line in wrong[:20]))
    print(f"{a.count} random jobs, done twice in other surroundings: {len(wrong)} give another archive")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
