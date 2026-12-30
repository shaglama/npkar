"""What a case works with: a directory of its own, the tool under test, and checks that say what they saw.

See docs/TESTING.md for how to write one.
"""
import os
import pathlib
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import ar_audit  # noqa: E402
import model  # noqa: E402, F401 (its users get it from here)

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
LLVM_BIN = pathlib.Path(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin"))
OLD = 1_000_000_000  # what every file is dated, so that no case hangs on the clock: 2001-09-09 01:46:40 UTC
# A command that takes longer hangs. What goes round and round is found by the processor's time, however busy the
# machine is; what sleeps, by the clock. What a case knows to differ gets less time for that.
WORK_SECONDS, WALL_SECONDS, KNOWN_SECONDS = 4, 90, 15

CASES = {}


class Wrong(Exception):
    """The tool did something else than the case says."""


def case(differs=None):
    """Registers a case. `differs` names the reference tools that do it in another way, and why.

    The case has to fail with these, or the claim is out of date."""
    def add(function):
        assert function.__name__ not in CASES, function.__name__
        assert function.__doc__, f"{function.__name__} doesn't say what is right"
        assert set(differs or {}) <= {"gnu", "llvm"}, differs
        CASES[function.__name__] = (function, dict(differs or {}))
        return function
    return add


def tools(which):
    """The two commands under test: the archiver and ranlib."""
    if which == "gnu":
        return ["ar"], ["ranlib"]
    if which == "llvm":
        return [str(LLVM_BIN / "llvm-ar")], [str(LLVM_BIN / "llvm-ranlib")]
    program = pathlib.Path(os.environ.get("NPKAR", ROOT / "build/npkar")).resolve()
    if not program.exists():
        sys.exit(f"there's no {program}: build it with scripts/build.sh src/npkar.npk")
    return [str(program)], ["npkar-ranlib", str(program)]


def short(value, most=700):
    text = repr(value)
    return text if len(text) <= most else f"{text[:most]}... ({len(text)} characters)"


class Ran:
    """How a command ended."""

    def __init__(self, command, code, out, err):
        self.command, self.code, self.out, self.err = command, code, out, err

    def __str__(self):
        return f"$ {' '.join(self.command)}\n  exit {self.code}\n  out {short(self.out)}\n  err {short(self.err)}"


class Dir:
    """The directory of a case, and what can be done in it."""

    def __init__(self, which, keep=False):
        self.which = which
        self.archiver, self.indexer = tools(which)
        self.path = pathlib.Path(tempfile.mkdtemp(prefix="npkar-case-"))
        self.keep = keep
        self.log = []
        self.patience = WALL_SECONDS  # so long a command may sleep
        self.strict = "NPKAR_HAS_NO_CODES" not in os.environ  # tests/ar_audit.py looks at what npkar writes

    def close(self):
        if self.keep:
            print(f"kept {self.path}")
            return
        for folder, _, _ in os.walk(self.path):
            os.chmod(folder, 0o700)
        shutil.rmtree(self.path)

    # files

    def file(self, name, data=b"", mode=0o644, date=OLD):
        path = self.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        path.chmod(mode)
        os.utime(path, (date, date))
        return name

    def files(self, names):
        """One small file for each letter: `a` holds "a\\n"."""
        for name in names:
            self.file(name, name + "\n")

    def compiled(self, compiler, name, *options):
        """An object of `int var; int fun(void)` that a compiler makes."""
        source = self.file("source.c", "int var = 1;\nint fun(void) { return var; }\nstatic int own;\nint *use(void);\n")
        r = subprocess.run([compiler, "-c", *options, source, "-o", name], cwd=self.path, capture_output=True, text=True)
        true(r.returncode == 0, f"{compiler} failed: {r.stderr}")
        return name

    def bytes(self, name):
        path = self.path / name
        if not path.exists():
            raise Wrong(f"there's no {name}; there is {sorted(os.listdir(self.path))}")
        return path.read_bytes()

    def there(self, name):
        return os.path.lexists(self.path / name)

    def stat(self, name):
        return os.lstat(self.path / name)

    # commands

    def command(self, words, given=b"", folder=".", umask=0o022, **env):
        settings = {k: v for k, v in os.environ.items() if not k.startswith(("LC_", "LANG", "TZ", "SYM64", "SOURCE_DATE"))}
        settings.update({"LC_ALL": "C", "TZ": "UTC"}, **{k: str(v) for k, v in env.items()})
        run, name = list(words), words[0]
        if name == "npkar-ranlib":  # the same program under another name, as its users have it
            link = self.path.parent / f"{self.path.name}-npkranlib"
            if not link.is_symlink():
                link.symlink_to(run[1])
            run = [str(link), *run[2:]]
        before = self.archives() if self.which == "npkar" else {}
        try:
            with subprocess.Popen(run, cwd=self.path / folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=settings, umask=umask) as process:
                try:
                    resource.prlimit(process.pid, resource.RLIMIT_CPU, (WORK_SECONDS, WORK_SECONDS + 1))
                except ProcessLookupError:
                    pass  # it has ended already
                try:
                    out, err = process.communicate(given, timeout=self.patience)
                except subprocess.TimeoutExpired:
                    process.kill()
                    raise Wrong(f"$ {' '.join(run)}\n  sleeps for ever") from None
        finally:
            if name == "npkar-ranlib":
                link.unlink()
        if process.returncode in (-signal.SIGXCPU, -signal.SIGKILL):
            raise Wrong(f"$ {' '.join(run)}\n  doesn't end")
        ran = Ran(run, process.returncode, out, err)
        self.log.append(str(ran))
        if self.which == "npkar" and self.strict:
            for path, stamp in self.archives().items():
                faults = [] if before.get(path) == stamp else ar_audit.audit(path, symbols=False)
                if faults:
                    raise Wrong(f"{path.name} isn't as an archive has to be: {faults[:3]}\n{ran}")
        return ran

    def archives(self):
        """All archives here, and what shows whether one was written to."""
        found = {}
        for path in self.path.rglob("*"):
            if path.is_file() and not path.is_symlink() and os.access(path, os.R_OK):
                with open(path, "rb") as f:
                    if f.read(8) in (model.MAGIC, model.THIN):
                        found[path] = (path.stat().st_ino, path.stat().st_mtime_ns, path.stat().st_size)
        return found

    def ar(self, *words, **how):
        return self.command([*self.archiver, *words], **how)

    def ranlib(self, *words, **how):
        return self.command([*self.indexer, *words], **how)

    def good(self, *words, **how):
        """Runs the archiver, which has to succeed without a word on standard error."""
        ran = self.ar(*words, **how)
        if ran.code != 0 or ran.err:
            raise Wrong(f"this should work without a message:\n{ran}")
        return ran

    def says(self, *words, out, **how):
        """Runs the archiver, which has to succeed and print just this."""
        same(self.good(*words, **how).out, out.encode() if isinstance(out, str) else out, f"what {' '.join(words)} prints")

    def refused(self, *words, about="", code="", ranlib=False, **how):
        """Runs the archiver, which has to fail with a message that has `about` in it. `code` is npkar's code
        for what's wrong, such as ARC-004, and says nothing to the others."""
        ran = self.ranlib(*words, **how) if ranlib else self.ar(*words, **how)
        if ran.code <= 0 or not ran.err:
            raise Wrong(f"this should fail with a message:\n{ran}")
        if about and about not in ran.err.decode(errors="replace"):
            raise Wrong(f"the message should name {about!r}:\n{ran}")
        # self_test.py puts GNU ar in npkar's place, which has no codes
        if code and self.which == "npkar" and "NPKAR_HAS_NO_CODES" not in os.environ and f"NPKAR-{code} ".encode() not in ran.err:
            raise Wrong(f"the message should have the code NPKAR-{code}:\n{ran}")
        return ran

    def names(self, archive, *want):
        """The members of an archive, in order, as the tool lists them."""
        same(self.good("t", archive).out.decode("utf-8", "surrogateescape").splitlines(), list(want), f"the members of {archive}")

    def is_archive(self, archive, want):
        """The bytes of an archive."""
        same(self.bytes(archive), want, f"the bytes of {archive}")


def same(got, want, what):
    if got == want:
        return
    if isinstance(got, bytes) and isinstance(want, bytes):
        at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
        raise Wrong(f"{what}: {len(got)} bytes instead of {len(want)}, and they differ from byte {at}\n"
                    f"  is        {short(got[max(0, at - 70):at + 130])}\n  should be {short(want[max(0, at - 70):at + 130])}")
    raise Wrong(f"{what}\n  is        {short(got)}\n  should be {short(want)}")


def true(condition, what):
    if not condition:
        raise Wrong(what)


def version(command):
    text = subprocess.run([*command, "--version"], capture_output=True, text=True).stdout
    found = re.search(r"\d+\.\d+(\.\d+)*", text.split("Copyright")[0])
    return found.group() if found else "unknown"
