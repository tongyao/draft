#!/usr/bin/env python3
"""
5-Year DCF Valuation Model — Audi Dealership in Hong Kong
==========================================================

Key Value Drivers:
  1. New vehicle unit sales volume & ASP (average selling price)
  2. After-sales / service & parts revenue
  3. Gross margins by segment (new cars, used cars, service/parts)
  4. Operating expense ratio (rent, staff, marketing)
  5. Working capital cycle (inventory days, receivable/payable days)
  6. CapEx for showroom refurbishment & equipment
  7. Discount rate (WACC) reflecting HK market risk
  8. Terminal growth rate

Scenarios modelled: Base, Bull, Bear
Sensitivity tables: WACC vs Terminal Growth, Revenue Growth vs EBITDA Margin
"""

import copy
import math

# ============================================================================
# 1.  MARKET & DEALERSHIP ASSUMPTIONS
# ============================================================================

HK_MARKET = {
    "description": "Hong Kong luxury auto market context",
    "total_new_car_registrations_2025": 32_000,       # approx annual
    "luxury_segment_share": 0.35,                      # ~35 % luxury/premium
    "audi_brand_share_of_luxury": 0.10,                # ~10 % among premium
    "estimated_audi_annual_units_hk": 1_120,           # ≈ 32k × 35% × 10%
    "dealership_count_audi_hk": 3,                     # ~3 authorised dealers
    "currency": "HKD",
    "corporate_tax_rate": 0.165,                       # HK profits tax 16.5 %
    "risk_free_rate": 0.042,                           # 10-yr HK gov bond ~4.2 %
}

# ============================================================================
# 2.  SCENARIO DEFINITIONS
# ============================================================================

def build_scenario(name, **overrides):
    """Return a complete assumption dict for one scenario."""
    base = {
        "name": name,

        # --- Revenue drivers (Year-0 = trailing 12 months) ---
        "new_car_units_y0": 380,                # units sold Year 0
        "new_car_asp_hkd": 480_000,             # avg selling price per unit
        "used_car_units_y0": 120,
        "used_car_asp_hkd": 280_000,
        "service_parts_rev_y0_hkd": 85_000_000, # after-sales revenue

        # --- Growth rates (annual) ---
        "new_car_unit_growth": [0.04, 0.05, 0.05, 0.04, 0.03],
        "new_car_asp_growth": [0.02, 0.02, 0.03, 0.02, 0.02],
        "used_car_unit_growth": [0.06, 0.07, 0.07, 0.06, 0.05],
        "used_car_asp_growth": [0.01, 0.02, 0.02, 0.01, 0.01],
        "service_parts_growth": [0.08, 0.09, 0.10, 0.08, 0.07],

        # --- Margins ---
        "gross_margin_new_car": 0.07,           # ~7 % on new Audi
        "gross_margin_used_car": 0.12,          # ~12 % on used
        "gross_margin_service": 0.45,           # ~45 % on service/parts
        "gross_margin_new_car_trend": 0.000,    # annual change
        "gross_margin_used_car_trend": 0.002,
        "gross_margin_service_trend": 0.003,

        # --- OpEx (% of total revenue) ---
        "rent_pct": 0.040,                      # HK rent is high
        "staff_pct": 0.055,
        "marketing_pct": 0.012,
        "other_opex_pct": 0.018,
        "opex_inflation": 0.02,                 # annual cost inflation

        # --- Working capital (days) ---
        "inventory_days": 55,
        "receivable_days": 20,
        "payable_days": 40,

        # --- CapEx ---
        "capex_y1_hkd": 12_000_000,            # showroom refresh
        "capex_maintenance_pct_rev": 0.008,     # ongoing maintenance capex

        # --- Depreciation ---
        "da_pct_rev": 0.012,                    # D&A as % of revenue

        # --- Valuation ---
        "wacc": 0.105,                          # 10.5 % WACC
        "terminal_growth": 0.025,               # 2.5 % perpetuity growth
        "tax_rate": HK_MARKET["corporate_tax_rate"],

        # --- Balance sheet adjustments ---
        "net_debt_hkd": 30_000_000,             # net debt (debt − cash)
    }
    base.update(overrides)
    return base


