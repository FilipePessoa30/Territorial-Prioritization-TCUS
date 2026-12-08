"""Figures (vector PDF + 300-dpi PNG) and tables (CSV, LaTeX, Markdown) generated
exclusively from result files. Missing inputs are recorded in the manifests as
'not_produced' (never replaced by typed values).

Palette: validated colour-blind-safe categorical order (blue, orange, aqua, yellow,
magenta, green, violet, red); sequential = single blue ramp; text in neutral inks.
"""
import json
import sys
import traceback
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "results"
FIG, TAB, SUPP = RES / "figures", RES / "tables", RES / "supplementary"
SCRIPT = "experiments/figures/make_figures_tables.py"
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID = "#1f2328", "#59636e", "#d8dee4"
ONE, TWO = 3.5, 7.16      # IEEE column widths (inches)
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42, "savefig.bbox": "tight", "lines.linewidth": 1.5})
FMAN, TMAN = [], []
NAMES = None


def names():
    global NAMES
    if NAMES is None:
        b = pd.read_csv(ROOT / "data/mcdm_v2/base_mcdm_v2.csv", index_col=0, encoding="utf-8-sig")
        off = pd.read_csv(ROOT / "data/datario/IPS_RA_2024.csv", sep=";", encoding="utf-8-sig").set_index("codra")["ra"]
        NAMES = {int(r): str(off.get(r, b.loc[r, "RA_Name"])).title().replace(" Da ", " da ").replace(" Do ", " do ").replace(" De ", " de ") for r in b.index}
    return NAMES


def save(fig, name, supp, caption, sources, result):
    d = SUPP if supp else FIG
    d.mkdir(parents=True, exist_ok=True)
    # deterministic outputs: no creation timestamp in the PDF, no software/date chunks beyond defaults in the PNG
    fig.savefig(d / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(d / f"{name}.png", dpi=300)
    plt.close(fig)
    FMAN.append({"figure": name, "status": "produced", "location": f"results/{d.name}/{name}.pdf|.png", "caption": caption,
                 "source_files": ";".join(sources), "script": SCRIPT, "result_represented": result})


def table(df, name, supp, caption, sources, floatfmt=3):
    d = SUPP if supp else TAB
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / f"{name}.csv", index=False, lineterminator="\n")   # LF on every platform
    def fmt(v):
        if isinstance(v, (float, np.floating)):
            return "" if np.isnan(v) else f"{v:.{floatfmt}f}"
        return str(v)
    cols = list(df.columns)
    md = "| " + " | ".join(cols) + " |\n|" + "|".join("---" for _ in cols) + "|\n"
    md += "".join("| " + " | ".join(fmt(v) for v in row) + " |\n" for row in df.itertuples(index=False))
    (d / f"{name}.md").write_text(f"**{caption}**\n\n" + md, encoding="utf-8", newline="\n")
    esc = lambda s: str(s).replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")
    tex = ["\\begin{table}[t]\\centering", f"\\caption{{{esc(caption)}}}", f"\\label{{tab:{name}}}", "\\small",
           "\\begin{tabular}{" + "l" * 1 + "r" * (len(cols) - 1) + "}", "\\toprule", " & ".join(esc(c) for c in cols) + " \\\\", "\\midrule"]
    tex += [" & ".join(esc(fmt(v)) for v in row) + " \\\\" for row in df.itertuples(index=False)]
    tex += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    (d / f"{name}.tex").write_text("\n".join(tex), encoding="utf-8", newline="\n")
    TMAN.append({"table": name, "status": "produced", "location": f"results/{d.name}/{name}.csv|.tex|.md", "caption": caption,
                 "source_files": ";".join(sources), "script": SCRIPT})


def safe(fn):
    def w():
        try:
            fn()
        except FileNotFoundError as e:
            FMAN.append({"figure": fn.__name__, "status": "not_produced", "caption": f"missing input: {Path(str(e.filename)).name}",
                         "script": SCRIPT})
        except Exception:
            FMAN.append({"figure": fn.__name__, "status": "error", "caption": traceback.format_exc()[-300:], "script": SCRIPT})
    return w


def box(ax, xy, w, h, text, color):
    ax.add_patch(FancyBboxPatch(xy, w, h, boxstyle="round,pad=0.02,rounding_size=0.03", fc="white", ec=color, lw=1.2))
    ax.text(xy[0] + w / 2, xy[1] + h / 2, text, ha="center", va="center", fontsize=6.2, color=INK, linespacing=1.1)


def arrow(ax, a, b):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=INK2, lw=0.8))


# ======================================================================= figures
@safe
def fig01_architecture():
    fig, ax = plt.subplots(figsize=(TWO, 2.4)); ax.set_axis_off(); ax.set_xlim(0, 10); ax.set_ylim(0, 3.2)
    cols = [("Data layer", ["IBGE 2022 tract\naggregates (X marks)", "SIDRA 6892\ncategory totals", "SPI 2024 (IPP)\nDataRio"], CAT[0]),
            ("Reconciliation", ["Household universe\n(occupied permanent)", "Coupled set X:\ncategory totals,\ntract sums", "Exact region bounds\n(LP, TU polytope)"], CAT[1]),
            ("Index", ["Non-collection rate\np = D / H", "Vulnerability\nv = 1 - SPI/100", "TCUS: fixed-anchor\nclipped min-max"], CAT[2]),
            ("Certification", ["Exact rate extremes\n(Dinkelbach)", "Pairwise dominance:\nrational duals\n+ witnesses", "Attained rank\nintervals, robust top-k"], CAT[6])]
    for c, (title, items, colr) in enumerate(cols):
        x = 0.15 + c * 2.5
        ax.text(x + 1.05, 3.05, title, ha="center", fontsize=7.5, fontweight="bold")
        for k, it in enumerate(items):
            box(ax, (x, 2.2 - k * 0.95), 2.1, 0.7, it, colr)
        if c < 3:
            arrow(ax, (x + 2.12, 1.4), (x + 2.48, 1.4))
    save(fig, "fig01_framework_architecture", False, "Architecture of the computational framework (data, reconciliation, index, certification).",
         ["src/tcus/*.py"], "framework structure")


