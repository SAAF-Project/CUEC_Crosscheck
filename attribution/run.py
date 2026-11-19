"""Run prompt attribution on the CUEC Crosscheck system prompt.

Uses the engine from a SAAF-Project checkout that has ``tools/scripts/prompt_attribution``
(pull request #157). The engine is standard library only; this repo does not copy it.

    python attribution/run.py --engine ../SAAF-Project/tools/scripts --show-segments
    python attribution/run.py --engine ../SAAF-Project/tools/scripts                  # dry run, no key
    python attribution/run.py --engine ../SAAF-Project/tools/scripts --live --repeats 3

A live run sends the synthetic documents in attribution/cuec_adapter.py to the Anthropic API with
your own key (ANTHROPIC_API_KEY, --api-key-file or a hidden prompt), and nothing else.
Leave-one-out on this prompt is 10 prompt variants x 2 cases x --repeats calls (60 at 3 repeats).
Results are for human review: they describe this prompt, model and synthetic cases only.
"""

import argparse
import importlib
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"


def _git_value(start: Path, kind: str) -> str:
    """The checkout's commit or origin URL, read from .git files (no git command is run)."""
    for repo in [start, *start.parents]:
        git = repo / ".git"
        if not git.is_dir():
            continue
        try:
            if kind == "remote":
                section = None
                for line in (git / "config").read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith("["):
                        section = line
                    elif section == '[remote "origin"]' and line.startswith("url"):
                        return line.split("=", 1)[1].strip()
                return "none"
            head = (git / "HEAD").read_text(encoding="utf-8").strip()
            if not head.startswith("ref: "):
                return head
            ref = head[5:]
            if (git / ref).is_file():
                return (git / ref).read_text(encoding="utf-8").strip()
            for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                if line.endswith(" " + ref):
                    return line.split(" ", 1)[0]
        except OSError:
            pass
        return "unknown"
    return "unknown"


