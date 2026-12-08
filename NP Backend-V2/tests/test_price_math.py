"""The statistics behind trusted prices (no API involved)."""
import numpy as np
from app.services.trust_score import robust_inlier_mask, weighted_median, compute_trusted_price


def test_mad_removes_fakes_that_hide_from_mean_and_sd():
    # The worked example: 4 honest prices + 3 fakes. Mean +/- 2 SD keeps all
    # three fakes; MAD removes exactly the fakes.
    prices = np.array([1300, 1320, 1340, 1350, 3000, 3000, 3000], dtype=float)
    mean, sd = prices.mean(), prices.std()
    assert ((prices >= mean - 2 * sd) & (prices <= mean + 2 * sd)).all()  # old method keeps everything
    kept = prices[robust_inlier_mask(prices)]
    assert kept.tolist() == [1300, 1320, 1340, 1350]


def test_mad_handles_mostly_identical_prices():
    assert robust_inlier_mask([1000] * 5).all()
    assert robust_inlier_mask([1000, 1000, 1000, 1000, 1500]).tolist() == [True, True, True, True, False]


def test_close_honest_prices_are_not_thrown_out():
    # Regression: three near-identical prices made MAD ~1 and dropped an honest N1,310
    assert robust_inlier_mask([1300, 1301, 1302, 1310]).all()
    # ...but a price far from the middle is still removed
    assert robust_inlier_mask([1300, 1301, 1302, 1310, 1800]).tolist() == [True, True, True, True, False]


def test_mad_keeps_everything_for_tiny_samples():
    assert robust_inlier_mask([100, 5000]).all()


def test_weighted_median():
    v = np.array([100.0, 200.0, 300.0])
    assert weighted_median(v, np.array([1.0, 1.0, 1.0])) == 200
    # a heavily trusted vote pulls the median towards it
    assert weighted_median(v, np.array([0.2, 0.2, 1.0])) == 300


def test_compute_trusted_price_needs_three():
    assert compute_trusted_price([1000, 1100]) is None
    assert compute_trusted_price([1000, 1100, 1050]) == 1050
