"""Contract-aware and work-code-aware activity descriptions.

Replaces hardcoded "Equipment hire" defaults (P1-003). Explicitly supplied
descriptions are always preserved. Missing descriptions are derived from
tenant configuration, known work codes, or contract metadata; otherwise a
neutral classification-required label is returned so the system never
invents operational facts.
"""

from __future__ import annotations

NEUTRAL_DESCRIPTION = "Unclassified contractor activity — classification required"

# Default work-code catalog (keys normalised to upper-case alphanumeric/hyphen).
WORK_TYPE_CATALOG: dict[str, str] = {
    "DRILL": "Exploration drilling",
    "EXP-DRILL": "Exploration drilling",
    "EXPLORATION-DRILLING": "Exploration drilling",
    "RC": "Reverse circulation drilling",
    "RC-DRILL": "Reverse circulation drilling",
    "RCD": "Reverse circulation drilling",
    "DD": "Diamond drilling",
    "DD-DRILL": "Diamond drilling",
    "DIAMOND": "Diamond drilling",
    "DIAMOND-DRILL": "Diamond drilling",
    "EQ-HIRE": "Equipment hire",
    "EQUIP": "Equipment hire",
    "EQUIPMENT-HIRE": "Equipment hire",
    "HIRE": "Equipment hire",
    "EXCAV": "Excavation",
    "EXCAVATION": "Excavation",
    "HAUL": "Material haulage",
    "HAULAGE": "Material haulage",
    "STRIP": "Waste stripping",
    "WASTE-STRIP": "Waste stripping",
    "GEO": "Geological field services",
    "GEO-FIELD": "Geological field services",
    "GEOLOGY": "Geological field services",
    "SAMPLE": "Sampling",
    "SAMPLING": "Sampling",
    "ASSAY": "Sampling",
    "SURVEY": "Surveying",
    "SURVEYING": "Surveying",
    "STANDBY": "Standby time",
    "MOB": "Mobilisation and demobilisation",
    "DEMOB": "Mobilisation and demobilisation",
}


def normalize_work_code(code: str | None) -> str:
    if not code:
        return ""
    return code.strip().upper().replace("_", "-").replace(" ", "-")


def is_known_work_code(code: str | None) -> bool:
    return normalize_work_code(code) in WORK_TYPE_CATALOG


def resolve_line_description(
    explicit_description: str | None,
    *,
    work_code: str | None = None,
    unit: str | None = None,
    contract_title: str | None = None,
    overrides: dict[str, str] | None = None,
) -> str:
    """Return an explicit, configured, catalogued, or neutral description.

    Never invents "Equipment hire" for non-hire work codes.
    """
    if explicit_description is not None:
        cleaned = explicit_description.strip()
        if cleaned:
            return cleaned

    key = normalize_work_code(work_code)
    if overrides:
        norm_overrides = {
            normalize_work_code(k): v.strip()
            for k, v in overrides.items()
            if v and v.strip()
        }
        if key in norm_overrides:
            return norm_overrides[key]

    if key in WORK_TYPE_CATALOG:
        return WORK_TYPE_CATALOG[key]

    # Prefix/keyword match only on well-defined mining activity tokens.
    if "RC" in key.split("-") and "DRILL" in key:
        return "Reverse circulation drilling"
    if ("DD" in key.split("-") or "DIAMOND" in key) and "DRILL" in key:
        return "Diamond drilling"
    if "DRILL" in key:
        return "Exploration drilling"
    if "EXCAV" in key:
        return "Excavation"
    if "HAUL" in key:
        return "Material haulage"
    if "STRIP" in key:
        return "Waste stripping"
    if "SAMPLE" in key or "ASSAY" in key:
        return "Sampling"
    if "SURVEY" in key:
        return "Surveying"
    if "GEO" in key:
        return "Geological field services"

    if contract_title and contract_title.strip():
        lower_title = contract_title.lower()
        for token, label in (
            ("reverse circulation", "Reverse circulation drilling"),
            ("diamond drilling", "Diamond drilling"),
            ("drilling", "Exploration drilling"),
            ("excavation", "Excavation"),
            ("haulage", "Material haulage"),
            ("waste stripping", "Waste stripping"),
            ("geological", "Geological field services"),
            ("sampling", "Sampling"),
            ("surveying", "Surveying"),
            ("equipment hire", "Equipment hire"),
        ):
            if token in lower_title:
                return label

    _ = unit  # unit alone never establishes an operational activity
    return NEUTRAL_DESCRIPTION
