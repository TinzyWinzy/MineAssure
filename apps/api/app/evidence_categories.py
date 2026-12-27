"""Governed evidence categories for pilot assurance.

A category describes what kind of operational record was supplied. It does
not prove quantity. Attestation by an independent verifier remains the
control that can turn a record into payment evidence.
"""

from fastapi import HTTPException

EVIDENCE_CATEGORIES = (
    "operational_record",
    "shift_record",
    "equipment_hours",
    "drill_log",
    "sample_dispatch",
    "weighbridge_ticket",
    "timesheet",
    "dispatch_extract",
    "production_record",
    "activity_log",
    "finance_record",
)

EVIDENCE_CATEGORY_LABELS = {
    "operational_record": "Operational record",
    "shift_record": "Shift record",
    "equipment_hours": "Equipment hours",
    "drill_log": "Drill log",
    "sample_dispatch": "Sample dispatch",
    "weighbridge_ticket": "Weighbridge ticket",
    "timesheet": "Timesheet",
    "dispatch_extract": "Dispatch extract",
    "production_record": "Production record",
    "activity_log": "Activity log",
    "finance_record": "Finance record",
}


def require_supported_evidence_category(category: str) -> str:
    if category not in EVIDENCE_CATEGORIES:
        supported = ", ".join(EVIDENCE_CATEGORIES)
        raise HTTPException(
            422,
            f"Unsupported evidence category {category}. Supported categories are {supported}.",
        )
    return category
