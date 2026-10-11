"""Confirm that main contains every local and origin development branch."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def main():
    branches = git(
        "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes/origin"
    ).splitlines()
    missing = []
    checked = 0
    for branch in branches:
        if branch.endswith("/HEAD") or branch == "refs/heads/main":
            continue
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", branch, "main"], cwd=ROOT
        )
        if result.returncode not in (0, 1):
            raise SystemExit(f"Could not check branch {branch}")
        checked += 1
        if result.returncode:
            missing.append(branch)
    if missing:
        raise SystemExit("Branches not fully included in main: " + ", ".join(missing))
    print(f"PASS: main includes all {checked} local/origin branch tips.")


if __name__ == "__main__":
    main()
