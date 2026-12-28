"""The marketplace is this folder, so `claude plugin update` copies all of it into Claude's plugin cache, the generated models of benchmark/ and the worktrees
in .claude/ too: 600 MB for a plugin of 9 MB, once per version. This lists what the installed versions hold and, only with --do, takes those copies out
of the versions named. Never a file git keeps, never anything in the repository itself.

    python setup/slim_cache.py                      what each version holds
    python setup/slim_cache.py --do 3.67.1 3.67.0   take the copies out of these"""
import os
import re
import shutil
import sys

CACHE = os.path.expanduser("~/.claude/plugins/cache/CAD4Ai/CAD4Ai")
# folders that only a build or a check writes (.gitignore) and that no part of the plugin reads
MADE = re.compile(r"(^|/)(\.claude/worktrees/[^/]+|(benchmark|examples)/.*(\.cad4ai|_sc|\.insight|history|bench_out|\.viewer-data))$")


def size(d):
    n = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            try:
                n += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return n


def made(version):
    """The folders of an installed version that are copies of generated data."""
    root, out = os.path.join(CACHE, version), []
    for top in (".claude", "benchmark", "examples"):
        for r, ds, _ in os.walk(os.path.join(root, top)):
            for d in list(ds):
                if MADE.search(os.path.relpath(os.path.join(r, d), root).replace("\\", "/")):
                    out.append(os.path.join(r, d))
                    ds.remove(d)
    return out


def main(argv):
    if not os.path.isdir(CACHE):
        print("no installed versions here")
        return 0
    versions = sorted(os.listdir(CACHE), key=lambda v: [int(x) if x.isdigit() else 0 for x in v.split(".")])
    do = argv[argv.index("--do") + 1:] if "--do" in argv else []
    for v in do or versions:
        if v not in versions:
            print(f"{v}: not installed")
            return 1
        ds = made(v)
        mb = sum(map(size, ds)) / 1e6
        if do:
            for d in ds:
                shutil.rmtree(d, ignore_errors=True)
        print(f"{v}: {mb:.0f} MB of generated copies in {len(ds)} folders" + (" taken out" if do else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
