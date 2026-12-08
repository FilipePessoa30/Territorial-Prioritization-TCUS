# Mathematical validation of the certified results

## 1. Admissible set

For suppressed tract–category cells $(s,c)\in S$ with integer bounds $L_{sc}\le U_{sc}$, category residuals $R_c=T_c-K_c$ (SIDRA total minus published tract sum) and tract residuals $r_s=\text{v0007}_s-\text{published}_s$,
$$\mathcal X=\{x\in\mathbb Z^{S}: L\le x\le U,\ \textstyle\sum_{s}x_{sc}=R_c\ \forall c,\ \sum_c x_{sc}\le r_s\ \forall s\}.$$
Bounds (IBGE Methodological Note 06, p. 28, as implemented): partial rows $[1,\min(2,r_s)]$; fully masked rows $[0,\min(r_s,R_c)]$. Note 06 does not mention complementary suppression; this is a hypothesis (sensitivity analysis in `suppression_hypothesis_sensitivity.csv`, produced by `experiments/certification/hypothesis_sensitivity.py`).

**Proposition 1 (integrality).** The constraint matrix $A=[A_{\text{cat}};A_{\text{tract}}]$ has exactly two non-zero entries (both $+1$) in every column, one in the category block and one in the tract block. It is the incidence matrix of a bipartite graph and therefore totally unimodular (Heller–Tompkins / Hoffman–Kruskal). With integer $L,U,R,r$, the polyhedron $P=\{x: L\le x\le U, A_{\text{cat}}x=R, A_{\text{tract}}x\le r\}$ is integral. *Consequence:* for every linear objective, $\min/\max_{x\in\mathcal X}c^\top x=\min/\max_{x\in P}c^\top x$ and an optimal vertex is an integer point of $\mathcal X$. The MILPs of the canonical code can be solved as LPs without loss of exactness.

**Proposition 2 (certificate).** For any $y\in\mathbb R^6$ and $\mu\le 0$ (tract rows), weak duality with box constraints gives, for every $x\in P$,
$$c^\top x\ \ge\ y^\top R+\mu^\top r+\textstyle\sum_j \min(d_jL_j,d_jU_j),\qquad d=c-A_{\text{cat}}^\top y-A_{\text{tract}}^\top\mu .$$
The multipliers are taken from the solver and converted *exactly* to rationals; any rounding only weakens the bound, never invalidates it. If $c$ has common denominator $D$, all values $c^\top x$ on $\mathcal X$ are multiples of $1/D$; hence a bound $>v-1/D$ together with an integer witness of value $v$ proves that $v$ is the exact optimum. All 132 region-count problems and all Dinkelbach steps were certified this way (max |primal − dual bound| = 6.4e-15).

## 2. Exact rate extremes

$p_i(x)=N_i(x)/H_i(x)$ with $N_i,H_i$ affine in $x$ and $H_i>0$ on $\mathcal X$. Linear-fractional optimisation over the integral polytope $P$ attains its optimum at a vertex (quasi-linearity), i.e. at an integer point. Dinkelbach's method solves $F(\lambda)=\min_x N_i(x)-\lambda H_i(x)$; at $\lambda^\*=p_i(x^\*)$, $F(\lambda^\*)=0$ is proven by the certificate of Proposition 2 (exact rational $\lambda$). The witness $x^\*$ attains $\lambda^\*$. Exact extremes are at least 99.47% of the conservative upper bound $N^{\max}/H^{\min}$ used by the canonical code (median 99.98%).

## 3. Score, dominance and ranking

TCUS: $s_i(x)=w_n\,g(p_i(x))+w_v\,h(v_i)$ with $g(p)=\text{clip}((p-a)/(b-a),0,1)$, $h(v)=\text{clip}((v-c)/(d-c),0,1)$, fixed anchors (canonical floating anchors converted exactly to rationals; $v_i=1-\text{SPI}_i/100$ as an exact decimal). $s_i$ depends on $x$ only through $p_i$ and is non-decreasing in it.

**Definitions.** Weak robust dominance $a\succeq_R b$: $s_a(x)\ge s_b(x)\ \forall x\in\mathcal X$. Robust dominance $a\succ_R b$: $a\succeq_R b$ and $\exists x: s_a(x)>s_b(x)$. Certified equality: $a\succeq_R b$ and $b\succeq_R a$ (then $s_a\equiv s_b$ on $\mathcal X$). Incomparability: witnesses of both strict reversals. A directed comparison $a\to b$ is classified as (1) dominance certified, (2) non-dominance demonstrated by a witness ($\exists x: s_b(x)>s_a(x)$), (3) equality certified, (4) incomparability (reversals both ways), (5) inconclusive.

**Sufficient conditions used (all evaluated in exact arithmetic).**
- No reversal: $g(p_b^{\max})-g(p_a^{\min})\le \tfrac{w_v}{w_n}(h_a-h_b)$ with exact extremes; otherwise a certified LP relaxation $\max_x [N_b(x)/H_b^{\min}-N_a(x)/H_a^{\max}]=M$ gives $g(p_b)-g(p_a)\le M^+/(b-a)$ (valid because $g$ is non-decreasing and $1/(b-a)$-Lipschitz; used only for clipped-linear $g$).
- Reversal / strictness: an integer witness $x$ (LP or Dinkelbach optimum, verified feasible with integer arithmetic) whose exact scores satisfy the strict inequality.