@safe
def fig02_flowchart():
    q = json.loads((ROOT / "data/census_v2/suppression_quality_report.json").read_text(encoding="utf-8"))
    p1 = json.loads((RES / "certification/summary.json").read_text())
    fq = json.loads((ROOT / "data/census_v2/quality_report.json").read_text(encoding="utf-8"))
    steps = [f"{fq['sectors']['total_rio']:,} census tracts -> 33 regions (official codes)",
             f"{q['cells']['total_suppressed']:,} suppressed cells; residual {q['residual_total']:,} households",
             f"Coupled set X: {q['cells']['determined_exactly_L_eq_U']:,} cells fixed by the rule",
             "Exact region bounds and rate extremes (certified LP)",
             "TCUS on 32 regions (fixed Q05/Q95 anchors)",
             f"992 directed comparisons: {p1['fixed_vulnerability']['n_dominance']} dominance, "
             f"{p1['fixed_vulnerability']['inconclusive']} inconclusive",
             "Rank intervals (attained) and robust top-k"]
    fig, ax = plt.subplots(figsize=(ONE, 3.6)); ax.set_axis_off(); ax.set_xlim(0, 4); ax.set_ylim(0, len(steps))
    for k, s in enumerate(steps):
        y = len(steps) - 1 - k
        box(ax, (0.1, y + 0.12), 3.8, 0.72, s.replace(" -> ", "\n-> "), CAT[k % 3 if k < 6 else 6])
        if k:
            arrow(ax, (2, y + 1.12), (2, y + 0.86))
    save(fig, "fig02_methodological_flowchart", False, "Methodological flowchart with counts read from the result files.",
         ["data/census_v2/*.json", "results/certification/summary.json"], "pipeline and key counts")


@safe
def fig03_published_vs_reconciled():
    reg = pd.read_csv(RES / "certification/region_exact_bounds.csv")
    b = pd.read_csv(ROOT / "data/mcdm_v2/base_mcdm_v2.csv", index_col=0, encoding="utf-8-sig")
    reg = reg.set_index("RA").loc[b.index]
    pub = (b["NoCollection_published"] / b["HH_occupied_published"]) * 100
    bal = b["NoCollectionRate"] * 100
    order = bal.sort_values().index
    fig, ax = plt.subplots(figsize=(ONE, 4.6))
    y = np.arange(len(order))
    ax.hlines(y, reg.loc[order, "rate_min"] * 100, reg.loc[order, "rate_max"] * 100, color=CAT[0], lw=3, alpha=0.35, label="Exact range over X")
    ax.plot(pub.loc[order], y, "o", ms=3.5, mfc="white", mec=CAT[1], mew=1, label="Published subtotals (X = 0)")
    ax.plot(bal.loc[order], y, "o", ms=3.5, color=CAT[0], label="Balanced reference")
    ax.set_yticks(y); ax.set_yticklabels([names()[r] for r in order], fontsize=6)
    ax.set_xlabel("Households without collection (% of occupied permanent households)")
    ax.legend(loc="lower right", frameon=False); ax.grid(axis="y", visible=False)
    save(fig, "fig03_published_vs_reconciled_rates", False, "Non-collection rate by region: published subtotals, balanced reference and exact range over the admissible set.",
         ["results/certification/region_exact_bounds.csv", "data/mcdm_v2/base_mcdm_v2.csv"], "published values lie outside the identified set")


@safe
def fig04_category_impact():
    r = pd.read_csv(ROOT / "data/census_v2/suppression_residuals_by_category.csv", encoding="utf-8-sig")
    r["rel"] = r["R_residual"] / r["T_sidra"] * 100
    fig, ax = plt.subplots(figsize=(ONE, 2.2))
    ax.bar(r["categoria"], r["rel"], color=CAT[0], width=0.6)
    for x, (v, n) in enumerate(zip(r["rel"], r["R_residual"])):
        ax.text(x, v + 1, f"{n:,}", ha="center", fontsize=6.5, color=INK2)
    ax.set_ylabel("Suppressed share of category total (%)"); ax.grid(axis="x", visible=False)
    ax.set_title("Residual households by disposal category (labels: count)", loc="left")
    save(fig, "fig04_suppression_impact_by_category", False, "Share of each SIDRA category total that is suppressed at tract level (labels: residual households).",
         ["data/census_v2/suppression_residuals_by_category.csv"], "rare categories most affected")


@safe
def fig05_indicator_distribution():
    b = pd.read_csv(ROOT / "data/mcdm_v2/base_mcdm_v2.csv", index_col=0, encoding="utf-8-sig")
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    fig, ax = plt.subplots(figsize=(ONE, 2.8))
    ax.scatter(b["NoCollectionRate"] * 100, b["Vulnerability"], s=14, color=CAT[0], edgecolor="white", lw=0.5, zorder=3)
    q = [b["NoCollectionRate"].quantile(x) * 100 for x in (.05, .95)]
    for v in q:
        ax.axvline(v, color=INK2, ls="--", lw=0.6)
    for r in fr.sort_values("rank").head(5).index:
        ax.annotate(names()[r], (b.loc[r, "NoCollectionRate"] * 100, b.loc[r, "Vulnerability"]), fontsize=6, xytext=(3, 2), textcoords="offset points")
    ax.set_xlabel("Non-collection rate (%)"); ax.set_ylabel("Vulnerability (1 - SPI/100)")
    ax.set_title("Dashed: fixed Q05/Q95 rate anchors", loc="left")
    save(fig, "fig05_indicator_distribution", False, "Joint distribution of the two TCUS criteria (balanced scenario) with the fixed rate anchors.",
         ["data/mcdm_v2/base_mcdm_v2.csv"], "criteria distribution and outliers")


