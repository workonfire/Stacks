import gettext
from pathlib import Path
import sys
from gi.repository import GLib

GETTEXT_DOMAIN = "stacks"


def _find_locale_dir() -> Path:
    package_dir = Path(__file__).resolve().parent
    raw_candidates = [
        package_dir / "locale",
        package_dir.parent.parent / "po",
        *(parent / "share" / "locale" for parent in package_dir.parents),
        Path(sys.prefix) / "share" / "locale",
        Path("/app/share/locale"),
        Path("/usr/local/share/locale"),
        Path("/usr/share/locale"),
    ]

    candidates: list[Path] = []
    seen: set[Path] = set()
    for candidate in raw_candidates:
        if candidate not in seen:
            seen.add(candidate)
            candidates.append(candidate)

    first_existing: Path | None = None
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        if first_existing is None:
            first_existing = candidate
        if any(candidate.glob(f"*/LC_MESSAGES/{GETTEXT_DOMAIN}.mo")):
            return candidate

    return first_existing or (package_dir.parent.parent / "po")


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
