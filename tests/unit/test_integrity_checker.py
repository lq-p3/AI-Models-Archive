import hashlib
import subprocess
from pathlib import Path

import pytest

from ai_archive.integrity_checker import (
    FileStatus,
    RemoteFile,
    check_file,
    checks_from_sha256_file,
    find_duplicates,
    find_incomplete_downloads,
    git_blob_sha1,
    is_healthy,
    sha256_file,
    write_sha256_file,
)


def test_sha256_matches_hashlib(tmp_path: Path) -> None:
    f = tmp_path / "w.bin"
    f.write_bytes(b"weights" * 1000)
    assert sha256_file(f) == hashlib.sha256(b"weights" * 1000).hexdigest()


def test_git_blob_sha1_matches_git(tmp_path: Path) -> None:
    f = tmp_path / "config.json"
    f.write_text('{"a": 1}\n')
    expected = subprocess.run(["git", "hash-object", str(f)], capture_output=True, text=True, check=True).stdout.strip()
    assert git_blob_sha1(f) == expected


@pytest.mark.parametrize(
    ("content", "remote_size", "remote_hash", "status"),
    [
        (b"abc", 3, hashlib.sha256(b"abc").hexdigest(), FileStatus.OK),
        (b"abd", 3, hashlib.sha256(b"abc").hexdigest(), FileStatus.HASH_MISMATCH),
        (b"ab", 3, hashlib.sha256(b"abc").hexdigest(), FileStatus.SIZE_MISMATCH),
        (b"abc", 3, None, FileStatus.UNVERIFIED),
    ],
)
def test_check_file_statuses(tmp_path: Path, content: bytes, remote_size: int, remote_hash, status) -> None:
    (tmp_path / "m.gguf").write_bytes(content)
    assert check_file(tmp_path, RemoteFile("m.gguf", remote_size, remote_hash)).status is status


def test_check_file_missing(tmp_path: Path) -> None:
    check = check_file(tmp_path, RemoteFile("gone.gguf", 10, "0" * 64))
    assert check.status is FileStatus.MISSING
    assert not is_healthy([check])


def test_sha256_file_roundtrip_detects_tampering(tmp_path: Path) -> None:
    (tmp_path / "a.gguf").write_bytes(b"A" * 100)
    check = check_file(tmp_path, RemoteFile("a.gguf", 100, None))
    write_sha256_file(tmp_path, [check])
    assert all(c.status is FileStatus.OK for c in checks_from_sha256_file(tmp_path))
    (tmp_path / "a.gguf").write_bytes(b"B" * 100)
    assert checks_from_sha256_file(tmp_path)[0].status is FileStatus.HASH_MISMATCH


def test_find_duplicates_only_reports_identical(tmp_path: Path) -> None:
    for name, data in {"a": b"x" * 2048, "b": b"x" * 2048, "c": b"y" * 2048, "d": b"small"}.items():
        (tmp_path / name).write_bytes(data)
    dups = find_duplicates(tmp_path.iterdir(), min_size=1024)
    assert len(dups) == 1
    assert sorted(p.name for p in next(iter(dups.values()))) == ["a", "b"]


def test_find_incomplete_downloads(tmp_path: Path) -> None:
    cache = tmp_path / ".cache" / "huggingface" / "download"
    cache.mkdir(parents=True)
    (cache / "abc.incomplete").write_bytes(b"")
    assert len(find_incomplete_downloads(tmp_path)) == 1