# Standard method identifiers used in every figure, table and document (raw keys are kept in the result files).
# B5-full: exact certification procedure (experiments/certification) (exact rate extremes, rational certificates, integer witnesses), real data only.
# B5-conservative: masking-benchmark variant with exact count bounds and conservative rate bounds N_min/H_max, N_max/H_min
#   (interval dominance on the real data; plus witness-based certifier in the masking benchmark).
METHOD_LABEL = {
    "B0_zero": "B0 zero substitution", "B1_complete_case": "B1 complete case", "B2_raking": "B2 raking",
    "B3_independent_intervals": "B3 independent intervals", "B3c_category_totals_only": "B3c category totals only",
    "B4_point_reconciliation": "B4 point reconciliation", "B5_coupled_set": "B5-conservative (interval dominance)",
    "B5_coupled_certified": "B5-conservative (benchmark certifier)", "B5_coupled_certified_exact (P1)": "B5-full (P1 exact certification)",
}


def label(m):
    return METHOD_LABEL.get(m, m)


@safe
def fig06_baselines_real():
    d = pd.read_csv(RES / "baselines/baseline_results.csv")
    iv = d[d.method.isin(["B3_independent_intervals", "B3c_category_totals_only", "B5_coupled_set"])]
    pt = d[d.method.isin(["B0_zero", "B1_complete_case", "B2_raking", "B4_point_reconciliation"])]
    fig, axs = plt.subplots(1, 2, figsize=(TWO, 2.1))
    axs[0].barh(pt.method.map(lambda m: __import__("textwrap").fill(label(m), 18)), pt.regions_outside_identified_set, color=CAT[1], height=0.55)
    axs[0].set_xlabel("Regions outside the identified set (of 32)"); axs[0].grid(axis="y", visible=False)
    axs[1].barh(iv.method.map(lambda m: __import__("textwrap").fill(label(m), 18)), iv.interval_dominance_relations_conservative, color=CAT[0], height=0.55)
    axs[1].set_xlim(470, 492); axs[1].set_xlabel("Relations implied by bounds")
    axs[1].grid(axis="y", visible=False); fig.subplots_adjust(wspace=0.55)
    for k, v in enumerate(iv.interval_dominance_relations_conservative):
        axs[1].text(v + 0.2, k, str(int(v)), va="center", fontsize=6.5)
    save(fig, "fig06_baselines_real_data", False, "Baselines on the real suppressed data: admissibility of point methods (left) and dominance relations implied by region bounds for interval methods (right; axis truncated at 470). B5-full (P1 exact certification) gives the same 488 relations with 0 inconclusive comparisons.",
         ["results/baselines/baseline_results.csv"], "admissibility and certification by baseline")


def _mask():
    return pd.read_csv(RES / "baselines/masking_validation.csv")


@safe
def fig07_masking_errors():
    d = _mask()
    meths = ["B0_zero", "B1_complete_case", "B2_raking", "B4_point_reconciliation"]
    mechs = ["MCAR", "MNAR_size", "MAR_tract", "RULE_k"]
    fig, axs = plt.subplots(1, 4, figsize=(TWO, 2.0), sharey=True)
    for a, m in zip(axs, mechs):
        for c, me in zip(CAT, meths):
            s = d[(d.mechanism == m) & (d.method == me)].groupby("level")["rate_MAE"]
            if s.ngroups:
                med = s.median() * 100
                a.plot(med.index * 100, med.values, marker="o", ms=3, color=c, label=me.split("_")[0])
                a.fill_between(med.index * 100, s.quantile(.25) * 100, s.quantile(.75) * 100, color=c, alpha=0.12, lw=0)
        a.set_title(m, fontsize=7); a.set_xlabel("Masked cells (%)"); a.set_yscale("log")
    axs[0].set_ylabel("Rate MAE (percentage points)")
    axs[-1].legend(frameon=False, fontsize=6, loc="lower right")
    save(fig, "fig07_masking_point_errors", False, "Masking validation on originally public cells: median rate error (IQR band) of point methods by mechanism and masking level.",
         ["results/baselines/masking_validation.csv"], "point-estimate error vs reference")


