"""The POC corpus is deterministic, labeled and covers every rule."""

from app.poc_corpus import build_corpus
from app.poc_eval import RULE_CATALOG


def test_corpus_is_deterministic_for_a_seed():
    assert build_corpus() == build_corpus()
    assert build_corpus(seed=1) != build_corpus(seed=2)


def test_scenario_keys_are_unique():
    keys = [scenario.key for scenario in build_corpus()]
    assert len(keys) == len(set(keys))


def test_every_rule_is_exercised():
    expected = set().union(*(s.expected_rules for s in build_corpus()))
    assert expected == set(RULE_CATALOG)


def test_clean_and_legitimate_scenarios_expect_no_findings():
    legitimate = {
        "clean",
        "clean-partial",
        "split-billing",
        "other-contractor",
        "multi-rate",
        "fractional-clean",
        "large-clean",
        "verified-exceeds",
    }
    for scenario in build_corpus():
        if scenario.template in legitimate:
            assert scenario.expected_rules == frozenset(), scenario.key
            assert scenario.expected_outcome == "supported", scenario.key


def test_golden_scenario_matches_the_hand_computed_figures():
    golden = next(s for s in build_corpus() if s.key == "golden-quantity-and-rate")
    assert golden.expected_amounts == {
        "invoiced_amount": "40000.00",
        "supported_amount": "34800.00",
        "unverified_amount": "0.00",
        "quantified_variance": "5200.00",
    }
