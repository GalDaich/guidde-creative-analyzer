import argparse
import sys
from collections.abc import Sequence
from itertools import cycle
from pathlib import Path
from threading import Event, Thread
from typing import TextIO

from pydantic import ValidationError

from guidde_creative_analyzer.config import (
    AppConfig,
    DEFAULT_COMPETITORS,
    RetrievalConfig,
    RetrievalProvider,
    RunInput,
    resolve_retrieval_provider,
    validation_messages,
)
from guidde_creative_analyzer.creative import (
    analyze_winner_with_openai,
    render_storyboard_image_with_openai,
)
from guidde_creative_analyzer.observability import langsmith_tracing_context
from guidde_creative_analyzer.ranking import annotate_candidates_with_openai
from guidde_creative_analyzer.retrieval import AdRetrievalError, fetch_ads
from guidde_creative_analyzer.workflow import WorkflowDependencies, run_workflow

PROGRESS_STEPS = {
    "validate_input": (1, "Validate input"),
    "fetch_ads": (2, "Fetch and normalize ads"),
    "annotate_and_rank": (3, "Annotate and rank candidates"),
    "analyze_winner": (4, "Analyze winner and plan creative"),
    "render_and_write": (5, "Render five storyboard images and write artifacts"),
}
SPINNER_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