@safe
def fig08_masking_intervals():
    d = _mask()
    d = d[d.mechanism.isin(["MCAR", "MNAR_size", "MAR_tract"])]   # constant composition: RULE_k has no 30% level (infeasible)
    fig, axs = plt.subplots(1, 2, figsize=(TWO, 2.1))
    for k, (me, c, lab) in enumerate([("B3_independent_intervals", CAT[1], "B3"), ("B5_coupled_certified", CAT[0], "B5-conservative")]):
        s = d[d.method == me].groupby("level")
        axs[0].plot(s["rate_interval_mean_width"].median().index * 100, s["rate_interval_mean_width"].median() * 100, marker="o", ms=3, color=c, label=lab)
        axs[1].plot(s["certified_share_of_true_order"].median().index * 100, s["certified_share_of_true_order"].median(), marker="o", ms=3, color=c, label=lab)
    cov = d[d.method.isin(["B3_independent_intervals", "B5_coupled_certified"])][["coverage_rate"]].min().iloc[0]
    fc = int(d[d.method == "B5_coupled_certified"]["false_certifications"].sum())
    axs[0].set_xlabel("Masked cells (%)"); axs[0].set_ylabel("Mean rate-interval width (p.p.)")
    axs[1].set_xlabel("Masked cells (%)"); axs[1].set_ylabel("Share of true strict orders certified")
    axs[0].set_title(f"Min coverage over all runs: {cov:.2f}", loc="left"); axs[1].set_title(f"B5-conservative false certifications: {fc}", loc="left")
    axs[1].legend(frameon=False)
    save(fig, "fig08_masking_interval_coverage", False, "Interval methods under masking (MCAR, MNAR_size and MAR_tract pooled; RULE_k, infeasible at 30%, is reported in Table S1): median width of rate intervals and median share of reference strict orders certified; coverage and false certifications in titles. B5-conservative is the benchmark variant (conservative rate bounds); its certified shares are lower bounds for B5-full.",
         ["results/baselines/masking_validation.csv"], "coverage, width and certification power")


@safe
def fig09_ablation():
    d = pd.read_csv(RES / "baselines/ablation_results.csv")
    fig, ax = plt.subplots(figsize=(ONE, 2.2))
    ax.barh(range(len(d)), d["kendall_tau_b"], color=CAT[0], height=0.55)
    ax.set_yticks(range(len(d))); ax.set_yticklabels(d["comparison"], fontsize=6)
    for k, (v, n) in enumerate(zip(d.kendall_tau_b, d.n_changed)):
        ax.text(v + 0.01, k, f"{v:.2f} ({n} moved)", va="center", fontsize=6)
    ax.set_xlim(0, 1.25); ax.set_xlabel("Kendall tau-b between rankings"); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    save(fig, "fig09_ablation", False, "Ablation on real data: ranking agreement when one component changes at a time (number of regions changing position).",
         ["results/baselines/ablation_results.csv"], "specification dominates data effect")


@safe
def fig10_ranking_comparison():
    rk = pd.read_csv(ROOT / "data/mcdm_v2/rankings_by_specification.csv", index_col=0, encoding="utf-8-sig")
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    a, b = rk["rank_legacy"], fr["rank"].reindex(rk.index)
    fig, ax = plt.subplots(figsize=(ONE, 4.4))
    for r in rk.index:
        moved = abs(a[r] - b[r]) >= 5
        ax.plot([0, 1], [a[r], b[r]], color=CAT[1] if moved else GRID, lw=1.2 if moved else 0.8, zorder=3 if moved else 1)
        ax.text(-0.03, a[r], names()[r], ha="right", va="center", fontsize=5.5)
        ax.text(1.03, b[r], names()[r], ha="left", va="center", fontsize=5.5)
    ax.set_xlim(-0.6, 1.6); ax.invert_yaxis(); ax.set_xticks([0, 1]); ax.set_xticklabels(["Original SAW", "TCUS"])
    ax.set_ylabel("Rank"); ax.grid(False)
    ax.set_title("Highlighted: shift of 5 or more positions", loc="left")
    save(fig, "fig10_ranking_comparison_legacy_tcus", True, "Original four-criterion SAW ranking versus TCUS.",
         ["data/mcdm_v2/rankings_by_specification.csv", "data/mcdm_v2_final/final_ranking.csv"], "specification change")


@safe
def fig11_weights():
    w = pd.read_csv(RES / "robustness/weight_sensitivity.csv")
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    top = list(fr.sort_values("rank").head(5).index)
    from tcus_local import point_ranks
    fig, axs = plt.subplots(1, 2, figsize=(TWO, 2.3))
    R = point_ranks(w["w_rate"].to_numpy())
    for c, r in zip(CAT, top):
        axs[0].plot(w["w_rate"], R[r], color=c, label=names()[r])
    axs[0].invert_yaxis(); axs[0].set_xlabel("Weight of non-collection rate"); axs[0].set_ylabel("Point rank (balanced scenario)")
    axs[0].axvline(0.5, color=INK2, ls="--", lw=0.6); axs[0].legend(frameon=False, fontsize=6)
    axs[1].plot(w["w_rate"], w["certified_dominance"], color=CAT[0], label="certified dominance relations")
    ax2 = axs[1]; ax2.set_xlabel("Weight of non-collection rate"); ax2.set_ylabel("Certified dominance relations (of 992)")
    ok = w["robust_top3"] == "26;27;28"
    ax2.fill_between(w["w_rate"], w["certified_dominance"].min() - 2, w["certified_dominance"].max() + 2, where=ok, color=CAT[2], alpha=0.15, lw=0, label="canonical robust top-3")
    ax2.legend(frameon=False, fontsize=6, loc="lower left")
    save(fig, "fig11_weight_sensitivity", False, "Weight sensitivity (step 0.01): point ranks of the five leading regions and number of certified dominance relations; shaded where the certified top-3 is {Jacarezinho, Guaratiba, Rocinha}.",
         ["results/robustness/weight_sensitivity.csv", "data/mcdm_v2/base_mcdm_v2.csv"], "stability regions of weights")


def _dotplot(df, label_col, cols, name, caption, sources, supp):
    fig, axs = plt.subplots(1, len(cols), figsize=(TWO, 0.32 * len(df) + 0.9), sharey=True)
    for a, (c, xl) in zip(np.atleast_1d(axs), cols):
        v = df[c].astype(float)
        a.plot(v, range(len(df)), "o", color=CAT[0], ms=4)
        a.set_xlabel(xl); a.grid(axis="y", visible=False)
    np.atleast_1d(axs)[0].set_yticks(range(len(df))); np.atleast_1d(axs)[0].set_yticklabels(df[label_col], fontsize=6)
    np.atleast_1d(axs)[0].invert_yaxis()
    save(fig, name, supp, caption, sources, "sensitivity")


