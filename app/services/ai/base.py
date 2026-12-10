from typing import Protocol, Sequence, runtime_checkable


@runtime_checkable
class AIProvider(Protocol):
    def generate_response(self, prompt: str, context: str) -> str:
        ...

    def generate_embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        ...
