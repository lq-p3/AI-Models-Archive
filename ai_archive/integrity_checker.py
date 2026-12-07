"""File integrity: SHA256 hashing, verification against the Hub, duplicates.

How the Hub lets us verify files
--------------------------------
* Large files (LFS: .gguf, .safetensors, .bin ...) carry an official
  ``lfs.sha256`` in the repo metadata. We compare our SHA256 to it.
* Small files (README, config.json ...) are plain git blobs. Their ``blob_id``
  is ``sha1("blob <size>\\0" + content)``, so we recompute that git hash.
* If neither is available, the file is marked ``unverified`` (size only).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

CHUNK = 8 * 1024 * 1024
IGNORED_PARTS = {".cache", ".git", "__pycache__"}
METADATA_FILES = {"ARCHIVE_INFO.json", "SHA256.txt", "MODEL_INFO.md", "MANIFEST.json", "REQUIREMENTS.txt"}


class FileStatus(StrEnum):
    OK = "ok"
    UNVERIFIED = "unverified"
    MISSING = "missing"
    SIZE_MISMATCH = "size_mismatch"
    HASH_MISMATCH = "hash_mismatch"


@dataclass(frozen=True)
class RemoteFile:
    """A file as described by the Hub at a pinned revision."""

    path: str
    size: int | None
    sha256: str | None = None  # LFS files only
    blob_id: str | None = None  # git SHA1 of the blob (non-LFS files)

    @property
    def is_lfs(self) -> bool:
        return self.sha256 is not None


@dataclass
class FileCheck:
    path: str
    status: FileStatus
    size: int | None
    expected_size: int | None
    sha256: str | None
    expected_sha256: str | None
    detail: str = ""

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


def sha256_file(path: Path, progress: Callable[[int], None] | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
            if progress:
                progress(len(chunk))
    return digest.hexdigest()


def git_blob_sha1(path: Path) -> str:
    """Git object id of a file, identical to ``git hash-object <file>``."""
    size = path.stat().st_size
    digest = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def local_files(model_dir: Path, include_metadata: bool = False) -> list[Path]:
    """Model files under ``model_dir`` excluding Hub cache folders."""
    files = []
    for path in sorted(model_dir.rglob("*")):
        if not path.is_file() or IGNORED_PARTS.intersection(path.relative_to(model_dir).parts):
            continue
        if not include_metadata and path.name in METADATA_FILES and path.parent == model_dir:
            continue
        files.append(path)
    return files


def check_file(model_dir: Path, remote: RemoteFile, hash_lfs: bool = True) -> FileCheck:
    """Verify one file against its remote description."""
    path = model_dir / remote.path
    if not path.exists():
        return FileCheck(remote.path, FileStatus.MISSING, None, remote.size, None, remote.sha256, "file not found")

    size = path.stat().st_size
    if remote.size is not None and size != remote.size:
        return FileCheck(
            remote.path,
            FileStatus.SIZE_MISMATCH,
            size,
            remote.size,
            None,
            remote.sha256,
            "size differs from Hub (partial or corrupted download)",
        )

    if remote.sha256 and hash_lfs:
        digest = sha256_file(path)
        status = FileStatus.OK if digest == remote.sha256 else FileStatus.HASH_MISMATCH
        return FileCheck(remote.path, status, size, remote.size, digest, remote.sha256, "lfs sha256")

    digest = sha256_file(path)
    if remote.blob_id:
        matches = git_blob_sha1(path) == remote.blob_id
        status = FileStatus.OK if matches else FileStatus.HASH_MISMATCH
        return FileCheck(remote.path, status, size, remote.size, digest, None, "git blob sha1")

    return FileCheck(remote.path, FileStatus.UNVERIFIED, size, remote.size, digest, None, "no remote hash")


def verify_model_dir(model_dir: Path, expected: Iterable[RemoteFile]) -> list[FileCheck]:
    return [check_file(model_dir, remote) for remote in expected]


def checks_from_sha256_file(model_dir: Path) -> list[FileCheck]:
    """Offline re-verification using the archive's own ``SHA256.txt``.

    Useful years later when the original repo may no longer exist.
    """
    manifest = model_dir / "SHA256.txt"
    if not manifest.exists():
        return []
    results = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        expected, rel = line.split(maxsplit=1)
        rel = rel.lstrip("*").strip()
        path = model_dir / rel
        if not path.exists():
            results.append(FileCheck(rel, FileStatus.MISSING, None, None, None, expected, "file not found"))
            continue
        digest = sha256_file(path)
        status = FileStatus.OK if digest == expected else FileStatus.HASH_MISMATCH
        results.append(FileCheck(rel, status, path.stat().st_size, None, digest, expected, "SHA256.txt"))
    return results


def write_sha256_file(model_dir: Path, checks: Iterable[FileCheck]) -> Path:
    """Write a ``sha256sum``-compatible file (verify with ``sha256sum -c SHA256.txt``)."""
    lines = [f"{c.sha256}  {c.path}" for c in sorted(checks, key=lambda c: c.path) if c.sha256]
    out = model_dir / "SHA256.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def find_incomplete_downloads(model_dir: Path) -> list[Path]:
    """``*.incomplete`` files left by an interrupted ``huggingface_hub`` download."""
    cache = model_dir / ".cache" / "huggingface" / "download"
    return sorted(cache.rglob("*.incomplete")) if cache.exists() else []


def find_duplicates(paths: Iterable[Path], min_size: int = 1024 * 1024) -> dict[str, list[Path]]:
    """Group identical files. Compares sizes first, hashes only same-size candidates."""
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path in paths:
        if path.is_file():
            size = path.stat().st_size
            if size >= min_size:
                by_size[size].append(path)

    duplicates: dict[str, list[Path]] = {}
    for group in by_size.values():
        if len(group) < 2:
            continue
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for path in group:
            by_hash[sha256_file(path)].append(path)
        duplicates.update({h: sorted(p) for h, p in by_hash.items() if len(p) > 1})
    return duplicates


def summarize(checks: Iterable[FileCheck]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for check in checks:
        counts[check.status.value] += 1
    return dict(counts)


def is_healthy(checks: Iterable[FileCheck]) -> bool:
    bad = {FileStatus.MISSING, FileStatus.SIZE_MISMATCH, FileStatus.HASH_MISMATCH}
    return not any(c.status in bad for c in checks)
