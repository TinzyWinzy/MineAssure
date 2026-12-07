//! Assurance core primitives, second reference implementation.
//!
//! Exact integer arithmetic only. Money is minor units with a currency,
//! quantities are micro units with a unit of measure, and rates are micro
//! currency per unit. A currency or unit mismatch is an error, never a
//! conversion. This crate follows the same specification as the Python
//! reference at packages/mineassure-assurance.

pub mod allocation;
pub mod interval;
pub mod money;
pub mod quantity;
pub mod rate;

pub use allocation::{check_conservation, Allocation, ConservationError};
pub use interval::{DateInterval, IntervalError};
pub use money::{Currency, Money, MoneyError};
pub use quantity::{Quantity, QuantityError, Unit};
pub use rate::{Rate, RateError};