@safe
def fig12_normalization():
    d = pd.read_csv(RES / "robustness/normalization_sensitivity.csv")
    d = d[d.certified_dominance.notna()]
    _dotplot(d, "configuration", [("kendall_tau_b_vs_canonical", "Kendall tau-b vs canonical"), ("certified_dominance", "Certified dominance"),
                                  ("mean_rank_interval_width", "Mean rank-interval width")],
             "fig12_normalization_sensitivity", "Normalisations with frozen parameters: agreement with canonical TCUS, certified dominance and mean certified rank-interval width.",
             ["results/robustness/normalization_sensitivity.csv"], False)


@safe
def fig13_anchors():
    d = pd.read_csv(RES / "robustness/quantile_sensitivity.csv")
    _dotplot(d, "configuration", [("kendall_tau_b_vs_canonical", "Kendall tau-b vs canonical"), ("certified_dominance", "Certified dominance"),
                                  ("mean_rank_interval_width", "Mean rank-interval width")],
             "fig13_anchor_sensitivity", "Anchor quantiles (Q01-Q99, Q05-Q95, Q10-Q90) estimated on balanced or published data.",
             ["results/robustness/quantile_sensitivity.csv"], True)


@safe
def fig14_vulnerability():
    d = pd.read_csv(RES / "robustness/vulnerability_comparison.csv")
    _dotplot(d, "configuration", [("kendall_tau_b_vs_canonical", "Kendall tau-b vs canonical"), ("jaccard_top10_vs_canonical", "Jaccard top-10"),
                                  ("certified_dominance", "Certified dominance")],
             "fig14_vulnerability_sensitivity", "Alternative vulnerability inputs (V0-V4): agreement with canonical ranking and certified dominance.",
             ["results/robustness/vulnerability_comparison.csv"], False)


@safe
def fig15_joint():
    j = pd.read_csv(RES / "robustness/joint_uncertainty.csv")
    piv3 = j.pivot_table(index="anchors", columns=["w_rate", "spi_points"], values="top3_canonical_robust", aggfunc="first").astype(float)
    piv10 = j.pivot_table(index="anchors", columns=["w_rate", "spi_points"], values="robust_top10_size", aggfunc="first").astype(float)
    fig, axs = plt.subplots(2, 1, figsize=(TWO, 3.4), gridspec_kw={"hspace": 0.35})
    for a, piv, t, cm in ((axs[0], piv3, "Canonical top-3 certified (1 = yes)", "Blues"), (axs[1], piv10, "Size of certified top-10 core", "Blues")):
        im = a.imshow(piv.values, aspect="auto", cmap=cm, vmin=0 if piv is piv3 else 0, vmax=1 if piv is piv3 else 10)
        a.set_yticks(range(len(piv.index))); a.set_yticklabels(piv.index, fontsize=6)
        a.set_xticks(range(piv.shape[1])); a.set_xticklabels([f"{w}|{s}" for w, s in piv.columns], rotation=90, fontsize=5)
        a.set_title(t, loc="left"); a.grid(False); plt.colorbar(im, ax=a, fraction=0.02, pad=0.01)
        for (yy, xx), v in np.ndenumerate(piv.values):
            a.text(xx, yy, f"{v:.0f}", ha="center", va="center", fontsize=4.5, color="white" if v > (0.5 if piv is piv3 else 6) else INK)
    axs[0].set_xticklabels([])
    axs[1].set_xlabel("rate weight | SPI box (+- points)")
    save(fig, "fig15_joint_uncertainty", False, "Joint uncertainty (80 certified configurations: anchors x rate weight x SPI box).",
         ["results/robustness/joint_uncertainty.csv"], "conditions under which top-3/top-10 lose robustness")


@safe
def fig16_rank_intervals():
    rk = pd.read_csv(RES / "certification/rank_certificates.csv")
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    order = list(fr.sort_values("rank").index)
    fig, ax = plt.subplots(figsize=(ONE, 4.6))
    for k, (s, c, off, lab) in enumerate([("fixed_vulnerability", CAT[0], -0.17, "Fixed SPI"), ("vulnerability_box_0.005", CAT[1], 0.17, "SPI +- 0.5 point")]):
        g = rk[rk.setting == s].set_index("region").loc[order]
        y = np.arange(len(order)) + off
        ax.hlines(y, g.best_rank_bound - 0.3, g.worst_rank_bound + 0.3, color=c, lw=3, label=lab)
    ax.plot(fr.loc[order, "rank"], np.arange(len(order)), "|", color=INK, ms=6, label="Point rank")
    ax.axvspan(0.5, 10.5, color=GRID, alpha=0.35, lw=0)
    ax.set_yticks(range(len(order))); ax.set_yticklabels([names()[r] for r in order], fontsize=6); ax.invert_yaxis()
    ax.set_xlabel("Certified rank interval (both endpoints attained)"); ax.legend(frameon=False, loc="lower right", fontsize=6)
    ax.grid(axis="y", visible=False)
    save(fig, "fig16_certified_rank_intervals", False, "Certified rank intervals over the admissible set at fixed SPI and with an SPI box of +-0.5 point; every endpoint is attained by an exact integer witness. Shaded: top-10 positions.",
         ["results/certification/rank_certificates.csv", "data/mcdm_v2_final/final_ranking.csv"], "exact rank intervals")


