import numpy as np
import pytest

from pccap.engines import aggregation as A


def test_hand_calculated_two_risk_example():
    # sqrt(3^2 + 4^2 + 2*0.5*3*4) = sqrt(37)
    assert A.aggregate([3.0, 4.0], [[1, 0.5], [0.5, 1]]) == pytest.approx(np.sqrt(37))
    assert A.aggregate([3.0, 4.0], np.eye(2)) == pytest.approx(5.0)
    assert A.aggregate([3.0, 4.0], np.ones((2, 2))) == pytest.approx(7.0)


def test_three_risk_example_with_bscr_table_a_values():
    # market 100, credit 50, P&C 200 with 0.25 / 0.125 / 0.50
    m = [[1, 0.25, 0.125], [0.25, 1, 0.5], [0.125, 0.5, 1]]
    expected = np.sqrt(100**2 + 50**2 + 200**2 + 2 * (0.25 * 100 * 50 + 0.125 * 100 * 200 + 0.5 * 50 * 200))
    assert A.aggregate([100, 50, 200], m) == pytest.approx(expected)


def test_diversified_total_is_bounded():
    rng = np.random.default_rng(0)
    m = np.array([[1, 0.25, 0.125], [0.25, 1, 0.5], [0.125, 0.5, 1]])
    for _ in range(50):
        c = rng.uniform(0, 100, 3)
        total = A.aggregate(c, m)
        assert c.max() - 1e-9 <= total <= c.sum() + 1e-9
        assert A.diversification(c, total) <= 1e-9


def test_euler_allocation_sums_to_total():
    c = [100.0, 50.0, 200.0]
    m = [[1, 0.25, 0.125], [0.25, 1, 0.5], [0.125, 0.5, 1]]
    alloc = A.euler_allocation(c, m)
    assert alloc.sum() == pytest.approx(A.aggregate(c, m))
    assert (alloc > 0).all()


def test_labelled_aggregation_and_validation():
    labels = ["a", "b"]
    assert A.aggregate_labelled({"b": 4.0, "a": 3.0}, labels, np.eye(2)) == pytest.approx(5.0)
    assert A.aggregate_labelled({"a": 3.0}, labels, np.eye(2)) == pytest.approx(3.0)
    with pytest.raises(KeyError):
        A.aggregate_labelled({"c": 1.0}, labels, np.eye(2))
    with pytest.raises(ValueError):
        A.check_correlation([[1, 0.5], [0.4, 1]])
    with pytest.raises(ValueError):
        A.check_correlation([[1, 2], [2, 1]])
    with pytest.raises(ValueError):
        A.check_correlation([[2, 0], [0, 1]])
