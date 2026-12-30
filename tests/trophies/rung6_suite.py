#!/usr/bin/env python3
"""Rung 6 (AT-23, plan doc 04 §9): the five tools of the family build a program, and nobody else helps.

npkmake reads a makefile as anybody would write it. npkcee compiles zlib and a program that packs and unpacks a text, npkasm assembles its beginning
and two functions that zlib asks for, npkar puts all that into two libraries, one of them thin, and npkld links the program. It runs and finds
its text again. Then one source changes: npkmake calls who's needed, npkar replaces one member, and the program does something else.

strace writes down every program that's started. Beside the five there may be the shell, for the recipes, and LLVM's `opt` and `llc`, by which
npkcee makes machine code of what it has compiled. The four sisters are built from pinned commits of their public repositories, once, by the
Nitpick compiler that builds npkar.
"""
import collections
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

from rung5_other_systems import PARTS, PROGRAM
from tools import LLVM_BIN, NPKAR, ROOT, SOURCES, need, pins, rung, shell, source

PROGRAMS = {"npkasm": ["npkasm"], "npkcee": ["npkcee", "npkcee_core"], "npkld": ["npkld"], "npkmake": ["npkmake"]}
MAKEFILE = f"""CC = npkcee
AS = npkasm
LD = npkld
RANLIB = ranlib
CFLAGS = -std=c99 -O2 -ffreestanding -DZ_SOLO -DNO_GZIP -w -Izlib
PARTS = {PARTS}

program: start.o main.o libz.a libmemory.a
	$(LD) -static -o $@ start.o main.o libz.a libmemory.a
libz.a: $(PARTS:%=%.o)
	$(AR) $(ARFLAGS) $@ $?
	$(RANLIB) $@
libmemory.a: memory.o
	$(AR) rcsT $@ $^
%.o: zlib/%.c
	$(CC) $(CFLAGS) -c -o $@ $<
main.o: main.c
	$(CC) $(CFLAGS) -c -o $@ $<
%.o: %.asm
	$(AS) -f elf64 -o $@ $<
"""
START = """global _start
extern trial
section .text
_start: xor ebp, ebp
        call trial
        mov edi, eax
        mov eax, 60
        syscall
"""
MEMORY = """global memcpy, memset
section .text
memcpy: mov rax, rdi
        mov rcx, rdx
        rep movsb
        ret
memset: mov r8, rdi
        mov eax, esi
        mov rcx, rdx
        rep stosb
        mov rax, r8
        ret
"""


def suite():
    """The directory with all programs of the sisters, which are built if they aren't there."""
    chosen = {name: pin for name, pin in pins().items() if pin.get("rung") == 6}
    chosen["npkld"] = __import__("tomllib").loads((ROOT / "tests/tools.toml").read_text())["npkld"]
    place = SOURCES.parent / ("suite-" + "-".join(chosen[name]["commit"][:7] for name in sorted(chosen)))
    if place.exists():
        return place
    new = place.with_name(f".suite-{os.getpid()}")
    try:
        new.mkdir(parents=True)
        for name, programs in PROGRAMS.items():
            files = source(name, chosen[name])
            if not (files / ".nitpick").exists():
                (files / ".nitpick").symlink_to(ROOT / ".nitpick")  # where they all look for the compiler's library
            for program in programs:
                shell(f"scripts/build.sh -O0 {files}/src/{program}.npk {new}/{program}", ROOT, {**os.environ, "LLVM_BIN": str(LLVM_BIN)})
                for rest in new.glob(f"{program}.*"):
                    rest.unlink()
        new.rename(place)
    finally:
        shutil.rmtree(new, ignore_errors=True)
    return place


