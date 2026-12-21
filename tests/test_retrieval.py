import json

import retrieval


def test_practice_pool(tmp_path):
    questions = retrieval.load_questions("data/o_level_maths.jsonl")
    calls = []

    def embed(texts):
        calls.extend(texts)
        return [[1.0, 0.0] for _ in texts]

    cache = tmp_path / "vectors.json"
    vectors = retrieval.cached_vectors(questions, cache, "test", embed)
    retrieval.cached_vectors(questions, cache, "test", embed)
    assert len(calls) == 2

    def run_turn(client, messages, tools, handlers):
        name = tools[0]["function"]["name"]
        if name == "submit_queries":
            handlers[name](individual=["equations"], combined=["triangles"])
        else:
            payload = json.loads(messages[1]["content"].split("\n", 1)[1])
            ids = [q["id"] for q in payload["questions"]]
            handlers[name](accepted_ids=ids if "example-1" in ids else [])

    pool = retrieval.practice_pool(None, run_turn, questions, "equations and triangles",
                                   vectors, embed, top_k=2, batch_size=1)
    assert [q["id"] for q in pool] == ["example-1"]
