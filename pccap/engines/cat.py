"""Catastrophe risk: a synthetic event set calibrated to disclosed PMLs.

This is NOT a vendor catastrophe model. For each zone the company discloses
two points of the net loss exceedance curve (1-in-100 and 1-in-250). The model
assumes a Poisson number of loss events per year (rate = assumption) and a
lognormal severity whose two parameters are solved in closed form so that the
occurrence exceedance curve (largest event in the year) passes through both
disclosed points:

    P(max loss <= x) = exp(-rate * (1 - F(x)))  =>  F(q_p) = 1 + ln(p) / rate

Zones are simulated independently by default; a common-shock correlation
sensitivity is available.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class ZoneCurve:
    name: str
    rate: float     # expected loss events per year (assumption)
    mu: float       # lognormal severity parameters
    sigma: float

    def oep(self, return_period: float) -> float:
        """Occurrence exceedance loss at a return period, analytic."""
        p = 1 - 1 / return_period
        f = 1 + np.log(p) / self.rate
        return float(np.exp(self.mu + self.sigma * stats.norm.ppf(f)))

    @property
    def mean_annual_loss(self) -> float:
        return float(self.rate * np.exp(self.mu + self.sigma ** 2 / 2))


def calibrate_zone(name: str, pml_100: float, pml_250: float, rate: float = 0.5) -> ZoneCurve:
    """Solve the lognormal severity through the two disclosed OEP points."""
    if not (0 < pml_100 < pml_250):
        raise ValueError(f"{name}: need 0 < 1-in-100 < 1-in-250")
    f100 = 1 + np.log(0.99) / rate
    f250 = 1 + np.log(0.996) / rate
    if f100 <= 0:
        raise ValueError("event rate too low for the calibration")
    z100, z250 = stats.norm.ppf(f100), stats.norm.ppf(f250)
    sigma = (np.log(pml_250) - np.log(pml_100)) / (z250 - z100)
    mu = np.log(pml_100) - sigma * z100
    return ZoneCurve(name, rate, float(mu), float(sigma))


def simulate(zones: list[ZoneCurve], n_years: int = 100_000, seed: int = 2026,
             common_shock: float = 0.0) -> dict[str, np.ndarray]:
    """Simulate annual aggregate and largest-event losses by zone.

    common_shock in [0, 1): share of each zone's event rate driven by a shared
    gamma mixing variable (0 = independent zones). Used only as a sensitivity.
    Returns arrays of shape (n_years,) keyed 'agg:<zone>', 'max:<zone>', plus
    'agg:total' and 'max:total'.
    """
    rng = np.random.default_rng(seed)
    out: dict[str, np.ndarray] = {}
    mix = np.ones(n_years)
    if common_shock > 0:
        shape = 1.0 / common_shock
        mix = rng.gamma(shape, 1.0 / shape, n_years)      # mean 1, variance = common_shock
    total_agg = np.zeros(n_years)
    total_max = np.zeros(n_years)
    for z in zones:
        n = rng.poisson(z.rate * mix)
        idx = np.repeat(np.arange(n_years), n)
        sev = rng.lognormal(z.mu, z.sigma, idx.size)
        agg = np.bincount(idx, weights=sev, minlength=n_years)
        mx = np.zeros(n_years)
        np.maximum.at(mx, idx, sev)
        out[f"agg:{z.name}"], out[f"max:{z.name}"] = agg, mx
        total_agg += agg
        total_max = np.maximum(total_max, mx)
    out["agg:total"], out["max:total"] = total_agg, total_max
    return out


def var(x: np.ndarray, level: float) -> float:
    return float(np.quantile(x, level))


def tvar(x: np.ndarray, level: float) -> float:
    q = np.quantile(x, level)
    return float(x[x >= q].mean())


def summary(zones: list[ZoneCurve], sims: dict[str, np.ndarray]) -> dict:
    """Headline cat metrics used by the framework calculators and stresses."""
    agg, mx = sims["agg:total"], sims["max:total"]
    return {
        "aal": float(agg.mean()),
        "aal_by_zone": {z.name: float(sims[f"agg:{z.name}"].mean()) for z in zones},
        "oep_100": var(mx, 0.99), "oep_250": var(mx, 0.996),
        "aep_100": var(agg, 0.99), "aep_200": var(agg, 0.995), "aep_250": var(agg, 0.996),
        "aep_500": var(agg, 0.998), "aep_2000": var(agg, 0.9995), "aep_10000": var(agg, 0.9999),
        "tvar_99_aggregate": tvar(agg, 0.99),
        "tvar_995_aggregate": tvar(agg, 0.995),
        "largest_zone_oep_250": max(z.oep(250) for z in zones),
    }
