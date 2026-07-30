"""
LLM client with function-calling (tool use) support.
Supports two providers:
  - Google Gemini (via google-genai SDK)
  - Groq (via OpenAI-compatible SDK) -- free tier, works in India
"""

from __future__ import annotations

import json
import time
from typing import Any

import config


# =====================================================================
# Unified response wrapper so the agent code doesn't care about provider
# =====================================================================

class UnifiedResponse:
    """Wraps responses from any provider into a common interface."""

    def __init__(self, text: str | None, function_calls: list[dict[str, Any]]):
        self.text = text
        self.function_calls = function_calls  # [{"name": ..., "args": {...}}, ...]


# =====================================================================
# Gemini Provider
# =====================================================================

class GeminiClient:
    """Wrapper around Google Gemini with function calling."""

    def __init__(self, tool_declarations: list[dict], system_prompt: str):
        from google import genai
        from google.genai import types

        if not config.API_KEY:
            raise RuntimeError("API_KEY is not set.")
        self.client = genai.Client(api_key=config.API_KEY)
        self.model = config.GEMINI_MODEL
        self.system_prompt = system_prompt
        self.types = types

        # Build tool config
        func_decls = []
        for decl in tool_declarations:
            func_decls.append(
                types.FunctionDeclaration(
                    name=decl["name"],
                    description=decl["description"],
                    parameters=decl["parameters"],
                )
            )
        self.tool = types.Tool(function_declarations=func_decls)
        self.history: list = []

    def send_message(self, user_text: str) -> UnifiedResponse:
        self.history.append(
            self.types.Content(role="user", parts=[self.types.Part.from_text(text=user_text)])
        )
        return self._generate()

    def send_tool_results(self, tool_results: list[dict[str, Any]]) -> UnifiedResponse:
        parts = []
        for result in tool_results:
            parts.append(
                self.types.Part.from_function_response(
                    name=result["name"],
                    response={"result": result["output"]},
                )
            )
        self.history.append(self.types.Content(role="user", parts=parts))
        return self._generate()

    def _generate(self) -> UnifiedResponse:
        from google.genai.errors import ClientError

        max_retries = 5
        base_delay = 5

        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=self.history,
                    config=self.types.GenerateContentConfig(
                        system_instruction=self.system_prompt,
                        tools=[self.tool],
                        temperature=config.TEMPERATURE,
                    ),
                )
                if response.candidates and response.candidates[0].content:
                    self.history.append(response.candidates[0].content)

                # Extract into UnifiedResponse
                text_parts = []
                fc_list = []
                if response.candidates:
                    for part in response.candidates[0].content.parts:
                        if part.function_call:
                            fc_list.append({
                                "name": part.function_call.name,
                                "args": dict(part.function_call.args) if part.function_call.args else {},
                            })
                        if part.text:
                            text_parts.append(part.text)

                return UnifiedResponse(
                    text="\n".join(text_parts) if text_parts else None,
                    function_calls=fc_list,
                )

            except ClientError as e:
                if e.code == 429 and attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)
                    print(f"\n[Rate Limit] Gemini API rate limit hit. Retrying in {delay} seconds... (Attempt {attempt+1}/{max_retries})")
                    time.sleep(delay)
                else:
                    raise


# =====================================================================
# Groq Provider (OpenAI-compatible)
# =====================================================================

class GroqClient:
    """Wrapper around Groq using the OpenAI SDK (free tier, works in India)."""

    def __init__(self, tool_declarations: list[dict], system_prompt: str):
        from openai import OpenAI

        if not config.API_KEY:
            raise RuntimeError("API_KEY is not set.")

        self.client = OpenAI(
            api_key=config.API_KEY,
            base_url=config.GROQ_BASE_URL,
        )
        self.model = config.GROQ_MODEL
        self.system_prompt = system_prompt

        # Build OpenAI-format tool declarations
        self.tools = []
        for decl in tool_declarations:
            self.tools.append({
                "type": "function",
                "function": {
                    "name": decl["name"],
                    "description": decl["description"],
                    "parameters": decl["parameters"],
                },
            })

        # Conversation history in OpenAI message format
        self.messages: list[dict] = [
            {"role": "system", "content": system_prompt},
        ]

    def send_message(self, user_text: str) -> UnifiedResponse:
        self.messages.append({"role": "user", "content": user_text})
        return self._generate()

    def send_tool_results(self, tool_results: list[dict[str, Any]]) -> UnifiedResponse:
        for result in tool_results:
            self.messages.append({
                "role": "tool",
                "tool_call_id": result.get("call_id", result["name"]),
                "content": result["output"],
            })
        return self._generate()

    def _generate(self) -> UnifiedResponse:
        from openai import RateLimitError

        max_retries = 5
        base_delay = 5

        for attempt in range(max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=self.messages,
                    tools=self.tools,
                    tool_choice="auto",
                    temperature=config.TEMPERATURE,
                )

                msg = response.choices[0].message

                # Add assistant message to history
                self.messages.append(msg.to_dict() if hasattr(msg, 'to_dict') else {
                    "role": "assistant",
                    "content": msg.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in (msg.tool_calls or [])
                    ] or None,
                })

                # Extract function calls
                fc_list = []
                if msg.tool_calls:
                    for tc in msg.tool_calls:
                        try:
                            args = json.loads(tc.function.arguments)
                        except json.JSONDecodeError:
                            args = {}
                        fc_list.append({
                            "name": tc.function.name,
                            "args": args,
                            "call_id": tc.id,
                        })

                return UnifiedResponse(
                    text=msg.content,
                    function_calls=fc_list,
                )

            except RateLimitError:
                if attempt < max_retries - 1:
                    delay = base_delay * (2 ** attempt)
                    print(f"\n[Rate Limit] Groq API rate limit hit. Retrying in {delay} seconds... (Attempt {attempt+1}/{max_retries})")
                    time.sleep(delay)
                else:
                    raise


# =====================================================================
# Factory: create the right client based on config
# =====================================================================

def create_llm_client(tool_declarations: list[dict], system_prompt: str):
    """Create the appropriate LLM client based on config.LLM_PROVIDER."""
    provider = config.LLM_PROVIDER.lower()
    if provider == "gemini":
        return GeminiClient(tool_declarations, system_prompt)
    elif provider == "groq":
        return GroqClient(tool_declarations, system_prompt)
    else:
        raise ValueError(f"Unknown LLM provider: {provider}. Use 'gemini' or 'groq'.")
