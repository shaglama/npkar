#!/usr/bin/env python3
"""Gate `diff` (AT-16, plan doc 04 §4): random jobs come out the same as with GNU ar.

    diff_ar.py [COUNT] [--from N] [-j N] [-v]

A job is one to twelve commands on one directory, 3,000 of them if it isn't said. GNU ar does them in one copy of the directory and npkar
in another. After each command both must have the same archive, byte for byte, the same standard output and the same files, and both
must have succeeded or both failed. One job in five is about the kinds of the BSDs, macOS and Windows, and then llvm-ar takes GNU ar's place.

A job's number makes it the same every time: `diff_ar.py 1 --from 4711 -v` shows its commands. What doc 02 §9 lists as a difference isn't
generated.
"""
import argparse
import concurrent.futures
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/units")]
import objects  # noqa: E402
import run as units  # noqa: E402

NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
LLVM_AR = os.path.join(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"), "llvm-ar")
AT_ONCE = 25  # jobs for one task of a worker
NAMES = ["a", "b", "c", "d.o", "e.o", "exactly15bytes_", "exactly16bytes__", "a_name_with_more_than_15_bytes.o", "a_name_with_more_than_15_too", "x" * 200, "ü", "-dash"]
FOLDERS = ["", "", "", "dir/", "other_folder/"]
NOW = 1_750_000_000  # what's dated later was written by the archivers under test
DATES = [1_000_000_000, 1_000_000_000, 1_100_000_000, 1, 1_700_000_000]


def contents(dice):
    kind = dice.random()
    if kind < 0.5:
        # Two random bytes can be the start of an object of some processor for LLVM's plugin, which GNU ar asks
        length = dice.choice([0, 1, 2, 3, 59, 60, 61, dice.randrange(300)])
        return (b"text" + dice.randbytes(length))[:length]
    if kind < 0.9:
        return dice.choice([lambda: units.random_elf(dice, 4, types=(0, 1, 2, 5, 6))[0], lambda: objects.elf("foo"), lambda: objects.elf(("only_local", 0)), lambda: units.random_gcc(dice, packed=False)[0]])()
    return objects.coff("win", ("weak", 105, 0), ("common", 2, 0, 8))


KINDS = ["bsd", "darwin", "coff"]


def kind_contents(dice):
    """What llvm-ar and npkar see the same symbols in."""
    if dice.random() < 0.4:
        return b"text"[:dice.randrange(5)] * dice.randrange(1, 9)
    names = [dice.choice(["foo", "bar", "zz", "Alpha", "a_long_name_of_a_symbol"]) + str(dice.randrange(4)) for _ in range(dice.randrange(5))]
    of_windows = lambda *names: objects.coff(*names, machine=dice.choice([0x8664, 0x8664, 0xAA64, 0xA641, 0xA64E, 0x14C]))  # an archive of Windows sorts them by that
    return dice.choice([objects.elf, of_windows, lambda *names: objects.macho(*("_" + name for name in names))])(*dict.fromkeys(names))


class Job:
    """What's random about a job: files, and commands on x.a."""

    def __init__(self, number):
        self.dice = random.Random(number)
        self.names = self.dice.sample(NAMES, 5)
        self.kind = self.dice.choice(KINDS) if self.dice.random() < 0.2 else ""
        self.thin = not self.kind and self.dice.random() < 0.25
        # What a thin archive opens. GNU ar can't read one that has another archive's member twice (doc 02 §9), so each comes once
        self.opened = self.dice.choice([["in.a"], ["./in.a"], ["dir/thin.a"], ["x.a", "x.a"], []])
        # What the archive is called on the command line
        self.path = self.dice.choice(["./x.a", "dir/../x.a", "dir/.././/x.a"]) if self.dice.random() < 0.2 else "x.a"
        self.stored = []  # in a job with a kind: the names that are in the archive
        self.scripts = not self.kind and not self.thin and self.dice.random() < 0.2
        self.commands = [self.kind_command() if self.kind else self.script() if self.scripts and self.dice.random() < 0.6 else self.command() for _ in range(self.dice.randrange(1, 13))]

    def make(self, folder):
        dice = random.Random(self.dice.random())
        for name in self.names:
            for sub in ("", "dir/", "other_folder/"):
                path = folder / (sub + name)
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(kind_contents(dice) if self.kind else contents(dice))
                path.chmod(dice.choice([0o644, 0o755, 0o600, 0o4755]))
                date = dice.choice(DATES)
                os.utime(path, (date, date))
        if self.kind or self.scripts:  # and an archive, for L and ADDLIB
            subprocess.run(["ar", "rc", "in.a", *(f"./{n}" for n in self.names[:3])], cwd=folder, check=True)
            os.utime(folder / "in.a", (1_300_000_000, 1_300_000_000))
        if self.thin:  # archives, whose members get into a thin one instead of them
            for name, letters, inside in (("in.a", "rc", self.names[:3]), ("dir/thin.a", "rcT", [f"other_folder/{n}" for n in self.names[1:4]] + ["in.a"]), ("empty.a", "rc", [])):
                subprocess.run(["ar", letters, name, *(f"./{n}" for n in inside)], cwd=folder, check=True)
                os.utime(folder / name, (1_300_000_000, 1_300_000_000))
        (folder / "out").mkdir()

    def word(self, missing=0.03):
        dice = self.dice
        if dice.random() < missing:
            return dice.choice(["missing", "dir/missing", "dir"])
        return dice.choice(FOLDERS) + dice.choice(self.names)

    def kind_command(self):
        """The same for an archive of another kind, as far as llvm-ar works like GNU ar."""
        dice = self.dice
        operation = dice.choice("rrrrqqdmtps") if self.stored else dice.choice("rq")
        files = [dice.choice(FOLDERS) + name for name in dice.sample(self.names, dice.randrange(1, 5))]
        if operation == "r" and len(set(self.stored)) < len(self.stored):
            operation = "q"
        letters = [operation, *(c for c in "cSD" if dice.random() < 0.2 and (c != "c" or operation in "rq") and (c != "S" or operation not in "qs"))]
        if operation in "rq":
            words, inside = files, []
            if operation == "q" and dice.random() < 0.3:
                letters.append("L")
                words, inside = [*words[:1], "in.a", *words[1:]], self.names[:3]
            kind = dice.choice(KINDS) if dice.random() < 0.1 and self.kind != "darwin" else self.kind  # which leaves dates behind
            self.stored += [name for name in (word.rsplit("/", 1)[-1] for word in files) if operation == "q" or name not in self.stored] + inside
            self.kind = kind
        else:
            words = [dice.choice(self.stored)] if operation in "dm" else []
            if operation == "d":
                self.stored.remove(words[0])
        dice.shuffle(letters)
        return ["ar", "".join(letters), f"--format={self.kind}", "x.a", *(f"./{word}" if word.startswith("-") else word for word in words)], {}

    def script(self):
        """The same as a script for -M, which env has as "script". GNU ar can't extract a new file, nor add a library twice, and prints names with
        letters beyond ASCII (doc 02 §9)."""
        dice, lines = self.dice, []
        names = [name for name in self.names if name.isascii()]
        some = lambda most=3: dice.sample(names, dice.randrange(1, min(most, len(names)) + 1))
        lines.append(dice.choice(["open x.a", "open x.a", "create x.a", "OPEN in.a" if dice.random() < 0.1 else "create x.a"]))
        library, new_files = True, False
        for _ in range(dice.randrange(1, 8)):
            what = dice.choice(["addmod", "addmod", "replace", "delete", "addlib", "list", "directory", "verbose", "extract", "clear" if dice.random() < 0.3 else "list"])
            words = some()
            if what in ("addmod", "replace"):
                new_files = True
                lines.append(f"{what} {dice.choice([', ', ' ']).join(dice.choice(['', '', 'dir/']) + name for name in words)}")
            elif what == "addlib" and library:
                library = False
                members = [name for name in words if name in self.names[:3]]
                lines.append("addlib in.a" + (f" ({', '.join(members)})" if members else ""))
            elif what == "directory":
                lines.append(f"directory {dice.choice(['x.a', 'in.a'])}" + (f" ({','.join(words)})" if dice.random() < 0.6 else "") + (" out/table" if dice.random() < 0.3 else ""))
            elif what in ("delete", "extract") and (what == "delete" or not new_files):
                lines.append(f"{what} {' '.join(words[:1] if what == 'delete' else words)}")
            elif what in ("list", "verbose", "clear"):
                lines.append(what)
            if dice.random() < 0.15:
                lines.append(dice.choice(["", "* a comment", "save", "; save"]))
        return ["ar", dice.choice(["-M", "-M", "-MU", "cM"]), "--output=out"], {"script": "\n".join([*lines, *dice.choice([["save", "end"], ["save"], ["end"]])]) + "\n"}

    def command(self):
        """A list of words, and the variables of the environment."""
        dice = self.dice
        operation = dice.choice("rrrrrrqqddmmtpxs")
        letters, before, env = [], [], {}
        some = lambda text, chance=0.25: letters.extend(c for c in text if dice.random() < chance)
        if operation in "rq":
            some("cvfsS")
            some("DU", 0.2)
            if operation == "r":
                some("u", 0.15)
            if dice.random() < 0.1:
                env["SOURCE_DATE_EPOCH"] = dice.choice(["1234567890", "0", "", "x"])
        elif operation in "dmx":
            some("vfsS" if operation != "x" else "vof", 0.2)
            some("c", 0.1)
        elif operation in "tp":
            some("vOf" if operation == "t" else "vf", 0.3)
        if operation in "rqm" and dice.random() < 0.3:
            letters.append(dice.choice("abi"))
            before.append(self.word(0.1).rsplit("/", 1)[-1])
        if operation in "dx" and dice.random() < 0.15:
            letters.append("N")
            before.append(dice.choice(["1", "2", "3", "0", "x"]))
        if operation == "s":
            some("vDU", 0.2)
        words = [] if operation == "s" else [self.word() for _ in range(dice.choice([0, 1, 1, 2, 3, 5]))]
        words = [f"./{word}" if word.startswith("-") else word for word in words]
        # The text of l stands in a member that has the date of now with U, and a thin archive can't have one (doc 02 §9)
        libdeps = operation in "rqdmtp" and not self.thin and "U" not in letters and dice.random() < 0.05
        # With P a short path is read again as far as its first slash only (doc 02 §9)
        if dice.random() < 0.15 and all("/" not in word or self.thin or len(word) > 15 and "f" not in letters for word in words):
            letters.append("P")
        if self.thin:
            letters += ["T"] * (operation in "rqdms" and dice.random() < 0.97)
            if operation in "rq" and self.opened and dice.random() < 0.4:
                # With a place, either archives or files: what a file replaces must not stand right behind it (see below)
                words = [] if before else words
                words[dice.randrange(len(words) + 1):0] = [self.opened.pop(), *(["empty.a"] if dice.random() < 0.2 else [])]
        dice.shuffle(letters)
        if operation == "s" and dice.random() < 0.5:
            return ["ranlib", *(["-D"] if "D" in letters else []), "x.a"], env
        first = "".join([operation, *letters, *("l" * libdeps)])
        before = [dice.choice(["-lfoo", "", "-L/some/where -lbar"]), *before] if libdeps else before
        return ["ar", *(["-" + first] if dice.random() < 0.2 else [first]), *before, "x.a", *(["--output=out"] if operation == "x" else []), *words], env


def seen(folder):
    """All files, without the dates of now that some and their indexes have."""
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not re.fullmatch(r"st\w{6}", path.name):  # which a script of GNU ar leaves behind
            stat = path.stat()
            path.chmod(0o600)
            data = path.read_bytes()
            path.chmod(stat.st_mode)
            if data[:8] in (b"!<arch>\n", b"!<thin>\n") and data[8:24].rstrip() in (b"/", b"/SYM64/") and data[24:36].strip() != b"0":
                data = data[:24] + b"(now)       " + data[36:]
            found[str(path.relative_to(folder))] = (stat.st_mode, int(stat.st_mtime) if stat.st_mtime < NOW else None, data)
    return found


def goes_wrong(words, archive):
    """Whether GNU ar does something that doc 02 §9 lists. It loses the new file, or puts it elsewhere, when it replaces a member that's PLACE itself, or
    stands right behind it with a, or if one of the same name has just been replaced by a file without a path. It stores an archive in
    itself that isn't there yet. It throws the contents of an ordinary archive away if d, m or s come with T. And it reads a path in a header up to
    its first slash. P and f together put one there, or P in an archive that isn't thin, though the command before had T, because it has no members."""
    letters = words[1].lstrip("-")
    if words[0] == "ar" and "T" in letters and set("dms") & set(letters) and not set("rqtpx") & set(letters) and archive.exists() and archive.read_bytes()[:8] == b"!<arch>\n" and archive.stat().st_size > 8:
        return True
    if "x.a" in words[words.index("x.a") + 1:] and not archive.exists():
        return True
    called = lambda: subprocess.run([NPKAR, "t", archive.name], cwd=archive.parent, capture_output=True, text=True).stdout.splitlines()
    if archive.exists() and archive.read_bytes()[:8] == b"!<arch>\n" and any("/" in name and len(os.fsencode(name)) < 16 for name in called()):
        return True
    if words[0] != "ar" or "r" not in letters and not ("q" in letters and set("sS") & set(letters)) and not ("m" in letters and "c" in letters):
        return False
    short = lambda name: name.rsplit("/", 1)[-1][:15]
    files = [short(word) for word in words[words.index("x.a") + 1:]] + ["__.LIBDEP"] * ("l" in letters)
    if len(set(files)) < len(files):
        return True
    if not set("abi") & set(letters):
        return False
    place = short(words[3] if "l" in letters else words[2])
    there = [short(name) for name in called()]
    return place in files and place in there or any(before == place and name in files for before, name in zip(there, there[1:]))


def has_equal_names(folder, script):
    """Whether two members may have one name when a script replaces some. If they're neighbours, GNU ar drops the second one (doc 02 §9)."""
    archives = [name for name in ("x.a", "in.a") if name in script and (folder / name).exists()]
    names = [name for archive in archives for name in subprocess.run([NPKAR, "t", archive], cwd=folder, capture_output=True, text=True).stdout.splitlines()]
    added = [word for line in script.splitlines() if line.startswith(("addmod", "replace")) for word in line.replace(",", " ").split()[1:]]
    return len(set(names + added)) < len(names + added)


def in_words(one, other):
    """What two sets of files differ in."""
    for name in sorted(one.keys() | other.keys()):
        a, b = one.get(name), other.get(name)
        if a != b:
            if a is None or b is None:
                return f"{name} is there only with {'npkar' if a is None else 'GNU ar'}"
            if a[2] == b[2]:
                return f"{name} has mode {a[0]:o} with GNU ar and {b[0]:o} with npkar"
            at = next((i for i, (x, y) in enumerate(zip(a[2], b[2])) if x != y), min(len(a[2]), len(b[2])))
            return f"{name} differs from byte {at} on: {a[2][at:at + 40]} with GNU ar, {b[2][at:at + 40]} with npkar"
    return ""


def one(number, verbose=False, commands=None):
    """What's wrong with a job, or nothing. Of a job these `commands` only, if there are any."""
    with tempfile.TemporaryDirectory(prefix="npkar-diff-") as name:
        folders = {tool: pathlib.Path(name) / tool for tool in ("gnu", "npkar")}
        job = Job(number)
        state = job.dice.getstate()
        for folder in folders.values():
            folder.mkdir()
            job.dice.setstate(state)
            job.make(folder)
        (pathlib.Path(name) / "npkar-ranlib").symlink_to(NPKAR)
        done, other = [], "llvm-ar" if job.kind else "GNU ar"
        for words, env in job.commands if commands is None else commands:
            env = dict(env)
            script = env.pop("script", None)
            if script and "replace" in script and has_equal_names(folders["gnu"], script):
                continue
            if not job.kind and script is None and goes_wrong(words, folders["gnu"] / "x.a"):
                continue
            done.append(" ".join([*(f"{k}={v}" for k, v in env.items()), *words, *([f"<<< {script!r}"] if script else [])]))
            ran, never_ends = {}, False
            if script is None:
                at = words.index("x.a")
                words = [*words[:at], job.path, *words[at + 1:]]
            for tool, folder in folders.items():
                program = (LLVM_AR if job.kind else words[0]) if tool == "gnu" else NPKAR if words[0] == "ar" else f"{name}/npkar-ranlib"
                try:
                    ran[tool] = subprocess.run([program, *words[1:]], cwd=folder, capture_output=True, input=(script or "").encode(), timeout=10 if script and tool == "gnu" else 60,
                                               env={"PATH": os.environ["PATH"], "LC_ALL": "C", "TZ": "UTC", **env})
                except subprocess.TimeoutExpired:
                    if tool != "gnu" or not script:
                        raise
                    never_ends = True
                    break
            if never_ends:
                return ""  # some scripts that add a library do this to GNU ar (doc 02 §9), and nothing can be compared then
            gnu, ours = ran["gnu"], ran["npkar"]
            gnu.stdout = b"".join(line for line in gnu.stdout.splitlines(True) if not line.startswith(b"bfd plugin: "))  # LLVM's plugin about a file of any kind
            gnu.stdout, ours.stdout = (re.sub(rb"(?m)^Current open archive is .*$", b"Current open archive is (its name)", text) for text in (gnu.stdout, ours.stdout))
            if verbose:
                print(done[-1], f"  GNU ar: {gnu.returncode} {gnu.stdout[-300:]} {gnu.stderr[-200:]}", f"  npkar:  {ours.returncode} {ours.stdout[-300:]} {ours.stderr[-200:]}", sep="\n")
            wrong = ""
            if ours.returncode not in (0, 1, 2) or (gnu.returncode == 0) != (ours.returncode == 0):
                wrong = f"{other} ends with {gnu.returncode}, npkar with {ours.returncode}: {(gnu.stderr or ours.stderr)[:160]}"
            elif gnu.stdout != ours.stdout:
                wrong = f"{other} prints {gnu.stdout[:160]}, npkar {ours.stdout[:160]}"
            else:
                wrong = in_words(seen(folders["gnu"]), seen(folders["npkar"]))
            if wrong:
                return f"job {number}, after {'; '.join(done)}: {wrong.replace('GNU ar', other)}"
            for folder in folders.values():
                shutil.rmtree(folder / "out")
                (folder / "out").mkdir()
    return ""


def shorter(number):
    """What's wrong with a job, shown with as few commands and words as it takes."""
    commands, found = Job(number).commands, one(number)
    if not found:
        return ""
    smaller = True
    while smaller:
        smaller = False
        tries = [commands[:i] + commands[i + 1:] for i in reversed(range(len(commands)))]
        for i, (words, env) in enumerate(commands):
            lines = env.get("script", "").splitlines(True)
            tries += [[*commands[:i], (words, {**env, "script": "".join(lines[:k] + lines[k + 1:])}), *commands[i + 1:]] for k in range(len(lines))]
            tries += [[*commands[:i], ([*words[:k], *words[k + 1:]], env), *commands[i + 1:]] for k in range(2, len(words)) if words[k] != "x.a" and not words[k].startswith("--format")]
            tries += [[*commands[:i], ([words[0], words[1].replace(c, ""), *words[2:]], env), *commands[i + 1:]] for c in words[1] if c in "vfsSuUDcPoO"]
        for fewer in tries:
            still = fewer and one(number, commands=fewer)
            if still:
                commands, found, smaller = fewer, still, True
                break
    return found


def some(first, count):
    """What's wrong with `count` jobs, up to the third that is. Making one shorter takes a while, so that's done with the first."""
    wrong = []
    for number in range(first, first + count):
        found = one(number)
        if found:
            wrong.append(found if wrong else shorter(number) or found)
        if len(wrong) == 3:
            break
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("count", nargs="?", type=int, default=3000)
    parser.add_argument("--from", dest="first", type=int, default=0)
    parser.add_argument("-j", type=int, default=max(2, min(8, os.cpu_count() or 2)))
    parser.add_argument("-v", action="store_true", help="show the commands and what comes of them")
    a = parser.parse_args()
    if a.v:
        for number in range(a.first, a.first + a.count):
            print(one(number, True) or "the same")
        return 0
    firsts = range(a.first, a.first + a.count, AT_ONCE)
    with concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        wrong = [line for lines in pool.map(some, firsts, [min(AT_ONCE, a.first + a.count - f) for f in firsts]) for line in lines]
    print("\n".join(line[:1200] for line in wrong[:20]))
    print(f"{a.count} random jobs: {len(wrong) or 'none'} come{'' if len(wrong) != 1 else 's'} out otherwise than with GNU ar")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
