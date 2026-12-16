import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any, Optional
import urllib.parse

ALLOWED_GITHUB_HOSTS = (
    "github.com",
    "api.github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
)
UPDATE_TEMP_DIRNAME = "Stacks-update"

_SEMVER_RE = re.compile(
    r"^[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")

__all__ = [
    "ALLOWED_GITHUB_HOSTS",
    "UPDATE_TEMP_DIRNAME",
    "parse_semver",
    "normalize_version",
    "is_newer_version",
    "is_allowed_download_url",
    "is_windows_updater_supported",
    "is_installed_windows_app",
    "get_update_temp_dir",
    "cleanup_temp_updates",
    "select_release_assets",
    "parse_sha256sums",
]


def parse_semver(raw: str) -> Optional[tuple[tuple[int, int, int], int, tuple[tuple[int, Any], ...]]]:
    """Parse a semantic version string into a comparable tuple.

    Final releases sort higher than prereleases of the same core version
    (e.g. 1.2.0-beta.2 < 1.2.0-rc.1 < 1.2.0).
    """
    match = _SEMVER_RE.match((raw or "").strip())
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    patch = int(match.group(3) or 0)
    prerelease = match.group(4)
    if not prerelease:
        return (major, minor, patch), 1, ()
    parts: list[tuple[int, Any]] = []
    for token in prerelease.split("."):
        if token.isdigit():
            parts.append((0, int(token)))
        else:
            parts.append((1, token.lower()))
    return (major, minor, patch), 0, tuple(parts)


def normalize_version(raw: str) -> str:
    return (raw or "").strip().lstrip("vV")


def is_newer_version(candidate: str, current: str) -> bool:
    parsed_candidate = parse_semver(candidate)
    parsed_current = parse_semver(current)
    if parsed_candidate is None or parsed_current is None:
        return False
    return parsed_candidate > parsed_current


def is_allowed_download_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host in ALLOWED_GITHUB_HOSTS:
        return True
    return host.endswith(".githubusercontent.com")


def is_windows_updater_supported() -> bool:
    if os.environ.get("STACKS_ENABLE_UPDATER") == "1":
        return True
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def _normalize_win_path(path: Path) -> str:
    return os.path.normcase(os.path.normpath(str(path.resolve())))


def is_installed_windows_app() -> bool:
    if os.environ.get("STACKS_FORCE_INSTALLED_MODE") == "1":
        return True
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False

    try:
        exe_dir = Path(sys.executable).resolve().parent
    except OSError:
        return False

    if (exe_dir / "uninstaller.exe").is_file():
        return True

    normalized_exe_dir = _normalize_win_path(exe_dir)

    try:
        import winreg

        uninstall_root = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, uninstall_root) as root_key:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(root_key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(root_key, subkey_name) as subkey:
                        install_loc, _val_type = winreg.QueryValueEx(subkey, "InstallLocation")
                        if install_loc and _normalize_win_path(Path(install_loc)) == normalized_exe_dir:
                            return True
                except OSError:
                    continue
    except OSError:
        pass

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        try:
            if _normalize_win_path(Path(local_app_data) / "Stacks") == normalized_exe_dir:
                return True
        except OSError:
            pass

    return False


def get_update_temp_dir() -> Path:
    return Path(tempfile.gettempdir()) / UPDATE_TEMP_DIRNAME


def cleanup_temp_updates(temp_dir: Optional[Path] = None) -> None:
    target_dir = temp_dir or get_update_temp_dir()
    if not target_dir.is_dir():
        return
    for entry in target_dir.iterdir():
        try:
            if entry.is_file() or entry.is_symlink():
                entry.unlink(missing_ok=True)
        except OSError:
            pass


def select_release_assets(
    assets: list[dict[str, Any]],
) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]]]:
    installer_asset: Optional[dict[str, Any]] = None
    fallback_exe: Optional[dict[str, Any]] = None
    checksum_asset: Optional[dict[str, Any]] = None

    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        url = str(asset.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        lower = name.lower()
        if lower.endswith(".exe"):
            if "setup" in lower:
                installer_asset = asset
            elif fallback_exe is None and "installer" in lower:
                fallback_exe = asset

    if installer_asset is None:
        installer_asset = fallback_exe

    installer_lower = str(installer_asset.get("name") or "").lower() if installer_asset else ""
    fallback_checksum: Optional[dict[str, Any]] = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "").strip()
        url = str(asset.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        lower = name.lower()
        if lower in ("sha256sums.txt", "sha256sums"):
            checksum_asset = asset
            break
        if installer_lower and lower == f"{installer_lower}.sha256":
            checksum_asset = asset
            break
        if fallback_checksum is None and (lower.endswith(".sha256") or "sha256" in lower):
            fallback_checksum = asset

    if checksum_asset is None:
        checksum_asset = fallback_checksum

    return installer_asset, checksum_asset


def parse_sha256sums(content: str, target_filename: str) -> Optional[str]:
    target_lower = Path(target_filename).name.lower()
    single_digest: Optional[str] = None
    non_empty_lines = 0

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        non_empty_lines += 1
        parts = line.split(None, 1)
        digest = parts[0].strip()
        if not _SHA256_HEX_RE.match(digest):
            continue
        if len(parts) == 1:
            single_digest = digest.lower()
            continue
        filename = parts[1].strip().lstrip("*")
        if Path(filename).name.lower() == target_lower:
            return digest.lower()

    if non_empty_lines == 1 and single_digest is not None:
        return single_digest
    return None
