#!/usr/bin/env python3
"""Rung 2 (AT-22, plan doc 04 §9): real C libraries are the same with npkar as with GNU ar, and pass their own tests.

    rung2_libraries.py [NAME...]

Each project of pins.toml is built twice in the same directory, by its own makefile and GNU Make: with npkar, where nobody may call another archiver,
and with GNU ar. The archives have to have the same bytes. Then the project's own tests run with npkar's.
"""
import shutil
import sys
import tempfile
import time

from tools import Desk, need, pins, rung, shell, source


def climb():
    chosen = {name: pin for name, pin in pins().items() if "libraries" in pin and (not sys.argv[1:] or name in sys.argv[1:])}
    need(chosen, "there's no such project in pins.toml")
    done = []
    with tempfile.TemporaryDirectory(prefix="npkar-rung2-") as name:
        desk = Desk(name)
        place = desk.folder / "work"
        built = {}
        for project, pin in chosen.items():
            began = time.monotonic()
            for tool in ("GNU ar", "npkar"):
                shutil.copytree(source(project, pin), place, symlinks=True)
                environment = desk.environment(ZLIB=str(built.get("zlib", ""))) if tool == "npkar" else desk.environment("ar", "ranlib", ZLIB=str(built.get("zlib", "")))
                for command in pin["build"]:
                    shell(command, place, environment)
                libraries = {library: (place / library).read_bytes() for library in pin["libraries"]}
                if tool == "GNU ar":
                    theirs = libraries
                    shutil.rmtree(place)
            for library in pin["libraries"]:
                need(theirs[library] == libraries[library], f"{project}: {library} isn't the one that GNU ar makes")
            for command in pin["test"]:
                shell(command, place, environment)
            desk.nobody_else()
            built[project] = place.rename(desk.folder / project)
            done.append(project)
            print(f"{project}: {', '.join(pin['libraries'])} as with GNU ar, and its tests pass ({time.monotonic() - began:.0f} s)", flush=True)
    return f"{len(done)} projects: {', '.join(done)}"


if __name__ == "__main__":
    rung(climb)
