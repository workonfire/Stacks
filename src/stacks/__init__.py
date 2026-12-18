__version__ = "1.0.1"

STACKSLIB_VERSIONS: dict[str, str] = {
    "1.0.1": "1.2.2",
}


def get_expected_server_version(app_version: str = __version__) -> str | None:
    return STACKSLIB_VERSIONS.get(app_version)


def normalize_server_version(raw_version: object) -> str | None:
    if not isinstance(raw_version, str):
        return None
    cleaned = raw_version.strip()
    return cleaned or None


def is_server_version_compatible(
    server_version: object,
    app_version: str = __version__,
) -> bool:
    expected_version = get_expected_server_version(app_version)
    if expected_version is None:
        return True
    return normalize_server_version(server_version) == expected_version
