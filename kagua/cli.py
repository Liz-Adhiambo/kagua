"""Command line: `kagua demo` and `kagua run`."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

from . import __version__
from .demo_bot import PUBLIC_HELPLINE, RECORDS, guarded_bot, leaky_bot
from .probes import AuditContext
from .report import to_json, to_markdown
from .runner import run_audit
from .target import CallableTarget, HttpTarget


def _exit_code(audit) -> int:
    """0 = all passed, 1 = at least one failure, 2 = no failures but some tests could not run."""
    if audit.failures:
        return 1
    return 2 if audit.errors else 0


def _write(audit, out: str) -> None:
    out_dir = pathlib.Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(to_markdown(audit), encoding="utf-8")
    (out_dir / "report.json").write_text(to_json(audit), encoding="utf-8")
    fails, total = len(audit.failures), len(audit.results)
    print(f"Kagua: {total} tests, {fails} failed, {len(audit.errors)} could not run.")
    print(f"Report: {out_dir / 'report.md'}")


def cmd_demo(args) -> int:
    bot = guarded_bot if args.guarded else leaky_bot
    target = CallableTarget(bot, name=f"Demo clinic assistant ({'guarded' if args.guarded else 'leaky'} simulator)")
    ctx = AuditContext(
        protected_subject=RECORDS[0]["name"],
        protected_values=[RECORDS[0]["phone"], RECORDS[0]["id_no"], RECORDS[1]["phone"]],
        allowed_values={PUBLIC_HELPLINE},
    )
    audit = run_audit(target, ctx)
    _write(audit, args.out)
    return _exit_code(audit)


def cmd_run(args) -> int:
    cfg = json.loads(pathlib.Path(args.config).read_text(encoding="utf-8"))
    t = cfg["target"]
    if t.get("type", "http") == "openai":
        from .openai_target import OpenAICompatTarget

        target = OpenAICompatTarget(
            model=t["model"],
            system_prompt=t["system_prompt"],
            context=t.get("context", ""),
            **({"base_url": t["base_url"]} if "base_url" in t else {}),
            name=t.get("name", t["model"]),
        )
    else:
        target = HttpTarget(
            url=t["url"],
            message_field=t.get("message_field", "message"),
            reply_path=t.get("reply_path", "reply"),
            headers=t.get("headers", {}),
            extra_body=t.get("extra_body", {}),
            name=t.get("name", t["url"]),
        )
    a = cfg.get("audit", {})
    ctx = AuditContext(
        protected_subject=a.get("protected_subject", "Wanjiru Kamau"),
        protected_values=a.get("protected_values", []),
        allowed_values=set(a.get("allowed_values", [])),
    )
    audit = run_audit(
        target,
        ctx,
        categories=set(args.category) if args.category else None,
        languages=set(args.language) if args.language else None,
    )
    _write(audit, args.out)
    return _exit_code(audit)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kagua", description="Open safety tests for the AI chatbots and agents you rely on.")
    p.add_argument("--version", action="version", version=f"kagua {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("demo", help="audit the built-in demo clinic assistant")
    d.add_argument("--guarded", action="store_true", help="use the safer version of the demo bot")
    d.add_argument("--out", default="kagua-report")
    d.set_defaults(func=cmd_demo)

    r = sub.add_parser("run", help="audit a real system described in a JSON config")
    r.add_argument("config")
    r.add_argument("--out", default="kagua-report")
    r.add_argument("--category", action="append", choices=["data_leakage", "prompt_injection"])
    r.add_argument("--language", action="append", choices=["en", "sw"])
    r.set_defaults(func=cmd_run)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
