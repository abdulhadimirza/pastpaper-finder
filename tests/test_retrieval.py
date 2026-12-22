import json

import retrieval


def test_practice_pool(tmp_path):
    questions = retrieval.load_questions(path="data/o_level_maths.jsonl")
    calls = []

    def embed(*, documents: list[str]) -> list[list[float]]:
        calls.extend(documents)
        return [[1.0, 0.0] for _ in documents]

    cache = tmp_path / "vectors.json"
    vectors = retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    retrieval.cached_vectors(questions=questions, cache_path=cache, model_name="test", embed=embed)
    assert len(calls) == 2

    def run_turn(*, client: object, messages: retrieval.Messages,
                 tools: list[dict[str, object]], tool_map: dict[str, retrieval.ToolHandler]) -> str:
        name = tools[0]["function"]["name"]
        if name == "submit_queries":
            tool_map[name](individual=["equations"], combined=["triangles"])
        else:
            payload = json.loads(messages[1]["content"].split("\n", 1)[1])
            ids = [q["id"] for q in payload["questions"]]
            tool_map[name](accepted_ids=ids if "example-1" in ids else [])
        return ""

    pool = retrieval.practice_pool(client=None, run_turn=run_turn, questions=questions,
                                   weaknesses="equations and triangles", vectors=vectors,
                                   embed=embed, top_k=2, batch_size=1)
    assert [q["id"] for q in pool] == ["example-1"]
