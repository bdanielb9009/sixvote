from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import replace
from importlib import resources
from pathlib import Path

from .core import Verdict, check_settings, decide
from .models import CHOICE, Model, check, load_models
from .privacy import find_private
from .sources import load


def show(verdict: Verdict) -> str:
    lines = []
    for f in verdict.fields.values():
        if f.agreed:
            lines.append(
                f"  AGREED    {f.name}: {f.value}  "
                f"({len(f.votes[f.value])} of {verdict.asked}"
                f"{', after cross-review' if f.first_votes else ''})"
            )
            others = [f"{v} ({', '.join(m)})" for v, m in f.votes.items() if v != f.value]
            if others:
                lines.append(f"            disagreed: {'; '.join(others)}")
        elif f.judge:
            lines.append(f"  JUDGED    {f.name}: {f.value}  (models split, settled by {f.judge})")
            said = "; ".join(f"{v} ({', '.join(m)})" for v, m in f.votes.items())
            lines.append(f"            votes were: {said}")
        else:
            said = "; ".join(f"{v} ({', '.join(m)})" for v, m in f.votes.items()) or "no answers"
            lines.append(f"  NOT SURE  {f.name}: {said}")
        if f.no_answer:
            lines.append(f"            no answer from: {', '.join(f.no_answer)}")
    lines += [f"  WHY       {name}: {why}" for name, why in verdict.reasons.items()]
    lines += [f"  WARNING   {text}" for text in verdict.warnings]
    lines += [f"  PROBLEM   {name}: {why}" for name, why in verdict.errors.items()]
    lines.append(f"  Pass mark: {verdict.needed} of {verdict.asked} models")
    lines.append(
        "  Result:   "
        + (
            "agreed"
            if verdict.sure
            else "settled, but not everyone agreed"
            if verdict.answer
            else "not sure, so check it yourself"
        )
    )
    return "\n".join(lines)


def save_for_review(path: Path, question: str, verdict: Verdict) -> None:
    """Add the unsettled fields to a file, one JSON line each, for a person to check."""
    with path.open("a", encoding="utf-8") as file:
        for f in verdict.fields.values():
            if not f.settled:
                file.write(
                    json.dumps(
                        {
                            "question": question,
                            "field": f.name,
                            "votes": f.votes,
                            "no_answer": f.no_answer,
                        }
                    )
                    + "\n"
                )


def plan(
    voters: list[Model],
    judge: Model | None,
    args: argparse.Namespace,
    private: list[str],
    needed: int,
) -> str:
    lines = ["  Nothing was sent. This is the plan:"]
    for m in [*voters, *([judge] if judge else [])]:
        ready = not m.key_env or m.key_env in os.environ
        lines.append(
            f"  {'judge' if m is judge else 'voter'}  {m.name}: {m.model} at {m.base_url}"
            + (f", effort {m.effort}" if m.effort else "")
            + ("" if ready else f"  (set {m.key_env} first)")
        )
    most = len(voters) * (2 if args.cross_review else 1) + bool(judge)
    lines.append(f"  Pass mark: {needed} of {len(voters)} models")
    lines.append(f"  Questions sent: {most} at most, not counting retries")
    lines += [f"  WARNING   this looks like it holds {kind}" for kind in private]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # some Windows consoles can't print every letter
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="sixvote", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="run made-up examples, no keys needed")
    ask = commands.add_parser("ask", help="ask your own models")
    ask.add_argument("question")
    ask.add_argument("--fields", default="", help="comma separated, e.g. limit,start,end")
    ask.add_argument("--options", default="", help="choices to pick from, e.g. yes,no,wait")
    ask.add_argument("--models", default="models.json", help="your model list")
    ask.add_argument("--image", type=Path, help="a photo, if your models can see")
    ask.add_argument("--agree", type=int, default=66, help="pass mark in percent, default 66")
    ask.add_argument("--needed", type=int, help="or an exact number of models")
    ask.add_argument(
        "--cross-review",
        action="store_true",
        help="on a split, show models the other answers and vote again",
    )
    ask.add_argument("--strict", default="", help="fields where every model must agree")
    ask.add_argument(
        "--source",
        action="append",
        default=[],
        type=Path,
        help="a plain text file to answer from, can be repeated",
    )
    ask.add_argument(
        "--judge",
        action="store_true",
        help="let the judge in your list settle splits, needs --source",
    )
    ask.add_argument("--save-unsure", type=Path, help="save unsettled answers here for a person")
    ask.add_argument("--effort", help="how hard to think, e.g. low, medium or high")
    ask.add_argument("--dry-run", action="store_true", help="show the plan, send nothing")
    ask.add_argument(
        "--allow-private", action="store_true", help="send even if private details were spotted"
    )
    args = parser.parse_args(argv)

    if args.command == "demo":
        text = resources.files(__package__).joinpath("demo.json").read_text("utf-8")
        for case in json.loads(text):
            print(f"\n{case['question']}")
            verdict = decide(case["answers"], case["fields"], agree=case["agree"])
            verdict.reasons = {m: a["reason"] for m, a in case["answers"].items() if "reason" in a}
            print(show(verdict))
        print("\nThese answers are made up to show the rules. No AI was called.")
        return 0

    try:
        fields, strict, options = (
            [part.strip() for part in text.split(",") if part.strip()]
            for text in (args.fields, args.strict, args.options)
        )
        if not fields and not options:
            raise ValueError("Add --fields or --options, so there is something to vote on.")
        models = load_models(args.models)
        if args.effort:
            models = [replace(m, effort=m.effort or args.effort) for m in models]
        voters = [m for m in models if not m.judge]
        judge = next((m for m in models if m.judge), None) if args.judge else None
        if args.judge and not judge:
            raise ValueError(f'No judge in {args.models}. Add "judge": true to one model.')
        sources = load(args.source)
        if args.source and not sources:
            raise ValueError("The sources are empty.")
        if judge and not sources:
            raise ValueError("A judge needs sources to check. Add --source.")
        needed = check_settings(
            len(voters), [*fields, *([CHOICE] if options else [])], args.needed, strict, args.agree
        )
        private = find_private([args.question, *fields, *options, *sources])
        if args.dry_run:
            print(plan(voters, judge, args, private, needed))
            return 0
        if private and not args.allow_private:
            raise ValueError(
                f"Nothing was sent. This looks like it holds {', '.join(private)}. "
                "Take it out, or add --allow-private."
            )
        verdict = check(
            args.question,
            fields,
            voters,
            options=options,
            agree=args.agree,
            needed=args.needed,
            cross_review=args.cross_review,
            strict=strict,
            sources=sources,
            judge=judge,
            image=args.image,
        )
        print(show(verdict))  # first, so a bad file name can't lose the answers
        if args.save_unsure:
            save_for_review(args.save_unsure, args.question, verdict)
    except (OSError, ValueError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0 if verdict.answer else 2


if __name__ == "__main__":
    sys.exit(main())
