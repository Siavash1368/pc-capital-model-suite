"""Loader for the CAS Loss Reserving Database (NAIC Schedule P).

Two releases are loaded: accident years 1988-1997 and 1998-2007. Each has
10 development lags and includes the lower triangle, which is used only for
back-testing. Amounts are in USD thousands, net of reinsurance.

Header names differ between the two releases, so each file's header is
asserted against the expected list before use.

Data note (checked on the files, see tests): the incurred column includes
bulk + IBNR reserves, so reported (case-incurred) loss = incurred - bulk.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .manifest import RAW, ROOT
from .sources import CAS_LINES

N = 10  # accident years and development lags per release
RELEASES = {"1988-97": (1988, 1997), "1998-07": (1998, 2007)}
STD_COLS = ["grcode", "grname", "ay", "dev_year", "lag", "incurred", "paid", "bulk",
            "ep_direct", "ep_ceded", "ep_net", "single", "posted_reserve"]
LINE_NAMES = {
    "ppauto": "Private passenger auto", "wkcomp": "Workers' compensation",
    "comauto": "Commercial auto", "medmal": "Medical malpractice (claims made)",
    "prodliab": "Products liability (occurrence)", "othliab": "Other liability (occurrence)",
}


def expected_header(line: str, release: str) -> list[str]:
    base = ["GRCODE", "GRNAME", "AccidentYear", "DevelopmentYear", "DevelopmentLag"]
    if release == "1998-07":
        return base + ["IncurredLosses", "CumPaidLoss", "BulkLoss", "EarnedPremDIR",
                       "EarnedPremCeded", "EarnedPremNet", "Single", "PostedReserves2007"]
    sfx = CAS_LINES[line][0]
    if line == "othliab":  # the 1988-97 other-liability file uses a lower-case suffix
        sfx = sfx.lower()
    return base + [f"{s}_{sfx}" for s in ("IncurLoss", "CumPaidLoss", "BulkLoss", "EarnedPremDIR",
                                         "EarnedPremCeded", "EarnedPremNet")] + ["Single", f"PostedReserve97_{sfx}"]


def raw_path(line: str, release: str) -> Path:
    tag = "1998_2007" if release == "1998-07" else "1988_1997"
    return RAW / "cas" / f"{line}_pos_{tag}.csv"


def load_line(line: str, release: str, path: Path | None = None) -> pd.DataFrame:
    """Load one line and release with standard column names; asserts the header."""
    df = pd.read_csv(path or raw_path(line, release))
    header = [c.strip() for c in df.columns]
    if header != expected_header(line, release):
        raise ValueError(f"Unexpected header for {line} {release}: {header}")
    df.columns = STD_COLS
    df["grname"] = df["grname"].astype(str).str.strip()
    df["line"], df["release"] = line, release
    if df.duplicated(["grcode", "ay", "lag"]).any():
        raise ValueError(f"Duplicate (company, AY, lag) rows in {line} {release}")
    return df


def clean(df: pd.DataFrame, single_only: bool = True) -> tuple[pd.DataFrame, dict]:
    """Apply the documented filters; return kept rows and a count of drops by rule."""
    stats = {"companies_in_file": df["grcode"].nunique()}
    if single_only:
        df = df[df["single"] == 1]
    stats["after_single_filter"] = df["grcode"].nunique()
    g = df.groupby("grcode")
    complete = g.size() == N * N
    ep_ok = g["ep_net"].min() > 0
    last_cal = df["ay"].min() + N - 1
    upper = df[df["dev_year"] <= last_cal]
    diag = df[df["dev_year"] == last_cal]
    # usable for chain-ladder: no negative cumulative paid in the upper triangle
    # and a positive latest-diagonal paid amount for every accident year
    paid_ok = (upper.groupby("grcode")["paid"].min() >= 0) & (diag.groupby("grcode")["paid"].min() > 0)
    keep = complete & ep_ok & paid_ok.reindex(complete.index, fill_value=False)
    stats["dropped_incomplete_square"] = int((~complete).sum())
    stats["dropped_nonpositive_net_premium"] = int((complete & ~ep_ok).sum())
    stats["dropped_unusable_paid_triangle"] = int((complete & ep_ok & ~keep).sum())
    stats["kept"] = int(keep.sum())
    return df[df["grcode"].isin(keep[keep].index)].copy(), stats


def square(df_company: pd.DataFrame, col: str = "paid") -> np.ndarray:
    """Full 10x10 array (rows = accident years, columns = lags) for one company."""
    return (df_company.pivot(index="ay", columns="lag", values=col)
            .sort_index().sort_index(axis=1).to_numpy(dtype=float))


def upper(sq: np.ndarray) -> np.ndarray:
    """Mask the lower triangle (cells unknown at the valuation date) with NaN."""
    n = sq.shape[0]
    out = sq.astype(float).copy()
    i, j = np.indices(out.shape)
    out[i + j > n - 1] = np.nan
    return out


def company_squares(df: pd.DataFrame, col: str = "paid") -> dict[int, np.ndarray]:
    return {int(code): square(g, col) for code, g in df.groupby("grcode")}


def industry_square(df: pd.DataFrame, col: str = "paid") -> np.ndarray:
    agg = df.groupby(["ay", "lag"], as_index=False)[col].sum()
    return square(agg, col)


def build_processed(single_only: bool = True) -> pd.DataFrame:
    """Load and clean all lines and releases; write parquet and the filter log."""
    frames, log = [], []
    for line in CAS_LINES:
        for release in RELEASES:
            kept, stats = clean(load_line(line, release), single_only)
            frames.append(kept)
            log.append({"line": line, "release": release, **stats})
    out = pd.concat(frames, ignore_index=True)
    proc = ROOT / "data" / "processed"
    proc.mkdir(parents=True, exist_ok=True)
    out.to_parquet(proc / "cas_triangles.parquet", index=False)
    pd.DataFrame(log).to_csv(proc / "cas_filter_log.csv", index=False)
    return out


def load_processed() -> pd.DataFrame:
    p = ROOT / "data" / "processed" / "cas_triangles.parquet"
    return pd.read_parquet(p) if p.exists() else build_processed()
