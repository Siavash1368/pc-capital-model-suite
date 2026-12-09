"""Internal economic capital model: one-year Monte Carlo with a copula.

Loss definition. Every risk produces a one-year loss measured against its
expected value, so capital = tail measure of the total loss minus the mean.

  reserve      R_b x (X - 1), X lognormal with mean 1 (one-year development), by book
  premium      P_b x (LR - E[LR]), attritional loss ratio only, by book
  catastrophe  annual aggregate net loss from the synthetic event set, minus its mean
  spread       sum over ratings of MV x duration x spread change (non-government bonds)
  equity       MV x (1 - exp(sigma z - sigma^2/2)) on fund and strategic holdings
  rate         (bonds x asset duration - reserves x liability duration) x yield change
  credit       reinsurer defaults, one-factor threshold model, LGD on net recoverables
  operational  lognormal

No double counting: catastrophe losses are only in the event set (premium
volatility is attritional); bond credit losses are only in the spread risk;
reinsurer default is only in credit risk.

Dependence: Gaussian copula over the risk drivers (10 reserve books, 10
premium books and six single drivers). A Student-t copula with the same
correlation matrix is the tail-dependence sensitivity.

Allocation: Euler contributions to TVaR, E[L_k | L >= VaR] - E[L_k], which
sum exactly to the diversified capital.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import yaml
from scipy import stats

from ..engines import cat as cat_engine
from ..inputs import CONFIG, CompanyInputs
from ..io.manifest import RAW, ROOT

CATEGORIES = ["reserve", "premium", "catastrophe", "spread", "equity", "rate", "credit", "operational"]
SEGMENT_OF_BOOK = lambda b: ("Insurance & Services" if b.startswith("ins_") else  # noqa: E731
                             "Reinsurance" if b.startswith("re_") else "Corporate run-off")


def load_ec_assumptions() -> dict:
    with open(CONFIG / "assumptions_ec.yaml", encoding="utf-8") as f:
        tree = yaml.safe_load(f)

    def strip(node):
        if isinstance(node, dict) and "value" in node and "rationale" in node:
            return node["value"]
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items()}
        return node
    return strip(tree)


def _lognormal_mean_one(z: np.ndarray, cov: float) -> np.ndarray:
    s2 = np.log1p(cov ** 2)
    return np.exp(np.sqrt(s2) * z - s2 / 2)


def nearest_correlation(m: np.ndarray) -> tuple[np.ndarray, float]:
    """Clip negative eigenvalues and rescale to a unit diagonal. Returns the
    matrix and the largest absolute change made (0 if already valid)."""
    w, v = np.linalg.eigh(m)
    if w.min() >= 1e-10:
        return m, 0.0
    fixed = (v * np.clip(w, 1e-8, None)) @ v.T
    d = np.sqrt(np.diag(fixed))
    fixed = fixed / np.outer(d, d)
    return fixed, float(np.abs(fixed - m).max())


@dataclass
class Calibration:
    books: list[str]
    reserve_cov: dict[str, float]
    lr_sd: dict[str, float]
    expected_lr: float
    spread_sd: dict[int, float]
    equity_vol: float
    rate_sd: float
    pd: dict[int, float]
    lgd: float
    rho: float
    names: dict[int, int]
    op_mean: float
    op_cov: float
    corr: np.ndarray
    corr_adjustment: float
    dof: int
    n_paths: int
    seed: int
    sources: dict


def _rate_sd(a: dict) -> tuple[float, str]:
    p = RAW / "fred" / f"{a['market']['rate_sd_source']}.csv"
    if p.exists():
        d = pd.read_csv(p)
        d.columns = ["date", "y"]
        y = pd.to_numeric(d["y"], errors="coerce")
        s = pd.Series(y.to_numpy(), index=pd.to_datetime(d["date"])).dropna().resample("ME").last()
        return float(s.diff(12).std() / 100.0), f"FRED {a['market']['rate_sd_source']}, {len(s)} months"
    return float(a["market"]["rate_sd_fallback"]), "fallback value (FRED file not present)"


def calibrate(inp: CompanyInputs, bscr_params: dict | None = None) -> Calibration:
    from ..analysis.undercoverage import scaling_by_line
    from ..frameworks.base import load_params
    a = load_ec_assumptions()
    books = list(inp.reserve_by_book)
    proc = ROOT / "data" / "processed"
    res = pd.read_csv(proc / "reserve_risk_params.csv").set_index("line")
    prem = pd.read_csv(proc / "premium_risk_params.csv").set_index("line")
    scale = scaling_by_line()

    reserve_cov = dict(a["reserve_cov"]["assumed_cov_by_book"])
    for b, line in a["reserve_cov"]["proxy_line_by_book"].items():
        reserve_cov[b] = float(res.loc[line, "cov_one_year_mw"]) * scale[line]
    lr_sd = dict(a["premium_loss_ratio_sd"]["assumed_sd_by_book"])
    for b, line in a["premium_loss_ratio_sd"]["proxy_line_by_book"].items():
        lr_sd[b] = float(prem.loc[line, "sd_industry"])

    p = bscr_params or load_params("bscr")
    shocks = p["fixed_income_risk"]["credit_derivative_spread_shocks"]["value"]["spread_up_basis_points_by_bscr_rating"]
    div = a["market"]["spread_sd_from_bscr_shock_divisor"]
    spread_sd = {int(r): float(bp) / 10_000 / div for r, bp in shocks.items()}
    rate_sd, rate_src = _rate_sd(a)

    # driver correlation: 10 reserve books, 10 premium books, then six single drivers
    cat_corr = np.array(a["dependence"]["category_correlation"]["matrix"], dtype=float)
    labels = a["dependence"]["category_correlation"]["labels"]
    assert labels == CATEGORIES
    within = a["dependence"]["within_category_book_correlation"]
    casualty = set(a["dependence"]["casualty_books"])
    cats = ["reserve"] * len(books) + ["premium"] * len(books) + CATEGORIES[2:]
    bks = books + books + [None] * 6
    n = len(cats)
    corr = np.eye(n)
    for i in range(n):
        for j in range(i + 1, n):
            if cats[i] == cats[j]:
                same = bks[i] in casualty and bks[j] in casualty
                c = within["same_class"] if same else within["other"]
            else:
                c = cat_corr[CATEGORIES.index(cats[i]), CATEGORIES.index(cats[j])]
            corr[i, j] = corr[j, i] = c
    corr, adj = nearest_correlation(corr)
    nwp = sum(inp.premium_by_book.values())
    return Calibration(
        books=books, reserve_cov=reserve_cov, lr_sd=lr_sd, expected_lr=0.0, spread_sd=spread_sd,
        equity_vol=float(a["market"]["equity_vol"]), rate_sd=rate_sd,
        pd={int(k): float(v) for k, v in a["credit"]["pd_by_bscr_rating"].items()},
        lgd=float(a["credit"]["lgd"]), rho=float(a["credit"]["asset_correlation"]),
        names={int(k): int(v) for k, v in a["credit"]["names_per_rating"].items()},
        op_mean=float(a["operational"]["expected_loss_pct_of_nwp"]) * nwp, op_cov=float(a["operational"]["cov"]),
        corr=corr, corr_adjustment=adj, dof=int(a["dependence"]["t_copula_dof"]),
        n_paths=int(a["simulation"]["n_paths"]), seed=int(a["simulation"]["seed"]),
        sources={"rate_sd": rate_src})


def _cat_marginal(inp: CompanyInputs, n: int, seed: int) -> np.ndarray:
    """Sorted simulated annual aggregate net cat losses (with the other-zones load)."""
    if not inp.pml_net:
        return np.zeros(n)
    rate = float(inp.cat["event_rate_per_zone"])
    zones = [cat_engine.calibrate_zone(z, a, b, rate) for z, (a, b) in sorted(inp.pml_net.items())]
    agg = cat_engine.simulate(zones, n, seed)["agg:total"] * (1 + float(inp.cat["other_zones_load"]))
    return np.sort(agg)


def simulate(inp: CompanyInputs, cal: Calibration | None = None, n_paths: int | None = None,
             seed: int | None = None, copula: str = "gaussian") -> dict:
    """Simulate one-year losses. Returns the loss matrix by driver and labels."""
    cal = cal or calibrate(inp)
    n = int(n_paths or cal.n_paths)
    rng = np.random.default_rng(cal.seed if seed is None else seed)
    k = cal.corr.shape[0]
    z = rng.standard_normal((n, k)) @ np.linalg.cholesky(cal.corr).T
    if copula == "t":
        w = np.sqrt(rng.chisquare(cal.dof, n) / cal.dof)
        u = stats.t.cdf(z / w[:, None], cal.dof)
        z = stats.norm.ppf(np.clip(u, 1e-12, 1 - 1e-12))
    elif copula != "gaussian":
        raise ValueError("copula must be 'gaussian' or 't'")

    nb = len(cal.books)
    cols: dict[tuple[str, str], np.ndarray] = {}
    for i, b in enumerate(cal.books):
        cols[("reserve", b)] = inp.reserve_by_book[b] * (_lognormal_mean_one(z[:, i], cal.reserve_cov[b]) - 1)
    for i, b in enumerate(cal.books):
        cols[("premium", b)] = inp.premium_by_book.get(b, 0.0) * cal.lr_sd[b] * z[:, nb + i]
    j = 2 * nb
    sorted_cat = _cat_marginal(inp, n, cal.seed + 1)
    u_cat = stats.norm.cdf(z[:, j])
    cat_loss = sorted_cat[np.minimum((u_cat * n).astype(int), n - 1)]
    cols[("catastrophe", "all")] = cat_loss - sorted_cat.mean()

    spread_exposure = sum(mv * cal.spread_sd.get(int(r), cal.spread_sd[8]) for cls in inp.bonds.values()
                          for r, mv in cls.items() if int(r) != 0) * inp.asset_duration
    cols[("spread", "all")] = spread_exposure * z[:, j + 1]
    eq = sum(inp.equities.values())
    cols[("equity", "all")] = eq * (1 - _lognormal_mean_one(-z[:, j + 2], np.sqrt(np.expm1(cal.equity_vol ** 2))))
    gap = inp.total_bonds * inp.asset_duration - sum(inp.reserve_by_book.values()) * inp.liability_duration
    cols[("rate", "all")] = gap * cal.rate_sd * z[:, j + 3]

    # reinsurer defaults: systematic factor = the credit driver (high z = bad year)
    credit = np.zeros(n)
    expected_credit = 0.0
    for r, exposure in inp.reinsurance_net.items():
        r = int(r)
        pd_r = cal.pd.get(r, cal.pd[8])
        if exposure <= 0 or pd_r <= 0:
            continue
        m = cal.names.get(r, 3)
        cond = stats.norm.cdf((stats.norm.ppf(pd_r) + np.sqrt(cal.rho) * z[:, j + 4]) / np.sqrt(1 - cal.rho))
        defaults = rng.binomial(m, cond)
        credit += defaults * (exposure / m) * cal.lgd
        expected_credit += exposure * cal.lgd * pd_r
    cols[("credit", "all")] = credit - credit.mean()
    op = cal.op_mean * _lognormal_mean_one(z[:, j + 5], cal.op_cov)
    cols[("operational", "all")] = op - cal.op_mean

    keys = list(cols)
    return {"keys": keys, "losses": np.column_stack([cols[c] for c in keys]), "calibration": cal,
            "expected": {"catastrophe": float(sorted_cat.mean()), "credit": float(expected_credit),
                         "operational": float(cal.op_mean)}, "copula": copula, "n_paths": n}


def _tail(x: np.ndarray, level: float) -> tuple[float, float]:
    q = float(np.quantile(x, level))
    return q, float(x[x >= q].mean())


def measure(sim: dict, levels=(0.99, 0.995, 0.996)) -> dict:
    """Capital measures, stand-alone and diversified, and Euler allocation."""
    L, keys = sim["losses"], sim["keys"]
    total = L.sum(axis=1)
    mean = float(total.mean())
    out = {"mean_total": mean, "sd_total": float(total.std(ddof=1)), "levels": {}}
    for lv in levels:
        v, t = _tail(total, lv)
        out["levels"][lv] = {"var": v - mean, "tvar": t - mean}

    cat_of = np.array([k[0] for k in keys])
    by_cat = {c: L[:, cat_of == c].sum(axis=1) for c in CATEGORIES}
    rows = []
    for alloc_level in (0.99, 0.995):
        q = np.quantile(total, alloc_level)
        tail = total >= q
        for c in CATEGORIES:
            x = by_cat[c]
            v, t = _tail(x, alloc_level)
            rows.append({"level": alloc_level, "category": c,
                         "standalone_var": v - x.mean(), "standalone_tvar": t - x.mean(),
                         "euler_tvar": float(x[tail].mean() - x.mean())})
    cat_table = pd.DataFrame(rows)

    q = np.quantile(total, 0.99)
    tail = total >= q
    seg_rows = []
    for key, col in zip(keys, L.T):
        seg = SEGMENT_OF_BOOK(key[1]) if key[0] in ("reserve", "premium") else (
            "Reinsurance" if key[0] == "catastrophe" else "Investments, credit and operational")
        seg_rows.append({"category": key[0], "book": key[1], "segment": seg,
                         "euler_tvar_99": float(col[tail].mean() - col.mean())})
    by_driver = pd.DataFrame(seg_rows)
    out.update({"by_category": cat_table, "by_driver": by_driver,
                "by_segment": by_driver.groupby("segment", as_index=False)["euler_tvar_99"].sum()})
    for lv, name in ((0.99, "tvar"), (0.995, "var")):
        t = cat_table[cat_table["level"] == lv]
        standalone = float(t[f"standalone_{name}"].sum())
        diversified = out["levels"][lv][name]
        out[f"diversification_{name}_{lv}"] = {"standalone_sum": standalone, "diversified": diversified,
                                              "benefit": diversified - standalone,
                                              "benefit_pct": diversified / standalone - 1}
    return out


def convergence(inp: CompanyInputs, cal: Calibration | None = None, n_batches: int = 10,
                level: float = 0.995) -> dict:
    """Batch estimates of the capital measure: mean, standard error, range."""
    cal = cal or calibrate(inp)
    per = cal.n_paths // n_batches
    vals_var, vals_tvar = [], []
    for b in range(n_batches):
        total = simulate(inp, cal, n_paths=per, seed=cal.seed + 100 + b)["losses"].sum(axis=1)
        v, t = _tail(total, level)
        vals_var.append(v - total.mean())
        vals_tvar.append(t - total.mean())
    v, t = np.array(vals_var), np.array(vals_tvar)
    return {"level": level, "batches": n_batches, "paths_per_batch": per,
            "var_mean": float(v.mean()), "var_se_full_sample": float(v.std(ddof=1) / np.sqrt(n_batches)),
            "var_batch_cv": float(v.std(ddof=1) / v.mean()),
            "tvar_mean": float(t.mean()), "tvar_se_full_sample": float(t.std(ddof=1) / np.sqrt(n_batches)),
            "tvar_batch_cv": float(t.std(ddof=1) / t.mean())}


def run(inp: CompanyInputs) -> dict:
    """Full economic capital run: Gaussian base, t-copula sensitivity, convergence."""
    cal = calibrate(inp)
    base = measure(simulate(inp, cal))
    t_sens = measure(simulate(inp, cal, copula="t"))
    return {"calibration": cal, "gaussian": base, "t_copula": t_sens, "convergence": convergence(inp, cal)}
