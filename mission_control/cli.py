"""Command-line interface: one-shot question or interactive chat."""
from __future__ import annotations

import argparse
import json
import sys

from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from mission_control.agent import AgentError, MissionControlAgent, ToolCall
from mission_control.config import ConfigError, load_llm_config

console = Console()


def show_tool_call(call: ToolCall) -> None:
    args = json.dumps(call.input)
    status = "[red]error[/red]" if "error" in call.output else "[green]ok[/green]"
    console.print(f"  [dim]tool[/dim] [cyan]{call.name}[/cyan] [dim]{args}[/dim] -> {status}")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="mission_control", description="Ask Mission Control about satellites.")
    parser.add_argument("question", nargs="*", help="Your question. Leave empty for interactive mode.")
    args = parser.parse_args()

    try:
        config = load_llm_config()
    except ConfigError as exc:
        console.print(f"[red]{exc}[/red]")
        sys.exit(1)
    agent = MissionControlAgent(config=config, on_tool_call=show_tool_call)

    def ask(question: str) -> None:
        try:
            result = agent.ask(question)
        except AgentError as exc:
            console.print(f"[red]{exc}[/red]")
            return
        console.print(Panel(Markdown(result.answer), title="Mission Control", border_style="blue"))

    if args.question:
        ask(" ".join(args.question))
        return

    console.print(f"[bold blue]Mission Control[/bold blue] online ({config.provider}: {config.model}). Type 'exit' to quit.\n")
    while True:
        try:
            question = console.input("[bold]You:[/bold] ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in {"exit", "quit", "q"}:
            break
        if not question:
            continue
        ask(question)


if __name__ == "__main__":
    main()
