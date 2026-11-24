"""Data transfer objects for user preferences and settings."""

from dataclasses import dataclass
from pathlib import Path

# 参考图基线（Owner 2026-10-30）：验收基线为浅色（按图验收），新装默认
# 浅色；跟随系统/深色仍为合法显式选项（VALID_THEMES 不变）。
DEFAULT_THEME = "light"
VALID_THEMES = ("system", "light", "dark")

DEFAULT_LANGUAGE = "system"
VALID_LANGUAGES = ("system", "zh", "en")

DEFAULT_MATCH_THRESHOLD = 0.40
MIN_MATCH_THRESHOLD = 0.0
MAX_MATCH_THRESHOLD = 1.0

# Owner 2026-11-24 裁决：数值阈值改为「匹配强度」三档——严格（减少误配）/
# 标准（现状默认）/宽松（提高召回）。match_threshold 退役为仅遗留读取字段，
# 有效阈值由 match_level 经 MATCH_LEVELS 映射产生（重启生效，与现状一致）。
DEFAULT_MATCH_LEVEL = "standard"
VALID_MATCH_LEVELS = ("strict", "standard", "lenient")
MATCH_LEVELS: dict[str, float] = {
    "strict": 0.55,
    "standard": 0.40,
    "lenient": 0.30,
}


def level_from_threshold(value: float) -> str:
    """把遗留数值阈值映射为最近的匹配强度档位（一次性迁移用）。"""
    return min(
        MATCH_LEVELS,
        key=lambda level: abs(MATCH_LEVELS[level] - value),
    )

DEFAULT_MAX_WORKERS = 4
MIN_MAX_WORKERS = 1
MAX_MAX_WORKERS = 32


@dataclass(frozen=True)
class UserPreferences:
    """User-facing preferences persisted independently of system configuration.

    System configuration (``AppSettings``) is loaded from environment variables
    and ``.env`` at startup and is treated as read-only at runtime. This value
    object holds per-user choices that can be changed from the UI and persisted
    through ``UserSettingsStore``.

    Validation lives in :func:`validate_preferences` rather than ``__post_init__``
    so a service can collect all field violations before raising and so tests
    can construct partially-overridden instances without tripping the bounds.
    """

    theme: str = DEFAULT_THEME
    language: str = DEFAULT_LANGUAGE
    default_import_path: Path | None = None
    default_export_path: Path | None = None
    # G-2（FEAT-14 收尾）：归档根目录进设置 UI——None 时归档回落 AppSettings
    # 的 ARCHIVE_ROOT（.env/锚定默认），显式配置优先。
    archive_root: Path | None = None
    match_threshold: float = DEFAULT_MATCH_THRESHOLD
    match_level: str = DEFAULT_MATCH_LEVEL
    max_workers: int = DEFAULT_MAX_WORKERS


class InvalidPreferencesError(ValueError):
    """Raised when one or more UserPreferences fields fall outside accepted bounds."""


def _validate_path(field_name: str, path: Path | None) -> list[str]:
    """Reject relative parent-traversal in a path field (review m-2: path safety).

    None (unset) is always accepted per the contract that ``None`` means "user
    never picked one". An existing absolute or relative path is accepted; only
    a ``..`` segment that would traverse above the working directory is rejected
    to keep an accidental paste of ``../../etc`` from being persisted.
    """
    if path is None:
        return []
    if path.is_absolute():
        return []
    if ".." in path.parts:
        return [f"{field_name} {path} contains parent-traversal '..'"]
    return []


def validate_preferences(preferences: UserPreferences) -> None:
    """Validate every preference field, raising with a combined message on failure.

    Args:
        preferences: The candidate preferences value object.

    Raises:
        InvalidPreferencesError: When any field violates its acceptance bound.
            The message lists every offending field so the UI can surface all
            issues at once rather than forcing the user to fix-and-resubmit.
    """
    violations: list[str] = []
    if preferences.theme not in VALID_THEMES:
        violations.append(f"theme {preferences.theme!r} not in {VALID_THEMES}")
    if preferences.language not in VALID_LANGUAGES:
        violations.append(f"language {preferences.language!r} not in {VALID_LANGUAGES}")
    if not MIN_MATCH_THRESHOLD <= preferences.match_threshold <= MAX_MATCH_THRESHOLD:
        violations.append(
            f"match_threshold {preferences.match_threshold} outside "
            f"[{MIN_MATCH_THRESHOLD}, {MAX_MATCH_THRESHOLD}]"
        )
    if preferences.match_level not in VALID_MATCH_LEVELS:
        violations.append(
            f"match_level {preferences.match_level!r} not in {VALID_MATCH_LEVELS}"
        )
    if not MIN_MAX_WORKERS <= preferences.max_workers <= MAX_MAX_WORKERS:
        violations.append(
            f"max_workers {preferences.max_workers} outside "
            f"[{MIN_MAX_WORKERS}, {MAX_MAX_WORKERS}]"
        )
    violations.extend(_validate_path("default_import_path", preferences.default_import_path))
    violations.extend(_validate_path("default_export_path", preferences.default_export_path))
    violations.extend(_validate_path("archive_root", preferences.archive_root))
    if violations:
        raise InvalidPreferencesError("; ".join(violations))
