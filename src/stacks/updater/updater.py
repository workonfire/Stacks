from dataclasses import dataclass
import hashlib
import json
import logging
import os
from pathlib import Path
import ssl
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Optional
import urllib.error
import urllib.request

from .. import __version__
from ..i18n import _
from ..settings import (
    UpdateSettings,
    get_settings_path,
    load_update_settings,
    save_update_settings,
)
from .updater_utils import (
    ALLOWED_GITHUB_HOSTS,
    UPDATE_TEMP_DIRNAME,
    cleanup_temp_updates,
    get_update_temp_dir,
    is_allowed_download_url,
    is_installed_windows_app,
    is_newer_version,
    is_windows_updater_supported,
    normalize_version,
    parse_semver,
    parse_sha256sums,
    select_release_assets,
)

GITHUB_REPO = "workonfire/Stacks"
RELEASES_LATEST_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"
DOWNLOAD_CHUNK_SIZE = 256 * 1024
PROGRESS_MIN_INTERVAL_SECONDS = 0.06

_ssl_context_lock = threading.Lock()
_cached_ssl_context: Optional[ssl.SSLContext] = None


def _get_ssl_context() -> ssl.SSLContext:
    global _cached_ssl_context
    if _cached_ssl_context is None:
        with _ssl_context_lock:
            if _cached_ssl_context is None:
                _cached_ssl_context = ssl.create_default_context()
    return _cached_ssl_context

__all__ = [
    "ALLOWED_GITHUB_HOSTS",
    "UPDATE_TEMP_DIRNAME",
    "UpdateSettings",
    "UpdateInfo",
    "UpdateCheckResult",
    "UpdateError",
    "UpdateCancelledError",
    "UpdateChecksumError",
    "get_settings_path",
    "load_update_settings",
    "save_update_settings",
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
    "check_for_updates",
    "download_installer",
    "launch_installer",
]


class UpdateError(Exception):
    """Base error raised during update download or installation."""


class UpdateCancelledError(UpdateError):
    """Raised when the user cancels an in-progress update download."""


class UpdateChecksumError(UpdateError):
    """Raised when the downloaded installer fails SHA-256 verification."""


@dataclass(slots=True)
class UpdateInfo:
    version: str
    tag_name: str
    release_url: str
    release_notes: str
    installer_url: Optional[str] = None
    installer_name: Optional[str] = None
    installer_size: Optional[int] = None
    checksum_url: Optional[str] = None
    sha256: Optional[str] = None
    can_auto_install: bool = False


@dataclass(slots=True)
class UpdateCheckResult:
    status: str  # "update_available" | "up_to_date" | "error"
    current_version: str
    update: Optional[UpdateInfo] = None
    error: Optional[str] = None


def _build_request(url: str, accept: str) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": f"Stacks/{__version__}",
        },
    )


def _fetch_checksum(
    checksum_url: str,
    installer_name: str,
    timeout: float,
    ssl_context: ssl.SSLContext,
    allow_any_host: bool = False,
) -> Optional[str]:
    if not allow_any_host and not is_allowed_download_url(checksum_url):
        return None
    try:
        req = _build_request(checksum_url, "text/plain, */*")
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as response:
            text = response.read(256 * 1024).decode("utf-8", errors="replace")
        return parse_sha256sums(text, installer_name)
    except (OSError, urllib.error.URLError) as exc:
        logging.warning("Could not fetch SHA-256 checksum from %s: %s", checksum_url, exc)
        return None


