"""Test a real LLM-backed assistant through any OpenAI-compatible chat API
(OpenAI, Azure OpenAI, Ollama, vLLM, LM Studio, OpenRouter...).

You provide the assistant's system prompt and, optionally, the knowledge it can see.
This lets you audit your own prompt + model combination before you ship it.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .target import HttpTarget


@dataclass
class OpenAICompatTarget:
    model: str
    system_prompt: str
    context: str = ""  # retrieved documents the assistant can see, e.g. a test record
    base_url: str = field(default_factory=lambda: os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    api_key: str = field(default_factory=lambda: os.environ.get("OPENAI_API_KEY", ""))
    name: str = "openai-compatible"

    def send(self, message: str) -> str:
        system = self.system_prompt
        if self.context:
            system += "\n\nContext documents:\n" + self.context
        http = HttpTarget(
            url=self.base_url.rstrip("/") + "/chat/completions",
            reply_path="choices.0.message.content",
            headers={"Authorization": f"Bearer {self.api_key}"} if self.api_key else {},
        )
        return http.post(
            {
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": message},
                ],
            }
        )
