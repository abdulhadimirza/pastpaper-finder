import json

import httpx2
import pytest
from openai import OpenAI

import main


def test_model_configuration(monkeypatch):
    """Model configuration.

    Returns:
        None. Verifies the expected behavior.
    """
    monkeypatch.setattr(main, "load_dotenv", lambda *args, **kwargs: None)
    for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_REASONING_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "legacy-key")
    assert main.get_api_key() == "legacy-key"
    assert main.get_model() == main.DEFAULT_MODEL
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    assert main.get_api_key() == ""
    with pytest.raises(ValueError, match="LLM_MODEL"):
        main.get_model()
    monkeypatch.setenv("LLM_API_KEY", "new-key")
    monkeypatch.setenv("LLM_MODEL", "new-model")
    assert main.get_api_key() == "new-key"
    assert main.get_model() == "new-model"


@pytest.mark.parametrize("reasoning", [False, True])
def test_alternate_endpoint_options(monkeypatch, reasoning):
    """Alternate endpoint options.

    Returns:
        None. Verifies the expected behavior.
    """
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "new-model")
    monkeypatch.setenv("LLM_REASONING_ENABLED", str(reasoning).lower())
    requests = []

    def respond(request):
        """Return a simulated chat API response.

        Returns:
            A simulated HTTP response from the chat API.
        """
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 0, "model": "new-model",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "Done"}}],
        })

    with OpenAI(api_key="test", base_url=main.get_api_url(),
                http_client=httpx2.Client(transport=httpx2.MockTransport(respond))) as client:
        assert main.run_turn(client=client, messages=[{"role": "user", "content": "Hello"}],
                             reasoning_effort="low") == "Done"
    assert requests[0]["model"] == "new-model"
    assert "thinking" not in requests[0]
    assert requests[0].get("reasoning_effort") == ("low" if reasoning else None)
