"""Command line: demo, check, report, policy, items, lexicon, rules."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hcahps_lab import __version__
from hcahps_lab.analysis import Analysis, analyze
from hcahps_lab.demo import write_demo
from hcahps_lab.html_report import to_html
from hcahps_lab.items import ITEMS_TOML, ItemsError, load_items
from hcahps_lab.lexicon import LEXICON_TOML, LexiconError, load_lexicon
from hcahps_lab.loader import InputError, load
from hcahps_lab.policy import POLICY_TOML, PolicyError, load_policy
from hcahps_lab.reports import issues_csv, to_json, to_text
from hcahps_lab.rules import RULES


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="hcahps-lab", description=__doc__)
    p.add_argument("--version", action="version", version=f"hcahps-lab {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("returns", help="a returns CSV file")
        sp.add_argument("--sent", help="optional sent-count CSV (columns unit, sent)")
        sp.add_argument("--policy", help="policy TOML (default: the built-in example policy)")
        sp.add_argument("--items", help="item map TOML (default: the built-in example map)")
        sp.add_argument("--lexicon", help="comment lexicon TOML (default: the built-in one)")
        sp.add_argument("-o", "--output", help="write to this file instead of stdout")

    d = sub.add_parser("demo", help="write the synthetic inputs and every output")
    d.add_argument("folder")
    d.add_argument("--inputs-only", action="store_true")
    c = sub.add_parser("check", help="list findings as CSV, exit 1 if any error")
    common(c)
    c.add_argument("--rule", help="only this rule, such as HC004")
    r = sub.add_parser("report", help="the full report")
    common(r)
    r.add_argument("--format", choices=["text", "json", "html"], default="text")
    for name, hlp in (("policy", "print the built-in example policy"),
                      ("items", "print the built-in item and composite map"),
                      ("lexicon", "print the built-in comment lexicon")):
        sp = sub.add_parser(name, help=hlp)
        sp.add_argument("-o", "--output")
    sub.add_parser("rules", help="list the data-quality rules")
    return p


def _emit(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _analysis(args: argparse.Namespace) -> Analysis:
    policy, schema, lex = load_policy(args.policy), load_items(args.items), load_lexicon(
        args.lexicon)
    return analyze(load(args.returns, schema, policy, args.sent), schema, policy, lex)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "demo":
            files = write_demo(args.folder, args.inputs_only)
            print(f"wrote {len(files)} files under {args.folder}")
            return 0
        text = {"policy": POLICY_TOML, "items": ITEMS_TOML, "lexicon": LEXICON_TOML}.get(args.cmd)
        if text is not None:
            _emit(text, args.output)
            return 0
        if args.cmd == "rules":
            for r in RULES.values():
                print(f"{r.id}  {r.severity:<8} {r.title}")
            return 0
        if args.cmd == "check" and args.rule and args.rule.upper() not in RULES:
            print(f"error: unknown rule {args.rule}", file=sys.stderr)
            return 2
        an = _analysis(args)
        if args.cmd == "check":
            if args.rule:
                an.issues[:] = [i for i in an.issues if i.rule == args.rule.upper()]
            _emit(issues_csv(an), args.output)
            return 1 if any(i.severity == "error" for i in an.issues) else 0
        fmt = args.format
        _emit(to_html(an) if fmt == "html" else to_json(an) if fmt == "json" else to_text(an),
              args.output)
        return 0
    except (InputError, PolicyError, ItemsError, LexiconError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
