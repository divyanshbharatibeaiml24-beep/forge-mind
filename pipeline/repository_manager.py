from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from git import GitCommandError, InvalidGitRepositoryError, Repo

from .commit_validator import (
    list_branches_and_commits,
    resolve_full_commit,
    run_native_tests,
)
from .models import (
    BaselineTestResult,
    DependencyItem,
    RepositoryRecord,
    StageStatus,
)
from .state_store import StateStore


IGNORE_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".venv",
    "venv",
    "dist",
    "build",
    ".tox",
    ".eggs",
}


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = (dest_resolved / member.filename).resolve()
            if not str(member_path).startswith(str(dest_resolved)):
                raise ValueError(f"Unsafe path in ZIP archive: {member.filename}")
        zf.extractall(dest_resolved)

    # Flatten single top-level directory common in GitHub ZIP downloads (e.g., click-main/)
    entries = [p for p in dest_resolved.iterdir() if p.name != "__MACOSX"]
    if len(entries) == 1 and entries[0].is_dir() and entries[0].name != ".git":
        inner = entries[0]
        for child in inner.iterdir():
            shutil.move(str(child), str(dest_resolved / child.name))
        shutil.rmtree(inner, ignore_errors=True)


def detect_language_and_frameworks(repo_path: Path) -> Tuple[str, List[str], str, List[str], int]:
    ext_counts: Dict[str, int] = {}
    file_count = 0
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in files:
            file_count += 1
            ext = Path(f).suffix.lower()
            if ext:
                ext_counts[ext] = ext_counts.get(ext, 0) + 1

    detected_langs: List[str] = []
    if ext_counts.get(".py", 0) > 0 or (repo_path / "pyproject.toml").exists() or (repo_path / "setup.py").exists():
        detected_langs.append("python")
    if ext_counts.get(".ts", 0) > 0 or ext_counts.get(".tsx", 0) > 0 or (repo_path / "tsconfig.json").exists():
        detected_langs.append("typescript")
    if ext_counts.get(".js", 0) > 0 or ext_counts.get(".jsx", 0) > 0:
        if "typescript" not in detected_langs:
            detected_langs.append("javascript")
    if ext_counts.get(".cpp", 0) > 0 or ext_counts.get(".cc", 0) > 0 or ext_counts.get(".hpp", 0) > 0 or (repo_path / "CMakeLists.txt").exists():
        detected_langs.append("cpp")

    primary = detected_langs[0] if detected_langs else "unknown"
    frameworks: List[str] = []
    test_framework = "unknown"

    if primary == "python":
        test_framework = "pytest"
        if (repo_path / "pytest.ini").exists() or (repo_path / "pyproject.toml").exists():
            frameworks.append("pytest")
        if (repo_path / "src" / "click").is_dir() or (repo_path / "click").is_dir():
            frameworks.append("click")
        if (repo_path / "tests").is_dir():
            frameworks.append("tests-dir")
    elif primary in ("typescript", "javascript"):
        pkg_json = repo_path / "package.json"
        if pkg_json.exists():
            try:
                pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
                all_deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                if "vitest" in all_deps:
                    test_framework = "vitest"
                    frameworks.append("vitest")
                elif "jest" in all_deps:
                    test_framework = "jest"
                    frameworks.append("jest")
                if "typescript" in all_deps:
                    frameworks.append("typescript")
            except Exception:
                pass
        if test_framework == "unknown":
            test_framework = "vitest"
    elif primary == "cpp":
        test_framework = "ctest"
        if (repo_path / "CMakeLists.txt").exists():
            frameworks.append("cmake")

    return primary, detected_langs, test_framework, frameworks, file_count


