"""Train, evaluate and register the dropout-risk models.

Usage:
  python -m scripts.train                      # both stages, activate the new versions
  python -m scripts.train --stage semester_1   # one stage
  python -m scripts.train --no-activate        # register without activating
Writes reports/model_report.md (human-readable) alongside the registry metadata.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from app.ml.dataset import file_sha256, load_raw, validate
from app.ml.registry import Registry
from app.ml.schema import FEATURE_LABELS, STAGES
from app.ml.training import train_stage

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "uci_dropout_697.csv"
REGISTRY = ROOT / "model_registry"
REPORT = ROOT / "reports" / "model_report.md"


def pct(x: float) -> str:
    return f"{x:.1%}"


def stage_section(meta: dict) -> list[str]:
    t = meta["thresholds"]
    med, high = meta["test"]["medium"], meta["test"]["high"]
    cm_m, cm_h = med["at_threshold"]["confusion_matrix"], high["at_threshold"]["confusion_matrix"]
    lines = [
        f"## Stage: `{meta['stage']}` — version `{meta['version']}`", "",
        f"Selected model: **{meta['model_type']}** (best CV PR-AUC, ties within "
        f"{meta['protocol']['tie_tolerance']} go to the more interpretable model).", "",
        "### Cross-validation on the training split (5-fold, mean ± sd)", "",
        "| Model | PR-AUC | ROC-AUC | Precision@0.5 | Recall@0.5 | F1@0.5 |", "|---|---|---|---|---|---|",
    ]
    for name, s in meta["cv"].items():
        mark = " ✔" if name == meta["model_type"] else ""
        lines.append(
            f"| {name}{mark} | {s['pr_auc']['mean']:.3f} ± {s['pr_auc']['std']:.3f} | "
            f"{s['roc_auc']['mean']:.3f} ± {s['roc_auc']['std']:.3f} | {s['precision@0.5']['mean']:.3f} | "
            f"{s['recall@0.5']['mean']:.3f} | {s['f1@0.5']['mean']:.3f} |")
    lines += [
        "", "### Held-out test set (20%, used once)", "",
        f"ROC-AUC **{med['roc_auc']:.3f}**, PR-AUC **{med['pr_auc']:.3f}**, Brier {med['brier']:.3f}, "
        f"base dropout rate {pct(med['base_rate'])}.", "",
        "| Cut-off | Threshold | Precision | Recall | F1 | Accuracy | Flagged | TP | FP | FN | TN |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, rep, cm in (("Medium or above", med, cm_m), ("High", high, cm_h)):
        a = rep["at_threshold"]
        lines.append(f"| {label} | {a['threshold']:.3f} | {a['precision']:.3f} | {a['recall']:.3f} | "
                     f"{a['f1']:.3f} | {a['accuracy']:.3f} | {pct(a['flagged_share'])} | "
                     f"{cm['tp']} | {cm['fp']} | {cm['fn']} | {cm['tn']} |")
    a = meta["test"]["at_0.5"]
    lines.append(f"| (reference) 0.5 | 0.500 | {a['precision']:.3f} | {a['recall']:.3f} | {a['f1']:.3f} | "
                 f"{a['accuracy']:.3f} | {pct(a['flagged_share'])} | {a['confusion_matrix']['tp']} | "
                 f"{a['confusion_matrix']['fp']} | {a['confusion_matrix']['fn']} | {a['confusion_matrix']['tn']} |")
    lines += [
        "", f"Thresholds were set on out-of-fold training predictions: High = lowest cut-off with "
        f"precision ≥ 0.85; Medium = highest cut-off with recall ≥ 0.90. Current values: "
        f"medium {t['medium']:.3f}, high {t['high']:.3f}. They are configurable in the app and re-validated "
        "against these test predictions.", "",
        "### Global feature importance (mean |SHAP|, test set)", "",
        "| Feature | Mean abs SHAP |", "|---|---|",
        *[f"| {f['label']} | {f['mean_abs_shap']:.4f} |" for f in meta["feature_importance"][:12]], "",
        f"SHAP units: {meta['explanation_units']}.", "",
        "### Subgroup check at the Medium cut-off (test set; attributes not used as inputs)", "",
        "| Attribute | Group | n | Dropout rate | Recall | Precision | False-positive rate |",
        "|---|---|---|---|---|---|---|",
    ]
    for attr in ("gender", "age_band", "scholarship"):
        for r in meta["fairness"][attr]:
            lines.append(f"| {attr} | {r['group']} | {r['n']} | {pct(r['dropout_rate'])} | {r['recall']:.3f} | "
                         f"{r['precision']:.3f} | {r['false_positive_rate']:.3f} |")
    ab = meta.get("ablation_financial")
    if ab:
        lines += ["", "### Ablation: fee/debt status removed (CV)", "",
                  f"PR-AUC {ab['cv_pr_auc_with']:.3f} → {ab['cv_pr_auc_without']:.3f}; "
                  f"ROC-AUC {ab['cv_roc_auc_with']:.3f} → {ab['cv_roc_auc_without']:.3f}."]
    ep = meta["enrolled_population"]
    lines += ["", f"Applied to the {ep['n']} still-enrolled students (no known outcome): "
              f"{pct(ep['share_medium_or_above'])} Medium or above, {pct(ep['share_high'])} High.", ""]
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=list(STAGES), action="append")
    ap.add_argument("--no-activate", action="store_true")
    args = ap.parse_args()

    raw = load_raw(DATA)
    val = validate(raw)
    if not val.ok:
        raise SystemExit(f"Dataset validation failed: {val}")
    sha = file_sha256(DATA)
    registry = Registry(REGISTRY)
    sections = []
    for stage in args.stage or list(STAGES):
        bundle, meta = train_stage(raw, stage, sha)
        version = registry.new_version_id(stage)
        meta["version"] = version
        registry.save(version, bundle, meta)
        if not args.no_activate:
            registry.activate(version)
        print(f"  registered {version}{'' if args.no_activate else ' (active)'}")
        sections += stage_section(meta)

    header = [
        "# Model evaluation report", "",
        "Dataset: UCI 697 (Realinho et al., 2021, CC BY 4.0), "
        f"SHA-256 `{sha[:16]}…`. Task: Dropout (1) vs Graduate (0); 'Enrolled' rows excluded from training.", "",
        "**These scores estimate risk from historical patterns at one institution. They are not "
        "predictions of what an individual will do and must only be used to prioritise human outreach.**", "",
        "Inputs per stage:", "",
        *[f"- `{s}`: " + ", ".join(FEATURE_LABELS[f] for f in spec["numeric"] + spec["binary"] + spec["categorical"])
          for s, spec in STAGES.items()], "",
        "## Known limitations (read before using scores)", "",
        "- **Single institution, 2008-2019.** Patterns are from one Portuguese polytechnic and may not "
        "transfer. Retrain on local data before operational use.",
        "- **No temporal validation.** The dataset has no intake year, so the test split is random, "
        "not past-vs-future. Real-world performance is likely lower than reported.",
        "- **Population shift.** Models learn Dropout vs Graduate. Currently-enrolled students include "
        "slow-progress cases the model has never seen labelled, and many of them score High (see each stage).",
        "- **Enrolment-stage model is weak and age-skewed.** At the Medium cut-off it flags most mature "
        "students who go on to graduate (see subgroup table). Prefer the semester-1 model once first-semester "
        "results exist; the app labels which stage produced each score.",
        "- **Fee/debt status timing is undocumented** in the source data and may partly reflect dropout "
        "rather than precede it (ablation below quantifies its contribution).",
        "- **Threshold rule revised once.** The High-band rule was first precision >= 0.80; it was raised "
        "to 0.85 after the first run produced a High band almost as wide as Medium for the semester-1 model. "
        "This change was made after viewing test results.", "",
    ]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(header + sections), encoding="utf-8")
    print(f"report -> {REPORT.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
