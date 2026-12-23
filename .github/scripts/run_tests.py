#!/usr/bin/env python3
"""Run every test folder of the kit, four at a time, and fail if any test fails — or if a folder runs no test at all.

    python3 .github/scripts/run_tests.py                     # from anywhere: every sample's and tool's tests
    python3 .github/scripts/run_tests.py tools/ivn/tests     # only the folders named, from the kit's root (the Site workflow names `site`)

It DISCOVERS the folders (any `tests/` directly under `samples/<name>/` or `tools/<name>/`), so a later change that adds a
sample or a tool with tests needs no edit here or in the CI workflow. The two checks that are not unittest folders are
listed in EXTRA. Needs only Python 3.9 or newer and the standard library (S29's template tests also use jinja2, which CI installs and which they skip without); no network, no secret. A test that needs a private
stand-in or a recorded bench run skips itself and says so; the skip count is printed so a rise is visible.

The folders run side by side, one on each of the machine's cores (at most four, what a GitHub-hosted runner has). Each of
the four works in a copy of the kit of its own, because some tests write a file beside the code and others compare the
kit's files before and after. A folder in SPLIT is long enough to hold up all the rest, so its tests are dealt out in
parts; every other folder is one part. The seconds each part took are printed: a folder that grows past about two minutes
belongs in SPLIT.

Each folder runs through `test_counts.py run`, which is `unittest discover` with a count of each test file's tests; once
every folder has run, each test count a sample's or tool's README states is held to what ran (test_counts.py says which
wordings it reads).
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import pathlib
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_counts  # noqa: E402

COUNTS = ".github/scripts/test_counts.py"
EXTRA = [("tools/selfcheck --self-test", [sys.executable, "tools/selfcheck/selfcheck.py", "--self-test"]),
         ("test_counts --self-test", [sys.executable, COUNTS, "--self-test"])]
SPLIT = {"tools/ivn/tests": 12, "tools/manifest/tests": 12, "site": 4}   # folder: parts (each part of `site` builds the site first)
WORKERS = min(4, os.cpu_count() or 1)


def folders() -> list[str]:
    found = sorted(p for pat in ("samples/*/tests", "tools/*/tests") for p in ROOT.glob(pat) if p.is_dir())
    return [str(p.relative_to(ROOT)) for p in found if any(p.glob("test_*.py"))]


def jobs_of(names: list[str]) -> list[tuple[str, str, list[str]]]:
    """``(folder, the name to print, command)`` for each part of each folder, the split folders first."""
    out = []
    for d in sorted(names, key=lambda d: d not in SPLIT):
        n = SPLIT.get(d, 1)
        out += [(d, d + (f" {i}/{n}" if n > 1 else ""), [sys.executable, COUNTS, "run", d, f"{i}/{n}"]) for i in range(1, n + 1)]
    return out


def main(argv: list[str]) -> int:
    names = [a.rstrip("/") for a in argv] or folders()
    jobs = jobs_of(names) + ([] if argv else [(name, name, cmd) for name, cmd in EXTRA])
    bad, total, counts, again = 0, 0, {}, []
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        kits = queue.Queue()
        for i in range(WORKERS):
            kits.put(pathlib.Path(shutil.copytree(ROOT, pathlib.Path(tmp) / str(i) / "kit", symlinks=True)))

        def run(job):
            kit, start = kits.get(), time.monotonic()
            try:
                env = dict(os.environ, PARTNER_KIT=str(kit), PYTHONDONTWRITEBYTECODE="1")
                r = subprocess.run(job[2], cwd=kit, env=env, capture_output=True, text=True)
                here = (r.stdout + r.stderr).replace(str(kit.resolve()), str(ROOT)).replace(str(kit), str(ROOT))   # the copy is gone when this is read
                return job, r.returncode, here, time.monotonic() - start
            finally:
                kits.put(kit)

        try:
            for done in concurrent.futures.as_completed([pool.submit(run, job) for job in jobs]):
                (folder, name, cmd), code, out, took = done.result()
                per_file = re.findall(r"^COUNTS (\{.*\})$", out, re.M)
                for file, (n, skipped) in (json.loads(per_file[-1]) if per_file else {}).items():
                    seen = counts.setdefault(str(pathlib.Path(folder).parent), {}).setdefault(file, [0, 0])
                    seen[0] += n
                    seen[1] += skipped
                ran = re.findall(r"Ran (\d+) tests?", out)
                skip = re.findall(r"skipped=(\d+)", out)
                n = int(ran[-1]) if ran else 0
                total += n
                ok = code == 0 and (n > 0 or name in dict(EXTRA))
                bad += not ok
                print(f"{'OK  ' if ok else 'FAIL'} {name:46} ran={n:<4} skipped={skip[-1] if skip else 0:<3} {took:4.0f} s", flush=True)
                if not ok:
                    print("     " + "\n     ".join(out.strip().split("\n")[-60:]), flush=True)
                    again.append("python3 " + " ".join(cmd[1:]))
        except BaseException:                      # Ctrl-C: drop everything still waiting
            pool.shutdown(cancel_futures=True)
            raise
    stale = test_counts.check(ROOT, counts)
    for s in stale:
        print(f"FAIL {s}")
    bad += len(stale)
    print(f"\n{len(names)} test folders, {total} tests" + (f", {len(stale)} README counts that do not match" if stale else "")
          + ": " + ("ALL GREEN" if not bad else f"{bad} FAILED"))
    for line in again:
        print(f"  to run it again, from the kit's root: {line}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
