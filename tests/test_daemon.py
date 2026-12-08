"""Tests for USB recorder daemon watcher."""

import argparse
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

from ideaforge.config import DeviceBinding, IdeaForgeConfig
from ideaforge.daemon import DeviceSnapshot, RecorderWatcher, snapshot_device
from ideaforge.notify import ProcessResult
from ideaforge.device import RecorderDevice
from ideaforge.device_profiles import Z28Profile
from ideaforge.pipeline import PipelineStages


def _device(tmp_path: Path, *, count: int = 1, mtime: float = 1000.0) -> RecorderDevice:
    tmp_path.mkdir(parents=True, exist_ok=True)
    record = tmp_path / "RECORD"
    record.mkdir()
    profile = Z28Profile()
    for i in range(count):
        wav = record / f"R2026-06-27-07-43-{10 + i:02d}.WAV"
        wav.write_bytes(b"\x00" * 1000)
        wav.touch()
    return RecorderDevice(
        mount_path=tmp_path,
        record_folder=record,
        settings_file=None,
        recording_count=count,
        profile_name="z28",
        profile=profile,
    )


def _watcher(**kwargs) -> RecorderWatcher:
    defaults = {
        "cfg": IdeaForgeConfig(),
        "stages": PipelineStages(copy=True, transcribe=True, diarize=False, llm=True),
        "poll_interval": 1.0,
        "settle_seconds": 0.0,
        "sleep_fn": lambda _s: None,
        "process_fn": MagicMock(return_value=ProcessResult(files_processed=1)),
    }
    defaults.update(kwargs)
    return RecorderWatcher(**defaults)


def test_snapshot_device_tracks_count_and_mtime(tmp_path: Path):
    device = _device(tmp_path, count=2)
    snap = snapshot_device(device)
    assert snap.recording_count == 2
    assert snap.newest_mtime > 0


def test_tick_runs_pipeline_on_new_device(tmp_path: Path, monkeypatch):
    device = _device(tmp_path)
    process_fn = MagicMock(return_value=ProcessResult(files_processed=1))
    watcher = _watcher(process_fn=process_fn)

    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )

    result = watcher.tick()
    assert result.files_processed == 1
    process_fn.assert_called_once()


def test_tick_skips_when_snapshot_unchanged(tmp_path: Path, monkeypatch, capsys):
    device = _device(tmp_path)
    process_fn = MagicMock(return_value=ProcessResult(files_processed=1))
    watcher = _watcher(process_fn=process_fn)

    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )

    watcher.tick()
    process_fn.reset_mock()
    assert watcher.tick() is None
    assert watcher.tick() is None
    process_fn.assert_not_called()
    out = capsys.readouterr().out
    assert out.count("No new recordings") == 1


def test_tick_logs_idle_once_per_mount(tmp_path: Path, monkeypatch, capsys):
    device = _device(tmp_path)
    watcher = _watcher(process_fn=MagicMock(return_value=ProcessResult(files_processed=1)))

    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )

    watcher.tick()
    for _ in range(5):
        watcher.tick()
    assert capsys.readouterr().out.count("No new recordings") == 1


def test_tick_runs_when_new_recording_added(tmp_path: Path, monkeypatch):
    device = _device(tmp_path, count=1)
    process_fn = MagicMock(return_value=ProcessResult(files_processed=1))
    watcher = _watcher(process_fn=process_fn)

    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )
    watcher.tick()
    process_fn.reset_mock()

    (device.record_folder / "R2026-06-27-08-00-00.WAV").write_bytes(b"\x00" * 1000)
    updated = RecorderDevice(
        mount_path=device.mount_path,
        record_folder=device.record_folder,
        settings_file=None,
        recording_count=2,
        profile_name="z28",
        profile=device.profile,
    )
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [updated],
    )

    result = watcher.tick()
    assert result.files_processed == 1
    process_fn.assert_called_once()


def test_tick_reingests_when_files_appear_during_process(tmp_path: Path, monkeypatch, capsys):
    """Regression: remount/new WAVs during long ML must not be snapshotted as done."""
    device = _device(tmp_path, count=2)
    process_fn = MagicMock(return_value=ProcessResult(files_processed=1))
    watcher = _watcher(process_fn=process_fn)

    def process_and_replace_files(*args, **kwargs):
        # Simulate ingest clearing the original set, then new files appearing
        # on a remount while ML runs.
        for wav in device.record_folder.glob("*.WAV"):
            wav.unlink()
        leftover = device.record_folder / "R2026-06-28-09-00-00.WAV"
        leftover.write_bytes(b"\x00" * 1000)
        return ProcessResult(files_processed=1)

    process_fn.side_effect = process_and_replace_files
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )

    result = watcher.tick()
    assert result.files_processed == 1
    mount_key = str(device.mount_path)
    assert mount_key not in watcher._last_snapshot
    out = capsys.readouterr().out
    assert "will re-ingest next poll" in out

    # Next tick must run again for the leftovers, not announce idle.
    process_fn.side_effect = None
    process_fn.return_value = ProcessResult(files_processed=1)
    process_fn.reset_mock()
    result2 = watcher.tick()
    assert result2.files_processed == 1
    process_fn.assert_called_once()