**Ranking.** Competition ranking: $\text{rank}_i(x)=1+\#\{j: s_j(x)>s_i(x)\}$ (tied regions share the better position). Best attainable rank $=1+\min_x\#\{j:s_j>s_i\}$; worst $=1+\max_x\#\{j:s_j>s_i\}$. Outer bounds: best $\ge 1+\#\{j \text{ always strictly above}\}$, worst $\le 1+\#\{j \text{ possibly strictly above}\}$. An endpoint is **attained** when (i) at most one region is "sometimes above" (the corresponding pairwise witness realises it), or (ii) a joint integer witness realises exactly that count. **Robust top-$k$ core:** $\{i:\text{worst rank}_i\le k\}$.

**SPI box.** With $v_i\in[v_i-\delta,v_i+\delta]$ chosen independently per region, the most adverse endpoints for any set of comparisons are simultaneously attainable, so pairwise and joint statements remain exact. **Weight interval.** For fixed $x$, $s_a-s_b$ is affine in $w_n$; dominance at both endpoints of $[w_1,w_2]$ implies dominance for every $w$ in between.

## 4. Results (fixed SPI; `dominance_certificates.csv`, `rank_certificates.csv`)

- 992 directed comparisons: 488 dominance certified, 488 non-dominance by witness (the reverse directions), 14 incomparability (7 unordered pairs: Cidade de Deus–Complexo do Alemão, Bangu–Inhaúma, Vigário Geral–Centro, Ramos–Madureira, Ilha do Governador–Méier, Ilha do Governador–Santa Teresa, Méier–Santa Teresa), 2 equality (both directions of the single pair Botafogo–Lagoa: both scores are 0 on all of $\mathcal X$), **0 inconclusive**. In unordered pairs: 496 = 488 dominance + 1 equality + 7 incomparable; each unordered pair corresponds to exactly two directed comparisons (`pairwise_classification.csv`, `directed_comparison_summary.csv`). Per-region counts identical to the canonical file.
- Evidence: 967 comparisons decided by exact marginal bounds, 1,017 by integer witnesses (each comparison may use both). No LP relaxation was needed at fixed SPI.
- Rank intervals (fixed SPI): 32/32 intervals attained at both ends (best endpoints: 29 by single pairwise witnesses, 3 by joint witnesses; same for worst endpoints). Jacarezinho 1–1, Guaratiba 2–2, Rocinha 3–3, São Cristóvão 4–4, Santa Cruz 5–5, Pavuna 6–6, Portuária 7–7 (fixed SPI); with ±0.5 SPI point: São Cristóvão/Santa Cruz 4–5, Pavuna/Portuária 6–7 (both endpoints attained). These are **exact** intervals under the stated hypotheses, not conservative ones.
- With ±0.5 SPI point: 475 dominance, 475 converse non-dominance, 40 incomparable directed (20 pairs), 2 equality directed (1 pair), 0 inconclusive (496 = 475 + 1 + 20 unordered pairs); non-dominated set {Jacarezinho}.

## 5. Audit of the canonical implementation (`tools/mcdm_v2_final.py`)

| Issue | Why it is not rigorous | Effect after exact re-certification |
|---|---|---|
| Strictness of dominance inferred from conservative bounds ($s^{\max}_a>s^{\min}_b$) | bounds need not be attained jointly | none: all 488 relations have strict integer witnesses |
| Tolerance $10^{-9}$ in weak-dominance tests | a pair within $10^{-9}$ could be misclassified | none: exact arithmetic gives identical classes |
| MILP incumbent value used as an upper bound in `can_exceed` | valid only at zero optimality gap (HiGHS default relative gap $10^{-4}$) | none: by Proposition 1 the problem is an LP; exact certificates obtained |
| Rate bounds $N^{\min}/H^{\max}$, $N^{\max}/H^{\min}$ | conservative (not attained) | exact extremes now available; classifications unchanged |
| Rank-interval exactness relies on sampled witnesses with random SPI draws | witnesses are valid but not exhaustive | all 128 endpoints (64 intervals) re-certified with exact witnesses |

## 6. Change 464 → 488 (formal explanation; `dominance_change_decomposition.csv`)

The earlier pre-correction result (464 relations; non-dominated {Guaratiba, Jacarezinho}) used (i) independent category bounds without tract coupling and without the partial-row floor of 1, (ii) anchors estimated on the published (X = 0) scenario, and (iii) a closed-form proof that assumed decoupled categories (withdrawn). Re-applying the withdrawn rule: changing only the anchors gives 467 (Jacarezinho then dominates Guaratiba); changing only the bounds gives 489; both give 488 — equal to the exact certification. The old documentation is superseded and must not be cited.

## 7. Independent verification (`independent_verification.csv`)

132/132 region bounds agree across HiGHS (exact dual), exact network simplex (networkx, integer arithmetic, no HiGHS) and CBC branch-and-bound; 0 of 488 certified relations is reversed in any of the 10,000 admissible samples; the samples alone detect 499 reversals (the exact procedure finds 502; 3 reversals are invisible to sampling); 29/29 brute-force tests on artificial instances pass.

## 8. Scope of the guarantee

Certificates hold for the admissible set defined by the implemented reading of Note 06, for the fixed anchors, weights and SPI (or the stated boxes), and for TCUS. They do not extend to re-estimated or rank-based normalisations (only observed stability is reported for those), nor to other territorial units. They make no statement about the true suppressed values.
