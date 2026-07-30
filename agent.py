"""
AI Coding Agent -- ReAct loop that explores, plans, modifies, and summarises.

Workflow
--------
1. The user provides a repo path and a natural-language request.
2. The agent enters a ReAct loop:
   a. The LLM reasons about the next step.
   b. If it issues tool calls, we execute them and feed results back.
   c. If it produces only text (no tool calls), the loop ends.
3. The final text response is treated as the summary of changes.
"""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

import config
from llm_client import create_llm_client, UnifiedResponse
from tools import execute_tool, get_tool_declarations

console = Console()

# ---- System prompt ----

SYSTEM_PROMPT = """\
You are an expert AI coding agent. You can explore codebases, understand them,
create implementation plans, and modify source code to fulfil user requests.

## Your Workflow
1. **Explore**: Use `list_directory`, `read_file`, and `search_in_files` to
   understand the project structure, models, routes, controllers, and config.
   Read EVERY source file before making any changes.
2. **Plan**: After exploration, output a clear, numbered implementation plan
   explaining what you will change and why.
3. **Execute**: Use `write_file` to create or modify files. Make sure to
   preserve all existing functionality while adding new features.
4. **Summarise**: After all changes, output a detailed summary of every file
   modified, what was changed, and how to test the new features.

## CRITICAL Rules
- Always explore the repo before making changes.
- Preserve existing API behaviour -- do NOT break current endpoints.
- Write clean, well-commented code in the same style as the existing codebase.
- When writing files, always write the COMPLETE file content (not partial diffs).
- NEVER use placeholder comments like "// ..." or "// existing code here".
  You MUST include ALL existing code in the file. Copy all existing functions
  and code exactly as they are, then ADD your new code alongside them.
- If a file has 100 lines of existing code, your modified version must include
  all 100 lines PLUS your additions. Never truncate or omit existing code.
- Output your implementation plan BEFORE making any file changes.
- After all changes, provide a comprehensive summary.
"""


# ---- Agent class ----

class CodingAgent:
    """ReAct coding agent that uses an LLM + tools to modify a codebase."""

    def __init__(self, repo_path: str):
        self.repo_path = repo_path
        self.tool_declarations = get_tool_declarations()
        self.llm = create_llm_client(self.tool_declarations, SYSTEM_PROMPT)
        self.iteration = 0
        self.changes_made: list[str] = []

    def run(self, user_request: str) -> str:
        """
        Run the agent with the given user request.

        Returns the final summary produced by the LLM.
        """
        # Construct the initial prompt with repo context
        initial_prompt = (
            f"The repository is located at: {self.repo_path}\n\n"
            f"User request: {user_request}\n\n"
            f"Please start by exploring the repository structure to understand "
            f"the codebase, then create an implementation plan, execute the "
            f"changes, and finally summarise what you did."
        )

        console.print(Panel(
            f"[bold cyan]User Request:[/bold cyan] {user_request}\n"
            f"[bold cyan]Repository:[/bold cyan] {self.repo_path}",
            title="AI Coding Agent",
            border_style="cyan",
        ))

        # Send the initial message
        console.print("\n[bold yellow]> Sending initial prompt to LLM...[/bold yellow]\n")
        response: UnifiedResponse = self.llm.send_message(initial_prompt)

        # ---- ReAct loop ----
        while self.iteration < config.MAX_ITERATIONS:
            self.iteration += 1

            # Check if response has function calls
            if not response.function_calls:
                # No tool calls -> the LLM has finished; extract final text
                final_text = response.text or "(No text in response)"
                console.print(Panel(
                    Markdown(final_text),
                    title="Agent Summary",
                    border_style="green",
                ))
                return final_text

            # Execute each tool call
            console.print(
                f"[bold blue]>  Iteration {self.iteration} - "
                f"{len(response.function_calls)} tool call(s)[/bold blue]"
            )
            tool_results = []
            for fc in response.function_calls:
                tool_name = fc["name"]
                tool_args = fc["args"]
                call_id = fc.get("call_id", tool_name)
                console.print(f"  [dim]-> {tool_name}({self._short_args(tool_args)})[/dim]")

                output = execute_tool(tool_name, tool_args)

                # Track writes
                if tool_name == "write_file" and "Successfully" in output:
                    self.changes_made.append(tool_args.get("path", "unknown"))

                # Print abbreviated result
                short_output = output[:300] + "..." if len(output) > 300 else output
                console.print(f"    [green]OK[/green] {short_output}\n")

                tool_results.append({
                    "name": tool_name,
                    "output": output,
                    "call_id": call_id,
                })

            # Feed results back to the LLM
            response = self.llm.send_tool_results(tool_results)

        # If we hit max iterations, return what we have
        final_text = response.text or "(No text in response)"
        console.print("[bold red]!  Max iterations reached.[/bold red]")
        return final_text

    # ---- Helpers ----

    @staticmethod
    def _short_args(args: dict) -> str:
        """Return a short string representation of tool arguments."""
        parts = []
        for k, v in args.items():
            s = str(v)
            if len(s) > 80:
                s = s[:77] + "..."
            parts.append(f"{k}={s!r}")
        return ", ".join(parts)
