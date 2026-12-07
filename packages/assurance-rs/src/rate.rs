//! A price per unit of measure, applied with exact rounding.

use crate::money::{Currency, Money};
use crate::quantity::{Quantity, Unit};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RateError {
    Negative,
    UnitMismatch { rate: Unit, quantity: Unit },
    Overflow,
}

/// Micro currency per unit, for example USD per tonne at six decimals.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rate {
    micros: i64,
    currency: Currency,
    unit: Unit,
}

impl Rate {
    pub fn new(micros: i64, currency: Currency, unit: Unit) -> Result<Self, RateError> {
        if micros < 0 {
            return Err(RateError::Negative);
        }
        Ok(Self {
            micros,
            currency,
            unit,
        })
    }

    pub fn from_whole(value: i64, currency: Currency, unit: Unit) -> Result<Self, RateError> {
        value
            .checked_mul(1_000_000)
            .ok_or(RateError::Overflow)
            .and_then(|micros| Self::new(micros, currency, unit))
    }

    pub const fn micros(self) -> i64 {
        self.micros
    }

    pub const fn currency(self) -> Currency {
        self.currency
    }

    pub const fn unit(self) -> Unit {
        self.unit
    }

    /// Price a quantity at this rate, rounding half up to minor units.
    ///
    /// Rate is micro currency per whole unit and quantity is micro units, so
    /// the product is in square micro units. Dividing by 10^10 yields minor
    /// currency units, because one minor unit is 10^4 micro currency and one
    /// whole unit is 10^6 micro units.
    pub fn apply(self, quantity: Quantity) -> Result<Money, RateError> {
        if self.unit != quantity.unit() {
            return Err(RateError::UnitMismatch {
                rate: self.unit,
                quantity: quantity.unit(),
            });
        }
        let product = i128::from(self.micros) * i128::from(quantity.micros());
        let minor = (product + 5_000_000_000) / 10_000_000_000;
        let minor = i64::try_from(minor).map_err(|_| RateError::Overflow)?;
        Ok(Money::from_minor(minor, self.currency))
    }
}
