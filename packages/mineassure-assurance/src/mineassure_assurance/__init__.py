"""The MineAssure assurance core.

A dependency free, executable specification of the assurance method. The
package holds exact value objects, typed ontology entities, a graph container,
the invariant set and a deterministic verifier. It is designed to be extracted
as a standalone SDK and licensed independently of the web application.
"""

from mineassure_assurance.entities import (
    Approval,
    AuditEvent,
    Contract,
    Contractor,
    ContractVariation,
    ContractVersion,
    Delegation,
    Dispute,
    EvidenceAllocation,
    EvidenceFile,
    EvidenceSource,
    ExportBatch,
    ExportLine,
    Finding,
    Invoice,
    InvoiceLine,
    LineResult,
    Membership,
    Organisation,
    RateLine,
    ReconciliationRun,
    Reversal,
    Site,
    User,
    WorkRecord,
)
from mineassure_assurance.graph import (
    AssuranceGraph,
    DuplicateNodeError,
    UnknownNodeError,
)
from mineassure_assurance.invariants import (
    DEFAULT_INVARIANTS,
    Index,
    Invariant,
    Violation,
    build_index,
)
from mineassure_assurance.primitives import (
    AssuranceValueError,
    DateInterval,
    Money,
    Quantity,
    Rate,
)
from mineassure_assurance.verify import Verdict, verify

__all__ = [
    "DEFAULT_INVARIANTS",
    "Approval",
    "AssuranceGraph",
    "AssuranceValueError",
    "AuditEvent",
    "Contract",
    "ContractVariation",
    "ContractVersion",
    "Contractor",
    "DateInterval",
    "Delegation",
    "Dispute",
    "DuplicateNodeError",
    "EvidenceAllocation",
    "EvidenceFile",
    "EvidenceSource",
    "ExportBatch",
    "ExportLine",
    "Finding",
    "Index",
    "Invariant",
    "Invoice",
    "InvoiceLine",
    "LineResult",
    "Membership",
    "Money",
    "Organisation",
    "Quantity",
    "Rate",
    "RateLine",
    "ReconciliationRun",
    "Reversal",
    "Site",
    "UnknownNodeError",
    "User",
    "Verdict",
    "Violation",
    "WorkRecord",
    "build_index",
    "verify",
]
