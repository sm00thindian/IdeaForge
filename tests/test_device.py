"""Tests for USB recorder detection."""

from pathlib import Path

from ideaforge.device import (
    RECORDING_PATTERN,
    is_recorder_volume,
    prune_stale_mountpoint,
    prune_stale_volume_dirs,
    unmount_volume,
)


def test_recording_filename_pattern():
    assert RECORDING_PATTERN.match("R2026-06-27-07-43-11.WAV")
    assert RECORDING_PATTERN.match("r2026-01-01-00-00-00.wav")
    # Voice-activated (VOR) mode on Z28 uses V… prefix
    assert RECORDING_PATTERN.match("V2118-10-05-12-48-15.WAV")
    assert RECORDING_PATTERN.match("v2118-10-09-10-46-57.wav")
    assert not RECORDING_PATTERN.match("meeting_notes.wav")
    assert not RECORDING_PATTERN.match("R2118-10-07-14-30-08_merged.wav")


def test_is_recorder_volume_with_record_folder(tmp_path: Path):
    record = tmp_path / "RECORD"
    record.mkdir()
    (record / "R2026-06-27-07-43-11.WAV").write_bytes(b"\x00" * 1000)
    assert is_recorder_volume(tmp_path)


def test_is_recorder_volume_with_vor_files_only(tmp_path: Path):
    record = tmp_path / "RECORD"
    record.mkdir()
    (record / "V2118-10-05-12-48-15.WAV").write_bytes(b"\x00" * 1000)
    assert is_recorder_volume(tmp_path)


def test_is_recorder_volume_with_recset_only(tmp_path: Path):
    (tmp_path / "recset.txt").write_text("BIT:2\n")
    assert is_recorder_volume(tmp_path)


def test_is_not_recorder_volume(tmp_path: Path):
    (tmp_path / "random.txt").write_text("hello")
    assert not is_recorder_volume(tmp_path)


def test_unmount_volume_prefers_eject(tmp_path: Path, monkeypatch):
    mount = tmp_path / "IDEAFORGE"
    mount.mkdir()
    (mount / "keep.txt").write_text("x", encoding="utf-8")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr("ideaforge.device.subprocess.run", fake_run)
    assert unmount_volume(mount)
    assert calls == [["diskutil", "eject", str(mount)]]


def test_unmount_volume_falls_back_when_eject_fails(tmp_path: Path, monkeypatch):
    mount = tmp_path / "IDEAFORGE"
    mount.mkdir()
    (mount / "keep.txt").write_text("x", encoding="utf-8")
    calls = []

    def fake_run(args, **kwargs):
        calls.append(args)
        rc = 0 if args[1] == "unmountDisk" else 1
        return type("R", (), {"returncode": rc, "stdout": "", "stderr": ""})()

    monkeypatch.setattr("ideaforge.device.subprocess.run", fake_run)
    assert unmount_volume(mount)
    assert [args[1] for args in calls] == ["eject", "unmountDisk"]


def test_unmount_volume_already_gone(tmp_path: Path):
    assert unmount_volume(tmp_path / "missing")


def test_prune_stale_mountpoint_removes_empty_non_mount(tmp_path: Path):
    leftover = tmp_path / "IDEAFORGE"
    leftover.mkdir()
    assert prune_stale_mountpoint(leftover)
    assert not leftover.exists()


def test_prune_stale_mountpoint_keeps_nonempty(tmp_path: Path):
    leftover = tmp_path / "IDEAFORGE"
    leftover.mkdir()
    (leftover / "file.txt").write_text("x", encoding="utf-8")
    assert not prune_stale_mountpoint(leftover)
    assert leftover.exists()


def test_prune_stale_volume_dirs(tmp_path: Path):
    empty = tmp_path / "NO NAME"
    empty.mkdir()
    kept = tmp_path / "IDEAFORGE"
    kept.mkdir()
    (kept / "recset.txt").write_text("BIT:2\n", encoding="utf-8")
    pruned = prune_stale_volume_dirs(tmp_path)
    assert empty in pruned
    assert not empty.exists()
    assert kept.exists()