SCENARIOS = {
    "Base": build_scenario("Base Case"),

    "Bull": build_scenario(
        "Bull Case",
        new_car_unit_growth=[0.06, 0.08, 0.08, 0.06, 0.05],
        new_car_asp_growth=[0.03, 0.03, 0.04, 0.03, 0.03],
        used_car_unit_growth=[0.08, 0.10, 0.10, 0.08, 0.07],
        service_parts_growth=[0.10, 0.12, 0.14, 0.12, 0.10],
        gross_margin_new_car=0.08,
        gross_margin_service=0.48,
        gross_margin_new_car_trend=0.002,
        gross_margin_service_trend=0.005,
        rent_pct=0.038,
        wacc=0.095,
        terminal_growth=0.030,
        net_debt_hkd=20_000_000,
    ),

    "Bear": build_scenario(
        "Bear Case",
        new_car_unit_growth=[0.01, 0.02, 0.02, 0.01, 0.00],
        new_car_asp_growth=[0.00, 0.01, 0.01, 0.00, 0.00],
        used_car_unit_growth=[0.03, 0.03, 0.04, 0.03, 0.02],
        service_parts_growth=[0.05, 0.05, 0.06, 0.05, 0.04],
        gross_margin_new_car=0.06,
        gross_margin_used_car=0.10,
        gross_margin_service=0.42,
        gross_margin_new_car_trend=-0.001,
        gross_margin_service_trend=0.001,
        rent_pct=0.045,
        staff_pct=0.060,
        wacc=0.120,
        terminal_growth=0.020,
        net_debt_hkd=45_000_000,
    ),
}

# ============================================================================
# 3.  DCF ENGINE
# ============================================================================

def project_financials(s):
    """Build 5-year projection from scenario assumptions *s*."""
    years = list(range(1, 6))
    proj = {yr: {} for yr in years}

    # --- Revenue build-up ---
    nc_units = s["new_car_units_y0"]
    nc_asp   = s["new_car_asp_hkd"]
    uc_units = s["used_car_units_y0"]
    uc_asp   = s["used_car_asp_hkd"]
    sp_rev   = s["service_parts_rev_y0_hkd"]

    for i, yr in enumerate(years):
        nc_units *= (1 + s["new_car_unit_growth"][i])
        nc_asp   *= (1 + s["new_car_asp_growth"][i])
        uc_units *= (1 + s["used_car_unit_growth"][i])
        uc_asp   *= (1 + s["used_car_asp_growth"][i])
        sp_rev   *= (1 + s["service_parts_growth"][i])

        rev_new  = nc_units * nc_asp
        rev_used = uc_units * uc_asp
        rev_svc  = sp_rev
        total_rev = rev_new + rev_used + rev_svc

        gm_new = s["gross_margin_new_car"] + s["gross_margin_new_car_trend"] * i
        gm_usd = s["gross_margin_used_car"] + s["gross_margin_used_car_trend"] * i
        gm_svc = s["gross_margin_service"] + s["gross_margin_service_trend"] * i

        gp_new  = rev_new  * gm_new
        gp_used = rev_used * gm_usd
        gp_svc  = rev_svc  * gm_svc
        gross_profit = gp_new + gp_used + gp_svc

        # OpEx
        inflation_factor = (1 + s["opex_inflation"]) ** i
        rent      = total_rev * s["rent_pct"]  * inflation_factor
        staff     = total_rev * s["staff_pct"] * inflation_factor
        marketing = total_rev * s["marketing_pct"] * inflation_factor
        other     = total_rev * s["other_opex_pct"] * inflation_factor
        total_opex = rent + staff + marketing + other

        ebitda = gross_profit - total_opex
        da     = total_rev * s["da_pct_rev"]
        ebit   = ebitda - da
        tax    = max(ebit * s["tax_rate"], 0)
        nopat  = ebit - tax                     # Net Operating Profit After Tax

        # CapEx
        if yr == 1:
            capex = s["capex_y1_hkd"]
        else:
            capex = total_rev * s["capex_maintenance_pct_rev"]

        # Change in working capital (simplified)
        nwc = total_rev * (s["inventory_days"] + s["receivable_days"]
                           - s["payable_days"]) / 365
        if yr == 1:
            delta_nwc = nwc * 0.04   # assume 4 % increase Y1
        else:
            prev_nwc = proj[yr - 1]["nwc"]
            delta_nwc = nwc - prev_nwc

        fcf = nopat + da - capex - delta_nwc    # Free Cash Flow

        proj[yr] = {
            "new_car_units": round(nc_units),
            "new_car_asp": nc_asp,
            "rev_new": rev_new,
            "used_car_units": round(uc_units),
            "used_car_asp": uc_asp,
            "rev_used": rev_used,
            "rev_service": rev_svc,
            "total_revenue": total_rev,
            "gm_new_pct": gm_new,
            "gm_used_pct": gm_usd,
            "gm_svc_pct": gm_svc,
            "gross_profit": gross_profit,
            "gross_margin_pct": gross_profit / total_rev,
            "rent": rent,
            "staff": staff,
            "marketing": marketing,
            "other_opex": other,
            "total_opex": total_opex,
            "ebitda": ebitda,
            "ebitda_margin": ebitda / total_rev,
            "da": da,
            "ebit": ebit,
            "tax": tax,
            "nopat": nopat,
            "capex": capex,
            "nwc": nwc,
            "delta_nwc": delta_nwc,
            "fcf": fcf,
        }

    return proj


