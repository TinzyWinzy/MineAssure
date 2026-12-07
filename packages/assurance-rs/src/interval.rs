//! Half open date intervals, start inclusive and end exclusive.

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum IntervalError {
    EndBeforeStart,
}

/// A day range where the start is included and the end is excluded.
/// Days are integers relative to an arbitrary epoch.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct DateInterval {
    start: i32,
    end: Option<i32>,
}

impl DateInterval {
    pub fn new(start: i32, end: Option<i32>) -> Result<Self, IntervalError> {
        if let Some(end) = end {
            if end <= start {
                return Err(IntervalError::EndBeforeStart);
            }
        }
        Ok(Self { start, end })
    }

    pub const fn start(self) -> i32 {
        self.start
    }

    pub const fn end(self) -> Option<i32> {
        self.end
    }

    pub fn contains(self, day: i32) -> bool {
        day >= self.start && self.end.is_none_or(|end| day < end)
    }

    pub fn covers(self, other: Self) -> bool {
        if other.start < self.start {
            return false;
        }
        match self.end {
            None => true,
            Some(end) => other.end.is_some_and(|other_end| other_end <= end),
        }
    }

    pub fn overlaps(self, other: Self) -> bool {
        let start = self.start.max(other.start);
        let end = match (self.end, other.end) {
            (Some(left), Some(right)) => Some(left.min(right)),
            (Some(end), None) | (None, Some(end)) => Some(end),
            (None, None) => None,
        };
        end.is_none_or(|end| start < end)
    }
}
