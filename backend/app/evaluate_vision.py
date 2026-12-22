"""Evaluate locally labeled civic photos using the installed image model."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from app.vision import PROMPTS, classify_image


def evaluate(manifest: Path) -> dict:
    matrix = Counter()
    with manifest.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            expected = row["category"]
            if expected not in PROMPTS:
                raise ValueError(f"Unsupported label: {expected}")
            path = manifest.parent / row["image"]
            prediction = classify_image(path.read_bytes())
            predicted = prediction["category"] or "abstained"
            matrix[(expected, predicted)] += 1
    total = sum(matrix.values())
    if not total:
        raise ValueError("The evaluation manifest is empty.")
    labeled = sum(count for (_, predicted), count in matrix.items() if predicted != "abstained")
    correct = sum(count for (expected, predicted), count in matrix.items()
                  if expected == predicted or (expected == "Other" and predicted == "abstained"))
    per_category = {}
    for name in PROMPTS:
        if name == "Other":
            continue
        true_positive = matrix[(name, name)]
        expected_total = sum(count for (expected, _), count in matrix.items() if expected == name)
        predicted_total = sum(count for (_, prediction), count in matrix.items() if prediction == name)
        per_category[name] = {
            "samples": expected_total,
            "precision": true_positive / predicted_total if predicted_total else None,
            "recall": true_positive / expected_total if expected_total else None,
        }
    return {
        "samples": total,
        "correct_or_other_abstained": correct,
        "accuracy_with_other_abstention": correct / total,
        "coverage": labeled / total,
        "categories": per_category,
        "confusion_counts": [{"expected": expected, "predicted": prediction, "count": count}
                             for (expected, prediction), count in sorted(matrix.items()) if count],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="CSV with image and category columns")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.manifest), indent=2))