def dcf_valuation(s, proj):
    """Compute enterprise & equity value via DCF."""
    wacc = s["wacc"]
    g    = s["terminal_growth"]

    # Discount FCFs
    pv_fcfs = []
    for yr in range(1, 6):
        pv = proj[yr]["fcf"] / (1 + wacc) ** yr
        pv_fcfs.append(pv)

    # Terminal value (Gordon Growth)
    terminal_fcf = proj[5]["fcf"] * (1 + g)
    terminal_value = terminal_fcf / (wacc - g)
    pv_terminal = terminal_value / (1 + wacc) ** 5

    enterprise_value = sum(pv_fcfs) + pv_terminal
    equity_value = enterprise_value - s["net_debt_hkd"]

    return {
        "pv_fcfs": pv_fcfs,
        "sum_pv_fcfs": sum(pv_fcfs),
        "terminal_value": terminal_value,
        "pv_terminal": pv_terminal,
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "tv_pct_of_ev": pv_terminal / enterprise_value,
        "implied_ev_to_ebitda_y1": enterprise_value / proj[1]["ebitda"],
    }


# ============================================================================
# 4.  SENSITIVITY ANALYSIS
# ============================================================================

def sensitivity_wacc_tg(s, proj_func):
    """2-D table: WACC (rows) × Terminal Growth (cols) → Equity Value."""
    wacc_range = [0.080, 0.090, 0.095, 0.100, 0.105, 0.110, 0.120, 0.130]
    tg_range   = [0.015, 0.020, 0.025, 0.030, 0.035]

    table = []
    for w in wacc_range:
        row = []
        for g in tg_range:
            s2 = copy.deepcopy(s)
            s2["wacc"] = w
            s2["terminal_growth"] = g
            p = proj_func(s2)
            v = dcf_valuation(s2, p)
            row.append(v["equity_value"])
        table.append(row)
    return wacc_range, tg_range, table


