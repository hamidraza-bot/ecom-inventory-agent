"""Compare agent flags with ground-truth labels. Prints ONLY measured numbers."""
import json
from pathlib import Path

from .bootstrap import ensure_demo_ready, raw_dir
from .pipeline import ROOT, compute_status, load_mart


def evaluate(db_path=None, labels_path=None) -> dict:
    labels_file = Path(labels_path) if labels_path else raw_dir() / "labels.json"
    labels = {x["asin"]: x for x in json.loads(labels_file.read_text(encoding="utf-8"))}
    status = compute_status(load_mart(db_path))
    tp = fp = fn = tn = 0
    wrong = []
    for s in status:
        lab = labels[s["asin"]]
        if lab["should_flag"] and s["flagged"]:
            tp += 1
        elif lab["should_flag"]:
            fn += 1
            wrong.append((s["asin"], lab["scenario"], s["risk"]))
        elif s["flagged"]:
            fp += 1
            wrong.append((s["asin"], lab["scenario"], s["risk"]))
        else:
            tn += 1
    injected = tp + fn
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / injected if injected else 0.0
    return dict(injected_stockouts=injected, detected=tp, false_positives=fp,
                false_negatives=fn, true_negatives=tn,
                precision=round(prec, 3), recall=round(rec, 3), misclassified=wrong)


def main():
    ensure_demo_ready()
    res = evaluate()
    print(f"Detected {res['detected']}/{res['injected_stockouts']} injected stockout cases | "
          f"FP={res['false_positives']} FN={res['false_negatives']} TN={res['true_negatives']} | "
          f"precision={res['precision']:.3f} recall={res['recall']:.3f}")
    for w in res["misclassified"]:
        print("  misclassified:", w)
    (ROOT / "docs").mkdir(exist_ok=True)
    saved = {k: v for k, v in res.items() if k != "misclassified"}
    (ROOT / "docs/results.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return res


if __name__ == "__main__":
    main()
