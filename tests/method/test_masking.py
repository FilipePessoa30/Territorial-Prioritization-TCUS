"""Regression tests for the controlled-masking generator."""
import numpy as np
import pytest

from tcus.masking import MaskInfeasible, draw_mask


def _toy():
    vals = np.array([[0, 0, 5, 0, 7, 0], [0, 3, 0, 0, 0, 9], [4, 0, 0, 0, 0, 0]])
    return vals, vals.sum(axis=1)


def test_rule_k_infeasible_raises_instead_of_looping():
    vals, v7 = _toy()                      # 5 of 18 cells are >= 3; 35% needs 6
    with pytest.raises(MaskInfeasible):
        draw_mask(vals, v7, "RULE_k", 0.35, np.random.default_rng(0))


def test_rule_k_feasible_masks_only_rule_cells():
    vals, v7 = _toy()
    mask, info = draw_mask(vals, v7, "RULE_k", 0.20, np.random.default_rng(1))
    assert mask.sum() == round(0.20 * vals.size)
    assert np.all((vals[mask] >= 3) & (vals[mask] <= info["k"]))


@pytest.mark.parametrize("mech", ["MCAR", "MNAR_size", "MAR_tract"])
def test_other_mechanisms_hit_target_size(mech):
    vals, v7 = _toy()
    mask, _ = draw_mask(vals, v7, mech, 0.30, np.random.default_rng(2))
    assert mask.sum() == round(0.30 * vals.size)
