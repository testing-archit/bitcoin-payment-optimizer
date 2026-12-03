"""Scenario-local normalization for comparable objective scores."""


def min_max_normalize(values: list[float]) -> list[float]:
    """Scale a metric to [0, 1], returning zero when candidates are indistinguishable."""
    if not values:
        return []
    minimum, maximum = min(values), max(values)
    if maximum == minimum:
        return [0.0] * len(values)
    return [(value - minimum) / (maximum - minimum) for value in values]