def sensitivity_rev_margin(s, proj_func):
    """2-D table: Revenue-growth delta (rows) × EBITDA-margin delta (cols)."""
    rev_deltas    = [-0.03, -0.02, -0.01, 0.00, 0.01, 0.02, 0.03]
    margin_deltas = [-0.02, -0.01, 0.00, 0.01, 0.02]

    table = []
    for rd in rev_deltas:
        row = []
        for md in margin_deltas:
            s2 = copy.deepcopy(s)
            # shift all yearly growth rates
            s2["new_car_unit_growth"]  = [x + rd for x in s["new_car_unit_growth"]]
            s2["service_parts_growth"] = [x + rd for x in s["service_parts_growth"]]
            s2["used_car_unit_growth"] = [x + rd for x in s["used_car_unit_growth"]]
            # shift margins
            s2["gross_margin_new_car"]  = s["gross_margin_new_car"]  + md
            s2["gross_margin_used_car"] = s["gross_margin_used_car"] + md
            s2["gross_margin_service"]  = s["gross_margin_service"]  + md
            p = proj_func(s2)
            v = dcf_valuation(s2, p)
            row.append(v["equity_value"])
        table.append(row)
    return rev_deltas, margin_deltas, table


# ============================================================================
# 5.  PRETTY-PRINT HELPERS
# ============================================================================

SEP  = "=" * 120
THIN = "-" * 120

def fmt(val, style="hkd"):
    """Format a number for display."""
    if style == "hkd":
        if abs(val) >= 1e6:
            return f"HK${val / 1e6:,.1f}M"
        return f"HK${val:,.0f}"
    if style == "pct":
        return f"{val * 100:.1f}%"
    if style == "units":
        return f"{val:,.0f}"
    return f"{val:,.2f}"


def print_projection(scenario_name, s, proj, val):
    """Print a full scenario projection."""
    print(f"\n{SEP}")
    print(f"  SCENARIO: {scenario_name.upper()}")
    print(SEP)

    # Revenue table
    print(f"\n{'REVENUE BUILD-UP':^120}")
    print(THIN)
    hdr = f"{'':>30}" + "".join(f"{'Year ' + str(y):>18}" for y in range(1, 6))
    print(hdr)
    print(THIN)

    rows = [
        ("New Car Units",       "new_car_units",  "units"),
        ("New Car ASP",         "new_car_asp",    "hkd"),
        ("New Car Revenue",     "rev_new",        "hkd"),
        ("Used Car Units",      "used_car_units", "units"),
        ("Used Car ASP",        "used_car_asp",   "hkd"),
        ("Used Car Revenue",    "rev_used",       "hkd"),
        ("Service & Parts Rev", "rev_service",    "hkd"),
        ("TOTAL REVENUE",       "total_revenue",  "hkd"),
    ]
    for label, key, style in rows:
        line = f"{label:>30}"
        for yr in range(1, 6):
            line += f"{fmt(proj[yr][key], style):>18}"
        print(line)
        if key == "TOTAL REVENUE":
            print(THIN)

    # Margins & P&L
    print(f"\n{'PROFITABILITY':^120}")
    print(THIN)
    print(hdr)
    print(THIN)

    pl_rows = [
        ("Gross Margin – New Cars",  "gm_new_pct",     "pct"),
        ("Gross Margin – Used Cars", "gm_used_pct",    "pct"),
        ("Gross Margin – Service",   "gm_svc_pct",     "pct"),
        ("Gross Profit",             "gross_profit",    "hkd"),
        ("Blended Gross Margin",     "gross_margin_pct","pct"),
        ("Rent",                     "rent",            "hkd"),
        ("Staff Costs",              "staff",           "hkd"),
        ("Marketing",                "marketing",       "hkd"),
        ("Other OpEx",               "other_opex",      "hkd"),
        ("Total OpEx",               "total_opex",      "hkd"),
        ("EBITDA",                   "ebitda",          "hkd"),
        ("EBITDA Margin",            "ebitda_margin",   "pct"),
        ("D&A",                      "da",              "hkd"),
        ("EBIT",                     "ebit",            "hkd"),
        ("Tax (16.5%)",              "tax",             "hkd"),
        ("NOPAT",                    "nopat",           "hkd"),
    ]
    for label, key, style in pl_rows:
        line = f"{label:>30}"
        for yr in range(1, 6):
            line += f"{fmt(proj[yr][key], style):>18}"
        print(line)
    print(THIN)

    # FCF
    print(f"\n{'FREE CASH FLOW':^120}")
    print(THIN)
    print(hdr)
    print(THIN)
    fcf_rows = [
        ("NOPAT",          "nopat",     "hkd"),
        ("(+) D&A",        "da",        "hkd"),
        ("(-) CapEx",      "capex",     "hkd"),
        ("(-) Δ NWC",      "delta_nwc", "hkd"),
        ("FREE CASH FLOW", "fcf",       "hkd"),
    ]
    for label, key, style in fcf_rows:
        line = f"{label:>30}"
        for yr in range(1, 6):
            line += f"{fmt(proj[yr][key], style):>18}"
        print(line)
    print(THIN)

    # Valuation summary
    print(f"\n{'DCF VALUATION SUMMARY':^120}")
    print(THIN)
    print(f"  WACC:                       {fmt(s['wacc'], 'pct')}")
    print(f"  Terminal Growth Rate:        {fmt(s['terminal_growth'], 'pct')}")
    print(f"  Sum of PV(FCFs) Yr 1-5:     {fmt(val['sum_pv_fcfs'])}")
    print(f"  Terminal Value:              {fmt(val['terminal_value'])}")
    print(f"  PV of Terminal Value:        {fmt(val['pv_terminal'])}")
    print(f"  TV as % of EV:              {fmt(val['tv_pct_of_ev'], 'pct')}")
    print(f"  Enterprise Value:            {fmt(val['enterprise_value'])}")
    print(f"  (-) Net Debt:                {fmt(s['net_debt_hkd'])}")
    print(f"  EQUITY VALUE:                {fmt(val['equity_value'])}")
    print(f"  Implied EV / EBITDA (Y1):    {val['implied_ev_to_ebitda_y1']:.1f}x")
    print(THIN)


