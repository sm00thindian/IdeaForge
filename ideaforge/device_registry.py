"""Map configured device bindings to mounted volumes and archive roots."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, List, Optional, Set, Tuple

from ideaforge.device_profiles import DeviceProfile, get_profile, mount_matches_glob

if TYPE_CHECKING:
    from ideaforge.config import DeviceBinding, IdeaForgeConfig
    from ideaforge.device import RecorderDevice


def archive_device_root(cfg: "IdeaForgeConfig", device_name: Optional[str] = None) -> Path:
    """Per-device archive subdir when ``[[devices]]`` is configured."""
    root = cfg.archive.expanduser().resolve()
    if device_name and cfg.devices:
        return root / device_name
    return root


def device_name_for_archive_root(cfg: "IdeaForgeConfig", archive: Path) -> Optional[str]:
    """Return configured device name when ``archive`` is a per-device archive root."""
    resolved = archive.expanduser().resolve()
    for name, root in list_device_archive_roots(cfg):
        if resolved == root.resolve() and cfg.devices:
            return name
    return None


def resolve_chunk_mode(cfg: "IdeaForgeConfig", device_name: Optional[str]) -> str:
    """Effective chunk_mode for a device (per-device override or global default)."""
    if device_name:
        for binding in cfg.devices:
            if binding.name == device_name and binding.chunk_mode:
                return binding.chunk_mode
    return cfg.chunk_mode


def list_device_archive_roots(cfg: "IdeaForgeConfig") -> List[Tuple[str, Path]]:
    """Return ``(device_name, archive_root)`` pairs for status and fleet aggregation."""
    archive = cfg.archive.expanduser().resolve()
    if cfg.devices:
        return [
            (binding.name, archive_device_root(cfg, binding.name))
            for binding in cfg.devices
        ]
    return [("default", archive)]


def _iter_volume_dirs(volumes_root: Path) -> List[Path]:
    """List mount candidates under ``volumes_root``, skipping hidden/symlink entries."""
    volumes: List[Path] = []
    try:
        if not volumes_root.is_dir():
            return volumes
        entries = sorted(volumes_root.iterdir(), key=lambda path: path.name)
    except OSError:
        return volumes
    for volume in entries:
        try:
            if volume.name.startswith(".") or volume.is_symlink() or not volume.is_dir():
                continue
        except OSError:
            continue
        volumes.append(volume)
    return volumes


def _profile_matches(profile: DeviceProfile, mount: Path) -> bool:
    try:
        return profile.matches_mount(mount)
    except OSError:
        return False


def _binding_for_mount(
    mount: Path,
    bindings: List["DeviceBinding"],
) -> Optional["DeviceBinding"]:
    matches = [
        binding
        for binding in bindings
        if mount_matches_glob(mount.name, binding.mount_glob)
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def _fallback_binding(
    mount: Path,
    bindings: List["DeviceBinding"],
    used_names: Set[str],
) -> Optional["DeviceBinding"]:
    """Bind a recorder-looking volume when the label misses ``mount_glob``.

    Cheap recorders often reset to ``NO NAME``, and macOS may remount as
    ``LABEL 1``. If exactly one unused binding's profile matches this
    volume, use it rather than ignoring the device.
    """
    matching: List["DeviceBinding"] = []
    for binding in bindings:
        if binding.name in used_names:
            continue
        if _profile_matches(get_profile(binding.profile), mount):
            matching.append(binding)
    if len(matching) == 1:
        return matching[0]
    return None


def _build_recorder_device(
    mount: Path,
    profile: DeviceProfile,
    *,
    device_name: Optional[str],
    profile_name: str,
) -> "RecorderDevice":
    from ideaforge.device import RecorderDevice

    record_folder = profile.scan_root(mount)
    return RecorderDevice(
        mount_path=mount,
        record_folder=record_folder,
        settings_file=profile.settings_file(mount),
        recording_count=profile.recording_count(mount),
        device_name=device_name,
        profile_name=profile_name,
        profile=profile,
    )


def discover_mount(
    mount: Path,
    cfg: "IdeaForgeConfig",
) -> Optional["RecorderDevice"]:
    """Resolve a mount to a configured or default recorder device."""
    if cfg.devices:
        binding = _binding_for_mount(mount, cfg.devices)
        if binding is None:
            binding = _fallback_binding(mount, cfg.devices, used_names=set())
        if binding is None:
            return None
        profile = get_profile(binding.profile)
        if not _profile_matches(profile, mount):
            return None
        return _build_recorder_device(
            mount,
            profile,
            device_name=binding.name,
            profile_name=binding.profile,
        )

    profile = get_profile("z28")
    if not _profile_matches(profile, mount):
        return None
    return _build_recorder_device(
        mount,
        profile,
        device_name=None,
        profile_name="z28",
    )


def find_recorder_mounts(
    volumes_root: Path = Path("/Volumes"),
    cfg: Optional["IdeaForgeConfig"] = None,
) -> List["RecorderDevice"]:
    """Scan volumes and return devices matched by config bindings or legacy z28."""
    from ideaforge.config import IdeaForgeConfig

    config = cfg or IdeaForgeConfig()
    devices: List[RecorderDevice] = []
    volumes = _iter_volume_dirs(volumes_root)
    seen_mounts: Set[str] = set()

    if config.devices:
        used_bindings: Set[str] = set()
        for volume in volumes:
            binding = _binding_for_mount(volume, config.devices)
            if binding is None:
                continue
            profile = get_profile(binding.profile)
            if not _profile_matches(profile, volume):
                continue
            devices.append(
                _build_recorder_device(
                    volume,
                    profile,
                    device_name=binding.name,
                    profile_name=binding.profile,
                )
            )
            seen_mounts.add(str(volume))
            used_bindings.add(binding.name)

        for volume in volumes:
            if str(volume) in seen_mounts:
                continue
            binding = _fallback_binding(volume, config.devices, used_bindings)
            if binding is None:
                continue
            profile = get_profile(binding.profile)
            if not _profile_matches(profile, volume):
                continue
            devices.append(
                _build_recorder_device(
                    volume,
                    profile,
                    device_name=binding.name,
                    profile_name=binding.profile,
                )
            )
            seen_mounts.add(str(volume))
            used_bindings.add(binding.name)
        return devices

    for volume in volumes:
        device = discover_mount(volume, config)
        if device is not None:
            devices.append(device)
    return devices


def list_unrecognized_recorder_volumes(
    volumes_root: Path = Path("/Volumes"),
    cfg: Optional["IdeaForgeConfig"] = None,
) -> List[Path]:
    """Recorder-looking volumes that did not bind to config (ambiguous glob miss)."""
    from ideaforge.config import IdeaForgeConfig

    config = cfg or IdeaForgeConfig()
    bound = {str(device.mount_path) for device in find_recorder_mounts(volumes_root, config)}
    unmatched: List[Path] = []
    profiles = (
        [get_profile(binding.profile) for binding in config.devices]
        if config.devices
        else [get_profile("z28")]
    )
    for volume in _iter_volume_dirs(volumes_root):
        if str(volume) in bound:
            continue
        if any(_profile_matches(profile, volume) for profile in profiles):
            unmatched.append(volume)
    return unmatched


def allows_multiple_mounts(cfg: "IdeaForgeConfig") -> bool:
    """True when distinct configured devices may be processed in parallel."""
    return bool(cfg.devices)
