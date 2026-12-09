"""Build one set of model inputs from disclosures and stated assumptions.

`config/reference_company.yaml` holds disclosed figures (each with document and
page). `config/assumptions.yaml` holds everything that is not disclosed. This
module combines them into a CompanyInputs object that every framework reads.
Amounts are USD millions.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"

BOOKS = {  # book key -> (segment key, line key) in reference_company.yaml
    "ins_accident_health": ("insurance_and_services", "accident_and_health"),
    "ins_casualty": ("insurance_and_services", "casualty"),
    "ins_other_specialties": ("insurance_and_services", "other_specialties"),
    "ins_property_other": ("insurance_and_services", "property_other"),
    "ins_property_catastrophe": ("insurance_and_services", "property_catastrophe"),
    "re_casualty": ("reinsurance", "casualty"),
    "re_other_specialties": ("reinsurance", "other_specialties"),
    "re_property_other": ("reinsurance", "property_other"),
    "re_property_catastrophe": ("reinsurance", "property_catastrophe"),
    "corporate_runoff": ("corporate_runoff", None),
}
ZONES = ["southeast_us_windstorm", "west_coast_us_earthquake", "northeast_us_windstorm",
         "uk_and_europe_windstorm"]


@lru_cache(maxsize=None)
def load_yaml(name: str) -> dict:
    with open(CONFIG / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def val(node):
    """Value of a {value, source, status} leaf."""
    return node["value"]


def assumption(*path):
    node = load_yaml("assumptions.yaml")
    for p in path:
        node = node[p]
    return node["value"]


@dataclass
class CompanyInputs:
    year: str
    available_capital: float                 # disclosed available statutory economic capital
    disclosed_ecr: float
    disclosed_ratio: float
    disclosed_msm: float
    premium_by_book: dict[str, float]        # net written premium
    reserve_by_book: dict[str, float]        # EBS best-estimate net loss provision
    line_mapping: dict[str, dict[str, float]]
    bonds: dict[str, dict[int, float]]       # BSCR class -> BSCR rating -> market value
    cash: float
    cash_rating: int
    cash_largest_share: float
    equities: dict[str, float]               # BSCR equity class -> market value
    asset_duration: float
    liability_duration: float
    reinsurance_net: dict[int, float]        # BSCR rating -> recoverable net of collateral
    largest_reinsurer_share: float
    receivables_due: float
    receivables_deferred: float
    pml_net: dict[str, tuple[float, float]]  # zone -> (1-in-100, 1-in-250), net pre-tax
    pml_gross: dict[str, tuple[float, float]]
    cat: dict = field(default_factory=dict)  # assumptions for the cat module
    non_usd_liabilities: float = 0.0
    prior_ecr_over_liabilities: float = 0.0
    operational_pct: float = 0.05
    tax_rate: float = 0.15
    man_made_cat: float = 0.0
    concentration: float = 0.0
    gaap: dict = field(default_factory=dict)  # headline GAAP figures for reports

    # ---- derived views ---------------------------------------------------
    def by_statutory_line(self, by_book: dict[str, float]) -> dict[str, float]:
        out: dict[str, float] = {}
        for book, amount in by_book.items():
            for line, w in self.line_mapping[book].items():
                out[line] = out.get(line, 0.0) + amount * w
        return out

    @property
    def premium_by_line(self) -> dict[str, float]:
        return self.by_statutory_line(self.premium_by_book)

    @property
    def reserve_by_line(self) -> dict[str, float]:
        return self.by_statutory_line(self.reserve_by_book)

    @property
    def total_bonds(self) -> float:
        return sum(sum(r.values()) for r in self.bonds.values())

    def copy(self) -> "CompanyInputs":
        return copy.deepcopy(self)


def _bond_buckets(inv: dict) -> dict[str, dict[int, float]]:
    """Cross-allocate disclosed rating totals to asset classes (see assumptions.yaml)."""
    afs, trd = inv["debt_securities_afs"], inv["debt_securities_trading"]

    def cls(key):
        return val(afs[key]) + (val(trd[key]) if key in trd else 0.0)

    ra, rt = inv["debt_securities_by_rating_afs"], inv["debt_securities_by_rating_trading"]
    rating = {k: val(ra[k]) + val(rt[k]) for k in ["AAA", "AA", "A", "BBB"]}
    other = val(ra["other_below_bbb_or_unrated"]) + val(rt["other_below_bbb_or_unrated"])
    sp = inv["structured_products"]
    us_gov = cls("us_government_and_agency")
    non_us_gov = cls("non_us_government_and_agency")
    agency_rmbs = val(sp["agency_rmbs"]["investment_grade"])
    agency_cmbs = val(sp["agency_cmbs"]["investment_grade"])
    nonag_rmbs_ig = val(sp["non_agency_rmbs"]["investment_grade"])
    nonag_cmbs_ig = val(sp["non_agency_cmbs"]["investment_grade"])
    abs_ig = (val(sp["asset_backed_ex_clo"]["investment_grade"])
              + val(sp["collateralized_loan_obligations"]["investment_grade"]))
    rmbs_nig = val(sp["non_agency_rmbs"]["non_investment_grade"])
    cmbs_abs_nig = (val(sp["non_agency_cmbs"]["non_investment_grade"])
                    + val(sp["asset_backed_ex_clo"]["non_investment_grade"])
                    + val(sp["collateralized_loan_obligations"]["non_investment_grade"]))
    mix = assumption("investments", "structured_ig_rating_mix")
    low = int(assumption("investments", "below_bbb_bscr_rating"))
    code = {"AAA": 1, "AA": 2, "A": 3, "BBB": 4}

    rmbs = {2: agency_rmbs}
    cmbs_abs = {2: agency_cmbs}
    corp = {0: us_gov + non_us_gov}
    left = dict(rating)
    left["AA"] -= us_gov + agency_rmbs + agency_cmbs
    left["AAA"] -= 0.0
    for k, w in mix.items():
        r = code[k]
        rmbs[r] = rmbs.get(r, 0.0) + nonag_rmbs_ig * w
        cmbs_abs[r] = cmbs_abs.get(r, 0.0) + (nonag_cmbs_ig + abs_ig) * w
        left[k] -= (nonag_rmbs_ig + nonag_cmbs_ig + abs_ig) * w
    # non-US government bonds sit in the AAA bucket of the disclosure
    left["AAA"] -= non_us_gov
    for k, amount in left.items():
        corp[code[k]] = max(amount, 0.0)
    rmbs[low] = rmbs.get(low, 0.0) + rmbs_nig
    cmbs_abs[low] = cmbs_abs.get(low, 0.0) + cmbs_abs_nig
    corp[low] = corp.get(low, 0.0) + max(other - rmbs_nig - cmbs_abs_nig, 0.0)
    return {"corporate_and_sovereign": corp, "rmbs": rmbs, "cmbs_abs": cmbs_abs}


def _prior_ecr(year: str) -> float:
    """Prior-year disclosed ECR for the currency proxy-BSCR factor; the current
    year's is used when no prior year is in the file (as the rule allows for a
    first filing)."""
    ref = load_yaml("reference_company.yaml")
    prior = f"ye{int(year[2:]) - 1}"
    y = prior if prior in ref else year
    return val(ref[y]["regulatory_capital"]["group"]["ecr"])


def build(year: str = "ye2025") -> CompanyInputs:
    ref = load_yaml("reference_company.yaml")[year]
    reg = ref["regulatory_capital"]["group"]
    prem, res, inv, rei = ref["premiums"], ref["reserves"], ref["investments"], ref["reinsurance"]

    # premium: segment NWP spread by NEP mix
    nep = prem["net_earned_premium_by_line"]
    premium = {}
    for seg in ("insurance_and_services", "reinsurance"):
        seg_nwp = val(prem["net_written_premium"][seg])
        lines = {b: val(nep[seg][l]) for b, (s, l) in BOOKS.items() if s == seg}
        tot = sum(lines.values())
        premium.update({b: seg_nwp * x / tot for b, x in lines.items()})
    premium["corporate_runoff"] = max(val(prem["net_written_premium"]["corporate"]), 0.0)

    # reserves: EBS best estimate spread by GAAP net reserves
    gaap_res = res["net_reserves_for_loss_and_alae_by_line"]
    by_book = {b: val(gaap_res[s][l]) if l else val(gaap_res[s]) for b, (s, l) in BOOKS.items()}
    ebs = val(reg["ebs_technical_provisions"]["best_estimate_net_loss_and_loss_expense_provision"])
    tot = sum(by_book.values())
    reserve = {b: ebs * x / tot for b, x in by_book.items()}

    olt = inv["other_long_term_investments_breakdown"]
    treat = assumption("investments", "other_long_term_treatment")
    equities: dict[str, float] = {}
    for k, cls in treat.items():
        equities[cls] = equities.get(cls, 0.0) + val(olt[k])

    rr = rei["recoverable_by_rating"]
    nr = int(assumption("credit", "not_rated_reinsurer_bscr_rating"))
    reins = {2: val(rr["AA"]["net_of_collateral"]), 3: val(rr["A"]["net_of_collateral"])}
    reins[4] = reins.get(4, 0.0) + val(rr["BBB_or_lower"]["net_of_collateral"])
    reins[nr] = reins.get(nr, 0.0) + val(rr["not_rated"]["net_of_collateral"])

    recv = val(ref["balance_sheet"]["insurance_and_reinsurance_balances_receivable_net"])
    due = assumption("credit", "receivables_in_course_of_collection_share")

    pml_key = next(k for k in ref["catastrophe"] if k.startswith("pml_at_"))
    pml = ref["catastrophe"][pml_key]
    net = {z: (val(pml["one_in_100"][z]["net_after_reinsurance_and_reinstatements"]),
               val(pml["one_in_250"][z]["net_after_reinsurance_and_reinstatements"])) for z in ZONES
           if z in pml["one_in_100"]}
    gross = {z: (val(pml["one_in_100"][z]["gross_loss"]), val(pml["one_in_250"][z]["gross_loss"]))
             for z in net}

    bs = ref["balance_sheet"]
    ebs_liab = assumption("currency", "ebs_total_liabilities_usd_m")
    return CompanyInputs(
        year=year,
        available_capital=val(reg["available_statutory_economic_capital_and_surplus"]),
        disclosed_ecr=val(reg["ecr"]), disclosed_ratio=val(reg["ecr_ratio"]) / 100.0,
        disclosed_msm=val(reg["msm"]),
        premium_by_book=premium, reserve_by_book=reserve,
        line_mapping=assumption("line_mapping"),
        bonds=_bond_buckets(inv),
        cash=val(inv["cash_and_cash_equivalents"]) + val(inv["short_term_investments"]),
        cash_rating=int(assumption("investments", "cash_bscr_rating")),
        cash_largest_share=assumption("investments", "cash_largest_counterparty_share"),
        equities=equities,
        asset_duration=val(inv["fixed_income_duration"]),
        liability_duration=assumption("investments", "liability_duration_years"),
        reinsurance_net=reins,
        largest_reinsurer_share=assumption("credit", "largest_reinsurer_net_share"),
        receivables_due=recv * due, receivables_deferred=recv * (1 - due),
        pml_net=net, pml_gross=gross,
        cat={k: assumption("catastrophe", k) for k in
             ("event_rate_per_zone", "other_zones_load", "collateral_for_cat_recoverables",
              "non_propcat_share_of_aal")},
        non_usd_liabilities=ebs_liab * assumption("currency", "non_usd_liability_share"),
        prior_ecr_over_liabilities=_prior_ecr(year) / ebs_liab,
        operational_pct=assumption("operational", "charge_pct"),
        tax_rate=assumption("tax", "rate"),
        man_made_cat=assumption("catastrophe", "man_made_catastrophe_charge"),
        concentration=assumption("concentration", "charge"),
        gaap={"total_shareholders_equity": val(bs["total_shareholders_equity"]),
              "common_shareholders_equity": val(bs["common_shareholders_equity"]),
              "debt": val(bs["debt_carrying_value"]),
              "net_reserves": val(res["net_loss_and_lae_reserves"]),
              "nwp": val(prem["net_written_premium"]["total"]),
              "total_investments": val(inv["total_investments"]),
              "ebs_best_estimate_net_loss": ebs,
              "ebs_liabilities_assumed": ebs_liab},
    )