@safe
def fig17_dominance_matrix():
    from tcus.provenance import load_enriched   # enriched certificates of the current certification run
    d, _ = load_enriched(RES / "certification"); d = d[d.setting == "fixed_vulnerability"]
    fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    order = list(fr.sort_values("rank").index); n = len(order); idx = {r: k for k, r in enumerate(order)}
    M = np.zeros((n, n))
    code = {"dominance_certified": 3, "equality_certified": 2, "incomparability_by_feasible_reversal": 1, "nondominance_demonstrated_by_witness": 0}
    for _, r in d.iterrows():
        M[idx[r.a], idx[r.b]] = code.get(r.final_classification, -1)
    from matplotlib.colors import ListedColormap
    cmap = ListedColormap(["#ffffff", CAT[1], CAT[3], CAT[0]])
    fig, ax = plt.subplots(figsize=(ONE, ONE))
    ax.imshow(M, cmap=cmap, vmin=0, vmax=3); ax.grid(False)
    ax.set_xticks(range(n)); ax.set_yticks(range(n))
    ax.set_xticklabels([names()[r] for r in order], rotation=90, fontsize=4.5); ax.set_yticklabels([names()[r] for r in order], fontsize=4.5)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=CAT[0], label="row dominates column"), Patch(color=CAT[3], label="certified equality"),
                       Patch(color=CAT[1], label="incomparable (reversals)")], frameon=False, fontsize=5.5, loc="upper right", bbox_to_anchor=(1.0, -0.25), ncol=1)
    save(fig, "fig17_dominance_matrix", False, "Certified robust dominance at fixed SPI (rows dominate columns); regions ordered by TCUS.",
         ["results/certification/dominance_certificates.csv"], "496 pairs: 488 dominance, 1 equality, 7 incomparable (992 directed comparisons)")


@safe
def fig18_topk_core():
    p = pd.read_csv(RES / "robustness/spi_perturbation.csv")
    rk_sets = []
    fig, ax = plt.subplots(figsize=(ONE, 2.2))
    ks = [3, 5, 10]
    for c, k in zip(CAT, ks):
        col = {3: "robust_top3", 5: "robust_top5"}.get(k)
        vals = p[col].fillna("").map(lambda s: len([x for x in str(s).split(";") if x])) if col else p["robust_top10_size"]
        ax.plot(p["spi_points"], vals, marker="o", ms=3, color=c, label=f"top-{k}")
    ax.set_xlabel("SPI perturbation box (+- points)"); ax.set_ylabel("Regions certified in robust top-k")
    ax.legend(frameon=False)
    save(fig, "fig18_robust_topk_core", False, "Size of the certified robust top-k core as the SPI box widens.",
         ["results/robustness/spi_perturbation.csv"], "robust core composition")


@safe
def fig19_scalability():
    s = pd.read_csv(RES / "scalability/scalability_summary.csv")
    fig, axs = plt.subplots(1, 2, figsize=(TWO, 2.1))
    u = s[s.scale.str.startswith("administrative") | s.scale.str.startswith("neighbourhoods")].copy()
    u["total"] = u[["time_extremes_s", "time_dominance_s", "time_ranks_s"]].sum(axis=1)
    g = u.groupby("units")["total"].median()
    axs[0].plot(g.index, g.values, marker="o", ms=3, color=CAT[0]); axs[0].set_xscale("log"); axs[0].set_yscale("log")
    axs[0].set_xlabel("Territorial units"); axs[0].set_ylabel("Certification wall time (s)")
    m = s[s.scale.str.startswith("masked") | s.scale.str.startswith("real")].dropna(subset=["lp_time_median_s"])
    axs[1].plot(m["variables"], m["lp_time_median_s"], "o", color=CAT[1], ms=4)
    axs[1].set_xlabel("Variables in the admissible set"); axs[1].set_ylabel("Median exact LP time (s)")
    save(fig, "fig19_scalability", False, "Scalability: certification time vs number of territorial units (regions; neighbourhood stress test) and exact LP time vs admissible-set size.",
         ["results/scalability/scalability_summary.csv"], "scaling")


@safe
def fig20_21_strategies():
    c = pd.read_csv(RES / "scalability/solver_calls.csv"); t = pd.read_csv(RES / "scalability/speedup_results.csv")
    fig, ax = plt.subplots(figsize=(ONE, 1.9))
    ax.barh(c.strategy, c.solver_calls_total, color=CAT[0], height=0.55); ax.set_xlabel("Solver calls"); ax.grid(axis="y", visible=False)
    save(fig, "fig20_solver_calls_by_strategy", True, "Number of LP calls by certification strategy.", ["results/scalability/solver_calls.csv"], "solver calls")
    fig, ax = plt.subplots(figsize=(ONE, 1.9))
    ax.barh(t.strategy, t.wall_time_s, color=CAT[1], height=0.55); ax.set_xlabel("Wall time (s)"); ax.grid(axis="y", visible=False)
    save(fig, "fig21_time_by_strategy", True, "Wall time by certification strategy (measured with other experiments running concurrently).",
         ["results/scalability/speedup_results.csv"], "time")


@safe
def figS_sampling():
    d = pd.read_csv(RES / "robustness/sampling_diagnostics.csv")
    fig, ax = plt.subplots(figsize=(ONE, 2.2))
    ax.scatter(d["canonical_range_coverage"], d["rhat_4chains"], s=12, color=CAT[0])
    ax.axhline(1.01, color=INK2, ls="--", lw=0.6); ax.set_xlabel("Share of exact NoCollection range visited (canonical chain)")
    ax.set_ylabel("R-hat (4 independent chains)")
    save(fig, "figS1_sampling_diagnostics", True, "Sampler diagnostics by region: exact-range coverage of the canonical chain and R-hat of four independent chains.",
         ["results/robustness/sampling_diagnostics.csv"], "sampling is not exhaustive")


