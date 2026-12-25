"""Run python src/train_model.py after preprocessing the UCI incident log."""
from pathlib import Path
import json
import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix,
                             precision_score, recall_score, f1_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
MODELS = ROOT / "models"
CUTOFF = pd.Timestamp("2016-05-01")  # Last high-volume month starts here.
FEATURES = ["priority", "impact", "urgency", "category", "subcategory",
            "contact_type", "assignment_group", "location"]
THRESHOLD = 0.5


def prepare():
    cols = FEATURES + ["number", "sys_updated_at", "sys_mod_count", "closed_at",
                       "incident_state", "made_sla", "opened_at"]
    events = pd.read_csv(DATA / "incident_events.csv", usecols=cols, low_memory=False)
    for col in ["sys_updated_at", "closed_at", "opened_at"]:
        events[col] = pd.to_datetime(events[col], format="ISO8601", errors="raise")
        if events[col].isna().any():
            raise ValueError(f"Missing {col}")
    if events.made_sla.dtype != bool:
        raise ValueError("Expected True/False values in made_sla")
    events = events.sort_values(["number", "sys_updated_at", "sys_mod_count"])
    # Keep entire rows. GroupBy.first() could fill gaps from future updates.
    first = events.drop_duplicates("number").set_index("number")
    last = events.drop_duplicates("number", keep="last").set_index("number")
    if not last.incident_state.eq("Closed").all():
        raise ValueError("Review non-closed tickets before using final outcomes.")
    # Predict at first observed triage, which can be later than opened_at.
    eligible = (first.incident_state.isin(["New", "Active"]) & first.made_sla
                & first.sys_mod_count.eq(0) & first.sys_updated_at.ge(first.opened_at))
    first = first.loc[eligible].copy()
    last = last.loc[first.index]
    # Working label only: final made_sla=False is treated as a breach.
    y = (~last.made_sla).astype(int)
    X = first[FEATURES].fillna("Unknown")
    # At the cutoff, labels for still-open tickets would be unavailable.
    train = (first.sys_updated_at < CUTOFF) & (last.closed_at < CUTOFF) & (last.sys_updated_at < CUTOFF)
    test = first.sys_updated_at >= CUTOFF
    if not all(y[mask].nunique() == 2 for mask in [train, test]):
        raise ValueError("Both outcomes must occur in each split. Check dates.")
    print(f"Total tickets {len(last.index) + (~eligible).sum()} | Eligible {len(first)} | "
          f"Train {train.sum()} | Test {test.sum()} | Awaiting outcome at cutoff {(~(train | test)).sum()}")
    return X, y, train, test, first.sys_updated_at


def evaluate(y, scores):
    predicted = (scores >= THRESHOLD).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel().tolist()
    return dict(roc_auc=float(roc_auc_score(y, scores)),
                average_precision=float(average_precision_score(y, scores)),
                precision=float(precision_score(y, predicted, zero_division=0)),
                recall=float(recall_score(y, predicted, zero_division=0)),
                f1=float(f1_score(y, predicted, zero_division=0)),
                true_negative=tn, false_positive=fp, false_negative=fn, true_positive=tp)


def main():
    X, y, train, test, observed = prepare()
    MODELS.mkdir(exist_ok=True)
    metrics = dict(cutoff=str(CUTOFF.date()), threshold=THRESHOLD,
                   train_rows=int(train.sum()), test_rows=int(test.sum()),
                   test_breach_fraction=float(y[test].mean()))
    report = pd.DataFrame({"first_observed_at": observed[test], "initial_priority": X.loc[test, "priority"],
                           "actual_breach": y[test]})
    for name, cols in [("priority_only", ["priority"]), ("full", FEATURES)]:
        model = make_pipeline(OneHotEncoder(handle_unknown="ignore"),
                              LogisticRegression(max_iter=1500, solver="liblinear", random_state=42))
        model.fit(X.loc[train, cols], y[train])
        scores = model.predict_proba(X.loc[test, cols])[:, 1]
        metrics[name] = evaluate(y[test], scores)
        report[name + "_risk"] = scores
        joblib.dump(model, MODELS / (name + ".joblib"))
    report["predicted_breach"] = (report.full_risk >= THRESHOLD).astype(int)
    report.to_csv(DATA / "sla_predictions.csv", index_label="number")
    summary = json.dumps(metrics, indent=2)
    (MODELS / "metrics.json").write_text(summary, encoding="utf-8")
    print(summary)
    print("Power BI: relate incidents[number] to sla_predictions[number]. Use predictions only for test metrics.")


if __name__ == "__main__":
    main()
