"""Command-line interface: demo, run, eval, status, and human PO decisions.

Examples:
    python -m inventory_agent demo            # data + warehouse + eval + run
    python -m inventory_agent run --notifier file
    python -m inventory_agent list-pos
    python -m inventory_agent approve 3 --by "Hamid Raza"
"""
import argparse
import json
import sys

from .alerts import make_notifier
from .approval import POStore
from .bootstrap import ensure_demo_ready
from .config import Config
from .pipeline import compute_status, default_store_path, load_mart, run, write_reports


def _store(args) -> POStore:
    return POStore(args.store or str(default_store_path()))


def _cmd_demo(args) -> int:
    ensure_demo_ready(force_data=args.force_data, force_build=True, prefer_dbt=args.dbt)
    from .evaluate import main as eval_main
    eval_main()
    return _cmd_run(args)


def _cmd_run(args) -> int:
    ensure_demo_ready(prefer_dbt=args.dbt)
    result = run(store=_store(args), notifier=make_notifier(args.notifier),
                 cfg=Config.from_env())
    paths = write_reports(result, args.out)
    report = result["report"]
    print(json.dumps({k: report[k] for k in (
        "products", "flagged", "alerts_sent", "risk_counts", "proposals_created",
        "proposals_reused", "total_suggested_units", "estimated_po_cost",
        "gap_revenue_at_risk")}, indent=1))
    print("Reports:", ", ".join(paths.values()))
    return 0


def _cmd_eval(args) -> int:
    ensure_demo_ready(prefer_dbt=args.dbt)
    from .evaluate import main as eval_main
    eval_main()
    return 0


def _cmd_status(args) -> int:
    ensure_demo_ready()
    status = compute_status(load_mart(), Config.from_env())
    status.sort(key=lambda s: (-s["urgency_score"], s["asin"]))
    print(f"{'RANK':<5}{'ASIN':<12}{'RISK':<10}{'COVER':>8}{'LEAD':>6}{'QTY':>8}  TITLE")
    for s in status[:args.limit]:
        cover = "inf" if s["days_of_cover"] == float("inf") else (
            "-" if s["days_of_cover"] is None else f"{s['days_of_cover']:.1f}d")
        print(f"{s['priority_rank']:<5}{s['asin']:<12}{s['risk']:<10}{cover:>8}"
              f"{s['lead_time_days']:>5}d{s['suggested_qty']:>8,}  {s.get('title') or ''}")
    return 0


def _cmd_list_pos(args) -> int:
    pos = _store(args).list_pos(status=args.status)
    if not pos:
        print("No purchase-order proposals yet. Run `python -m inventory_agent run` first.")
        return 0
    for po in pos:
        cost = f" ${po['estimated_cost']:,.2f}" if po.get("estimated_cost") is not None else ""
        decided = f" by {po['decided_by']}" if po.get("decided_by") else ""
        print(f"#{po['id']:<4} {po['status']:<9} {po['asin']} qty={po['qty']:,} "
              f"risk={po['risk']}{cost} supplier={po.get('supplier') or '-'}{decided}")
    return 0


def _cmd_decide(args) -> int:
    store = _store(args)
    if args.command == "approve":
        store.approve(args.po_id, args.by, args.note or "")
    elif args.command == "reject":
        store.reject(args.po_id, args.by, args.note or "")
    else:
        store.log(args.po_id)
    po = store.get(args.po_id)
    print(f"PO #{po['id']} ({po['asin']}) is now {po['status']}"
          + (f" — decided by {po['decided_by']}" if po.get("decided_by") else ""))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inventory-agent",
                                     description="Inventory Intelligence Agent")
    parser.add_argument("--store", help="SQLite PO/alert store path "
                        "(default: reports/inventory_agent.db)")
    sub = parser.add_subparsers(dest="command")

    demo = sub.add_parser("demo", help="generate data, build warehouse, evaluate, run")
    demo.add_argument("--dbt", action="store_true", help="build warehouse with dbt")
    demo.add_argument("--force-data", action="store_true", help="regenerate synthetic data")
    demo.add_argument("--notifier", default=None, help="console|file|telegram")
    demo.add_argument("--out", default=None, help="report output directory")
    demo.set_defaults(func=_cmd_demo)

    run_cmd = sub.add_parser("run", help="one agent pass: propose POs + alerts + reports")
    run_cmd.add_argument("--dbt", action="store_true", help="rebuild warehouse with dbt first")
    run_cmd.add_argument("--notifier", default=None, help="console|file|telegram")
    run_cmd.add_argument("--out", default=None, help="report output directory")
    run_cmd.set_defaults(func=_cmd_run)

    eval_cmd = sub.add_parser("eval", help="score flags against ground-truth labels")
    eval_cmd.add_argument("--dbt", action="store_true", help="rebuild warehouse with dbt first")
    eval_cmd.set_defaults(func=_cmd_eval)

    status = sub.add_parser("status", help="ranked inventory risk table")
    status.add_argument("--limit", type=int, default=30)
    status.set_defaults(func=_cmd_status)

    list_pos = sub.add_parser("list-pos", help="list purchase-order proposals")
    list_pos.add_argument("--status", default=None,
                          choices=["proposed", "approved", "rejected", "logged"])
    list_pos.set_defaults(func=_cmd_list_pos)

    for name, help_text in (("approve", "approve a proposal (named human required)"),
                            ("reject", "reject a proposal (named human required)"),
                            ("log", "mark a decided proposal as logged")):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("po_id", type=int)
        if name != "log":
            cmd.add_argument("--by", required=True, help="name of the human deciding")
            cmd.add_argument("--note", default="", help="decision note for the audit log")
        cmd.set_defaults(func=_cmd_decide)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return args.func(args)
    except (KeyError, ValueError, FileNotFoundError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
