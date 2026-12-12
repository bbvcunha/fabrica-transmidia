"""CLI para atualizar `painel/live_status.json` a partir do SQLite local da fábrica.

Uso:
  uv run python -m scripts.export_panel_status
  uv run python -m scripts.export_panel_status --push
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from src.api.live_status import DEFAULT_PANEL_STATUS_PATH, export_panel_live_status

DEFAULT_DB_PATH = Path("./data/fabrica_transmidia.db")
GIT_TIMEOUT_SEC = 30.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Exporta telemetria sanitizada da fábrica para painel/live_status.json."
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help="Caminho do SQLite WAL (default: ./data/fabrica_transmidia.db).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_PANEL_STATUS_PATH,
        help="Arquivo JSON de saída (default: painel/live_status.json).",
    )
    parser.add_argument(
        "--push",
        action="store_true",
        default=False,
        help="Faz commit e push de painel/live_status.json para atualizar o GitHub Pages.",
    )
    return parser


def _git_push_status_file(output_path: Path) -> None:
    rel = str(output_path)
    subprocess.run(
        ["git", "add", rel],
        check=True,
        timeout=GIT_TIMEOUT_SEC,
    )
    diff = subprocess.run(
        ["git", "diff", "--cached", "--quiet", "--", rel],
        check=False,
        timeout=GIT_TIMEOUT_SEC,
    )
    if diff.returncode == 0:
        return
    subprocess.run(
        ["git", "commit", "-m", "chore(painel): update live_status.json telemetry snapshot"],
        check=True,
        timeout=GIT_TIMEOUT_SEC,
    )
    subprocess.run(
        ["git", "push", "origin", "main"],
        check=True,
        timeout=GIT_TIMEOUT_SEC,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    snapshot = export_panel_live_status(output_path=args.output, db_path=args.db)
    if args.push:
        _git_push_status_file(args.output)
    print(json.dumps(snapshot.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
