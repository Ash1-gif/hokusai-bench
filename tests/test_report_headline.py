"""The Vernissage headline answers first, but never claims more than the scores support."""

from atelier.report import _headline


def entry(model, score, tested=("B",), **extra):
    return {"model": model, "atelier": {"score": score, "tested": list(tested)}, **extra}


def test_clear_lead_and_tie():
    assert _headline([entry("b", 60), entry("a", 80)], False) == "a liegt vorn"
    assert _headline([entry("a", 80), entry("b", 77)], False) == "a und b liegen fast gleichauf"
    assert _headline([entry("a", 88), entry("b", 86), entry("c", 85)], False) == "a, b und c liegen fast gleichauf"
    assert _headline([entry("a", 80)], False) == "a erreicht 80 von 100 Punkten"


def test_no_claim_when_scores_are_not_comparable():
    assert _headline([entry("a", 80), entry("b", 50, ("B", "C"))], False) == "Vernissage"
    assert _headline([entry("a", 80, not_comparable=True), entry("b", 50)], False) == "Vernissage"
    assert _headline([entry("a", None)], False) == "Vernissage"
    assert _headline([entry("a", 80), entry("a", 50)], True) == "Gemeinsame Galerie"
