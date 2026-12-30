#!/usr/bin/env python3
"""Gate `stopping` (AT-15, plan doc 04 §6): whatever stops npkar, the archive is the old one or the new one.

    stopping.py [-j N] [-v] [SCENE...]

Each scene is one command in a small folder. npkar runs under ptrace, so that this can do something at any of its system calls:

- kill it there;
- let the call fail with each of some errors, or read and write less than was asked for;
- change the archive, or a file that's to become a member, as another program might.

And another npkar changes the archive at the same time, begun at any of these calls, or two do, and then many at once. One finds the archive
locked by a program that never gives it back.

What's in the folder afterwards has to be what doc 02 §6 allows. A full disk and a file that's mounted by itself need a small file system
of their own, which this mounts in a namespace of the user's.
"""
import argparse
import collections
import concurrent.futures
import contextlib
import ctypes
import errno
import fcntl
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import model  # noqa: E402
import objects  # noqa: E402
from model import Member  # noqa: E402

NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
OLD_DATE = 1_000_000_000

# ptrace

PTRACE_TRACEME, PTRACE_GETREGS, PTRACE_SETREGS, PTRACE_SYSCALL, PTRACE_SETOPTIONS = 0, 12, 13, 24, 0x4200
OPTIONS = 1 | 0x100000  # a stop at a call can be told from others; if this dies, so does npkar
CALLS = {0: "read", 1: "write", 3: "close", 9: "mmap", 10: "mprotect", 11: "munmap", 13: "rt_sigaction", 17: "pread64", 18: "pwrite64", 28: "madvise", 35: "nanosleep", 39: "getpid", 40: "sendfile",
         59: "execve", 72: "fcntl", 77: "ftruncate", 79: "getcwd", 82: "rename", 86: "link", 87: "unlink", 89: "readlink", 91: "fchmod", 93: "fchown", 97: "getrlimit",
         131: "sigaltstack", 158: "arch_prctl", 190: "fsetxattr", 193: "fgetxattr", 196: "flistxattr", 199: "fremovexattr", 228: "clock_gettime", 231: "exit_group", 257: "openat", 265: "linkat", 280: "utimensat", 316: "renameat2", 318: "getrandom", 326: "copy_file_range",
         332: "statx", 439: "faccessat2"}
NUMBERS = {name: number for number, name in CALLS.items()}
LENGTH_IN = {"read": "rdx", "write": "rdx", "pread64": "rdx", "copy_file_range": "r8", "sendfile": "r10"}
O_TMPFILE = 0o20000000


class Regs(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in
                "r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base ds es fs gs".split()]


libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]

Ran = collections.namedtuple("Ran", "code out err calls")


