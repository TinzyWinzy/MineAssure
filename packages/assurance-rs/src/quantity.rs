//! Measured quantities in micro units with a unit of measure.

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Unit {
    Hour,
    Tonne,
    Metre,
}

impl Unit {
    pub const fn as_str(self) -> &'static str {
        match self {
            Unit::Hour => "hour",
            Unit::Tonne => "tonne",
            Unit::Metre => "metre",
        }
    }

    pub fn parse(value: &str) -> Result<Self, QuantityError> {
        match value {
            "hour" => Ok(Unit::Hour),
            "tonne" => Ok(Unit::Tonne),
            "metre" => Ok(Unit::Metre),
            other => Err(QuantityError::UnsupportedUnit(other.to_string())),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum QuantityError {
    Negative,
    UnitMismatch { left: Unit, right: Unit },
    UnsupportedUnit(String),
    Overflow,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Quantity {
    micros: i64,
    unit: Unit,
}

impl Quantity {
    pub fn new(micros: i64, unit: Unit) -> Result<Self, QuantityError> {
        if micros < 0 {
            return Err(QuantityError::Negative);
        }
        Ok(Self { micros, unit })
    }

    pub fn from_whole(value: i64, unit: Unit) -> Result<Self, QuantityError> {
        value
            .checked_mul(1_000_000)
            .ok_or(QuantityError::Overflow)
            .and_then(|micros| Self::new(micros, unit))
    }

    pub const fn zero(unit: Unit) -> Self {
        Self { micros: 0, unit }
    }

    pub const fn micros(self) -> i64 {
        self.micros
    }

    pub const fn unit(self) -> Unit {
        self.unit
    }

    pub fn checked_add(self, other: Self) -> Result<Self, QuantityError> {
        if self.unit != other.unit {
            return Err(QuantityError::UnitMismatch {
                left: self.unit,
                right: other.unit,
            });
        }
        self.micros
            .checked_add(other.micros)
            .map(|micros| Self { micros, unit: self.unit })
            .ok_or(QuantityError::Overflow)
    }
}
