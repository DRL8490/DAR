"""
1-Command Multi-Laptop Git Sync Tool (sync.py)
Usage in VS Code Terminal:
    py sync.py --pull
    py sync.py
    py sync.py "optional custom commit message"
"""
import os
import sys
import subprocess
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
NOREPLY_AUTHOR = "DRL8490 <DRL8490@users.noreply.github.com>"


def run(cmd):
    print(f"-> {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=BASE_DIR, text=True, capture_output=True, encoding="utf-8")
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip())
    return res


def pull_only():
    print("=== [PULL] Checking Local Status & Pulling Latest from origin/main ===")
    run(["git", "status", "-s"])
    run(["git", "fetch", "origin", "main"])
    res = run(["git", "pull", "--rebase", "--autostash", "origin", "main"])
    if res.returncode != 0:
        print("\nSTOP: Rebase conflict while pulling. Resolve conflicts before running sync.py.")
        sys.exit(1)
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=BASE_DIR, text=True, capture_output=True)
    print(f"\nUP TO DATE! Local workspace is now on commit {rev.stdout.strip()}.")


def main():
    args = sys.argv[1:]
    if args and args[0] in ("--pull", "-p", "pull"):
        pull_only()
        return

    print("=== [1/4] Locking GitHub Privacy-Safe Author (GH007) & Checking Status ===")
    run(["git", "config", "user.name", "DRL8490"])
    run(["git", "config", "user.email", "DRL8490@users.noreply.github.com"])
    run(["git", "status", "-s"])

    print("\n=== [2/4] Staging & Committing Local Laptop Changes ===")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=BASE_DIR, text=True, capture_output=True)
    if status.stdout.strip():
        run(["git", "add", "-A"])
        custom_msg = " ".join(args).strip()
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        commit_msg = custom_msg if custom_msg else f"sync: workspace update ({ts})"
        c_res = run(["git", "commit", f"--author={NOREPLY_AUTHOR}", "-m", commit_msg])
        if c_res.returncode != 0:
            print("\nSTOP: git commit failed. Push aborted.")
            sys.exit(1)
    else:
        print("No new local file edits to commit.")

    print("\n=== [3/4] Safely Pulling & Rebasing Updates from origin/main ===")
    run(["git", "fetch", "origin", "main"])
    pull_res = run(["git", "pull", "--rebase", "origin", "main"])
    if pull_res.returncode != 0:
        print("\nSTOP: Real merge conflict detected with the other laptop!")
        print("Aborting rebase to prevent silently overwriting newer code on Render.")
        run(["git", "rebase", "--abort"])
        print("Run 'git pull --rebase origin main' manually to review and resolve the conflict.")
        sys.exit(1)

    print("\n=== [4/4] Pushing Unified History to GitHub & Render ===")
    push_res = run(["git", "push", "origin", "main"])
    if push_res.returncode == 0:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=BASE_DIR, text=True, capture_output=True)
        print(f"\nSUCCESS! Commit {rev.stdout.strip()} is synced to GitHub and deploying to Render.")
    else:
        print("\nWARNING: Push encountered an issue. Check the git output above.")
        sys.exit(1)


if __name__ == "__main__":
    main()
