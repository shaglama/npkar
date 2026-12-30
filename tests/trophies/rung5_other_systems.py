#!/usr/bin/env python3
"""Rung 5 (AT-23, plan doc 04 §9): a real library for Windows and macOS, archived by npkar, is what linkers for these systems take.

zlib's compression, which needs no C library, is compiled by Clang for both systems and for Linux. npkar's archives have to have the bytes of
llvm-ar's. lld-link and ld64.lld link a program with them that packs and unpacks a text, and what they make has to be the same as with llvm-ar's
archive and hold the library's code. Built for Linux, by the same steps, the program runs and finds its text again.
"""
import tempfile

from tools import LLVM_BIN, Desk, need, pins, rung, shell, source

PARTS = "adler32 crc32 deflate infback inffast inflate inftrees trees zutil"
PROGRAM = r"""
#include "zlib.h"
static unsigned char room[1 << 19], packed[4096], text[20000], again[20000];
static unsigned long used;
static void *give(void *all, unsigned items, unsigned size) { unsigned long at = used; used += ((unsigned long)items * size + 15) & ~15ul; return used > sizeof room ? 0 : room + at; }
static void take(void *all, void *what) { }
int trial(void) {
    z_stream s;
    unsigned i;
    for (i = 0; i < sizeof text; i++) text[i] = "npkar packs this text. "[i % 23];
    s.zalloc = give; s.zfree = take; s.opaque = 0;
    if (deflateInit(&s, 9) != Z_OK) return 1;
    s.next_in = text; s.avail_in = sizeof text; s.next_out = packed; s.avail_out = sizeof packed;
    if (deflate(&s, Z_FINISH) != Z_STREAM_END || deflateEnd(&s) != Z_OK) return 2;
    unsigned long size = s.total_out;
    used = 0;
    s.next_in = packed; s.avail_in = size;
    if (inflateInit(&s) != Z_OK) return 3;
    s.next_out = again; s.avail_out = sizeof again;
    if (inflate(&s, Z_FINISH) != Z_STREAM_END || inflateEnd(&s) != Z_OK) return 4;
    for (i = 0; i < sizeof text; i++) if (text[i] != again[i]) return 5;
    return size < 1000 ? 42 : 6;
}
void *memcpy(void *to, const void *from, __SIZE_TYPE__ n) { char *a = to; const char *b = from; while (n--) *a++ = *b++; return to; }
void *memset(void *to, int byte, __SIZE_TYPE__ n) { char *a = to; while (n--) *a++ = byte; return to; }
#ifdef __linux__
__attribute__((force_align_arg_pointer)) void _start(void) { __asm__ volatile("syscall" : : "a"(60), "D"(trial())); __builtin_unreachable(); }
#elif defined(_WIN32)
int _fltused;
int main(void) { return trial(); }
#endif
"""
SYSTEMS = {  # the target, the kind of archive, and how a program is linked
    "Linux": ("x86_64-linux-gnu", "gnu", "{llvm}/ld.lld -static -o program main.o libz.a", "program"),
    "Windows": ("x86_64-pc-windows-msvc", "coff", "{llvm}/lld-link /entry:main /subsystem:console /nodefaultlib /brepro /out:program.exe main.o libz.a", "program.exe"),
    "macOS": ("arm64-apple-macos13", "darwin", "{llvm}/ld64.lld -dylib -arch arm64 -platform_version macos 13 13 -o program.dylib main.o libz.a", "program.dylib")}


def climb():
    zlib = source("zlib", pins()["zlib"])
    done = []
    with tempfile.TemporaryDirectory(prefix="npkar-rung5-") as name:
        desk = Desk(name)
        for system, (target, kind, link, made) in SYSTEMS.items():
            place = desk.folder / system
            place.mkdir()
            (place / "main.c").write_text(PROGRAM)
            compiler = f"{LLVM_BIN}/clang -target {target} -O2 -ffreestanding -fno-builtin -fno-stack-protector -DZ_SOLO -DNO_GZIP -w -I{zlib} -c"
            environment = desk.environment()
            objects = " ".join(f"{part}.o" for part in PARTS.split())
            shell(f"{compiler} main.c && for part in {PARTS}; do {compiler} {zlib}/$part.c; done", place, environment)
            shell(f"$AR rc --format={kind} libz.a {objects} && $RANLIB libz.a && $AR --check libz.a", place, environment)
            ours = (place / "libz.a").read_bytes()
            shell(link.format(llvm=LLVM_BIN), place, environment)
            program = (place / made).read_bytes()
            desk.nobody_else()
            (place / "libz.a").unlink()
            shell(f"{LLVM_BIN}/llvm-ar rc --format={kind} libz.a {objects}", place, desk.environment("ar", "ranlib"))
            need((place / "libz.a").read_bytes() == ours, f"{system}: llvm-ar makes another libz.a")
            (place / made).unlink()
            shell(link.format(llvm=LLVM_BIN), place, environment)
            need((place / made).read_bytes() == program, f"{system}: the linker makes something else with llvm-ar's archive")
            need(b"unknown compression method" in program, f"{system}: zlib's inflate isn't in {made}")
            if system == "Linux":
                shell("code=0; ./program || code=$?; [ $code = 42 ] || { echo it exits $code; false; }", place, environment)
            done.append(f"{system} ({len(program):,} bytes)")
    return f"zlib for {', '.join(done)} is archived as by llvm-ar and linked from there"


if __name__ == "__main__":
    rung(climb)