def load_engine(engine_dir: Path):
    """Import the engine from ``engine_dir`` (the folder that holds ``prompt_attribution/``)."""
    package = engine_dir / "prompt_attribution"
    for name in ("__init__.py", "segments.py", "shapley.py", "experiment.py", "evidence.py", "cli.py"):
        path = package / name
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError(f"{path} is missing or a symlink: point --engine at SAAF-Project/tools/scripts")
    # Load the package from its exact folder. Putting engine_dir on sys.path instead would let any
    # file there named like a standard module (secrets.py, json.py) replace it for this process.
    package = package.resolve()
    loaded = sys.modules.get("prompt_attribution")
    if loaded is not None and Path(getattr(loaded, "__file__", "")).resolve().parent != package:
        raise ImportError(f"another prompt_attribution is already loaded from {loaded.__file__}")
    if loaded is None:
        spec = importlib.util.spec_from_file_location(
            "prompt_attribution", package / "__init__.py", submodule_search_locations=[str(package)])
        module = importlib.util.module_from_spec(spec)
        sys.modules["prompt_attribution"] = module
        spec.loader.exec_module(module)
    names = ("segments", "shapley", "experiment", "evidence", "cli")
    return {n: importlib.import_module(f"prompt_attribution.{n}") for n in names}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--engine", type=Path, required=True, help="path to SAAF-Project/tools/scripts")
    parser.add_argument("--show-segments", action="store_true", help="print the segments and stop")
    parser.add_argument("--live", action="store_true", help="call the model with your own key")
    parser.add_argument("--model", default=None, help="model id (default: the agent's MODEL)")
    parser.add_argument("--method", choices=("loo", "permutation", "exact"), default="loo")
    parser.add_argument("--repeats", type=int, default=3, help="runs per case per prompt variant")
    parser.add_argument("--permutations", type=int, default=10)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4, help="model calls in parallel")
    parser.add_argument("--max-calls", type=int, default=100,
                        help="live runs refuse to start, and stop, beyond this many model calls (default 100)")
    parser.add_argument("--api-key-file", type=Path, default=None,
                        help="file holding your key (bare, or ANTHROPIC_API_KEY=...); keep it outside the repo")
    parser.add_argument("--ask-key", action="store_true", help="ask for your key with hidden input")
    parser.add_argument("--out", type=Path, default=None, help="output folder (default: attribution/runs/<time>)")
    args = parser.parse_args(argv)

    engine = load_engine(args.engine)
    import cuec_adapter as adapter  # after the engine, so both import cleanly

    segs = adapter.segments(engine["segments"].split_prompt)
    players = engine["segments"].players(segs)
    if args.show_segments:
        for s in segs:
            print(f"{'fixed ' if s.fixed else 'player'} | {s.name}")
        return 0

    cases = adapter.cases(engine["experiment"].Case)
    per_variant = len(cases) * args.repeats
    planned = per_variant * engine["cli"].planned_coalitions(args.method, len(players), args.permutations)
    print(f"Planned: up to {planned} model calls ({args.method}, {len(players)} segments, {per_variant} per variant).")
    if args.live and planned > args.max_calls:
        print(f"Refused: more than --max-calls {args.max_calls}. Lower --repeats, use --method loo, "
              f"or raise --max-calls deliberately.")
        return 2

    model = args.model or adapter.agent.MODEL
    if args.live:
        runner_mod = importlib.import_module("prompt_attribution.runner")
        try:
            key = runner_mod.resolve_api_key(args.api_key_file, ask=args.ask_key or sys.stdin.isatty())
            # The agent's own settings: its max_tokens, no extended thinking.
            runner = runner_mod.AnthropicRunner(model, max_tokens=adapter.agent.MAX_TOKENS, thinking=None, api_key=key)
        except (RuntimeError, OSError) as exc:
            print(f"Not started: {exc}.")
            return 2
    else:
        runner, model = adapter.SyntheticModel(), "synthetic-dry-run"

    # SAAF_AUDIT_KEY keys the evidence chain (HMAC-SHA256), so only its holder can rebuild it.
    evidence = engine["evidence"]
    if not hasattr(evidence, "key_from_env"):
        print("Not started: this engine has no keyed evidence chain; update the SAAF-Project checkout (#157).")
        return 2
    try:
        evidence_key = evidence.key_from_env()
    except ValueError as exc:
        print(f"Not started: {exc}.")
        return 2
    if evidence_key is None:
        print(f"Note: {evidence.KEY_ENV} is not set, so the evidence chain is unkeyed; pin its final hash.")
    out = args.out or RUNS / f"cuec-{args.method}-{datetime.now():%Y%m%d-%H%M%S}"
    out.mkdir(parents=True, exist_ok=False)
    log = evidence.EvidenceLog(out / "evidence.jsonl", key=evidence_key)
    commit = _git_value(adapter.ROOT, "commit")
    log.append({"event": "run_start", "agent": "CUEC_Crosscheck", "commit": commit,
                "remote": _git_value(adapter.ROOT, "remote"),
                "engine_commit": _git_value(args.engine.resolve(), "commit"),
                "engine_remote": _git_value(args.engine.resolve(), "remote"),
                "system_prompt_sha256": engine["segments"].prompt_hash(adapter.system_prompt()),
                "model": model, "method": args.method, "repeats": args.repeats, "players": players,
                "planned_calls": planned, "dry_run": not args.live})
    exp_mod, shapley = engine["experiment"], engine["shapley"]
    experiment = exp_mod.Experiment(segs, runner, cases, adapter.score, args.repeats, log, model, commit,
                                    workers=args.workers, max_calls=args.max_calls if args.live else None)
    game = shapley.Game(players, experiment)

    stderr = None
    try:
        if args.method == "loo":
            attribution = shapley.leave_one_out(game)
        elif args.method == "permutation":
            attribution, stderr = shapley.permutation(game, args.permutations, seed=args.seed)
        else:
            attribution = shapley.exact(game)
    except (exp_mod.BudgetExceeded, exp_mod.RunAborted) as exc:
        last = log.append({"event": "run_aborted", "reason": str(exc), "model_calls": experiment.calls})
        print(f"Stopped: {exc}. Evidence so far: {out / 'evidence.jsonl'} (final hash {last['record_hash']}).")
        return 2
    gap = shapley.efficiency_gap(game, attribution)
    last = log.append({"event": "run_end", "coalitions": game.evaluations, "model_calls": experiment.calls,
                       "attribution": attribution, "efficiency_gap": gap})

    title = f"Live run, model {model}" if args.live else \
        "DRY RUN with a synthetic stand-in model: plumbing check, not a result"
    if experiment.failed_calls:
        failed = sum(experiment.failed_calls.values())
        title = (f"**INCOMPLETE: {failed} of {experiment.calls} model calls failed**. Failed calls count as 0, "
                 f"so any share that involves those variants is not a result; see evidence.jsonl. {title}")
    report = (f"# Prompt attribution: CUEC Crosscheck\n\n{title}.\n\n"
              f"- Method: {args.method}\n- Cases: clean and planted synthetic documents, {args.repeats} run(s) each\n"
              f"- Prompt variants evaluated: {game.evaluations}; model calls: {experiment.calls}\n"
              f"- Agent commit: `{commit}`\n\n"
              f"Each cell is the segment's share of the pass rate of that criterion on that case "
              f"(criteria: AUDIT-CRITERIA.md).\n\n{engine['cli']._table(game, attribution, stderr)}\n\n"
              f"Efficiency gap: {', '.join(f'{k} {v:+.2f}' for k, v in gap.items())}.\n\n"
              f"Final evidence hash: `{last['record_hash']}` ({engine['cli'].chain_note(log.chain)}).\n\n"
              f"These shares are for human review. They describe this prompt, model and synthetic cases "
              f"only, and are not an audit conclusion.\n")
    (out / "report.md").write_text(report, encoding="utf-8")
    (out / "attribution.json").write_text(json.dumps(
        {"method": args.method, "model": model, "attribution": attribution, "stderr": stderr}, indent=2),
        encoding="utf-8")
    print(report)
    ok, line, reason = evidence.verify(out / "evidence.jsonl", key=evidence_key)
    print(f"evidence: {out / 'evidence.jsonl'}  chain {'intact' if ok else f'BROKEN at line {line}'} ({reason})")
    return 0 if ok and not experiment.failed_calls else 1


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    sys.exit(main())
