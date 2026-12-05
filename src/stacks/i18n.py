import gettext
from pathlib import Path

GETTEXT_DOMAIN = "stacks"


def _find_locale_dir() -> Path:
    package_dir = Path(__file__).resolve().parent
    candidates = (
        package_dir / "locale",
        package_dir.parent.parent / "po",
        Path("/app/share/locale"),
        Path("/usr/share/locale"),
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return package_dir.parent.parent / "po"


LOCALE_DIR = _find_locale_dir()


def setup_translations() -> gettext.NullTranslations:
    translation = gettext.translation(
        GETTEXT_DOMAIN,
        localedir=LOCALE_DIR,
        fallback=True,
    )
    translation.install()
    return translation


_translation = setup_translations()
_ = _translation.gettext
