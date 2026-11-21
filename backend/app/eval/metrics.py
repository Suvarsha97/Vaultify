"""Small, dependency-free evaluation metrics (so every number is easy to explain)."""

from collections import Counter


def accuracy(expected: list, predicted: list) -> float:
    """Share of rows where the prediction equals the expected label."""
    if not expected:
        return 0.0
    return sum(e == p for e, p in zip(expected, predicted, strict=True)) / len(expected)


def per_label(expected: list, predicted: list) -> dict[str, dict[str, float]]:
    """Precision, recall, F1 and support for every label that appears in either list."""
    pairs = list(zip(expected, predicted, strict=True))
    results = {}
    for label in sorted(set(expected) | set(predicted)):
        true_pos = sum(e == label and p == label for e, p in pairs)
        predicted_count = sum(p == label for _, p in pairs)
        support = sum(e == label for e, _ in pairs)
        precision = true_pos / predicted_count if predicted_count else 0.0
        recall = true_pos / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        results[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": support,
        }
    return results


def macro_f1(expected: list, predicted: list) -> float:
    """Average F1 over the labels that really occur in the gold set (each label counts equally)."""
    scores = per_label(expected, predicted)
    labels = [label for label, s in scores.items() if s["support"] > 0]
    return sum(scores[label]["f1"] for label in labels) / len(labels) if labels else 0.0


def recall_for(expected: list, predicted: list, label) -> float | None:
    """Of the rows whose true label is `label`, the share predicted as `label`."""
    hits = [p == label for e, p in zip(expected, predicted, strict=True) if e == label]
    return sum(hits) / len(hits) if hits else None


def top_confusions(expected: list, predicted: list, n: int = 5) -> list[tuple[str, str, int]]:
    """The most common (expected, predicted) mistakes."""
    mistakes = Counter((e, p) for e, p in zip(expected, predicted, strict=True) if e != p)
    return [(e, p, count) for (e, p), count in mistakes.most_common(n)]


def percentile(values: list[float], fraction: float) -> float | None:
    """Linear-interpolated percentile, the same method as PostgreSQL's percentile_cont."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
