use mineassure_assurance::{
    check_conservation, Allocation, ConservationError, Currency, DateInterval, Money, MoneyError,
    Quantity, Rate, RateError, Unit,
};

fn allocation(record: &str, line: &str, whole: i64, unit: Unit) -> Allocation {
    Allocation {
        work_record: record.to_string(),
        invoice_line: line.to_string(),
        quantity: Quantity::from_whole(whole, unit).expect("valid quantity"),
    }
}

#[test]
fn money_rejects_currency_mixing() {
    let usd = Money::from_minor(100, Currency::USD);
    let eur = Money::from_minor(100, Currency::EUR);
    assert!(matches!(
        usd.checked_add(eur),
        Err(MoneyError::CurrencyMismatch { .. })
    ));
}

#[test]
fn money_adds_exactly_and_displays() {
    let total = Money::from_minor(3_480_000, Currency::USD)
        .checked_add(Money::from_minor(520_000, Currency::USD))
        .expect("same currency");
    assert_eq!(total, Money::from_minor(4_000_000, Currency::USD));
    assert_eq!(total.to_string(), "40000.00 USD");
}

#[test]
fn rate_prices_hours_at_the_contract_rate() {
    let rate = Rate::from_whole(240, Currency::USD, Unit::Hour).expect("valid rate");
    let quantity = Quantity::from_whole(145, Unit::Hour).expect("valid quantity");
    assert_eq!(
        rate.apply(quantity).expect("matching units"),
        Money::from_minor(3_480_000, Currency::USD)
    );
}

#[test]
fn rate_prices_tonnes_at_the_unit_rate() {
    let rate = Rate::from_whole(12, Currency::USD, Unit::Tonne).expect("valid rate");
    let quantity = Quantity::from_whole(90, Unit::Tonne).expect("valid quantity");
    assert_eq!(
        rate.apply(quantity).expect("matching units"),
        Money::from_minor(108_000, Currency::USD)
    );
}

#[test]
fn rate_rejects_a_unit_mismatch() {
    let rate = Rate::from_whole(12, Currency::USD, Unit::Tonne).expect("valid rate");
    let quantity = Quantity::from_whole(90, Unit::Hour).expect("valid quantity");
    assert!(matches!(
        rate.apply(quantity),
        Err(RateError::UnitMismatch { .. })
    ));
}

#[test]
fn interval_is_half_open_and_ordered() {
    let interval = DateInterval::new(0, Some(10)).expect("valid interval");
    assert!(interval.contains(0));
    assert!(!interval.contains(10));
    assert!(interval.covers(DateInterval::new(2, Some(5)).expect("valid")));
    assert!(!interval.covers(DateInterval::new(2, Some(12)).expect("valid")));
    assert!(interval.overlaps(DateInterval::new(9, Some(20)).expect("valid")));
    assert!(!interval.overlaps(DateInterval::new(10, Some(20)).expect("valid")));
    assert!(DateInterval::new(5, Some(5)).is_err());
}

#[test]
fn conservation_accepts_an_exact_allocation() {
    let attested = Quantity::from_whole(145, Unit::Hour).expect("valid");
    let allocated = check_conservation(
        attested,
        &[
            allocation("w", "l1", 100, Unit::Hour),
            allocation("w", "l2", 45, Unit::Hour),
        ],
    )
    .expect("within attested quantity");
    assert_eq!(allocated, attested);
}

#[test]
fn conservation_rejects_over_allocation() {
    let attested = Quantity::from_whole(145, Unit::Hour).expect("valid");
    let errors = check_conservation(
        attested,
        &[
            allocation("w", "l1", 100, Unit::Hour),
            allocation("w", "l2", 50, Unit::Hour),
        ],
    )
    .expect_err("over allocated");
    assert!(errors.contains(&ConservationError::OverAllocated {
        attested: 145_000_000,
        allocated: 150_000_000,
    }));
}

#[test]
fn conservation_rejects_a_duplicate_claim() {
    let attested = Quantity::from_whole(145, Unit::Hour).expect("valid");
    let errors = check_conservation(
        attested,
        &[
            allocation("w", "l1", 10, Unit::Hour),
            allocation("w", "l1", 10, Unit::Hour),
        ],
    )
    .expect_err("duplicate pair");
    assert!(errors
        .iter()
        .any(|error| matches!(error, ConservationError::DuplicateClaim { .. })));
}