def make(folder, tools, environment):
    """Lets npkmake work under strace, and counts the programs that are started."""
    log = folder / "started"
    log.mkdir()
    ran = subprocess.run([shutil.which("strace"), "-ff", "-qq", "-s", "300", "-e", "trace=execve,execveat", "-e", "signal=none", "-o", str(log / "by"), str(tools / "npkmake"), "-j4"],
                         cwd=folder, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600)
    need(ran.returncode == 0, f"npkmake exits {ran.returncode}: {(ran.stdout + ran.stderr)[-1500:]}")
    started = collections.Counter()
    for path in log.iterdir():
        for name in re.findall(r'^execve\("([^"]+)".*= 0$', path.read_text(), re.M):
            started[pathlib.Path(name).name if name != "/proc/self/exe" else "itself again"] += 1
    shutil.rmtree(log)
    return started


def climb():
    need(shutil.which("strace"), "strace isn't there, and it's what sees which programs are started")
    tools = suite()
    with tempfile.TemporaryDirectory(prefix="npkar-rung6-") as name:
        folder = pathlib.Path(name)
        programs = folder / "programs"
        programs.mkdir()
        for path in tools.iterdir():
            (programs / path.name).symlink_to(path)
        for called in ("ar", "ranlib"):
            (programs / called).symlink_to(NPKAR)
        for called in ("opt", "llc"):
            (programs / called).symlink_to(LLVM_BIN / called)
        (programs / "sh").symlink_to("/bin/sh")
        # With no other directory on PATH, a program that isn't one of these isn't found either
        environment = {"PATH": str(programs), "LC_ALL": "C", "HOME": str(folder), "TMPDIR": str(folder)}
        work = folder / "work"
        work.mkdir()
        shutil.copytree(source("zlib", pins()["zlib"]), work / "zlib")
        # memcpy and memset come from npkasm here, and so does the beginning
        text = "\n".join(line for line in PROGRAM.splitlines() if not line.startswith(("void *mem", "void _start", "__attribute__")))
        for file, contents in {"makefile": MAKEFILE, "start.asm": START, "memory.asm": MEMORY, "main.c": text}.items():
            (work / file).write_text(contents)
        allowed = {*(program for some in PROGRAMS.values() for program in some), "ar", "ranlib", "sh", "opt", "llc", "itself again"}

        def step(expect, archiving):
            started = make(work, tools, environment)
            need(set(started) <= allowed, f"others were started: {sorted(set(started) - allowed)}")
            need((started["ar"], started["ranlib"]) == archiving, f"npkar was started {started['ar']} times as ar and {started['ranlib']} as ranlib, and not {archiving}")
            got = subprocess.run([work / "program"], timeout=30).returncode
            need(got == expect, f"the program exits {got}, and not {expect}")
            return started

        first = step(42, (2, 1))
        parts = PARTS.split()
        listed = subprocess.run([NPKAR, "t", "libz.a"], cwd=work, capture_output=True, text=True).stdout.split()
        need(listed == [f"{part}.o" for part in parts], f"libz.a has {listed}")
        need((work / "libmemory.a").read_bytes().startswith(b"!<thin>"), "libmemory.a isn't thin")
        changed = work / "zlib/deflate.c"
        # Without the check for the version, deflateInit fails if somebody says so here
        source_text = changed.read_text()
        there = "int ZEXPORT deflateInit2_("
        need(there in source_text, "zlib's deflateInit2_ isn't where it was")
        begins = source_text.index("{", source_text.index(there)) + 1
        changed.write_text(source_text[:begins] + "\n    if (strm) return Z_MEM_ERROR;" + source_text[begins:])
        os.utime(changed)
        second = step(1, (1, 1))
        need(second["npkcee"] == 1 and second["npkasm"] == 0, f"one source has changed, and npkmake started {dict(second)}")
        need(subprocess.run([NPKAR, "t", "libz.a"], cwd=work, capture_output=True, text=True).stdout.split() == listed, "the members of libz.a aren't in their order any more")
    return "npkmake, npkcee, npkasm, npkar and npkld build zlib and a program: " + ", ".join(f"{name} {count}×" for name, count in sorted(first.items()))


if __name__ == "__main__":
    rung(climb)
