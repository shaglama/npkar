#!/usr/bin/env python3
"""Gate `malformed` (AT-12, plan doc 04 §5): no input makes npkar crash, hang, or do harm.

    malformed.py [COUNT] [--from N] [-j N]

Takes COUNT numbered inputs, 10,000 if it isn't said: good archives of every kind, files of words, and objects of every format,
damaged by changed, missing, doubled and swapped bytes, by fields at their limits, and by lengths and names that somebody chose with care.
npkar lists, prints, extracts, checks and changes each archive. It has to end by itself, soon and with little memory; if it fails, it has to say
why with a code; and nothing outside the directory that it extracts to may change. What it makes of an archive has to be one in which
tests/ar_audit.py finds nothing wrong, or stay what it was. Objects are put into an archive, eight at a time, with the same condition.

An input's number makes it the same every time: `malformed.py 1 --from 4711` tries that one again, and says where its
files are if it goes wrong.
"""
import argparse
import concurrent.futures
import os
import pathlib
import random
import re
import resource
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/units")]
import ar_audit  # noqa: E402
import model  # noqa: E402
import objects  # noqa: E402
import run as units  # noqa: E402
from model import Member  # noqa: E402

CLANG = os.path.join(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"), "clang")
NPKAR = os.path.abspath(os.environ.get("NPKAR", ROOT / "build/npkar"))
WORK_SECONDS, WALL_SECONDS, MOST_KB = 2, 90, 256 * 1024
AT_ONCE = 100  # inputs for one task of a worker

# --- good inputs, and what goes wrong with them -------------------------------------------------------

EVIL_PARTS = ["..", ".", "", "a", "sub", "sub/deep", "...", "..a", " ", "\n", "-rf", "sub/../..", "x" * 300]
NAME_FIELDS = [b"/", b"//", b"/0", b"/1", b"/99999", b"/-1", b"/0:8", b"/0:68", b"/0:99999999", b"/999999999999999", b"/SYM64/", b"/<ECSYMBOLS>/", b"#1/0",
               b"#1/4", b"#1/60", b"#1/9999999999", b"#1/-4", b"__.SYMDEF", b"__.SYMDEF_64", b"../../evil", b"/etc/evil/", b"a/", b"", b"x.a/", b".."]
SIZES = [b"0", b"1", b"2", b"59", b"60", b"61", b"-1", b"-60", b"4294967295", b"4294967296", b"9999999999", b"", b"x", b"1x", b" 4", b"0x10"]
FIELDS = {"name": (0, 16), "date": (16, 12), "owner": (28, 6), "group": (34, 6), "mode": (40, 8), "size": (48, 10), "the end": (58, 2)}


def some_name(dice):
    if dice.random() < 0.3:
        return ("/" if dice.random() < 0.2 else "") + "/".join(dice.choice(EVIL_PARTS) for _ in range(dice.randrange(1, 5)))
    return dice.choice(["a", "b.o", "exactly15bytes_", "exactly16bytes__", "a_name_with_more_than_15_bytes.o", "ü"])


def good_archive(dice):
    """An archive of any kind, thin ones too, whose files are there."""
    kind = dice.choice(["gnu", "gnu", "wide", "thin", "thin", "bsd", "darwin", "coff"])
    make = {"darwin": objects.macho, "coff": objects.coff}.get(kind, objects.elf)
    members = []
    for _ in range(dice.randrange(5)):
        m = Member(some_name(dice), dice.randbytes(dice.randrange(50)), None, dice.randrange(10 ** 10), dice.randrange(10 ** 6), dice.randrange(10 ** 6), dice.randrange(8 ** 6))
        if dice.random() < 0.4:
            m.symbols = [dice.choice(["foo", "bar"])]
            m.data = make(*m.symbols)
        members.append(m)
    if kind == "thin":
        for m in members:
            m.name = dice.choice(["one", "two", "sub/three", "missing", "in.a", "x.a", "."])
            m.inside = dice.choice([0, 0, 8, 70, 74, 132, 9999]) if m.name.endswith(".a") else 0
        return model.gnu(members, thin=True, index=dice.random() < 0.5)
    if kind in ("bsd", "darwin"):
        return model.bsd(members, darwin=kind == "darwin", index=dice.random() < 0.7, wide=dice.random() < 0.2)
    return model.coff(members) if kind == "coff" else model.gnu(members, wide=kind == "wide", index=dice.random() < 0.7)


def headers(data):
    """Where headers seem to be: 60 bytes in front of what stands behind one."""
    found, at = [], data.find(b"`\n")
    while at >= 0:
        if at >= 66:
            found.append(at - 58)
        at = data.find(b"`\n", at + 1)
    return found


def damaged(dice, data):
    """`data` with one to four things wrong."""
    data = bytearray(data)
    for _ in range(dice.choice([1, 1, 2, 4])):
        if len(data) < 2:
            break
        # Without its magic an archive is none, and that's soon said
        at, to = sorted(dice.randrange(0 if len(data) < 9 or dice.random() < 0.1 else 8, len(data) + 1) for _ in range(2))
        to = min(to, at + dice.choice([1, 2, 8, 60, 400]))
        there = headers(bytes(data))
        way = dice.randrange(9)
        if way <= 3 and there:  # a field at its limits, or something else in it
            head = dice.choice(there)
            name = dice.choice(["name", "name", "size", "size", *FIELDS])
            begin, width = FIELDS[name]
            text = {"name": dice.choice(NAME_FIELDS), "size": dice.choice([*SIZES, b"%d" % (len(data) - head - 60 + dice.choice([-1, 0, 1])), b"%d" % (len(data) - head)])}.get(
                name, dice.choice([b"", b"-1", b"9" * width, b"x", dice.randbytes(width)]))
            data[head + begin:head + begin + width] = text[:width].ljust(width)
        elif way == 4:
            data[at:to] = b""
        elif way == 5:
            data[at:at] = data[at:to] * dice.choice([1, 2, 30])
        elif way == 6:
            data[at:to] = dice.choice([bytes(to - at), b"\xff" * (to - at), dice.randbytes(to - at), b"\n" * (to - at)])
        elif way == 7:
            del data[at:]
        else:
            other = dice.randrange(len(data))
            piece = bytes(data[at:to])
            data[at:to] = b""
            data[min(other, len(data)):min(other, len(data))] = piece
    return bytes(data)


def some_words(dice):
    """A file of words, with everything that means something in one."""
    return bytes(dice.choice(b"ab '\"\\@\n\t \0\xff-xw") for _ in range(dice.randrange(60)))


REAL = {  # what a compiler makes, beside the objects of tests/objects.py
    "gcc -flto -ffat-lto-objects": ["gcc", "-flto", "-ffat-lto-objects", "-O1"], "clang -flto": [CLANG, "-flto", "-O1"],
    "clang in ELF": [CLANG, "-flto", "-ffat-lto-objects", "-O1"], "Windows": [CLANG, "-target", "x86_64-pc-windows-msvc", "-O1"],
    "macOS": [CLANG, "-target", "arm64-apple-macos11", "-O1"], "ELF": ["gcc", "-ffunction-sections", "-g"]}
SOURCE = """int f(int x) { return x; } int common; static int s = 2; int g(void) { return s; } __attribute__((weak)) int w; extern int u; int h(void) { return u; }
#ifdef __linux__
asm(".globl one, two\\n one: two = 5\\n .symver one, one@V1; /* x */ .GLOBL c; c: .byte '#', '\\"' # d\\n .ascii \\"; e:\\"\\n.end\\n");
#endif
#ifdef __clang__
struct big { char a; double b; }; __attribute__((vectorcall)) int vector(struct big x, int y, const char *z) { return y; }
#endif
"""


def real_objects():
    with tempfile.TemporaryDirectory(prefix="npkar-malformed-") as name:
        folder = pathlib.Path(name)
        (folder / "a.c").write_text(SOURCE)
        found = []
        for command in REAL.values():
            subprocess.run([*command, "-w", "-c", "a.c", "-o", "a.o"], cwd=folder, check=True)
            found.append((folder / "a.o").read_bytes())
            (folder / f"{len(found)}.o").write_bytes(found[-1])
        subprocess.run(["objcopy", "-O", "pe-x86-64", "1.o", "for_windows.o"], cwd=folder, check=True)
        for parts in (("1.o", "6.o"), ("3.o", "6.o")):  # GCC's code or LLVM's, and the last one, which has none
            subprocess.run(["ld", "-r", "-z", "muldefs", *parts, "-o", "joined.o"], cwd=folder, check=True)
            found.append((folder / "joined.o").read_bytes())
        return [*found, (folder / "for_windows.o").read_bytes(), objects.windows_program(objects.coff("f", "a_name_with_more_than_8"))]


def damaged_object(dice, real):
    """An object of any format with a few bytes changed: most often a number, where numbers are, to one at its limits."""
    if dice.random() < 0.5:
        data = bytearray(dice.choice(real))
    else:
        data = bytearray(dice.choice([units.random_elf, units.random_gcc, units.random_coff, units.random_import, units.random_macho, units.random_bitcode])(dice)[0])
    for _ in range(dice.choice([0, 1, 1, 2, 3, 8])):
        if len(data) < 8:
            break
        # Headers stand in front, and those of ELF's sections and the tables behind
        at = dice.choice([dice.randrange(min(len(data), 300)), dice.randrange(len(data)), len(data) - 1 - dice.randrange(min(len(data), 1500))])
        way = dice.randrange(8)
        if way <= 4:
            size = dice.choice([1, 2, 4, 8])
            at -= at % size
            limit = 256 ** size
            number = dice.choice([0, 1, limit - 1, limit // 2, limit // 2 - 1, len(data), len(data) - at, len(data) + 1, dice.randrange(limit), dice.randrange(300)])
            data[at:at + size] = (number % limit).to_bytes(size, dice.choice(["little", "little", "big"]))
        elif way == 5:
            data[at] ^= 1 << dice.randrange(8)
        elif way == 6:
            del data[at:at + dice.choice([1, 4, 100])]
        else:
            del data[at:]
    return bytes(data)


# --- trying them ----------------------------------------------------------------------------------------


def state(folder):
    """All that's outside of the directory for what's extracted."""
    found = {}
    for path, folders, files in os.walk(folder):
        if "out" in folders:
            folders.remove("out")
        for name in files:
            whole = os.path.join(path, name)
            found[whole] = os.lstat(whole).st_mode
            if os.access(whole, os.R_OK):
                with open(whole, "rb") as f:
                    found[whole] = f.read()
        found[path] = sorted(folders)
    return found


def npkar(folder, words, script=None):
    """What's wrong about how npkar ended, if anything, and its exit code."""
    with subprocess.Popen([NPKAR, *words], cwd=folder, stdin=subprocess.DEVNULL if script is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={"TZ": "UTC"}) as p:
        try:
            resource.prlimit(p.pid, resource.RLIMIT_CPU, (WORK_SECONDS, WORK_SECONDS + 1))
        except ProcessLookupError:
            pass
        try:
            out, err = p.communicate(script, timeout=WALL_SECONDS)
        except subprocess.TimeoutExpired:
            p.kill()
            return "sleeps for ever", -1
    if p.returncode not in (0, 1, 2):
        return f"exit {p.returncode}: {err[-300:]!r}", p.returncode
    if p.returncode and b"NPKAR-" not in err:
        return f"exit {p.returncode} without a message", p.returncode
    if resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss > MOST_KB:
        return "takes more than 256 MiB of memory", p.returncode
    if words[0] == "tvO" and re.search(rb"^[-r][-w]\S{7} \d+/\d+ +-", out, re.MULTILINE):
        return "shows a member that's shorter than nothing", p.returncode
    return "", p.returncode


def objects_of(folder, number, real):
    """What's wrong with eight objects."""
    dice = random.Random(number)
    files = [(f"o{i}", damaged_object(dice, real)) for i in range(8)]
    for name, data in files:
        (folder / "objects" / name).write_bytes(data)
    (folder / "objects/n.a").unlink(missing_ok=True)
    said, status = npkar(folder / "objects", ["rc", "n.a", *[name for name, _ in files]])
    if said or status:
        return [f"input {number}: rc: {said or status}"]
    faults = ar_audit.audit(folder / "objects/n.a", files, symbols=False)
    return [f"input {number}: rc: the new archive isn't right: {faults[:2]}"] if faults else []


CHANGES = [["r", "c.a", "one"], ["rb", "a", "c.a", "sub/three"], ["q", "c.a", "one", "two"], ["d", "c.a", "a"], ["dN", "1", "c.a", "b.o"], ["m", "c.a"], ["ma", "a", "c.a", "b.o"],
           ["s", "c.a"], ["rf", "c.a", "a_name_with_more_than_15_bytes.o"], ["rUP", "c.a", "one", "sub/three"], ["rcS", "c.a", "one"],
           ["rT", "c.a", "one", "in.a"], ["qT", "c.a", "x.a"], ["rTb", "a", "c.a", "sub/three"],
           ["r", "--format=bsd", "c.a", "one"], ["m", "--format=darwin", "c.a", "a"], ["q", "--format=coff", "c.a", "one", "sub/three"], ["s", "--format=gnu", "c.a"],
           ["qcL", "n.a", "one", "c.a"]]
SCRIPTS = ["open c.a\nlist\naddmod one\nextract a\ndelete a\nreplace one, sub/three\nsave\n", "create n.a\naddlib c.a\ndirectory c.a (a, b.o)\nsave\n",
           "create c.a\naddlib in.a (m)\naddlib c.a\nsave\nend\n", "createthin n.a\naddlib c.a\naddmod in.a, a\nlist\nsave", "open c.a\naddlib c.a\nreplace a\nclear\naddlib c.a (a)\nsave"]
SCRIPT_WORDS = ["create", "open", "addmod", "addlib", "delete", "replace", "extract", "list", "directory", "verbose", "clear", "save", "end", "c.a", "n.a", "one", "a", "(", ")", ",", "+", "\n", "\n",
                "\r\n", ";", "*", "\0", "\xff", "createthin", "sub/three", "in.a", "nonsense"]


def faults_of(archive, words):
    """What the audit finds in an archive that npkar has written."""
    # A name without a letter stays as it is, and with S nobody looks whether a thin archive's member is where it's said to be
    known = lambda f: f[0] == "Names" and ("''" in f[2] or re.search(r"'#1/\d", f[2]) or "no member of" in f[2] and "S" in words[0])
    faults = [f for f in ar_audit.audit(archive, symbols=False) if not known(f)]
    return f"the archive that it makes isn't right: {faults[:2]}" if faults else ""


def changed(folder, number, data, dice):
    """What's wrong when it changes the archive."""
    copy, words = folder / "c.a", dice.choice(CHANGES)
    made = folder / "n.a" if "n.a" in words else copy
    copy.write_bytes(data)
    before = state(folder)
    said, status = npkar(folder, words)
    after = state(folder)
    if not said and status and after != before:
        said = "it fails, and what's there has changed"
    if not said and not status and made.read_bytes() != data:
        said = faults_of(made, words)
    copy.unlink()
    (folder / "n.a").unlink(missing_ok=True)
    return [f"input {number}: {' '.join(words)}: {said}"] if said else []


def scripted(folder, number, data, dice):
    """What's wrong when a script does. It may write anything here, so it has a directory of its own."""
    desk = folder / "out/desk"
    (desk / "sub").mkdir(parents=True)
    there = {"c.a": data, "one": b"one", "a": b"a", "sub/three": b"three", "in.a": (folder / "in.a").read_bytes()}
    for name, content in there.items():
        (desk / name).write_bytes(content)
    script = dice.choice(SCRIPTS) if dice.random() < 0.5 else " ".join(dice.choice(SCRIPT_WORDS) for _ in range(dice.randrange(40)))
    before = state(folder)
    said, _ = npkar(desk, ["-M"], script.encode("latin-1"))
    if not said and state(folder) != before:
        said = "something outside of the directory has changed"
    for path in desk.rglob("*") if not said else ():
        if path.is_file():
            path.chmod(0o600)  # what's extracted has the mode that the archive says
        content = path.read_bytes() if path.is_file() else b""
        if content[:8] in (model.MAGIC, model.THIN) and content not in there.values():
            said = said or faults_of(path, ["-M"])
    shutil.rmtree(desk)
    return [f"input {number}: {script!r}: {said}"] if said else []


def one(folder, number, real):
    """What's wrong with one input: a list of lines."""
    if number % 3 == 2:
        return objects_of(folder, number, real)
    dice = random.Random(number)
    data = good_archive(dice)
    if dice.random() < 0.97:
        data = damaged(dice, data)
    (folder / "x.a").write_bytes(data)
    (folder / "words").write_bytes(some_words(dice))
    before, wrong, codes = state(folder), [], {}
    for words in (["t", "x.a"], ["tvO", "x.a"], ["p", "x.a"], ["pvP", "x.a", "a", "@words"], ["x" + dice.choice(["", "o", "P", "f"]), "x.a", "--output=out"],
                  ["--json", "t", "x.a"], ["--check", "x.a"]):
        said, codes[words[0]] = npkar(folder, words)
        if said:
            wrong.append(f"input {number}: {' '.join(words)}: {said}")
        after = state(folder)
        if after != before:
            wrong.append(f"input {number}: {' '.join(words)}: outside of the directory, this changed: {[k for k in after if before.get(k) != after[k]] or 'something is gone'}")
            before = after
    # An archive is refused as a whole or not at all. Only the files of a thin one may be missing.
    if codes["t"] != codes["tvO"] or codes["t"] != codes["--json"] or bool(codes["t"]) > bool(codes["--check"]) or bool(codes["t"]) > bool(codes["p"]) or (codes["p"] and not codes["t"] and data.startswith(model.MAGIC)):
        wrong.append(f"input {number}: t ends with {codes['t']}, tvO with {codes['tvO']}, --json with {codes['--json']}, --check with {codes['--check']}, p with {codes['p']}")
    wrong += changed(folder, number, data, dice)
    wrong += scripted(folder, number, data, dice) if number % 2 else []
    out = folder / "out"
    for path, folders, _ in os.walk(out):
        for name in folders:
            os.chmod(os.path.join(path, name), 0o700)
    shutil.rmtree(out)
    make_out(folder)
    return wrong


def make_out(folder):
    (folder / "out/sub/deep").mkdir(parents=True)


def some(first, count, real):
    """Tries `count` inputs in a directory of their own."""
    folder = pathlib.Path(tempfile.mkdtemp(prefix="npkar-malformed-"))
    for name in ("sub", "objects"):
        (folder / name).mkdir()
    for name in ("one", "two", "sub/three", "a_name_with_more_than_15_bytes.o"):
        (folder / name).write_text(name)
    (folder / "in.a").write_bytes(model.gnu([Member("m", b"1\n"), Member("a_name_with_more_than_15_bytes", b"2\n")]))
    make_out(folder)
    wrong = []
    for number in range(first, first + count):
        wrong += one(folder, number, real)
        if wrong and count == 1:
            return wrong + [f"its files are in {folder}"]
    shutil.rmtree(folder)
    return wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("count", nargs="?", type=int, default=10_000)
    parser.add_argument("--from", dest="first", type=int, default=0)
    parser.add_argument("-j", type=int, default=max(2, min(8, os.cpu_count() or 2)))
    a = parser.parse_args()
    real = real_objects()
    firsts = range(a.first, a.first + a.count, AT_ONCE)
    with concurrent.futures.ProcessPoolExecutor(a.j) as pool:
        found = [line for lines in pool.map(some, firsts, [min(AT_ONCE, a.first + a.count - f) for f in firsts], [real] * len(firsts)) for line in lines]
    print("\n".join(found[:30]))
    print(f"{a.count} damaged inputs: {len(found)} times npkar did what it shouldn't")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
