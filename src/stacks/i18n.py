import gettext
from pathlib import Path
from gi.repository import GLib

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


def _detect_languages() -> list[str]:
    languages: list[str] = []
    for lang in GLib.get_language_names():
        languages.append(lang)
        base = lang.split("_", 1)[0].split(".", 1)[0].lower()
        if base == "en" or lang in ("C", "POSIX"):
            break
    return languages


LOCALE_DIR = _find_locale_dir()


def setup_translations(
    languages: list[str] | None = None,
) -> gettext.NullTranslations:
    resolved_languages = _detect_languages() if languages is None else languages
    translation = gettext.translation(
        GETTEXT_DOMAIN,
        localedir=LOCALE_DIR,
        languages=resolved_languages,
        fallback=True,
    )
    translation.install()
    return translation


_translation = setup_translations()
_ = _translation.gettext
_n = _translation.ngettext
