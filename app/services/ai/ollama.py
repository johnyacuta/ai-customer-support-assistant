from collections.abc import Sequence

import ollama


class OllamaProvider:
    def __init__(
        self,
        base_url: str,
        generation_model: str,
        embedding_model: str,
        client: ollama.Client | None = None,
    ) -> None:
        self._client = client or ollama.Client(host=base_url)
        self._generation_model = generation_model
        self._embedding_model = embedding_model

    def generate_response(self, prompt: str, context: str) -> str:
        response = self._client.generate(
            model=self._generation_model,
            prompt=f"Context:\n{context}\n\nPrompt:\n{prompt}",
        )
        return response.response

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        response = self._client.embed(model=self._embedding_model, input=list(texts))
        return response.embeddings
