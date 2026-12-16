import pytest

from imposter.core.rules import is_valid_timer_seconds, max_imposters, recommended_imposters

TABLE = {
    3: (1, 1),
    4: (1, 1),
    5: (2, 1),
    6: (2, 1),
    7: (3, 1),
    8: (3, 2),
    9: (4, 2),
    10: (4, 2),
    12: (5, 2),
    15: (7, 3),
    20: (9, 3),
}


@pytest.mark.parametrize(("players", "expected"), sorted(TABLE.items()))
def test_spec_table_13_2(players: int, expected: tuple[int, int]) -> None:
    assert (max_imposters(players), recommended_imposters(players)) == expected


def test_strict_minority_for_all_sizes() -> None:
    for n in range(3, 21):
        k = max_imposters(n)
        assert k < n - k
        assert k + 1 >= n - (k + 1)  # one more would not be a strict minority
        assert recommended_imposters(n) <= k


def test_degenerate_sizes() -> None:
    assert max_imposters(0) == 0 and max_imposters(2) == 0


@pytest.mark.parametrize(
    ("seconds", "ok"), [(30, True), (180, True), (900, True), (0, False), (45, False), (930, False)]
)
def test_timer_steps(seconds: int, ok: bool) -> None:
    assert is_valid_timer_seconds(seconds) is ok
