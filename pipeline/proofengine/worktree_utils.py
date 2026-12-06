from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Tuple

from git import Repo


def create_clean_checkout(repo_path: Path, base_commit: str, dest_dir: Path) -> Path:
    """Create an independent clean checkout of the repository at exact base_commit."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    # Copy repository cleanly and reset to exact base_commit so each task is 100% isolated
    shutil.copytree(repo_path, dest_dir, dirs_exist_ok=True)
    repo = Repo(dest_dir)
    repo.git.reset("--hard", base_commit)
    repo.git.clean("-fdx")
    return dest_dir


def capture_git_diff(worktree_dir: Path) -> str:
    """Stage intent-to-add for untracked files and export full unified git diff."""
    repo = Repo(worktree_dir)
    repo.git.add("-N", ".")
    diff = repo.git.diff("--binary")
    if diff and not diff.endswith("\n"):
        diff += "\n"
    return diff


def verify_patch_on_fresh_checkout(
    repo_path: Path,
    base_commit: str,
    patch_text: str,
    scratch_dir: Path,
) -> Tuple[bool, str]:
    """Verify that a reference patch applies cleanly to a brand-new checkout of base_commit."""
    if not patch_text.strip():
        return False, "Reference patch is empty."

    check_dir = scratch_dir / "patch_verify_checkout"
    try:
        create_clean_checkout(repo_path, base_commit, check_dir)
        patch_file = check_dir / ".forge_verify.patch"
        patch_file.write_text(patch_text, encoding="utf-8")

        proc_check = subprocess.run(
            ["git", "apply", "--check", str(patch_file)],
            cwd=str(check_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc_check.returncode != 0:
            return False, f"git apply --check failed:\n{proc_check.stderr}\n{proc_check.stdout}"

        proc_apply = subprocess.run(
            ["git", "apply", str(patch_file)],
            cwd=str(check_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        patch_file.unlink(missing_ok=True)
        if proc_apply.returncode != 0:
            return False, f"git apply failed:\n{proc_apply.stderr}\n{proc_apply.stdout}"

        return True, f"Patch verified cleanly against fresh checkout at {base_commit[:10]}."
    except Exception as exc:
        return False, f"Patch verification exception: {exc}"
    finally:
        shutil.rmtree(check_dir, ignore_errors=True)
