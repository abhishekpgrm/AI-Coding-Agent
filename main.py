#!/usr/bin/env python3
"""
Entry point for the AI Coding Agent.

Usage
-----
    python main.py --provider groq --api-key YOUR_GROQ_KEY
    python main.py --provider gemini --api-key YOUR_GEMINI_KEY

If arguments are omitted, defaults are used that match the assignment:
    provider = gemini
    repo     = ./node-easy-notes-app
    request  = "Improve the application so users can better organise and search their notes."
"""

from __future__ import annotations

import argparse
import sys
import os

from rich.console import Console

console = Console()


def main():
    parser = argparse.ArgumentParser(
        description="AI Coding Agent -- autonomously improves a codebase",
    )
    parser.add_argument(
        "--repo",
        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "node-easy-notes-app"),
        help="Path to the target repository (default: ./node-easy-notes-app)",
    )
    parser.add_argument(
        "--request",
        default="Improve the application so users can better organise and search their notes.",
        help="Natural-language request for the agent",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="API key for the LLM provider",
    )
    parser.add_argument(
        "--provider",
        default="gemini",
        choices=["gemini", "groq"],
        help="LLM provider: 'gemini' or 'groq' (default: gemini)",
    )
    args = parser.parse_args()

    # Set provider and API key in config
    import config
    if args.provider:
        config.LLM_PROVIDER = args.provider
    if args.api_key:
        config.API_KEY = args.api_key

    # Validate repo path
    if not os.path.isdir(args.repo):
        console.print(f"[bold red]Error:[/bold red] Repository path '{args.repo}' does not exist.")
        console.print("Clone it first:  git clone https://github.com/callicoder/node-easy-notes-app.git")
        sys.exit(1)

    # Validate API key
    if not config.API_KEY:
        console.print("[bold red]Error:[/bold red] API key is not set.")
        console.print("Pass it via:  python main.py --provider groq --api-key YOUR_KEY")
        sys.exit(1)

    console.print(f"\n[bold]Provider: {config.LLM_PROVIDER}[/bold]")

    # Run the agent
    from agent import CodingAgent

    console.print("\n[bold magenta]--- AI Coding Agent ---[/bold magenta]\n")

    agent = CodingAgent(repo_path=os.path.abspath(args.repo))
    summary = agent.run(args.request)

    console.print("\n[bold magenta]--- Done ---[/bold magenta]\n")

    # Write summary to file
    summary_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHANGES_SUMMARY.md")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# Changes Summary\n\n")
        f.write(summary)
    console.print(f"[dim]Summary written to {summary_path}[/dim]")

    if agent.changes_made:
        console.print(f"\n[bold green]* Modified {len(agent.changes_made)} file(s):[/bold green]")
        for path in agent.changes_made:
            console.print(f"   - {path}")


if __name__ == "__main__":
    main()
