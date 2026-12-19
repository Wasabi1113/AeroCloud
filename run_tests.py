"""Runs every test. Usage:  python run_tests.py"""
import subprocess
import sys

TESTS = ["tests/test_no_cad.py", "tests/test_selfremove.py", "tests/test_iss.py", "tests/test_apps.py", "tests/test_server.py", "tests/test_versions.py"]
bad = [t for t in TESTS if subprocess.run([sys.executable, "-I", t]).returncode]
print("ALL TESTS PASSED" if not bad else "FAILED: %s" % bad)
raise SystemExit(1 if bad else 0)
