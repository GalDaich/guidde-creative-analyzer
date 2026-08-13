import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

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


def _print_progress(node: str, status: str) -> None:
    step, label = PROGRESS_STEPS.get(
        node,
        ("?", node.replace("_", " ").capitalize()),
    )
    symbol = {"started": "→", "completed": "✓", "failed": "✗"}[status]
    suffix = "..." if status == "started" else ""
    print(f"{symbol} [{step}/5] {label}{suffix}", file=sys.stderr, flush=True)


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
        analyst=lambda candidate, ranked: analyze_winner_with_openai(
            candidate,
            ranked,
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
    try:
        with langsmith_tracing_context(config):
            result = run_workflow(run_input, dependencies, progress=_print_progress)
    except Exception as error:
        print(f"Workflow failed: {error}", file=sys.stderr)
        return 1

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
