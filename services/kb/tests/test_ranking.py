from datetime import datetime, timezone

from services.kb.src.retrieval import Candidate, by_card, rerank


def candidate(card_id: str, suffix: str, text: str, cosine: float) -> Candidate:
    return Candidate(card_id, f"{card_id}#{suffix}", text, "github", "https://github.com/test/repo",
                     datetime(2026, 11, 10, tzinfo=timezone.utc), cosine)


def test_fusion_considers_both_branches_and_reranks_evidence() -> None:
    keyword_only = candidate("a", "c1", "calendar reminder", 0.12)
    shared_keyword = candidate("b", "c1", "calendar", 0.42)
    shared_vector = candidate("b", "c2", "shared calendar booking", 0.66)
    vector_only = candidate("c", "c1", "schedule resources", 0.56)
    first_branch = by_card([keyword_only, shared_keyword, shared_vector])
    assert first_branch == [keyword_only, shared_keyword]
    ranked = rerank({"calendar", "booking"}, first_branch, [vector_only, shared_vector])
    assert ranked == [shared_vector, vector_only, keyword_only]
    assert rerank({"calendar"}, [], []) == []
