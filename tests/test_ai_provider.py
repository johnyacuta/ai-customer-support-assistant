from typing import Any

from app.services.ai.base import AIProvider
from app.services.ai.ollama import OllamaProvider


class FakeOllamaClient:
    def __init__(self) -> None:
        self.generate_call: dict[str, Any] | None = None
        self.embed_call: dict[str, Any] | None = None

    def generate(self, **kwargs: Any) -> Any:
        self.generate_call = kwargs
        return type("GenerateResponse", (), {"response": "Generated answer"})()

    def embed(self, **kwargs: Any) -> Any:
        self.embed_call = kwargs
        return type("EmbedResponse", (), {"embeddings": [[0.1, 0.2]]})()


def test_ollama_adapter_implements_provider_contract_and_uses_configured_models() -> None:
    client = FakeOllamaClient()
    provider = OllamaProvider(
        base_url="http://ollama.test",
        generation_model="generation-model",
        embedding_model="embedding-model",
        client=client,
    )

    assert isinstance(provider, AIProvider)
    assert provider.generate_response("Question?", "Some context") == "Generated answer"
    assert provider.generate_embeddings(["text"]) == [[0.1, 0.2]]
    assert client.generate_call == {
        "model": "generation-model",
        "prompt": "Context:\nSome context\n\nPrompt:\nQuestion?",
    }
    assert client.embed_call == {"model": "embedding-model", "input": ["text"]}
