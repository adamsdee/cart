from __future__ import annotations

SERVICE_LEVEL_VALUES: tuple[str, ...] = ("same_day", "standard", "extended")
LEGACY_SERVICE_LEVEL_ALIASES: dict[str, str] = {"extreme": "extended"}


def canonical_service_level_code(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    if normalized == "":
        return None
    return LEGACY_SERVICE_LEVEL_ALIASES.get(normalized, normalized)


def compatible_service_level_codes(value: str | None) -> tuple[str, ...]:
    canonical = canonical_service_level_code(value)
    if canonical is None:
        return tuple()
    if canonical == "extended":
        return ("extended", "extreme")
    return (canonical,)


def canonical_service_level_codes_list(values: list[str] | tuple[str, ...] | None) -> list[str]:
    if not values:
        return []
    canonical: list[str] = []
    for value in values:
        normalized = canonical_service_level_code(value)
        if normalized is not None and normalized not in canonical:
            canonical.append(normalized)
    return canonical
