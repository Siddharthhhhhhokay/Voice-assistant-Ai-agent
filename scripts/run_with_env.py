"""Run a command with GROQ_* variables from .env loaded (plain parse; .env is not shell-safe). Never prints values.
Usage: python scripts/run_with_env.py <command...>"""
import os, subprocess, sys
for line in open(os.path.join(os.path.dirname(__file__), "..", ".env"), encoding="utf-8"):
    k, sep, v = line.strip().partition("=")
    if sep and k.startswith("GROQ_"):
        os.environ[k] = v.strip().strip('"').strip("'")
sys.exit(subprocess.call(sys.argv[1:]))