def print_sensitivity(title, row_labels, col_labels, table, row_hdr, col_hdr,
                      row_fmt="pct", col_fmt="pct"):
    """Print a 2-D sensitivity table."""
    print(f"\n{'SENSITIVITY: ' + title:^120}")
    print(THIN)
    sep_str = row_hdr + " \\ " + col_hdr
    header = f"{sep_str:>18}"
    for c in col_labels:
        header += f"{fmt(c, col_fmt):>16}"
    print(header)
    print(THIN)
    for i, r in enumerate(row_labels):
        line = f"{fmt(r, row_fmt):>18}"
        for j, _ in enumerate(col_labels):
            line += f"{fmt(table[i][j]):>16}"
        print(line)
    print(THIN)


# ============================================================================
# 6.  KEY VALUE DRIVERS COMMENTARY
# ============================================================================

KEY_VALUE_DRIVERS = """
================================================================================
  KEY VALUE DRIVERS — AUDI DEALERSHIP IN HONG KONG
================================================================================

  1. NEW VEHICLE VOLUME & MIX
     - Core revenue driver. Audi's EV transition (e-tron / Q6 e-tron) creates
       both risk (transition friction) and upside (government EV incentives,
       first-registration-tax waivers for EVs in HK).
     - Allocation from Audi AG/FAW-VW import quota directly constrains volume.

  2. AFTER-SALES / SERVICE & PARTS
     - Highest-margin segment (~45 % gross margin vs ~7 % on new cars).
     - Grows with the installed base of Audi vehicles on HK roads.
     - Stickiness driven by warranty, genuine parts, and certified technicians.
     - EV transition may reduce service frequency long-term (fewer moving parts).

  3. USED CAR OPERATIONS
     - Trade-in and certified pre-owned (CPO) programmes improve customer
       retention and provide ~12 % gross margins.
     - Residual-value trends in HK's small, import-dependent market are key.

  4. SHOWROOM RENT / OCCUPANCY COST
     - HK is one of the world's most expensive retail-rent markets.
     - Rent as % of revenue is a critical profitability lever.
     - Lease renewal terms and location strategy (e.g. moving to Kowloon Bay
       from Central) can shift margins materially.

  5. WORKING CAPITAL EFFICIENCY
     - Inventory days are high for luxury auto (long lead times from Europe).
     - Floor-plan financing cost is implicitly captured in net debt.
     - Faster inventory turns directly improve FCF.

  6. REGULATORY & MACRO ENVIRONMENT
     - HK first-registration tax on private vehicles (up to 115 % of value).
     - EV concessions (full FRT waiver up to HK$97,500 for EVs).
     - HK dollar peg to USD → imported inflation / interest-rate pass-through.
     - Greater Bay Area integration may open cross-border service opportunities.

  7. BRAND & COMPETITIVE DYNAMICS
     - Tesla, BYD, and Chinese EV brands are gaining luxury market share in HK.
     - Audi's response (new EV models, PPE platform) will determine volume
       trajectory over the projection period.

================================================================================
"""