def parse_dependencies(repo_path: Path) -> List[DependencyItem]:
    deps: List[DependencyItem] = []

    # 1. requirements*.txt
    for req_file in sorted(repo_path.glob("requirements*.txt")):
        kind = "dev" if "dev" in req_file.name or "test" in req_file.name else "runtime"
        for raw_line in req_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", line)
            if m:
                deps.append(DependencyItem(name=m.group(1), spec=m.group(2).strip(), source_file=req_file.name, kind=kind))

    # 2. pyproject.toml
    pyproject = repo_path / "pyproject.toml"
    if pyproject.exists():
        try:
            import tomllib
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            project = data.get("project", {})
            for dep_str in project.get("dependencies", []):
                m = re.match(r"^([A-Za-z0-9_.\-\[\]]+)\s*(.*)$", str(dep_str).strip())
                if m:
                    deps.append(DependencyItem(name=m.group(1), spec=m.group(2).strip(), source_file="pyproject.toml", kind="runtime"))
            for grp, grp_deps in project.get("optional-dependencies", {}).items():
                for dep_str in grp_deps:
                    m = re.match(r"^([A-Za-z0-9_.\-\[\]]+)\s*(.*)$", str(dep_str).strip())
                    if m:
                        deps.append(DependencyItem(name=m.group(1), spec=m.group(2).strip(), source_file=f"pyproject.toml [{grp}]", kind="dev" if grp in ("test", "tests", "dev") else "optional"))
        except Exception:
            pass

    # 3. package.json
    pkg_json = repo_path / "package.json"
    if pkg_json.exists():
        try:
            pkg = json.loads(pkg_json.read_text(encoding="utf-8"))
            for name, ver in pkg.get("dependencies", {}).items():
                deps.append(DependencyItem(name=name, spec=str(ver), source_file="package.json", kind="runtime"))
            for name, ver in pkg.get("devDependencies", {}).items():
                deps.append(DependencyItem(name=name, spec=str(ver), source_file="package.json", kind="dev"))
        except Exception:
            pass

    # 4. CMakeLists.txt
    cmake = repo_path / "CMakeLists.txt"
    if cmake.exists():
        txt = cmake.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"find_package\s*\(\s*([A-Za-z0-9_]+)", txt):
            deps.append(DependencyItem(name=m.group(1), spec="cmake-package", source_file="CMakeLists.txt", kind="build"))

    return deps


