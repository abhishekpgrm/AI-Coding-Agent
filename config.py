"""
Configuration for the AI Coding Agent.
"""

import os

# ---- LLM Settings ----
# Provider: "gemini" or "groq"
LLM_PROVIDER: str = os.environ.get("LLM_PROVIDER", "gemini")

# API key (set via environment variable or CLI --api-key)
API_KEY: str = os.environ.get("API_KEY", "")

# Gemini model
GEMINI_MODEL: str = "gemini-2.0-flash"

# Groq model (llama-3.3-70b-versatile has great function calling support)
GROQ_MODEL: str = "llama-3.3-70b-versatile"

# Groq API base URL
GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"

# ---- Agent Settings ----
# Maximum iterations the ReAct loop can run before force-stopping
MAX_ITERATIONS: int = 40

# Temperature for LLM generation (lower = more deterministic)
TEMPERATURE: float = 0.2