def traced(words, folder, at_call, script=b""):
    """Runs a command and calls at_call((name, k), regs) in front of each system call, the k-th of its name; regs.pid says whose. That gives
    None to go on, "kill", ("fail", ERRNO) or ("short", LENGTH)."""
    calls, count = [], collections.Counter()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as given:
        given.write(script)
        given.seek(0)
        p = subprocess.Popen(words, cwd=folder, stdin=given, stdout=out, stderr=err, preexec_fn=lambda: libc.ptrace(PTRACE_TRACEME, 0, None, None),
                             env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
        os.waitpid(p.pid, 0)
        if libc.ptrace(PTRACE_SETOPTIONS, p.pid, None, OPTIONS) != 0:
            sys.exit("FAILED: this machine allows no ptrace, so npkar can't be stopped")
        regs, inside, fault, sig = Regs(), False, 0, 0
        regs.pid = p.pid
        while True:
            libc.ptrace(PTRACE_SYSCALL, p.pid, None, sig)
            _, status = os.waitpid(p.pid, 0)
            sig = 0
            if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                p.returncode = os.waitstatus_to_exitcode(status)
                break
            if os.WSTOPSIG(status) != signal.SIGTRAP | 0x80:
                sig = os.WSTOPSIG(status)
                continue
            inside = not inside
            if inside:
                libc.ptrace(PTRACE_GETREGS, p.pid, None, ctypes.byref(regs))
                name = CALLS.get(regs.orig_rax, str(regs.orig_rax))
                calls.append((name, count[name]))
                count[name] += 1
                what = at_call(calls[-1], regs)
                if what == "kill":
                    os.kill(p.pid, signal.SIGKILL)
                elif what and what[0] == "short":
                    setattr(regs, LENGTH_IN[name], what[1])
                    libc.ptrace(PTRACE_SETREGS, p.pid, None, ctypes.byref(regs))
                elif what:
                    fault, regs.orig_rax = what[1], (1 << 64) - 1
                    libc.ptrace(PTRACE_SETREGS, p.pid, None, ctypes.byref(regs))
            elif fault:
                libc.ptrace(PTRACE_GETREGS, p.pid, None, ctypes.byref(regs))
                regs.rax, fault = (1 << 64) - fault, 0
                libc.ptrace(PTRACE_SETREGS, p.pid, None, ctypes.byref(regs))
        out.seek(0)
        err.seek(0)
        return Ran(p.returncode, out.read(), err.read(), calls)


# Scenes

BIG = bytes(range(256)) * 400  # more than npkar gathers, so the kernel copies it
FIRST, SECOND, THIRD = objects.elf("first", "both"), objects.elf("second", ("weak", objects.WEAK)), objects.elf("third")


def member(name, data, symbols=()):
    return Member(name, data, list(symbols))


def small_archive(folder):
    """x.a with a.o, a big member and b.o, and beside it a new b.o."""
    (folder / "x.a").write_bytes(model.gnu([member("a.o", FIRST, ["first", "both"]), member("big", BIG), member("b.o", THIRD, ["third"])]))
    (folder / "b.o").write_bytes(SECOND)
    (folder / "x.a").chmod(0o640)
    for name in ("x.a", "b.o"):
        os.utime(folder / name, (OLD_DATE, OLD_DATE))


def two_names(folder):
    small_archive(folder)
    os.link(folder / "x.a", folder / "other_name.a")


def with_attribute(folder):
    small_archive(folder)
    os.setxattr(folder / "x.a", "user.npkar", b"kept")


def other_group(folder):
    small_archive(folder)
    group = next((g for g in os.getgroups() if g != os.getgid()), None)
    if group is not None:
        os.chown(folder / "x.a", -1, group)


def just_the_file(folder):
    (folder / "b.o").write_bytes(SECOND)
    (folder / "big").write_bytes(BIG)


def no_nameless(name, regs):
    """A file system that makes no files without a name."""
    return ("fail", errno.EOPNOTSUPP) if name == "openat" and regs.rdx & O_TMPFILE else None


def only_links(name, regs):
    """The same, and it can't give a file a name that isn't taken in one step."""
    return ("fail", errno.EINVAL) if name == "renameat2" else no_nameless(name, regs)


def no_links(name, regs):
    """And it knows no second names. File systems have different ways to say so."""
    return ("fail", errno.ENOSYS) if name == "link" else only_links(name, regs)


def no_attribute(name, regs):
    return ("fail", errno.EPERM) if name == "fsetxattr" else None


def no_owner(name, regs):
    return ("fail", errno.EPERM) if name == "fchown" else None


# make: what's in the folder; words: the command; always: calls that fail each time; fills: the old file is filled and not replaced;
# named: the new file has a name from the beginning
Scene = collections.namedtuple("Scene", "make words always fills named", defaults=[None, False, False])
SCENES = {
    "replace": Scene(small_archive, ["r", "x.a", "b.o"]),
    "new": Scene(just_the_file, ["rcv", "x.a", "b.o", "big"]),
    "delete": Scene(small_archive, ["d", "x.a", "a.o"]),
    "index": Scene(small_archive, ["sU", "x.a"]),
    "extract": Scene(small_archive, ["xo", "x.a"]),
    "print": Scene(small_archive, ["p", "x.a"]),
    "named": Scene(small_archive, ["r", "x.a", "b.o"], no_nameless, named=True),
    "named-new": Scene(just_the_file, ["rc", "x.a", "b.o", "big"], no_nameless, named=True),
    "linked-new": Scene(just_the_file, ["rc", "x.a", "b.o", "big"], only_links, named=True),
    "renamed-new": Scene(just_the_file, ["rc", "x.a", "b.o", "big"], no_links, named=True),
    "two-names": Scene(two_names, ["r", "x.a", "b.o"], fills=True),
    "attribute": Scene(with_attribute, ["r", "x.a", "b.o"]),
    "attribute-refused": Scene(with_attribute, ["r", "x.a", "b.o"], no_attribute, fills=True),
    "owner": Scene(other_group, ["r", "x.a", "b.o"], no_owner, fills=True),
}
DRAFT = re.compile(r"\.npkar-\d+-\d+$")


def without_date(data):
    """An archive, without the date that an index has of now."""
    return data[:24] + b" " * 12 + data[36:] if data[8:10] == b"/ " and data[24:36].strip() != b"0" else data


def files(folder):
    """What's there: the mode and the bytes of each file."""
    found = {}
    for path in folder.iterdir():
        data = path.read_bytes()
        found[path.name] = (path.stat().st_mode & 0o7777, without_date(data) if path.suffix == ".a" or DRAFT.match(path.name) else data)
    return found


class Play:
    """A scene in a folder of its own, again and again."""

    def __init__(self, scene):
        self.name, self.scene = scene, SCENES[scene]
        self.words = [NPKAR, *self.scene.words]
        self.later = {}

    def run(self, at_call):
        """What comes of it: (before, how it ran, after)."""
        always = self.scene.always
        with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
            folder = pathlib.Path(name)
            self.scene.make(folder)
            before = files(folder)
            ran = traced(self.words, folder, lambda call, regs: at_call(call, regs, folder) or (always and always(call[0], regs)))
            return before, ran, files(folder)

    def expect(self):
        """What it does if nothing happens."""
        self.before, self.right, self.after = self.run(lambda *_: None)
        with tempfile.TemporaryDirectory(prefix="npkar-stop-") as folder:
            self.scene.make(pathlib.Path(folder))
            subprocess.run(self.words, cwd=folder, capture_output=True)
            self.members = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
        if self.right.code != 0 or self.right.err:
            sys.exit(f"FAILED: {self.name} doesn't work even if nothing happens: it ends with {self.right.code} and says {self.right.err[:300]}")
        does_fill = ("ftruncate", 0) in self.right.calls
        if does_fill != self.scene.fills and (self.name != "owner" or set(os.getgroups()) - {os.getgid()}):
            sys.exit(f"FAILED: {self.name}: the old file is {'' if does_fill else 'not '}filled")
        return self


    def changed_after(self, change, name):
        """What's there if the change comes when all is done."""
        if (change, name) not in self.later:
            with tempfile.TemporaryDirectory(prefix="npkar-stop-") as folder:
                folder = pathlib.Path(folder)
                self.scene.make(folder)
                subprocess.run(self.words, cwd=folder, check=True, capture_output=True)
                CHANGES[change](folder / name)
                self.later[change, name] = files(folder)
        return self.later[change, name]


def drafts(after):
    return {name: what for name, what in after.items() if DRAFT.match(name)}


def others(after):
    return {name: what for name, what in after.items() if not DRAFT.match(name)}


def killed(play, when):
    """What's wrong when it's killed in front of a call."""
    before, _, after = play.run(lambda call, *_: "kill" if call == when else None)
    left, there = drafts(after), others(after)
    new = play.after.get("x.a", (0, b""))[1]
    if len(left) > 1:
        return f"{len(left)} files are left behind: {sorted(left)}"
    for name, (mode, data) in left.items():
        if not (new.startswith(data) if play.scene.named else data == new):
            return f"{name} is left behind and isn't the new archive"
    is_new = there == play.after
    if play.name == "extract":
        for name, (mode, data) in there.items():
            if name not in before and data != play.after[name][1] and mode & 0o077:
                return f"others can read the half of {name}"
        there, before = there.get("x.a"), before["x.a"]
    if there == before or is_new:
        return ""
    if play.scene.fills and [data for _, data in left.values()] == [new]:
        return ""  # and the archive that was being filled can be had from the copy
    return f"x.a is neither the old archive nor the new one, and there's no copy of it (left behind: {sorted(left)})"


# What each call can fail with. Memory has its own, and the rest may see anything that a disk or a network has to offer.
# How often it asks for memory isn't the same each time, as it depends on where the kernel puts it.
MEMORY = {"mmap", "mprotect", "munmap", "madvise"}
NEVER = {"exit_group", "getpid", "execve", "getrlimit", "arch_prctl", "rt_sigaction", "sigaltstack", "munmap", "clock_gettime"}
ERRORS = (errno.EIO, errno.ENOSPC, errno.EINTR, errno.EACCES)


def ways_to_fail(call):
    if call in NEVER:
        return []
    if call in MEMORY:
        return [("fail", errno.ENOMEM)]
    return [*(("fail", e) for e in ERRORS), *([("short", 1), ("short", 100)] if call in LENGTH_IN else [])]


def failed(play, when, way):
    """What's wrong when a call fails, or does a part only."""
    call = when[0]
    before, ran, after = play.run(lambda c, regs, _: way if c == when and (way[0] == "fail" or getattr(regs, LENGTH_IN[call]) > way[1]) else None)
    left, there = drafts(after), others(after)
    if way[0] == "short" and ran.code != 0:
        return f"it fails: {ran.err[:200]}"
    if ran.code == 0:
        if left and call != "unlink":
            return f"it succeeds and leaves {sorted(left)}"
        if ran.out != play.right.out:
            return f"it succeeds and prints {ran.out[:80]}"
        same = {name: data for name, (_, data) in there.items()} == {name: data for name, (_, data) in play.after.items()}
        # Some file systems know no modes; x doesn't insist on them
        return "" if there == play.after or same and call == "fchmod" else f"it succeeds, and {differ(there, play.after)}"
    if ran.code not in (1, 2, 3) or not ran.err.startswith(b"npkar: "):
        # Without any memory, the compiler's runtime ends before npkar begins
        return "" if when == ("mmap", 0) and after == before else f"it ends with {ran.code} and says {ran.err[:200]}"
    if play.scene.named and call in MEMORY and all(play.after["x.a"][1].startswith(data) for _, data in left.values()) and there == before:
        return ""  # nothing can be done any more then
    if left and call != "unlink":
        kept = play.scene.fills and b"NPKAR-FILE-007" in ran.err and next(iter(left)).encode() in ran.err
        if len(left) != 1 or not kept or next(iter(left.values()))[1] != play.after["x.a"][1]:
            return f"it leaves {sorted(left)} behind and says {ran.err[:200]}"
        return ""  # the message names the copy
    if play.name in ("extract", "print"):
        halves = [name for name, (_, data) in there.items() if name not in before and data != play.after[name][1]]
        return f"it leaves half of {halves}" if halves and call != "unlink" else "" if there.get("x.a") == before["x.a"] else "the archive has changed"
    # What's left to be done behind the last step is to give files back, and to print
    if there == before or there == play.after and (call == "close" or b"standard output" in ran.err):
        return ""
    return f"it fails with {ran.err[:200]}, and {differ(there, before)}"


def differ(one, other):
    return "; ".join(f"{name} is {'gone' if name not in one else 'new' if name not in other else 'another'}" for name in sorted(one.keys() | other.keys()) if one.get(name) != other.get(name))


# Another program that changes a file meanwhile

def half(path):
    os.truncate(path, path.stat().st_size // 2)


def longer(path):
    with open(path, "ab") as f:
        f.write(b"more" * 20)


def same_length(path):
    """As when somebody writes over it: a member's contents, and the last bytes of a file."""
    data = path.read_bytes()
    with open(path, "r+b") as f:
        f.write(data.replace(b"first", b"tsrif").replace(b"second", b"dnoces").replace(b"\0\1\2\3", b"\3\2\1\0"))


def another_file(path):
    """As when somebody else replaces it in one step."""
    copy = path.with_name("copy")
    shutil.copy(path, copy)
    same_length(copy)
    copy.rename(path)


CHANGES = {"half": half, "longer": longer, "same_length": same_length, "another_file": another_file}


def came_out(play, change, name):
    """What the command makes of a folder where that file has changed already: (how it ran, the files), and what's there without it."""
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as folder:
        folder = pathlib.Path(folder)
        play.scene.make(folder)
        CHANGES[change](folder / name)
        there = files(folder)
        r = subprocess.run(play.words, cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
        return there, r.returncode, r.stdout, files(folder)


def changed(play, when, change, name, can_see):
    """What's wrong when another program changes a file in front of a call. If npkar `can_see` it from there, it has to."""
    def at_call(call, regs, folder):
        if call == when:
            CHANGES[change](folder / name)
    _, ran, after = play.run(at_call)
    there, code, out, made = came_out(play, change, name)
    if drafts(after):
        return f"it leaves {sorted(drafts(after))}"
    data = lambda found: {key: value for key, (_, value) in found.items()}
    if ran.code == 0:
        if data(after) == data(made) and ran.out == out and code == 0 or ran.out == play.right.out and data(after) == data(play.changed_after(change, name)):
            return ""  # the change came first, or behind all
        came_later = data(play.after) | ({} if name == "x.a" and play.name not in ("extract", "print") else {name: there[name][1]})
        if data(after) == came_later and ran.out == play.right.out:
            # Between the last look and the last step nobody can be seen
            return "" if name != "x.a" or not can_see else "it doesn't see that the archive has changed, and writes over it"
        return f"it succeeds, and has a mixture: {differ(after, play.after)}"
    if ran.code not in (1, 2, 3) or not ran.err.startswith(b"npkar: "):
        return f"it ends with {ran.code} and says {ran.err[:200]}"
    if play.name in ("extract", "print"):
        return "" if data(after).get("x.a") == there["x.a"][1] else "the archive has changed"
    return "" if data(after) == data(there) else f"it fails, and {differ(after, there)}"


# A file system of its own

def in_a_namespace():
    """The scenes that need one: this runs as root of a user's namespace, where it can mount."""
    wrong = []
    disk = pathlib.Path(tempfile.mkdtemp(prefix="npkar-disk-"))

    def on_disk(kilobytes, then):
        subprocess.run(["mount", "-t", "tmpfs", "-o", f"size={kilobytes}k", "none", disk], check=True)
        try:
            return then(disk)
        finally:
            subprocess.run(["umount", "-l", disk], check=True)

    whole = {"a.o": FIRST, "big": BIG, "b.o": THIRD}

    def filled(scene, words, room):
        """With `room` KiB on the disk: whether it was enough, or what's wrong."""
        def play(folder):
            scene(folder)
            before = files(folder)
            r = subprocess.run([NPKAR, *words], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
            after = files(folder)
            if r.returncode == 0:
                return True, "", after
            kept = drafts(after)
            if scene is two_names and kept:
                return False, "" if b"NPKAR-FILE-007" in r.stderr else f"it leaves {sorted(kept)} and says nothing of it", after
            if r.returncode != 2 or b"No space left" not in r.stderr:
                return False, f"it ends with {r.returncode} and says {r.stderr[:200]}", after
            if words[0] == "x":  # what was extracted before stays, and half a file goes
                after = {name: what for name, what in after.items() if name == "x.a" or what[1] != whole.get(name)}
                before = {name: what for name, what in before.items() if name == "x.a" or name in after}
            return False, "" if after == before else f"it leaves the folder changed: {differ(after, before)}", after
        return on_disk(room, play)

    tried = 0
    for title, scene, words in (("replace", small_archive, ["r", "x.a", "b.o"]), ("new", just_the_file, ["rc", "x.a", "b.o", "big"]),
                                ("two-names", two_names, ["r", "x.a", "b.o"]), ("extract", small_archive, ["x", "x.a"])):
        with tempfile.TemporaryDirectory(prefix="npkar-stop-") as folder:
            folder = pathlib.Path(folder)
            scene(folder)
            sizes = {path.stat().st_ino: path.stat().st_size for path in folder.iterdir()}
            needs = sum((size + 4095) // 4096 * 4 for size in sizes.values()) + 4  # the folder itself takes a page
            subprocess.run([NPKAR, *words], cwd=folder, check=True, capture_output=True)
            right = files(folder)
        failures = 0
        for room in range(needs, needs + 400, 4):
            enough, what, after = filled(scene, words, room)
            tried += 1
            if what:
                wrong.append(f"{title} on a disk with {room} KiB: {what}")
            if enough:
                if after != right:
                    wrong.append(f"{title} on a disk with {room} KiB: it succeeds, and {differ(after, right)}")
                break
            failures += 1
        else:
            wrong.append(f"{title}: 400 KiB more aren't enough")
        if failures < 20:
            wrong.append(f"{title}: only {failures} disks were too small, so this tries nothing")

    def mounted(folder):
        """An archive that's mounted by itself can't be replaced, and is filled."""
        small_archive(folder)
        subprocess.run(["mount", "--bind", folder / "x.a", folder / "x.a"], check=True)
        inode = (folder / "x.a").stat().st_ino
        r = subprocess.run([NPKAR, "r", "x.a", "b.o"], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
        after = files(folder)
        want = model.gnu([member("a.o", FIRST, ["first", "both"]), member("big", BIG), member("b.o", SECOND, ["second", "weak"])])
        if r.returncode or after != {"x.a": (0o640, want), "b.o": after["b.o"]} or (folder / "x.a").stat().st_ino != inode:
            return f"an archive that's mounted by itself: it ends with {r.returncode} and says {r.stderr[:200]}; there's {sorted(after)}"
        return ""

    what = on_disk(4000, mounted)
    wrong += [what] if what else []
    os.rmdir(disk)
    print("\n".join(wrong))
    print(f"{tried + 1} runs on disks of their own")
    return 1 if wrong else 0


def beside(play, when, wait):
    """What's wrong when another npkar changes the archive as well, begun in front of a call. If this one is to `wait`, the other one has done all
    by then, or as much as it can while the archive is locked."""
    other = []

    def at_call(call, regs, folder):
        if call == when:
            (folder / "more").write_bytes(b"more")
            other.append(subprocess.Popen([NPKAR, "rc", "x.a", "more"], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            if wait:
                try:
                    other[0].wait(0.03)
                except subprocess.TimeoutExpired:
                    pass
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        play.scene.make(folder)
        always = play.scene.always
        ran = traced(play.words, folder, lambda call, regs: at_call(call, regs, folder) or (always and always(call[0], regs)))
        err = other[0].communicate()[1] if other else b""
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
        left = drafts(files_named(folder))
    if ran.code or not other or other[0].returncode:
        return f"it ends with {ran.code} and says {ran.err[:200]}, and the other one says {err[:200]}"
    want = [name.decode() if isinstance(name, bytes) else name for name in play.members] + ["more"]
    return "" if sorted(got) == sorted(want) and not left else f"there's {sorted(got)} in the archive, and {sorted(left)} beside it"


def together(at_once=12, files=60, rounds=4):
    """What's lost when many npkars add a file each to one archive, which isn't there yet in half of the rounds."""
    wrong = []
    for turn in range(rounds):
        with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
            folder = pathlib.Path(name)
            names = [f"member{i}" for i in range(files)]
            for file in names:
                (folder / file).write_text(file)
            if turn % 2:
                (folder / "x.a").write_bytes(model.MAGIC)
            add = lambda file: subprocess.run([NPKAR, "rc", "x.a", file], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
            with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
                failed = [ran.stderr for ran in pool.map(add, names) if ran.returncode]
            got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
            if failed or sorted(got) != sorted(names) or drafts(files_named(folder)):
                wrong.append(f"together: {len(failed)} of {files} npkars at one archive fail ({failed[:1]}), and {len(set(names) - set(got))} members are lost")
    return wrong


F_OFD_SETLK = 37


def three_in_turn(words=("r", "x.a", "first"), script=b"", left=("old", "first", "second", "third")):
    """What's wrong when the archive gets replaced right between the moment in which an npkar opens it and the one in which it takes the lock. It then
    has a lock on a file that nobody asks for any more, so a third one, begun before the last step, wouldn't wait. That one's member would be lost.
    `left` is what the archive has to hold in the end."""
    others = []

    def another(folder, name):
        (folder / name).write_text(name)
        others.append(subprocess.Popen([NPKAR, "rc", "x.a", name], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE))

    def at_call(call, regs, folder):
        if call[0] == "fcntl" and regs.rsi == F_OFD_SETLK and not others:
            another(folder, "second")
            others[0].wait()
        elif call[0] == "rename" and len(others) == 1:
            another(folder, "third")
            with contextlib.suppress(subprocess.TimeoutExpired):
                others[1].wait(0.5)
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        (folder / "x.a").write_bytes(model.gnu([Member("old", b"old")]))
        (folder / "first").write_text("first")
        ran = traced([NPKAR, *words], folder, lambda call, regs: at_call(call, regs, folder), script)
        said = [other.communicate()[1] for other in others]
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
    if len(others) == 2 and not ran.code and not any(other.returncode for other in others) and sorted(got) == sorted(left):
        return []
    return [f"three in turn, {words}: there's {got} in the archive, the first one ends with {ran.code} and says {ran.err[:200]}, and the others say {said}"]


def none_yet(words, script=b"", makes=()):
    """What's wrong when there's no archive as an npkar looks for it, and another one makes it right behind that. Who then takes the new archive for the one
    to change has no lock on it, and a third npkar, begun before the last step, wouldn't wait. That one's member would be lost."""
    others, is_missing = [], []

    def another(folder, name):
        (folder / name).write_text(name)
        others.append(subprocess.Popen([NPKAR, "rc", "x.a", name], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE))

    def at_call(call, regs, folder):
        if is_missing and not others:
            another(folder, "second")
            others[0].wait()
        elif call[0] == "openat" and not (folder / "x.a").exists() and memory_text(regs.pid, regs.rsi) == b"x.a":
            is_missing.append(call)
        elif call[0] == "rename" and len(others) == 1:
            another(folder, "third")
            with contextlib.suppress(subprocess.TimeoutExpired):
                others[1].wait(0.5)
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        (folder / "first").write_text("first")
        ran = traced([NPKAR, *words], folder, lambda call, regs: at_call(call, regs, folder), script)
        if len(others) == 1:
            another(folder, "third")
        said = [other.communicate()[1] for other in others]
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
    if len(others) == 2 and bool(ran.code) != bool(makes) and not any(other.returncode for other in others) and sorted(got) == sorted([*makes, "second", "third"]):
        return []
    return [f"none yet, {words}: there's {got} in the archive, the first one ends with {ran.code} and says {ran.err[:200]}, and the others say {said}"]


def memory_text(pid, at):
    """The text at a place in the memory of a program that stands still."""
    with open(f"/proc/{pid}/mem", "rb", buffering=0) as memory:
        memory.seek(at)
        return memory.read(200).partition(b"\0")[0]


def late_news():
    """What's wrong when only the end of a descriptor tells that the new archive hasn't found room, as over a network or where there are quotas. That's
    told once, and then the old archive has to be there still."""
    wrong = []
    for scene in ("replace", "new", "index", "named", "named-new", "two-names"):
        told = []

        def at_call(call, regs, _):
            if call[0] != "close" or told:
                return None
            path = os.readlink(f"/proc/{regs.pid}/fd/{regs.rdi}")
            if not (path.endswith(" (deleted)") or DRAFT.search(path)):
                return None
            told.append(path)
            return ("fail", errno.EDQUOT)
        before, ran, after = Play(scene).run(at_call)
        if not told or ran.code != 2 or after != before or b"NPKAR-FILE-002" not in ran.err:
            wrong.append(f"{scene}, no room as the end of the new file tells: it ends with {ran.code}, says {ran.err[:200]}, and {differ(after, before) or 'nothing has changed'}")
    return wrong


def locked():
    """What's wrong when another program holds a lock on the archive and never gives it back. npkar waits for half a minute, does its work and says so."""
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        (folder / "x.a").write_bytes(model.gnu([Member("old", b"old")]))
        (folder / "new").write_text("new")
        with open(folder / "x.a", "r+b") as archive:
            fcntl.lockf(archive, fcntl.LOCK_EX)
            began = time.monotonic()
            ran = subprocess.run([NPKAR, "r", "x.a", "new"], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL)
            waited = time.monotonic() - began
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
    if ran.returncode == 0 and b"NPKAR-FILE-008" in ran.stderr and got == ["old", "new"] and waited > 25:
        return []
    return [f"a lock that nobody gives back: after {waited:.0f} s it ends with {ran.returncode}, says {ran.stderr[:200]}, and there's {got} in the archive"]


def a_long_queue():
    """What's wrong when others hold the lock for longer than half a minute together, but each for less, as a queue of npkars does. npkar goes on waiting."""
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        (folder / "x.a").write_bytes(model.gnu([Member("old", b"old")]))
        (folder / "next").write_bytes(model.gnu([Member("old", b"old"), Member("other", b"other")]))
        (folder / "new").write_text("new")
        with open(folder / "x.a", "r+b") as first, open(folder / "next", "r+b") as second:
            fcntl.lockf(first, fcntl.LOCK_EX)
            fcntl.lockf(second, fcntl.LOCK_EX)
            npkar = subprocess.Popen([NPKAR, "r", "x.a", "new"], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            time.sleep(17)
            (folder / "next").rename(folder / "x.a")
            fcntl.lockf(first, fcntl.LOCK_UN)
            time.sleep(17)
            fcntl.lockf(second, fcntl.LOCK_UN)
        err = npkar.communicate()[1]
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
    if npkar.returncode == 0 and not err and got == ["old", "other", "new"]:
        return []
    return [f"a long queue: it ends with {npkar.returncode}, says {err[:200]}, and there's {got} in the archive"]


def gone():
    """What's wrong when the archive is removed right behind the look at it. Then it's one that isn't there yet, and that's no failure."""
    opened = []

    def at_call(call, regs, folder):
        if call[0] == "openat" and memory_text(regs.pid, regs.rsi) == b"x.a":
            opened.append(call)
            if len(opened) == 2:
                (folder / "x.a").unlink()
    with tempfile.TemporaryDirectory(prefix="npkar-stop-") as name:
        folder = pathlib.Path(name)
        (folder / "x.a").write_bytes(model.gnu([Member("old", b"old")]))
        (folder / "new").write_text("new")
        ran = traced([NPKAR, "rc", "x.a", "new"], folder, lambda call, regs: at_call(call, regs, folder))
        got = subprocess.run([NPKAR, "t", "x.a"], cwd=folder, capture_output=True, text=True).stdout.split()
    if len(opened) > 2 and ran.code == 0 and not ran.err and got == ["new"]:
        return []
    return [f"the archive is gone: it ends with {ran.code}, says {ran.err[:200]}, and there's {got} in the archive"]


def files_named(folder):
    return {path.name: None for path in folder.iterdir()}


def one(job):
    """A job is (what to do, scene, call, ...). Gives what's wrong, or nothing."""
    kind, scene, call, *rest = job
    play = one.plays.get(scene) or one.plays.setdefault(scene, Play(scene).expect())
    what = {"kill": killed, "fail": failed, "change": changed, "beside": beside}[kind](play, call, *rest)
    if not what:
        return ""
    where = f"{call[0]} {call[1] + 1}"
    if kind == "kill":
        return f"{scene}, killed at {where}: {what}"
    if kind == "beside":
        return f"{scene}, another npkar begun at {where}: {what}"
    if kind == "fail":
        way, value = rest[0]
        return f"{scene}, {where} " + (f"fails with {errno.errorcode[value]}" if way == "fail" else f"does {value} bytes") + f": {what}"
    return f"{scene}, {rest[1]} changed ({rest[0]}) at {where}: {what}"


one.plays = {}


def jobs_of(scene):
    calls = Play(scene).expect().right.calls
    # Everything before the first look at a file is the start of any program of this compiler, and one scene is enough for that
    first = calls.index(("statx", 0))
    chosen = calls if scene == "replace" else calls[first:]
    yield from (("kill", scene, call) for call in chosen)
    yield from (("fail", scene, call, way) for call in chosen for way in ways_to_fail(call[0]))
    if scene in ("replace", "new", "index", "two-names", "named-new", "linked-new"):
        yield from (("beside", scene, call, wait) for call in chosen if call[0] not in MEMORY and call != ("exit_group", 0) for wait in (False, True))
    if scene in ("replace", "delete", "extract", "print", "named"):
        files_too = [call for call in calls[first:] if call[0] not in MEMORY]
        last_write = max(i for i, call in enumerate(files_too) if call[0] in LENGTH_IN)
        for name in ("x.a", "b.o") if scene in ("replace", "named") else ("x.a",):
            # A file that's open stays what it was if another one gets its name, and that's as good to read
            yield from (("change", scene, call, change, name, i <= last_write + 1 and (change != "another_file" or scene not in ("extract", "print"))) for i, call in enumerate(files_too) for change in CHANGES)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenes", nargs="*", metavar="SCENE", help=", ".join(SCENES) + ", together or disk; all if there's none")
    parser.add_argument("-j", type=int, default=max(2, min(8, os.cpu_count() or 2)))
    parser.add_argument("-v", action="store_true", help="show the calls of each scene")
    parser.add_argument("--in-a-namespace", action="store_true", help=argparse.SUPPRESS)
    a = parser.parse_args()
    if a.in_a_namespace:
        return in_a_namespace()
    chosen = a.scenes or [*SCENES, "together", "disk"]
    if unknown := set(chosen) - {*SCENES, "together", "disk"}:
        parser.error(f"there's no scene {', '.join(sorted(unknown))}")
    jobs = [job for scene in chosen if scene in SCENES for job in jobs_of(scene)]
    if a.v:
        for scene in chosen:
            if scene in SCENES:
                print(scene, *(name for name, _ in Play(scene).expect().right.calls))
    wrong = 0
    waiting = []
    if "together" in chosen:  # meanwhile, since these only wait
        idle = concurrent.futures.ThreadPoolExecutor(2)
        waiting = [idle.submit(locked), idle.submit(a_long_queue)]
    disk = "disk" in chosen and subprocess.Popen(["unshare", "-Urm", sys.executable, __file__, "--in-a-namespace"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    with concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        several = [
            pool.submit(together), pool.submit(three_in_turn), pool.submit(late_news), pool.submit(gone),
            pool.submit(three_in_turn, ["-M"], b"create x.a\naddmod first\nsave\n", ["first", "third"]),
            pool.submit(none_yet, ["rc", "x.a", "first"], makes=["first"]), pool.submit(none_yet, ["s", "x.a"]),
            pool.submit(none_yet, ["-M"], b"open x.a\naddmod first\nsave\n"),
        ] if waiting else []
        said = [line for line in pool.map(one, jobs, chunksize=16) if line]
        for scene in several:
            said += scene.result()
    for scene in waiting:
        said += scene.result()
    if disk:
        text = disk.communicate()[0].strip()
        said += [line for line in text.splitlines()[:-1] if line] if disk.returncode == 1 else [] if disk.returncode == 0 else [f"no file system could be mounted: {text[-300:]}"]
        print(text.splitlines()[-1] if text else "")
    print("\n".join(line[:600] for line in said[:40]))
    wrong = len(said)
    print(f"{len(jobs)} runs in {len(chosen)} scenes: {wrong} leave something else than doc 02 §6 allows")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