# ======================================================================= tables
def tables():
    r = pd.read_csv(ROOT / "data/census_v2/suppression_residuals_by_category.csv", encoding="utf-8-sig")
    t = r[["categoria", "T_sidra", "K_setores_publicado", "R_residual", "n_celulas_X"]].rename(columns={
        "categoria": "Category", "T_sidra": "SIDRA total", "K_setores_publicado": "Published tract sum", "R_residual": "Residual", "n_celulas_X": "Suppressed cells"})
    t.loc[len(t)] = ["Total", t["SIDRA total"].sum(), t["Published tract sum"].sum(), t["Residual"].sum(), t["Suppressed cells"].sum()]
    table(t, "tab01_reconciliation_by_category", False, "Municipal reconciliation by disposal category (occupied permanent households).",
          ["data/census_v2/suppression_residuals_by_category.csv"])
    rk = pd.read_csv(RES / "certification/rank_certificates.csv"); fr = pd.read_csv(ROOT / "data/mcdm_v2_final/final_ranking.csv", index_col=0)
    a = rk[rk.setting == "fixed_vulnerability"].set_index("region"); b = rk[rk.setting != "fixed_vulnerability"].set_index("region")
    top = fr.sort_values("rank").head(10)
    t2 = pd.DataFrame({"Rank": top["rank"].values, "Region": [names()[r] for r in top.index], "TCUS": top["TCUS"].round(3).values,
                       "Interval (fixed SPI)": [f"{a.loc[r,'best_rank_bound']}-{a.loc[r,'worst_rank_bound']}" for r in top.index],
                       "Interval (SPI +-0.5)": [f"{b.loc[r,'best_rank_bound']}-{b.loc[r,'worst_rank_bound']}" for r in top.index]})
    table(t2, "tab02_top10_certified_intervals", False, "Top-ten TCUS and certified rank intervals (all endpoints attained by exact witnesses).",
          ["results/certification/rank_certificates.csv", "data/mcdm_v2_final/final_ranking.csv"])
    # unordered pairs (496) and directed comparisons (992 = 2 x 496) side by side; written by experiments/certification/pairwise_classification.py
    sm = pd.read_csv(RES / "certification/directed_comparison_summary.csv")
    t3 = sm.pivot(index="pair_class", columns="setting", values=["unordered_pairs", "directed_comparisons"])
    t3.columns = [f"{a} ({'fixed SPI' if b == 'fixed_vulnerability' else 'SPI +-0.5'})" for a, b in t3.columns]
    t3 = t3.reindex(["dominance", "equality", "incomparability", "TOTAL"]).reset_index()
    t3["directed classes"] = t3.pair_class.map({"dominance": "dominance certified + converse non-dominance by witness",
                                                "equality": "equality certified (both directions)",
                                                "incomparability": "feasible reversal (both directions)", "TOTAL": "0 inconclusive"})
    table(t3, "tab03_directed_comparisons_by_class", False,
          "Classification of the 496 unordered region pairs and of the 992 directed comparisons (exact rational arithmetic; no tolerance). "
          "Each unordered pair corresponds to exactly two directed comparisons.",
          ["results/certification/directed_comparison_summary.csv", "results/certification/dominance_certificates.csv"])
    iv = pd.read_csv(RES / "certification/independent_verification_bounds.csv")
    t4 = pd.DataFrame([{"Check": "Region bounds (33 regions x N/H x min/max)", "Problems": len(iv), "HiGHS = network simplex = CBC": int(iv.agree.sum()),
                        "Dual certificates valid": int(iv.highs_certified.sum())}])
    table(t4, "tab04_independent_verification", True, "Independent verification of region bounds by three solvers.", ["results/certification/independent_verification_bounds.csv"])
    dec = pd.read_csv(RES / "certification/dominance_change_decomposition.csv")
    table(dec, "tab05_dominance_464_to_488", False, "Decomposition of the change from 464 to 488 dominance relations.", ["results/certification/dominance_change_decomposition.csv"])
    hs = pd.read_csv(RES / "certification/suppression_hypothesis_sensitivity.csv")
    cols = ["hypothesis", "fixed_dominance", "fixed_nondominated", "fixed_robust_top3", "fixed_robust_top10_size", "box_dominance", "box_robust_top5", "fixed_inconclusive"]
    table(hs[cols], "tab06_suppression_hypotheses", False, "Influence of the suppression hypotheses on certified results.", ["results/certification/suppression_hypothesis_sensitivity.csv"])
    bl = pd.read_csv(RES / "baselines/baseline_results.csv")
    bl.insert(0, "method_id", bl.method.map(label))
    table(bl[["method_id", "method", "municipal_total_deviation_33RA", "regions_outside_identified_set", "kendall_tau_b", "interval_dominance_relations_conservative",
              "mean_rank_interval_width_conservative", "time_s"]], "tab07_baselines_real_data", False, "Baselines on the real suppressed data (no reference values exist; errors are not computed).",
          ["results/baselines/baseline_results.csv"])
    ab = pd.read_csv(RES / "baselines/ablation_results.csv")
    table(ab[["comparison", "kendall_tau_b", "jaccard_top10", "mean_abs_rank_shift", "n_changed"]], "tab08_ablation", False,
          "Ablation on real data: one component changed at a time.", ["results/baselines/ablation_results.csv"])
    if (RES / "baselines/masking_summary.csv").exists():
        ms = pd.read_csv(RES / "baselines/masking_summary.csv")
        cols = [c for c in ["mechanism", "level", "method", "n_seeds", "rate_MAE_median", "kendall_tau_b_median", "jaccard_top10_median",
                            "coverage_rate_min" if "coverage_rate_min" in ms.columns else "coverage_rate_median", "certified_share_of_true_order_median", "false_certifications_mean"] if c in ms.columns]
        ms.insert(3, "method_id", ms.method.map(label)); cols.insert(2, "method_id")
        table(ms[cols], "tabS1_masking_summary", True, "Masking validation: medians by mechanism, level and method (RULE_k at 30% is structurally infeasible and absent). B5-conservative is the benchmark variant of B5 (conservative rate bounds), not B5-full.", ["results/baselines/masking_summary.csv"])
        st = pd.read_csv(RES / "baselines/statistical_tests.csv")
        st["method_a_id"] = st.method_a.map(label); st["method_b_id"] = st.method_b.map(label)
        table(st[["hypothesis", "method_a_id", "method_b_id", "mechanism", "level", "n_pairs", "median_diff", "ci95_low", "ci95_high", "rank_biserial", "p_holm", "supported_at_0.05_holm"]],
              "tabS2_statistical_tests", True, "Paired tests (Wilcoxon, Holm within hypothesis) and effect sizes.", ["results/baselines/statistical_tests.csv"], floatfmt=4)
    v = pd.read_csv(RES / "robustness/vulnerability_comparison.csv")
    table(v[["configuration", "kendall_tau_b_vs_canonical", "jaccard_top10_vs_canonical", "certified_dominance", "nondominated", "robust_top3", "robust_top10_size",
             "pearson_with_rate", "VIF_two_criteria"]], "tab09_vulnerability_variants", False, "Alternative vulnerability inputs (certified).", ["results/robustness/vulnerability_comparison.csv"])
    n = pd.read_csv(RES / "robustness/normalization_sensitivity.csv")
    table(n[["configuration", "evidence_type", "kendall_tau_b_vs_canonical", "certified_dominance", "inconclusive_directed", "robust_top3", "robust_top10_size", "mean_rank_interval_width"]],
          "tab10_normalizations", False, "Normalisations: certified (frozen parameters) vs observed (recomputed).", ["results/robustness/normalization_sensitivity.csv"])
    q = pd.read_csv(RES / "robustness/quantile_sensitivity.csv")
    table(q[["configuration", "rate_anchor_low", "rate_anchor_high", "kendall_tau_b_vs_canonical", "certified_dominance", "nondominated", "robust_top3"]],
          "tabS3_anchor_quantiles", True, "Anchor quantiles and anchor source.", ["results/robustness/quantile_sensitivity.csv"], floatfmt=4)
    p = pd.read_csv(RES / "robustness/spi_perturbation.csv")
    table(p[["spi_points", "delta_normalised_vulnerability_unclipped", "certified_dominance", "nondominated", "robust_top3", "robust_top5", "robust_top10_size", "mean_rank_interval_width"]],
          "tab11_spi_perturbation", False, "SPI perturbation boxes (certified).", ["results/robustness/spi_perturbation.csv"])
    sr = pd.read_csv(RES / "robustness/ranking_stability_regions.csv")
    table(sr[sr.quantity.isin(["robust_top3", "nondominated", "dominance_valid_for_all_weights_in_interval"])], "tab12_weight_stability_regions", False,
          "Weight stability regions (certified).", ["results/robustness/ranking_stability_regions.csv"])
    if (RES / "scalability/scalability_summary.csv").exists():
        s = pd.read_csv(RES / "scalability/scalability_summary.csv")
        table(s, "tabS4_scalability", True, "Scalability measurements.", ["results/scalability/scalability_summary.csv"])
        c = pd.read_csv(RES / "scalability/solver_calls.csv")
        table(c, "tabS5_solver_calls", True, "Solver calls by strategy.", ["results/scalability/solver_calls.csv"])


