#!/usr/bin/env python3
"""Gate `thin` (AT-07, plan doc 05 §4): the shortest way through npkar.

npkar, built at -O0 and at -O2, makes the archive of the example in doc 01 §2 and one of the parts of a
program. Both have to be those that GNU ar makes, byte for byte, and to be listed and printed the
same. ld.lld takes from the second what the program needs and leaves the rest, and the program exits 7.
"""
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
import objects  # noqa: E402

LLD = pathlib.Path(os.environ.get("LLVM_BIN", "/usr/lib/llvm-20/bin")) / "ld.lld"
PARTS = {  # a program without a C library: it leaves with what `seven` gives
    "start.c": "int seven(void); void _start(void) { __asm__ volatile(\"syscall\" : : \"a\"(60), \"D\"(seven())); __builtin_unreachable(); }",
    "seven.c": "extern int four; int three(void); int seven(void) { return four + three(); }",
    "three.c": "int four = 4; int three(void) { return 3; }",
    "unused.c": "int missing(void); int unused(void) { return missing(); }",  # taking this would be an error
}


def main():
    wrong = []
    with tempfile.TemporaryDirectory(prefix="npkar-thin-") as name:
        folder = pathlib.Path(name)

        def run(*words):
            return subprocess.run([str(w) for w in words], cwd=folder, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)

        (folder / "a.txt").write_text("x")
        (folder / "an_object_with_a_long_name.o").write_bytes(objects.elf("foo"))
        for source, text in PARTS.items():
            (folder / source).write_text(text)
            r = run("gcc", "-c", "-O1", "-ffreestanding", "-fno-stack-protector", source)
            assert r.returncode == 0, r.stderr.decode()
        jobs = {"example.a": ["a.txt", "an_object_with_a_long_name.o"], "parts.a": ["unused.o", "seven.o", "three.o", "a.txt"], "empty.a": []}
        for level in "", "-O0":
            npkar = ROOT / f"build/npkar{level}"
            for archive, members in jobs.items():
                for made in (archive, "gnu.a"):
                    (folder / made).unlink(missing_ok=True)
                for program, made in (npkar, archive), ("ar", "gnu.a"):
                    r = run(program, "rc", made, *members)
                    if r.returncode or r.stdout or r.stderr:
                        wrong.append(f"{program} rc {made} exits {r.returncode} and says {r.stdout + r.stderr}")
                if (folder / archive).read_bytes() != (folder / "gnu.a").read_bytes():
                    wrong.append(f"{npkar.name} makes another {archive} than GNU ar")
                for letter in "tp":
                    ours, theirs = run(npkar, letter, archive), run("ar", letter, archive)
                    if (ours.returncode, ours.stdout, ours.stderr) != (0, theirs.stdout, b""):
                        wrong.append(f"{npkar.name} {letter} {archive} exits {ours.returncode} and gives {ours.stdout[:200]} {ours.stderr[:200]}")
            r = run(LLD, "-static", "-o", "program", "start.o", "parts.a")
            if r.returncode:
                wrong.append(f"ld.lld can't link with {npkar.name}'s archive: {r.stderr.decode()[:400]}")
            elif (r := run("./program")).returncode != 7:
                wrong.append(f"the program linked with {npkar.name}'s archive exits {r.returncode}, and should exit 7")
    print("\n".join(wrong) or f"{len(jobs)} archives are GNU ar's, at -O0 and -O2, and a program linked from one exits 7")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
