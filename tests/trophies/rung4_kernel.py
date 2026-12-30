#!/usr/bin/env python3
"""Rung 4 (AT-23, plan doc 04 §9): the Linux kernel is built with npkar, and starts.

    rung4_kernel.py [--keep]

A small configuration of the pinned kernel, for processors of 32 bits since those of 64 want a library's headers, is built twice in the same place, with npkar and with GNU ar. The kernel puts its objects into some
hundred thin archives, one in the other, and moves members in the last one. All of them have to have the same bytes, and so do vmlinux and the
image. Then QEMU starts the image that npkar helped to make, with a first program that says something and turns the machine off.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

from tools import JOBS, Desk, need, pins, rung, shell, source

# Beside `make tinyconfig`: a console on a serial line, a first program from memory, and enough else to have some hundred archives
WANTED = """PRINTK TTY SERIAL_8250 SERIAL_8250_CONSOLE BLK_DEV_INITRD RD_GZIP BINFMT_ELF PCI ACPI NET UNIX PROC_FS SYSFS MODULES EXT4_FS CRYPTO""".split()
INIT = r"""
static long call(long n, long a, long b, long c, long d) { __asm__ volatile("int $0x80" : "+a"(n) : "b"(a), "c"(b), "d"(c), "S"(d) : "memory"); return n; }
void _start(void) {
    static const char text[] = "the kernel that npkar helped to build runs\n";
    call(4, 1, (long)text, sizeof text - 1, 0);
    call(88, 0xfee1dead, 672274793, 0x4321fedc, 0);
    for (;;) call(29, 0, 0, 0, 0);
}
"""


def build(kernel, place, environment):
    place.mkdir()
    make = f"make -C {kernel} O={place} ARCH=i386 AR=$AR HOSTAR=$AR"
    fixed = environment | {"KBUILD_BUILD_TIMESTAMP": "2026-01-01", "KBUILD_BUILD_USER": "npkar", "KBUILD_BUILD_HOST": "npkar"}
    shell(f"{make} tinyconfig && {kernel}/scripts/config --file .config {' '.join(f'-e {name}' for name in WANTED)} && {make} olddefconfig", place, fixed)
    shell(f"{make} -j{JOBS} bzImage modules", place, fixed, seconds=3000)
    found = {str(path.relative_to(place)): path.read_bytes() for path in place.rglob("*.a") if not path.is_symlink()}
    return found | {name: (place / name).read_bytes() for name in ("vmlinux", "arch/x86/boot/bzImage")}


def start(folder, image):
    """What the kernel and its first program say."""
    (folder / "init.c").write_text(INIT)
    shell("gcc -m32 -static -nostdlib -fno-pic -O1 -ffreestanding -fno-stack-protector -o init init.c && echo init | cpio -o -H newc --quiet | gzip > init.gz", folder, None)
    ran = subprocess.run(["qemu-system-x86_64", "-m", "256", "-nographic", "-no-reboot", "-kernel", str(image), "-initrd", "init.gz", "-append", "console=ttyS0 panic=-1", "-net", "none"],
                         cwd=folder, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=300)
    return ran.stdout


def climb():
    kernel, began = source("linux", pins()["linux"]), time.monotonic()
    folder = pathlib.Path(tempfile.mkdtemp(prefix="npkar-rung4-"))
    try:
        desk = Desk(folder)
        place = folder / "work"
        theirs = build(kernel, place, desk.environment(shutil.which("ar"), shutil.which("ranlib")))
        shutil.rmtree(place)
        ours = build(kernel, place, desk.environment())
        desk.nobody_else()
        need("vmlinux.a" in ours and len(ours) > 50, f"there are only {len(ours)} archives")
        need(ours.keys() == theirs.keys(), f"other archives come out: {sorted(ours.keys() ^ theirs.keys())[:10]}")
        others = sorted(name for name in ours if ours[name] != theirs[name])
        need(not others, f"{len(others)} files aren't those that GNU ar makes: {others[:10]}")
        thin = sum(data.startswith(b"!<thin>") for data in ours.values())
        said = start(folder, place / "arch/x86/boot/bzImage")
        need("the kernel that npkar helped to build runs" in said, f"the kernel doesn't start:\n{said[-2000:]}")
    finally:
        if "--keep" in sys.argv:
            print(f"it's in {folder}")
        else:
            shutil.rmtree(folder, ignore_errors=True)
    return f"Linux 6.18.71: {len(ours) - 2} archives, {thin} of them thin, vmlinux and the image are the same as with GNU ar, and it starts in QEMU ({time.monotonic() - began:.0f} s)"


if __name__ == "__main__":
    rung(climb)
