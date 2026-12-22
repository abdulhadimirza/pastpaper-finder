import json
from datetime import date

import httpx2
from openai import OpenAI

import main


def test_get_date_full_flow(capsys):
    """Check the date tool completes a full chat round.

    Args:
        capsys: Captures terminal output.
    """
    requests = []

    def respond(request):
        """Simulate tool-call and final API responses.

        Args:
            request: Incoming HTTP request.
        """
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            message = {
                "role": "assistant", "content": None, "reasoning_content": "first step",
                "tool_calls": [{"id": "call_1", "type": "function", "function": {
                    "name": "get_date", "arguments": "{}",
                }}],
            }
        else:
            message = {"role": "assistant", "content": "Done", "reasoning_content": "finished"}
        return httpx2.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 0, "model": "deepseek-flash",
            "choices": [{"index": 0, "finish_reason": "tool_calls" if len(requests) == 1 else "stop",
                         "message": message}],
        })

    with OpenAI(api_key="test", base_url="https://example.test",
                http_client=httpx2.Client(transport=httpx2.MockTransport(respond))) as client:
        history = [{"role": "user", "content": "What date is it?"}]
        assert main.run_turn(client=client, messages=history) == "Done"

    assert len(requests) == 2
    assert requests[1]["messages"][1]["reasoning_content"] == "first step"
    result = requests[1]["messages"][2]
    assert result["tool_call_id"] == "call_1"
    assert json.loads(result["content"]) == {"result": date.today().isoformat()}
    output = capsys.readouterr().out
    assert "LLM request 1" in output
    assert "LLM response 1" in output
    assert "first step" in output
    assert "Tool result · get_date" in output
    assert "LLM request 2" in output
    assert "LLM response 2" in output
    assert "Done" in output
