"""Run every test, with the test classes side by side: python tools/test.py"""

import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def classes(suite):
    for part in suite:
        if isinstance(part, unittest.TestSuite):
            yield from classes(part)
        else:
            kind = type(part)
            # A file that can't be imported becomes one failing test named after it.
            yield f"{kind.__module__}.{kind.__qualname__}" if kind.__module__ != "unittest.loader" else part.id().split("_FailedTest.")[-1]


def run(name):
    done = subprocess.run([sys.executable, "-m", "unittest", name], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return name, done.returncode, done.stderr


names = sorted(set(classes(unittest.TestLoader().discover(os.path.join(ROOT, "tests"), top_level_dir=ROOT))))
total = failed = 0
with ThreadPoolExecutor(min(6, max(2, (os.cpu_count() or 2) // 2))) as pool:
    for name, code, output in pool.map(run, names):
        total += int(output.split("Ran ")[-1].split()[0]) if "Ran " in output else 0
        if code:
            failed += 1
            print(output)
print(f"{total} tests in {len(names)} groups, {failed} groups failed")
sys.exit(bool(failed))