def check_for_updates(
    current_version: str = __version__,
    *,
    api_url: Optional[str] = None,
    timeout: float = 8.0,
    installed_override: Optional[bool] = None,
) -> UpdateCheckResult:
    target_url = api_url or os.environ.get("STACKS_UPDATE_API_URL") or RELEASES_LATEST_URL
    allow_any_host = api_url is not None or bool(os.environ.get("STACKS_UPDATE_API_URL"))
    ssl_context = _get_ssl_context()

    try:
        req = _build_request(target_url, "application/vnd.github+json")
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as response:
            payload = json.loads(response.read(2 * 1024 * 1024).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return UpdateCheckResult(status="up_to_date", current_version=current_version)
        if exc.code in (403, 429):
            return UpdateCheckResult(
                status="error",
                current_version=current_version,
                error=_("GitHub API rate limit exceeded. Please try again later."),
            )
        return UpdateCheckResult(
            status="error",
            current_version=current_version,
            error=_("Update server returned HTTP {code}.").format(code=exc.code),
        )
    except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError, ValueError) as exc:
        return UpdateCheckResult(
            status="error",
            current_version=current_version,
            error=_("Could not check for updates: {error}").format(error=exc),
        )

    if not isinstance(payload, dict):
        return UpdateCheckResult(
            status="error",
            current_version=current_version,
            error=_("Update server returned invalid data."),
        )

    tag_name = str(payload.get("tag_name") or "").strip()
    latest_version = normalize_version(tag_name)
    if not latest_version or not is_newer_version(latest_version, current_version):
        return UpdateCheckResult(status="up_to_date", current_version=current_version)

    release_url = str(payload.get("html_url") or RELEASES_PAGE_URL).strip()
    if not allow_any_host and not is_allowed_download_url(release_url):
        release_url = RELEASES_PAGE_URL

    release_notes = str(payload.get("body") or "").strip()
    raw_assets = payload.get("assets")
    assets = raw_assets if isinstance(raw_assets, list) else []
    installer_asset, checksum_asset = select_release_assets(assets)

    installer_url: Optional[str] = None
    installer_name: Optional[str] = None
    installer_size: Optional[int] = None
    checksum_url: Optional[str] = None
    sha256: Optional[str] = None

    if installer_asset is not None:
        candidate_url = str(installer_asset.get("browser_download_url") or "").strip()
        if allow_any_host or is_allowed_download_url(candidate_url):
            installer_url = candidate_url
            installer_name = Path(str(installer_asset.get("name") or "Stacks-setup.exe")).name
            raw_size = installer_asset.get("size")
            if isinstance(raw_size, int) and raw_size > 0:
                installer_size = raw_size

    installed = is_installed_windows_app() if installed_override is None else installed_override
    if checksum_asset is not None and installer_name is not None:
        candidate_checksum = str(checksum_asset.get("browser_download_url") or "").strip()
        if allow_any_host or is_allowed_download_url(candidate_checksum):
            checksum_url = candidate_checksum
            if installed:
                sha256 = _fetch_checksum(
                    checksum_url,
                    installer_name,
                    timeout=timeout,
                    ssl_context=ssl_context,
                    allow_any_host=allow_any_host,
                )

    update_info = UpdateInfo(
        version=latest_version,
        tag_name=tag_name,
        release_url=release_url,
        release_notes=release_notes,
        installer_url=installer_url,
        installer_name=installer_name,
        installer_size=installer_size,
        checksum_url=checksum_url,
        sha256=sha256,
        can_auto_install=bool(installer_url and installed),
    )
    return UpdateCheckResult(
        status="update_available",
        current_version=current_version,
        update=update_info,
    )


def download_installer(
    update: UpdateInfo,
    *,
    on_progress: Optional[Callable[[int, Optional[int]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    dest_dir: Optional[Path] = None,
    timeout: float = 30.0,
    allow_any_host: bool = False,
) -> Path:
    effective_allow_any = allow_any_host or bool(os.environ.get("STACKS_UPDATE_API_URL"))
    if not update.installer_url:
        raise UpdateError(_("No Windows installer was found for this release."))
    if not effective_allow_any and not is_allowed_download_url(update.installer_url):
        raise UpdateError(_("Refusing to download update from an untrusted address."))

    if cancel_event is not None and cancel_event.is_set():
        raise UpdateCancelledError(_("Download cancelled."))

    target_dir = dest_dir or get_update_temp_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(update.installer_name or f"Stacks-{update.version}-setup.exe").name
    final_path = target_dir / safe_name
    part_path = target_dir / f"{safe_name}.part"

    ssl_context = _get_ssl_context()
    req = _build_request(update.installer_url, "application/octet-stream")
    hasher = hashlib.sha256()
    downloaded = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as response:
            final_url = response.geturl()
            if not effective_allow_any and final_url and not is_allowed_download_url(final_url):
                raise UpdateError(_("Update download redirected to an untrusted address."))

            content_length = response.headers.get("Content-Length")
            total_size = update.installer_size
            if content_length and content_length.isdigit():
                total_size = int(content_length)

            last_progress_time = time.monotonic()
            last_reported_bytes = 0
            if on_progress is not None:
                on_progress(0, total_size)

            with part_path.open("wb") as out_file:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise UpdateCancelledError(_("Download cancelled."))
                    chunk = response.read(DOWNLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    out_file.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if on_progress is not None:
                        now = time.monotonic()
                        if now - last_progress_time >= PROGRESS_MIN_INTERVAL_SECONDS:
                            on_progress(downloaded, total_size)
                            last_progress_time = now
                            last_reported_bytes = downloaded

            if on_progress is not None and downloaded != last_reported_bytes:
                on_progress(downloaded, total_size)

        if update.sha256:
            actual_digest = hasher.hexdigest().lower()
            if actual_digest != update.sha256.lower():
                raise UpdateChecksumError(
                    _("Downloaded file checksum does not match. The update was aborted.")
                )

        os.replace(part_path, final_path)
        return final_path
    except Exception:
        try:
            part_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def launch_installer(installer_path: Path) -> None:
    if not installer_path.is_file():
        raise UpdateError(_("Downloaded installer file could not be found."))

    cmd = [str(installer_path), "/noninteractive", "/launch", "/force"]
    if os.environ.get("STACKS_DRY_RUN_INSTALLER") == "1":
        logging.info("[UPDATER DRY-RUN] Would launch installer: %s", cmd)
        return

    kwargs: dict[str, Any] = {
        "close_fds": True,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        detached = getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        kwargs["creationflags"] = detached | new_group

    try:
        subprocess.Popen(cmd, **kwargs)
    except OSError as exc:
        raise UpdateError(
            _("Failed to launch the installer: {error}").format(error=exc)
        ) from exc
