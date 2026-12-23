"""Command-line entry point for swe-fix-agent."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

import click

try:
    from rich.console import Console
    from rich.panel import Panel
except Exception:  # pragma: no cover
    Console = None  # type: ignore

from .agent import FixAgent
from .utils.config import load_config


def _print_report(agent: FixAgent, report, output_patch: Optional[str]) -> None:
    if Console is None:  # pragma: no cover
        print("Success" if report.success else "Failed")
        return
    console = Console()
    console.rule("[bold]SWE-Fix-Agent[/bold]")
    console.print(report.summary())
    if report.best_patch:
        console.print(
            f"Changed files: {', '.join(report.best_patch.changed_files) or 'none'}"
        )
        console.print(
            f"Tokens used: {agent.llm.usage.total_tokens} "
            f"(prompt {agent.llm.usage.prompt_tokens}, "
            f"completion {agent.llm.usage.completion_tokens})"
        )
        if output_patch:
            Path(output_patch).write_text(report.best_patch.diff, encoding="utf-8")
            console.print(f"Patch written to [cyan]{output_patch}[/cyan]")
        console.print(
            Panel(report.best_patch.diff, title="unified diff", border_style="dim")
        )


@click.command(context_settings=dict(help_option_names=["-h", "--help"]))
@click.option("--repo", required=True, type=click.Path(exists=True), help="Path to the code repository.")
@click.option("--issue", type=click.Path(exists=True), help="Text file containing the bug report.")
@click.option("--issue-text", default=None, help="Inline bug report text.")
@click.option("--hint-file", "hint_files", multiple=True, help="File likely involved (repeatable).")
@click.option("--hint-symbol", "hint_symbols", multiple=True, help="Function likely at fault (repeatable).")
@click.option("--config", "config_path", type=click.Path(exists=True), help="Override config YAML.")
@click.option("--save-patch", type=click.Path(), help="Write the winning patch to this path.")
@click.option("--no-apply", is_flag=True, help="Do not modify the working tree.")
def main(
    repo: str,
    issue: Optional[str],
    issue_text: Optional[str],
    hint_files: tuple,
    hint_symbols: tuple,
    config_path: Optional[str],
    save_patch: Optional[str],
    no_apply: bool,
) -> None:
    """Autonomously localize and fix a bug in a git repository."""
    if issue:
        issue_text = Path(issue).read_text(encoding="utf-8")
    if not issue_text:
        click.echo("Provide --issue FILE or --issue-text.", err=True)
        sys.exit(2)

    cfg = load_config(config_path)
    agent = FixAgent(repo, cfg)
    report = agent.fix(
        issue_text,
        hint_files=list(hint_files) or None,
        hint_symbols=list(hint_symbols) or None,
        apply=not no_apply,
    )
    _print_report(agent, report, save_patch)
    sys.exit(0 if report.success else 1)


if __name__ == "__main__":
    main()
