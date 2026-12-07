//! Evidence conservation, one attested quantity cannot support two claims.

use std::collections::HashSet;

use crate::quantity::{Quantity, Unit};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Allocation {
    pub work_record: String,
    pub invoice_line: String,
    pub quantity: Quantity,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ConservationError {
    UnitMismatch { attested: Unit, allocated: Unit },
    OverAllocated { attested: i64, allocated: i64 },
    DuplicateClaim { work_record: String, invoice_line: String },
    QuantityOverflow,
}

/// Sum allocations against one attested work record and enforce conservation.
///
/// Returns the allocated quantity when every allocation is valid. Returns all
/// breaches otherwise, so a caller sees the duplicate and the over allocation
/// in one pass.
pub fn check_conservation(
    attested: Quantity,
    allocations: &[Allocation],
) -> Result<Quantity, Vec<ConservationError>> {
    let mut errors = Vec::new();
    let mut seen = HashSet::new();
    let mut allocated = Quantity::zero(attested.unit());
    for allocation in allocations {
        if allocation.quantity.unit() != attested.unit() {
            errors.push(ConservationError::UnitMismatch {
                attested: attested.unit(),
                allocated: allocation.quantity.unit(),
            });
            continue;
        }
        if !seen.insert((allocation.work_record.clone(), allocation.invoice_line.clone())) {
            errors.push(ConservationError::DuplicateClaim {
                work_record: allocation.work_record.clone(),
                invoice_line: allocation.invoice_line.clone(),
            });
        }
        match allocated.checked_add(allocation.quantity) {
            Ok(next) => allocated = next,
            Err(_) => {
                errors.push(ConservationError::QuantityOverflow);
                break;
            }
        }
    }
    if allocated.micros() > attested.micros() {
        errors.push(ConservationError::OverAllocated {
            attested: attested.micros(),
            allocated: allocated.micros(),
        });
    }
    if errors.is_empty() {
        Ok(allocated)
    } else {
        Err(errors)
    }
}