# ============================================================================
# 7.  MAIN EXECUTION
# ============================================================================

def main():
    print("\n" + "=" * 120)
    print(f"{'5-YEAR DCF VALUATION MODEL':^120}")
    print(f"{'AUDI DEALERSHIP — HONG KONG':^120}")
    print(f"{'All figures in HKD unless stated otherwise':^120}")
    print("=" * 120)

    results = {}

    for name, scenario in SCENARIOS.items():
        proj = project_financials(scenario)
        val  = dcf_valuation(scenario, proj)
        results[name] = (scenario, proj, val)
        print_projection(name, scenario, proj, val)

    # --- Scenario comparison ---
    print(f"\n{'SCENARIO COMPARISON':^120}")
    print(THIN)
    hdr = f"{'':>30}" + "".join(f"{n:>25}" for n in SCENARIOS.keys())
    print(hdr)
    print(THIN)
    metrics = [
        ("Revenue Y1",        lambda s, p, v: p[1]["total_revenue"],   "hkd"),
        ("Revenue Y5",        lambda s, p, v: p[5]["total_revenue"],   "hkd"),
        ("EBITDA Y1",         lambda s, p, v: p[1]["ebitda"],          "hkd"),
        ("EBITDA Y5",         lambda s, p, v: p[5]["ebitda"],          "hkd"),
        ("EBITDA Margin Y1",  lambda s, p, v: p[1]["ebitda_margin"],   "pct"),
        ("EBITDA Margin Y5",  lambda s, p, v: p[5]["ebitda_margin"],   "pct"),
        ("FCF Y1",            lambda s, p, v: p[1]["fcf"],             "hkd"),
        ("FCF Y5",            lambda s, p, v: p[5]["fcf"],             "hkd"),
        ("Enterprise Value",  lambda s, p, v: v["enterprise_value"],   "hkd"),
        ("Equity Value",      lambda s, p, v: v["equity_value"],       "hkd"),
        ("EV/EBITDA (Y1)",    lambda s, p, v: v["implied_ev_to_ebitda_y1"], "x"),
        ("TV % of EV",        lambda s, p, v: v["tv_pct_of_ev"],      "pct"),
    ]
    for label, fn, style in metrics:
        line = f"{label:>30}"
        for name in SCENARIOS:
            s, p, v = results[name]
            val = fn(s, p, v)
            if style == "x":
                line += f"{val:>24.1f}x"
            else:
                line += f"{fmt(val, style):>25}"
        print(line)
    print(THIN)

    # --- Sensitivity tables (on Base case) ---
    base_s = SCENARIOS["Base"]

    wacc_r, tg_r, tbl1 = sensitivity_wacc_tg(base_s, project_financials)
    print_sensitivity("WACC vs Terminal Growth Rate → Equity Value",
                      wacc_r, tg_r, tbl1, "WACC", "Terminal g")

    rd_r, md_r, tbl2 = sensitivity_rev_margin(base_s, project_financials)
    print_sensitivity("Revenue Growth Delta vs Margin Delta → Equity Value",
                      rd_r, md_r, tbl2, "Rev Δ", "Margin Δ")

    # --- Key value drivers ---
    print(KEY_VALUE_DRIVERS)

    # --- Footer ---
    print("=" * 120)
    print(f"{'END OF MODEL':^120}")
    print("=" * 120)
    print()


if __name__ == "__main__":
    main()
