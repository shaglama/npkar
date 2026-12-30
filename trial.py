import subprocess, sys, os, collections, re, concurrent.futures
sys.path.insert(0, "tests")
import real
paths = real.libraries(["/usr", "/opt", "/home/runner", "/snap"])
by = collections.Counter(p.split("/")[1] + "/" + "/".join(p.split("/")[2:5]) for p in paths)
print(len(paths), "archives", sum(map(os.path.getsize, paths)) // 1000000, "MB"); print(by.most_common(40))
def check(part):
    return subprocess.run([real.TOOLS["npkar"], "--check", *part], capture_output=True, text=True, errors="replace").stderr
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    said = "".join(pool.map(check, [paths[i:i + 50] for i in range(0, len(paths), 50)])).splitlines()
kinds = collections.defaultdict(list)
for line in said:
    kinds[re.sub(r"`[^']*'", "X", re.sub(r"\d+", "N", line.split("fault: ")[-1]))].append(line)
for kind, lines in sorted(kinds.items(), key=lambda k: -len(k[1])):
    print(f"== {len(lines)} x {kind[:200]}")
    for line in lines[:: max(1, len(lines) // 6)][:7]:
        print("  ", line[:400])