def main():
    base = ROOT / "data/mcdm_v2/base_mcdm_v2.csv"
    if not base.exists():   # not distributed publicly (provenance/not_distributed.json)
        raise SystemExit(f"{base.relative_to(ROOT)} is needed by several figures and is not distributed publicly; "
                         "it is a restricted input (disclosure control), so the figures cannot be rebuilt from the "
                         "public package; the distributed figures and tables are the reference outputs "
                         "(results/figure_manifest.csv, results/table_manifest.csv)")
    sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(ROOT / "src"))
    for f in [fig01_architecture, fig02_flowchart, fig03_published_vs_reconciled, fig04_category_impact, fig05_indicator_distribution,
              fig06_baselines_real, fig07_masking_errors, fig08_masking_intervals, fig09_ablation, fig10_ranking_comparison,
              fig11_weights, fig12_normalization, fig13_anchors, fig14_vulnerability, fig15_joint, fig16_rank_intervals,
              fig17_dominance_matrix, fig18_topk_core, fig19_scalability, fig20_21_strategies, figS_sampling]:
        f()
    tables()
    pd.DataFrame(FMAN).to_csv(RES / "figure_manifest.csv", index=False, lineterminator=chr(10))
    pd.DataFrame(TMAN).to_csv(RES / "table_manifest.csv", index=False, lineterminator=chr(10))
    fm = pd.DataFrame(FMAN)
    print(fm.status.value_counts().to_dict()); print(fm[fm.status != "produced"][["figure", "caption"]].to_string())
    print(len(TMAN), "tables")


if __name__ == "__main__":
    main()
