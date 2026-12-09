from collections.abc import Callable


def choose_step(steps: list[int], max_cells: int, count: Callable[[int], int]) -> int | None:
    """smallest block step whose aggregated cell count fits max_cells."""
    for step in steps:
        if count(step) <= max_cells:
            return step
    return None
