import argparse
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from guidde_creative_analyzer.config import (
    AppConfig,
    DEFAULT_COMPETITORS,
    MetaConfig,
    RunInput,
    validation_messages,
)
from guidde_creative_analyzer.retrieval import MetaRetrievalError, fetch_meta_ads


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
        help="retrieve and normalize Meta ads; requires META_ACCESS_TOKEN",
    )
    _add_retrieval_inputs(retrieve)
    return parser


def _add_retrieval_inputs(parser: argparse.ArgumentParser) -> None:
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
    )


def validate_config(args: argparse.Namespace) -> int:
    try:
        run_input = _run_input(args)
        config = AppConfig()
    except ValidationError as error:
        print(f"Configuration invalid: {validation_messages(error)}", file=sys.stderr)
        return 2

    competitor_names = ", ".join(item.value for item in run_input.competitors)
    lookback = run_input.lookback_days or "unbounded"
    tracing = "enabled" if config.langsmith_tracing else "disabled"
    print("Configuration valid; no provider calls were made.")
    print(f"competitors: {competitor_names}")
    print(f"country: {run_input.country}")
    print(f"max_ads_per_competitor: {run_input.max_ads_per_competitor}")
    print(f"lookback_days: {lookback}")
    print(f"text_model: {config.openai_text_model}")
    print(f"langsmith_tracing: {tracing}")
    return 0


def retrieve_ads(args: argparse.Namespace) -> int:
    try:
        run_input = _run_input(args)
        config = MetaConfig()
    except ValidationError as error:
        print(f"Configuration invalid: {validation_messages(error)}", file=sys.stderr)
        return 2

    try:
        result = fetch_meta_ads(
            run_input,
            config.meta_access_token.get_secret_value(),
        )
    except MetaRetrievalError as error:
        print(f"Retrieval failed: {error}", file=sys.stderr)
        return 1

    print(result.model_dump_json(indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "validate-config":
        return validate_config(args)
    if args.command == "retrieve-ads":
        return retrieve_ads(args)

    parser.error(f"unsupported command: {args.command}")
    return 2
