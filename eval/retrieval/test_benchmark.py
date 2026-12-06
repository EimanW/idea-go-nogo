import pytest
from pydantic import ValidationError

from .benchmark import QuerySet, passes, score


def test_recall_and_mrr_with_repeated_cards_and_misses() -> None:
    assert score(["other", "other", "b", "x", "c", "z"], {"b", "c", "d"}) == {
        "recall_at_5": 2 / 3, "mrr": 1 / 2,
    }
    assert score(["a", "b", "c", "d", "e", "f"], {"f"}) == {"recall_at_5": 0.0, "mrr": 0.0}
    assert score([], {"a"}) == score(["a"], set()) == {"recall_at_5": 0.0, "mrr": 0.0}


def test_frozen_thresholds_and_human_review_requirements() -> None:
    assert passes({"recall_at_5": 0.60, "mrr": 0.50})
    assert not passes({"recall_at_5": 0.599, "mrr": 1.0})
    assert not passes({"recall_at_5": 1.0, "mrr": 0.499})
    query = {"id": "q1", "query": "study calendar", "relevant": ["card_" + "a" * 24]}
    provisional = {"status": "provisional", "corpus_sha256": "abc", "queries": [query]}
    assert QuerySet.model_validate(provisional).status == "provisional"
    with pytest.raises(ValidationError, match="20 human-written queries"):
        QuerySet.model_validate({**provisional, "status": "human-reviewed"})
    with pytest.raises(ValidationError, match="duplicate query"):
        QuerySet.model_validate({**provisional, "queries": [query, query]})