class CliProgress:
    """Render graph progress with a spinner only for interactive terminals."""

    def __init__(self, stream: TextIO | None = None, interval: float = 0.1) -> None:
        self.stream = stream if stream is not None else sys.stderr
        self.interval = interval
        self._interactive = self.stream.isatty()
        self._stop = Event()
        self._thread: Thread | None = None
        self._active: tuple[int | str, str] | None = None

    def __call__(self, node: str, status: str) -> None:
        step, label = PROGRESS_STEPS.get(
            node,
            ("?", node.replace("_", " ").capitalize()),
        )
        if status == "started":
            self._start(step, label)
            return
        self._finish("✓" if status == "completed" else "✗")

    def fail_active(self) -> None:
        if self._active is not None:
            self._finish("✗")

    def close(self) -> None:
        self._stop_spinner()

    def _start(self, step: int | str, label: str) -> None:
        self._stop_spinner()
        self._active = (step, label)
        if not self._interactive:
            print(f"→ [{step}/5] {label}...", file=self.stream, flush=True)
            return

        self._stop.clear()
        self._write_frame(SPINNER_FRAMES[0], step, label)
        self._thread = Thread(
            target=self._spin,
            args=(step, label),
            daemon=True,
        )
        self._thread.start()

    def _spin(self, step: int | str, label: str) -> None:
        for frame in cycle(SPINNER_FRAMES[1:]):
            if self._stop.wait(self.interval):
                return
            self._write_frame(frame, step, label)

    def _finish(self, symbol: str) -> None:
        active = self._active
        self._stop_spinner()
        if active is None:
            return
        step, label = active
        prefix = "\r" if self._interactive else ""
        print(f"{prefix}{symbol} [{step}/5] {label}", file=self.stream, flush=True)
        self._active = None

    def _stop_spinner(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    def _write_frame(self, frame: str, step: int | str, label: str) -> None:
        self.stream.write(f"\r{frame} [{step}/5] {label}...")
        self.stream.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="guidde-creative-analyzer",
        description=(
            "Rank public competitor ads with an observed-success proxy and create "
            "a Guidde creative storyboard."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser(
        "validate-config",
        help="validate local inputs and environment without provider calls",
    )
    _add_retrieval_inputs(validate)

    retrieve = subparsers.add_parser(
        "retrieve-ads",
        help="retrieve and normalize Meta ads with the selected provider",
    )
    _add_retrieval_inputs(retrieve)

    run = subparsers.add_parser(
        "run",
        help="run the fixed workflow and write one local artifact directory",
    )
    _add_retrieval_inputs(run)
    return parser


def _add_retrieval_inputs(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--provider",
        type=_provider_argument,
        default=RetrievalProvider.FIRECRAWL,
        metavar="{firecrawl,meta_ad_library}",
        help="retrieval provider (default: firecrawl)",
    )
    parser.add_argument(
        "--competitor",
        dest="competitors",
        action="append",
        metavar="NAME",
        help="competitor name; repeat for multiple (default: all supported competitors)",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        help="optional positive number of days used to bound eligible ads",
    )


def _run_input(args: argparse.Namespace) -> RunInput:
    return RunInput(
        competitors=args.competitors or DEFAULT_COMPETITORS,
        lookback_days=args.lookback_days,
        provider=args.provider,
    )


def _provider_argument(value: str) -> RetrievalProvider:
    try:
        return resolve_retrieval_provider(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _configuration_error(error: ValidationError | ValueError) -> str:
    return validation_messages(error) if isinstance(error, ValidationError) else str(error)


def validate_config(args: argparse.Namespace) -> int:
    try:
        run_input = _run_input(args)
        config = AppConfig()
        config.credential_for(run_input.provider)
    except (ValidationError, ValueError) as error:
        print(f"Configuration invalid: {_configuration_error(error)}", file=sys.stderr)
        return 2

    competitor_names = ", ".join(item.value for item in run_input.competitors)
    lookback = run_input.lookback_days or "unbounded"
    tracing = "enabled" if config.langsmith_tracing else "disabled"
    print("Configuration valid; no provider calls were made.")
    print(f"competitors: {competitor_names}")
    print(f"country: {run_input.country}")
    print(f"max_ads_per_competitor: {run_input.max_ads_per_competitor}")
    print(f"lookback_days: {lookback}")
    print(f"provider: {run_input.provider.value}")
    print(f"text_model: {config.openai_text_model}")
    print(f"langsmith_tracing: {tracing}")
    if config.langsmith_tracing:
        print(f"langsmith_endpoint: {config.langsmith_endpoint}")
    return 0


def retrieve_ads(args: argparse.Namespace) -> int:
    try:
        run_input = _run_input(args)
        config = RetrievalConfig()
        provider_credential = config.credential_for(run_input.provider)
    except (ValidationError, ValueError) as error:
        print(f"Configuration invalid: {_configuration_error(error)}", file=sys.stderr)
        return 2

    try:
        result = fetch_ads(
            run_input,
            provider_credential,
        )
    except AdRetrievalError as error:
        print(f"Retrieval failed: {error}", file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


def run(args: argparse.Namespace) -> int:
    try:
        run_input = _run_input(args)
        config = AppConfig()
        provider_credential = config.credential_for(run_input.provider)
    except (ValidationError, ValueError) as error:
        print(f"Configuration invalid: {_configuration_error(error)}", file=sys.stderr)
        return 2

    openai_api_key = config.openai_api_key.get_secret_value()
    dependencies = WorkflowDependencies(
        fetcher=lambda value: fetch_ads(value, provider_credential),
        annotator=lambda candidates: annotate_candidates_with_openai(
            candidates,
            text_model=config.openai_text_model,
            api_key=openai_api_key,
        ),
        analyst=lambda candidate, ranked, visual_evidence: analyze_winner_with_openai(
            candidate,
            ranked,
            visual_evidence,
            text_model=config.openai_text_model,
            api_key=openai_api_key,
        ),
        image_renderer=lambda shot: render_storyboard_image_with_openai(
            shot,
            api_key=openai_api_key,
        ),
        artifacts_root=Path("artifacts"),
        text_model=config.openai_text_model,
    )
    progress = CliProgress()
    try:
        with langsmith_tracing_context(config):
            result = run_workflow(run_input, dependencies, progress=progress)
    except Exception as error:
        progress.fail_active()
        print(f"Workflow failed: {error}", file=sys.stderr)
        return 1
    finally:
        progress.close()

    print(f"Artifacts written: {result['artifact_directory']}")
    print(
        "Storyboard images: "
        + ("complete (5/5)" if result["storyboard_complete"] else "incomplete")
    )
    return 0 if result["storyboard_complete"] else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate-config":
        return validate_config(args)
    if args.command == "retrieve-ads":
        return retrieve_ads(args)
    if args.command == "run":
        return run(args)

    parser.error(f"unsupported command: {args.command}")
    return 2