class RepositoryManager:
    """Manages cloning, ZIP ingestion, commit verification, and baseline validation."""

    def __init__(self, store: StateStore):
        self.store = store

    def _infer_repo_name(self, url_or_name: str) -> str:
        clean = url_or_name.strip().rstrip("/")
        if clean.endswith(".git"):
            clean = clean[:-4]
        parts = clean.replace("\\", "/").split("/")
        if len(parts) >= 2 and ("github.com" in clean or "gitlab.com" in clean or "http" in clean):
            return f"{parts[-2]}/{parts[-1]}"
        return parts[-1] or "repository"

    def load_from_github_or_path(self, repo_url: str, ref: Optional[str] = None) -> RepositoryRecord:
        t0 = time.perf_counter()
        self.store.set_stage_status("repository", StageStatus.RUNNING, f"Loading {repo_url}")
        self.store.emit_event("REPO_MANAGER", f"Initializing repository acquisition for '{repo_url}'...")

        repo_id = f"repo_{uuid.uuid4().hex[:8]}"
        dest_dir = self.store.workspaces_dir / repo_id
        dest_dir.mkdir(parents=True, exist_ok=True)

        source_path = Path(repo_url)
        try:
            if source_path.exists() and source_path.is_dir():
                shutil.copytree(source_path, dest_dir, dirs_exist_ok=True)
                source_type = "local"
                repo_name = source_path.name
            else:
                clone_url = repo_url.strip()
                if re.match(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$", clone_url):
                    clone_url = f"https://github.com/{clone_url}.git"
                source_type = "github"
                repo_name = self._infer_repo_name(clone_url)
                Repo.clone_from(clone_url, dest_dir)
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            self.store.set_stage_status("repository", StageStatus.FAILED, str(exc))
            self.store.emit_event("REPO_MANAGER", f"Repository acquisition failed: {exc}", level="error")
            raise RuntimeError(f"Failed to clone or open repository '{repo_url}': {exc}") from exc

        try:
            sha, branch, is_clean = resolve_full_commit(dest_dir, ref=ref)
        except (InvalidGitRepositoryError, GitCommandError, ValueError) as exc:
            self.store.set_stage_status("repository", StageStatus.FAILED, str(exc))
            self.store.emit_event("REPO_MANAGER", f"Commit resolution failed: {exc}", level="error")
            raise RuntimeError(f"Commit validation failed: {exc}") from exc

        branches, commits = list_branches_and_commits(dest_dir)
        lang, langs, test_fw, fws, file_count = detect_language_and_frameworks(dest_dir)
        deps = parse_dependencies(dest_dir)

        record = RepositoryRecord(
            repo_id=repo_id,
            repository_name=repo_name,
            repository_url=repo_url,
            source_type=source_type,
            local_path=str(dest_dir),
            language=lang,
            detected_languages=langs,
            test_framework=test_fw,
            frameworks=fws,
            branch=branch,
            available_branches=branches,
            available_commits=commits,
            base_commit=sha,
            commit_provenance_verified=True,
            provenance_warning=None,
            working_tree_clean=is_clean,
            dependencies=deps,
            file_count=file_count,
        )

        self.store.state.repository = record
        # Reset downstream artifacts when repository changes
        self.store.state.repodna = None
        self.store.state.candidates = []
        self.store.state.behaviorspace = None
        self.store.state.tasks = []
        for st in ("baseline", "repodna", "needfinder", "novelty", "behaviorspace", "proofengine", "trustgate"):
            self.store.state.stage_statuses[st] = StageStatus.IDLE

        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        self.store.set_stage_status("repository", StageStatus.PASSED, f"{repo_name} @ {sha[:10]}")
        self.store.emit_event(
            "REPO_MANAGER",
            f"Repository '{repo_name}' checked out at commit {sha} (clean={is_clean}, lang={lang}, runner={test_fw}).",
            level="success",
            duration_ms=dur,
        )
        return record

    def load_from_zip(self, zip_bytes: bytes, filename: str) -> RepositoryRecord:
        t0 = time.perf_counter()
        self.store.set_stage_status("repository", StageStatus.RUNNING, f"Extracting ZIP {filename}")
        self.store.emit_event("REPO_MANAGER", f"Ingesting manual ZIP upload '{filename}'...")

        repo_id = f"zip_{uuid.uuid4().hex[:8]}"
        dest_dir = self.store.workspaces_dir / repo_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        tmp_zip = self.store.workspaces_dir / f"{repo_id}.zip"
        tmp_zip.write_bytes(zip_bytes)

        try:
            _safe_extract_zip(tmp_zip, dest_dir)
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            self.store.set_stage_status("repository", StageStatus.FAILED, str(exc))
            self.store.emit_event("REPO_MANAGER", f"ZIP extraction failed: {exc}", level="error")
            raise RuntimeError(f"ZIP extraction failed: {exc}") from exc
        finally:
            tmp_zip.unlink(missing_ok=True)

        has_git = (dest_dir / ".git").exists()
        provenance_verified = False
        provenance_warning = (
            "ZIP upload warning: Manual archive provenance cannot be verified against an upstream Git remote. "
            "Upstream commit history and authenticity are unverified."
        )

        if has_git:
            try:
                sha, branch, is_clean = resolve_full_commit(dest_dir)
                provenance_warning = (
                    "ZIP archive includes a local .git directory, but remote upstream provenance was not cloned directly. "
                    "Verify the 40-character SHA against the official repository."
                )
            except Exception:
                has_git = False

        if not has_git:
            # Initialize a local git snapshot so ProofEngine worktrees & git diff operate deterministically
            repo = Repo.init(dest_dir)
            repo.index.add("*")
            with repo.config_writer() as cw:
                cw.set_value("user", "name", "FORGE-MIND Snapshot")
                cw.set_value("user", "email", "snapshot@forge-mind.local")
            commit = repo.index.commit(f"Local snapshot from uploaded ZIP: {filename}")
            sha = commit.hexsha
            branch = "zip-snapshot"
            is_clean = True

        branches, commits = list_branches_and_commits(dest_dir)
        lang, langs, test_fw, fws, file_count = detect_language_and_frameworks(dest_dir)
        deps = parse_dependencies(dest_dir)
        repo_name = Path(filename).stem

        record = RepositoryRecord(
            repo_id=repo_id,
            repository_name=repo_name,
            repository_url=None,
            source_type="zip",
            local_path=str(dest_dir),
            language=lang,
            detected_languages=langs,
            test_framework=test_fw,
            frameworks=fws,
            branch=branch,
            available_branches=branches,
            available_commits=commits,
            base_commit=sha,
            commit_provenance_verified=provenance_verified,
            provenance_warning=provenance_warning,
            working_tree_clean=is_clean,
            dependencies=deps,
            file_count=file_count,
        )

        self.store.state.repository = record
        self.store.state.repodna = None
        self.store.state.candidates = []
        self.store.state.behaviorspace = None
        self.store.state.tasks = []
        for st in ("baseline", "repodna", "needfinder", "novelty", "behaviorspace", "proofengine", "trustgate"):
            self.store.state.stage_statuses[st] = StageStatus.IDLE

        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        self.store.set_stage_status("repository", StageStatus.WARNING, f"ZIP snapshot @ {sha[:10]}")
        self.store.emit_event(
            "REPO_MANAGER",
            f"ZIP '{filename}' extracted ({file_count} files, lang={lang}). {provenance_warning}",
            level="warning",
            duration_ms=dur,
        )
        return record

    def switch_commit(self, ref: str) -> RepositoryRecord:
        record = self.store.state.repository
        if not record:
            raise RuntimeError("No repository loaded.")
        repo_path = Path(record.local_path)
        sha, branch, is_clean = resolve_full_commit(repo_path, ref=ref)
        branches, commits = list_branches_and_commits(repo_path)
        lang, langs, test_fw, fws, file_count = detect_language_and_frameworks(repo_path)
        deps = parse_dependencies(repo_path)

        record.base_commit = sha
        record.branch = branch
        record.working_tree_clean = is_clean
        record.available_branches = branches
        record.available_commits = commits
        record.language = lang
        record.detected_languages = langs
        record.test_framework = test_fw
        record.frameworks = fws
        record.file_count = file_count
        record.baseline = BaselineTestResult()

        self.store.state.repodna = None
        self.store.state.candidates = []
        self.store.state.behaviorspace = None
        self.store.state.tasks = []
        for st in ("baseline", "repodna", "needfinder", "novelty", "behaviorspace", "proofengine", "trustgate"):
            self.store.state.stage_statuses[st] = StageStatus.IDLE
        self.store.emit_event("REPO_MANAGER", f"Checked out commit {sha} (branch={branch}, clean={is_clean}).", level="info")
        return record

    def run_baseline(self) -> BaselineTestResult:
        record = self.store.state.repository
        if not record:
            raise RuntimeError("No repository loaded.")

        self.store.set_stage_status("baseline", StageStatus.RUNNING, "Executing native test suite")
        self.store.emit_event(
            "BASELINE_GATE",
            f"Running native baseline tests ({record.test_framework}) on commit {record.base_commit[:10]}...",
        )
        res = run_native_tests(
            Path(record.local_path),
            language=record.language,
            test_framework=record.test_framework,
        )
        record.baseline = res

        log_path = self.store.logs_dir / f"baseline_{record.repo_id}.log"
        log_path.write_text(
            f"Command: {res.command}\nExit Code: {res.exit_code}\nDuration: {res.duration_seconds}s\n\n"
            f"=== STDOUT ===\n{res.stdout}\n\n=== STDERR ===\n{res.stderr}\n",
            encoding="utf-8",
        )

        self.store.set_stage_status(
            "baseline",
            res.status,
            f"{res.passed_count} passed, {res.failed_count} failed",
        )
        self.store.emit_event(
            "BASELINE_GATE",
            f"Baseline {res.status.value.upper()}: {res.passed_count}/{res.total_count} passed, "
            f"{res.failed_count} failed ({res.duration_seconds}s).",
            level="success" if res.status == StageStatus.PASSED else "error",
            duration_ms=res.duration_seconds * 1000.0,
        )
        return res