def test_tick_unmounts_empty_remount_after_process(tmp_path: Path, monkeypatch, capsys):
    """If volume remounts empty during ML, eject it again when configured."""
    device = _device(tmp_path, count=1)

    def process_and_clear(*args, **kwargs):
        for wav in device.record_folder.glob("*.WAV"):
            wav.unlink()
        return ProcessResult(files_processed=1)

    unmount = MagicMock(return_value=True)
    watcher = _watcher(
        cfg=IdeaForgeConfig(daemon_unmount_after_ingest=True),
        process_fn=process_and_clear,
    )
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )
    monkeypatch.setattr("ideaforge.daemon.unmount_volume", unmount)

    watcher.tick()
    unmount.assert_called_once_with(device.mount_path)
    assert "Unmounted" in capsys.readouterr().out
    assert str(device.mount_path) not in watcher._last_snapshot


def test_tick_warns_unrecognized_volume_once(tmp_path: Path, monkeypatch, capsys):
    leftover = tmp_path / "NO NAME"
    leftover.mkdir()
    watcher = _watcher()
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [],
    )
    monkeypatch.setattr(
        "ideaforge.daemon.list_unrecognized_recorder_volumes",
        lambda *args, **kwargs: [leftover],
    )
    assert watcher.tick() is None
    assert watcher.tick() is None
    out = capsys.readouterr().out
    assert out.count("not bound") == 1
    assert "NO NAME" in out


def test_tick_logs_glob_fallback(tmp_path: Path, monkeypatch, capsys):
    device = _device(tmp_path)
    device.device_name = "z28"
    watcher = _watcher(
        cfg=IdeaForgeConfig(
            devices=[DeviceBinding(name="z28", mount_glob="IDEAFORGE", profile="z28")],
        )
    )
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device],
    )
    watcher.tick()
    out = capsys.readouterr().out
    assert "does not match mount_glob 'IDEAFORGE'" in out
    assert "using device 'z28'" in out


def test_tick_skips_multiple_devices(tmp_path: Path, monkeypatch):
    device_a = _device(tmp_path / "a")
    device_b = _device(tmp_path / "b")
    process_fn = MagicMock(return_value=ProcessResult(files_processed=1))
    watcher = _watcher(process_fn=process_fn)

    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [device_a, device_b],
    )

    assert watcher.tick() is None
    process_fn.assert_not_called()


def test_daemon_rotates_logs_once_when_due(tmp_path, monkeypatch, capsys):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (log_dir / "daemon.log").write_text("old\n", encoding="utf-8")
    archive = tmp_path / "archive"
    old_merged = archive / "2026-06-20" / "R2026-06-20-09-00-00_merged.wav"
    old_merged.parent.mkdir(parents=True)
    old_merged.write_bytes(b"\x00" * 512)
    os.utime(old_merged, (1_000_000.0, 1_000_000.0))  # far in the past

    times = [
        datetime(2026, 7, 2, 2, 5, 0),
        datetime(2026, 7, 2, 2, 10, 0),
    ]

    def fake_now():
        return times.pop(0) if times else datetime(2026, 7, 2, 2, 15, 0)

    # Patch before constructing the watcher — __init__ loads last-rotated date.
    monkeypatch.setattr("ideaforge.log_util.DEFAULT_LOG_DIR", log_dir)
    monkeypatch.setattr("ideaforge.daemon.load_last_rotated_date", lambda: None)
    monkeypatch.setattr(
        "ideaforge.daemon.find_recorder_mounts",
        lambda *args, **kwargs: [],
    )

    cfg = IdeaForgeConfig(
        archive=archive,
        daemon_log_rotate_enabled=True,
        daemon_log_rotate_hour=2,
        daemon_log_rotate_minute=0,
        daemon_merged_wav_retain_days=3,
    )
    watcher = RecorderWatcher(
        cfg=cfg,
        stages=PipelineStages(copy=True, transcribe=True, diarize=False, llm=True),
        sleep_fn=lambda _s: None,
        process_fn=MagicMock(return_value=ProcessResult()),
        now_fn=fake_now,
    )

    watcher._maybe_rotate_logs()
    watcher._maybe_rotate_logs()
    out = capsys.readouterr().out
    assert out.count("Daily log rotation") == 1
    assert out.count("Pruned 1 merged WAV") == 1
    assert (log_dir / "daemon.log.1").read_text(encoding="utf-8") == "old\n"
    assert not old_merged.exists()


def test_device_snapshot_equality():
    a = DeviceSnapshot("/Volumes/Z29", 3, 1234.5)
    b = DeviceSnapshot("/Volumes/Z29", 3, 1234.5)
    c = DeviceSnapshot("/Volumes/Z29", 4, 1234.5)
    assert a == b
    assert a != c