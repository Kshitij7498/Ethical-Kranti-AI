from app.services.rag.vector_store import query_similar_chunks


def get_article_numbers(results):
    return [
        str(item["metadata"].get("article_number"))
        for item in results
    ]


def test_broad_fundamental_rights_retrieval():
    results = query_similar_chunks(
        "Fundamental rights in the Indian Constitution",
        n_results=5,
    )
    articles = get_article_numbers(results)

    assert len(results) == 5
    assert len(set(articles)) == 5
    assert {"14", "19", "21", "25", "32"}.issubset(set(articles))


def test_equality_query_ranks_article_14_first():
    results = query_similar_chunks(
        "Equality before law and prohibition of discrimination",
        n_results=5,
    )
    assert results
    assert get_article_numbers(results)[0] == "14"


def test_life_and_liberty_query_ranks_article_21_first():
    results = query_similar_chunks(
        "Right to life and personal liberty under the Constitution",
        n_results=5,
    )
    assert results
    assert get_article_numbers(results)[0] == "21"


def test_directive_principles_retrieval():
    results = query_similar_chunks(
        "Explain the Directive Principles of State Policy",
        n_results=5,
    )
    articles = get_article_numbers(results)

    assert len(results) == 5
    assert articles[0] == "39"
    assert {"38", "37", "41"}.issubset(set(articles))


def test_explicit_article_reference_returns_one_article():
    results = query_similar_chunks(
        "Explain Article 21",
        n_results=5,
    )
    assert len(results) == 1
    assert get_article_numbers(results) == ["21"]


def test_multiple_explicit_articles_preserve_requested_order():
    results = query_similar_chunks(
        "Explain Articles 14, 19 and 21",
        n_results=5,
    )
    assert len(results) == 3
    assert get_article_numbers(results) == ["14", "19", "21"]
