# =====================================================================
# v12: run on dev, compare with v11, bucket the disagreements, run on test once
# Paste each "# %%" block into its own cell of the sNPS_PS_Validation notebook, in order.
#
# Needs in the notebook (all already there from the earlier tests):
#   scored_u, OUTPUT_DIR, BINARY_PATH, USER_DATA_DIR, PSRunner, the pipeline functions
#   (load_library, apply_library, score_predictions, run_ps_pipeline, normalize_verbatim, _d, SUBDRIVER_TO_DRIVER)
#   `rerun` = the re-run set built by cell 7 of pre_v12_checks.py (run that cell first)
# Files: sNPS_verbatim_tagging_prompt_v12.md next to the notebook (built by apply_v12_edits.py)
#
# Rules of the exercise
#   - v11 rows in the library are the frozen baseline. v12 rows are added beside them.
#   - Tune on DEV only. If you edit the prompt, change PV (v12b, v12c ...) so rows never mix.
#   - TEST is run once, with the final prompt. That is the number you report.
# =====================================================================


# %% 0. Settings and safety checks (run once per kernel)
import contextlib
import hashlib
import io

import numpy as np
import pandas as pd
from IPython.display import display

PROMPT_V12 = "sNPS_verbatim_tagging_prompt_v12.md"
PV, PV_BASE = "v12", "v11"
V12_JSONL = OUTPUT_DIR / f"ps_snps_{PV}.txt"
MD5_FILE = OUTPUT_DIR / f"{PV}_prompt.md5"

EXAMPLE_TEXTS = ["The customer service team was courteous", "客服同事好有禮貌"]   # the two worked examples in v12
SERVICE_RE = r"客戶服務|客服|customer service"
ATTITUDE_RE = r"服務態度|服务态度"
MDRI_SHARE = 0.8        # MDRi counts as inconsistent on a text when its most common tag set covers < 80% of that text + context

GROUPS = {"1.11": "B", "1.14": "B", "1.15": "B", "1.2": "B", "2.1": "J", "2.3": "J", "2.5": "J"}   # merged grain
# disagreement families that need a ruling (a disagreement counts when every differing code is inside one family)
FAMILIES = [("ruling: card 3.3/3.6", {"3.3", "3.6"}),
            ("ruling: staff 4.1/4.3", {"4.1", "4.3"}),
            ("ruling: 5.2 convention", {"5.2", "1.2", "2.5"}),
            ("ruling: brand 1.11/1.14/1.15/1.2", {"1.11", "1.14", "1.15", "1.2"})]
ORDER = ["agree", "prompt error", "ruling: brand 1.11/1.14/1.15/1.2", "ruling: 5.2 convention",
         "ruling: staff 4.1/4.3", "ruling: card 3.3/3.6", "MDRi inconsistent", "unexplained"]

assert "rerun" in globals(), "Run cell 7 of pre_v12_checks.py first (it builds `rerun`)."
prompt_text = open(PROMPT_V12, encoding="utf-8").read()
assert "T00015" in prompt_text and "(v12)" in prompt_text, "this is not the v12 prompt file"
print("prompt md5:", hashlib.md5(prompt_text.encode("utf-8")).hexdigest())


def to_drv(tags):
    return {SUBDRIVER_TO_DRIVER[c] for c in _d(tags) if c in SUBDRIVER_TO_DRIVER}


def merge_grain(tags):
    return {GROUPS.get(c, c) for c in _d(tags)}


# responses, keyed to the re-run set (group = service / control, split = dev / test; NaN = not re-run)
RR = (rerun.assign(_c=rerun["no_qtn_detail"].fillna("").astype(str).str.strip())
      [["_k", "_c", "group", "split"]].drop_duplicates(["_k", "_c"]))
S = scored_u.copy()
S["_k"] = S["verbatim"].map(normalize_verbatim)
S["_c"] = S["no_qtn_detail"].fillna("").astype(str).str.strip()
S = S.merge(RR, on=["_k", "_c"], how="left").reset_index(drop=True)
assert len(S) == len(scored_u), "the merge changed the number of rows"

# MDRi's own consistency on each text + context (needs >= 3 responses); NaN where it cannot be judged
_m = S["mdri_drivers"].apply(lambda x: frozenset(_d(x)))
_g = pd.DataFrame({"_k": S["_k"], "_c": S["_c"], "m": _m})
_n = _g.groupby(["_k", "_c"])["m"].transform("size")
_top = _g.groupby(["_k", "_c"])["m"].transform(lambda s: s.value_counts().iloc[0])
S["mdri_share"] = (_top / _n).where(_n >= 3)

# the worked examples must not be real verbatims
real = set(S["_k"].str.lower())
bad = [e for e in EXAMPLE_TEXTS if normalize_verbatim(e).lower() in real]
assert not bad, f"a worked example in the prompt is also a real verbatim, rewrite it: {bad}"

print(S.groupby(["group", "split"], dropna=False).size().unstack())


# %% 1. DEV run: tags the dev keys with v12 (adds v12 rows to the library, v11 stays)
def run_split(split_name):
    u = S[S["split"] == split_name].drop_duplicates(["_k", "_c"])[["verbatim", "no_qtn", "no_qtn_detail"]]
    print(f"{split_name}: {len(u)} unique keys, about {len(u) / 50 * 48 / 3600:.1f} hours at 48 s per 50 keys")
    runner = PSRunner(BINARY_PATH, output_path=V12_JSONL, user_data_dir=USER_DATA_DIR)
    _, flagged = run_ps_pipeline(u, PROMPT_V12, runner, prompt_version=PV)
    return flagged


flagged_dev = run_split("dev")
MD5_FILE.write_text(hashlib.md5(prompt_text.encode("utf-8")).hexdigest())     # remembers which prompt ran on dev
flagged_dev


# %% 2. Helpers for the comparison (definitions only)
def with_tags(rows, pv, lib):
    with contextlib.redirect_stdout(io.StringIO()):          # apply_library warns about every untagged row
        return apply_library(rows, lib, pv)


def score(rows, pv, lib):
    return score_predictions(with_tags(rows, pv, lib))


def odd_one_out(tagged):
    """(text, context) pairs whose PS codes differ from the text's most common PS codes across banks.
    Bank NPS only: there the context is the bank, which must never change a code. Journey, Product and Channel
    contexts can legitimately differ (the codeframe defines some codes by question), so they are not judged here.
    Only the deviating contexts count as inconsistent; 3.1/3.4 are ignored because context may decide those."""
    d = tagged[tagged["llm_tags"].notna() & tagged["no_qtn"].eq("Bank NPS")].copy()
    d["_p"] = d["llm_tags"].apply(lambda x: frozenset(set(_d(x)) - {"3.1", "3.4"}))
    odd = set()
    for k, g in d.groupby("_k"):
        if g["_c"].nunique() < 2 or g["_p"].nunique() < 2:
            continue
        modal = g["_p"].value_counts().index[0]
        odd |= set(zip(g.loc[g["_p"] != modal, "_k"], g.loc[g["_p"] != modal, "_c"]))
    return odd


def buckets(s, odd):
    """One label per response. Order matters: prompt error first, then rulings, then MDRi noise, then the rest."""
    t = [set(_d(x)) for x in s["mdri_drivers"]]
    p = [set(_d(x)) for x in s["llm_tags"]]
    is_cs = s["verbatim"].str.contains(SERVICE_RE, case=False, regex=True).values
    is_att = s["verbatim"].str.contains(ATTITUDE_RE, regex=True).values
    flip = [(k, c) in odd for k, c in zip(s["_k"], s["_c"])]
    share = s["mdri_share"].values
    out = []
    for i, (a, b) in enumerate(zip(t, p)):
        if a == b:
            out.append("agree")
            continue
        wrong_service = "4.1" in a and "4.1" not in b and "2.5" in b      # staff theme tagged as general service
        if (is_cs[i] or is_att[i]) and wrong_service:
            out.append("prompt error")
            continue
        if flip[i]:
            out.append("prompt error")                                    # same text, different codes by context
            continue
        d = a ^ b
        fam = next((name for name, f in FAMILIES if d <= f and (name != "ruling: 5.2 convention" or "5.2" in d)), None)
        if fam:
            out.append(fam)
            continue
        out.append("MDRi inconsistent" if share[i] < MDRI_SHARE else "unexplained")
    return pd.Series(out, index=s.index)


def waterfall(s, odd):
    b = buckets(s, odd)
    return (b.value_counts(normalize=True).reindex(ORDER).fillna(0) * 100).round(1)


def say(name, w):
    ruling = w[[i for i in ORDER if i.startswith("ruling")]].sum() + w["MDRi inconsistent"]
    print(f"{name}: agreement {w['agree']}% | prompt error {w['prompt error']}% | "
          f"unclear ruling {ruling:.1f}% (of which MDRi inconsistent {w['MDRi inconsistent']}%) | "
          f"unexplained {w['unexplained']}%")


# %% 3. Compare v12 with v11 on one half (dev while tuning; test once at the end)
def compare(split_name):
    lib = load_library()
    rows = S[S["split"] == split_name].reset_index(drop=True)
    ok = (score(rows, PV_BASE, lib)["llm_tags"].notna() & score(rows, PV, lib)["llm_tags"].notna()).values
    if not ok.all():     # rejected or not-yet-run keys must not count as "wrong"
        print(f"{int((~ok).sum())} of {len(rows)} {split_name} responses lack {PV_BASE} or {PV} tags (rejected or not run): left out")
    rows = rows[ok].reset_index(drop=True)
    sa, sb = score(rows, PV_BASE, lib), score(rows, PV, lib)

    def per_response(s):
        return pd.DataFrame({
            "exact": s["exact_match"].values,
            "merged": [merge_grain(a) == merge_grain(b) for a, b in zip(s["mdri_drivers"], s["llm_tags"])],
            "driver": [to_drv(a) == to_drv(b) for a, b in zip(s["mdri_drivers"], s["llm_tags"])],
            "group": rows["group"].values})
    A, B = per_response(sa), per_response(sb)
    tab = pd.concat({PV_BASE: A.groupby("group").mean(), PV: B.groupby("group").mean()}, axis=1).round(3)
    tab[("n", "responses")] = A.groupby("group").size()
    print(f"--- {split_name}: service = the slice the fix targets, control = should not move")
    display(tab)
    print(f"fixed (v11 wrong, v12 right): {int(((A.exact == 0) & (B.exact == 1)).sum())} | "
          f"broken (v11 right, v12 wrong): {int(((A.exact == 1) & (B.exact == 0)).sum())}")

    cs = rows["verbatim"].str.contains(SERVICE_RE, case=False, regex=True).values

    def rate(tags, code):
        return round(float(np.mean([code in _d(x) for x in tags[cs]])), 3)
    display(pd.DataFrame({"mdri": {"4.1": rate(sa["mdri_drivers"], "4.1"), "2.5": rate(sa["mdri_drivers"], "2.5")},
                          PV_BASE: {"4.1": rate(sa["llm_tags"], "4.1"), "2.5": rate(sa["llm_tags"], "2.5")},
                          PV: {"4.1": rate(sb["llm_tags"], "4.1"), "2.5": rate(sb["llm_tags"], "2.5")}})
            .rename_axis("customer-service responses, share tagged").round(3))

    rr = S[S["group"].notna()]                                   # compare on the same keys for both versions
    t12 = with_tags(rr, PV, lib)
    has12 = t12["llm_tags"].notna().values
    fa = odd_one_out(with_tags(rr, PV_BASE, lib)[has12])
    fb = odd_one_out(t12[has12])
    print(f"texts with a context that gets different codes from the rest (re-run keys): "
          f"{PV_BASE} {len({k for k, _ in fa})} -> {PV} {len({k for k, _ in fb})}")
    print("disagreement buckets on this half, % of responses")
    display(pd.DataFrame({PV_BASE: waterfall(sa, fa), PV: waterfall(sb, fb)}))


compare("dev")


# %% 4. TEST run (once, with the frozen prompt) and the same comparison
frozen = MD5_FILE.read_text().strip()
assert hashlib.md5(open(PROMPT_V12, encoding="utf-8").read().encode("utf-8")).hexdigest() == frozen, \
    "the prompt changed since the dev run: give it a new PV (v12b ...) and re-run dev first"
flagged_test = run_split("test")
display(flagged_test)
compare("test")


# %% 5. The headline numbers for the write-up (full population, v12 shown as an estimate)
# v12 tags exist only for the re-run keys. Everywhere else the v11 tags stand in. This assumes v12 = v11 outside the
# service keys, which the control keys check, and it is conservative where the new context rule would also have helped.
lib = load_library()
s11 = with_tags(S, PV_BASE, lib)
s12 = with_tags(S, PV, lib)
hybrid = s11.copy()
hybrid["llm_tags"] = s12["llm_tags"].where(s12["llm_tags"].notna(), s11["llm_tags"])
n_missing = int(hybrid["llm_tags"].isna().sum())
if n_missing:
    print(f"Warning: {n_missing} responses have neither {PV} nor {PV_BASE} tags; they count as disagreement below")
sc11, sc12 = score_predictions(s11), score_predictions(hybrid)
w11 = waterfall(sc11, odd_one_out(s11))
w12 = waterfall(sc12, odd_one_out(hybrid))
display(pd.DataFrame({f"{PV_BASE} (internal)": w11, f"{PV} (estimate)": w12}))
say(PV_BASE, w11)
say(PV, w12)


def delta_estimate(n_boot=2000, seed=0):
    """v12 minus v11 exact match over the whole population, measured on the TEST half only (the dev half was tuned on)."""
    rows = S[S["split"] == "test"].reset_index(drop=True)
    d = pd.DataFrame({"delta": score(rows, PV, lib)["exact_match"].values - score(rows, PV_BASE, lib)["exact_match"].values,
                      "group": rows["group"].values, "key": (rows["_k"] + "||" + rows["_c"]).values})
    share_svc = float((S["group"] == "service").mean())          # service responses; everything else follows the control keys
    per = {g: d[d["group"] == g].groupby("key")["delta"].agg(["sum", "size"]) for g in ("service", "control")}

    def est(parts):
        m = {g: p["sum"].sum() / p["size"].sum() for g, p in parts.items()}
        return share_svc * m["service"] + (1 - share_svc) * m["control"]
    rng = np.random.default_rng(seed)
    boots = [est({g: p.iloc[rng.integers(0, len(p), len(p))] for g, p in per.items()}) for _ in range(n_boot)]
    return est(per), *np.percentile(boots, [5, 95])


pt, lo, hi = delta_estimate()
base = float(sc11["exact_match"].mean())
print(f"{PV_BASE} exact {base:.1%} -> {PV} estimate {base + pt:.1%} (change {pt * 100:+.1f} points, 90% range {lo * 100:+.1f} to {hi * 100:+.1f})")


# %% 6. Check the buckets with people (the buckets are rules on code pairs, not verdicts)
def review_sample(s, odd, per_bucket=40, seed=1):
    b = buckets(s, odd)
    d = s.assign(bucket=b)
    d = d[d["bucket"] != "agree"]
    parts = [g.sample(min(per_bucket, len(g)), random_state=seed) for _, g in d.groupby("bucket")]
    out = pd.concat(parts)[["bucket", "verbatim", "no_qtn_detail", "mdri_drivers", "llm_tags"]]
    out["reviewer_verdict"] = ""        # fill in: PS wrong | MDRi wrong | both defensible
    return out


path = OUTPUT_DIR / f"{PV}_bucket_review.csv"
review_sample(hybrid, odd_one_out(hybrid)).to_csv(path, index=False, encoding="utf-8-sig")
print("review file:", path, "(contains verbatims: keep it local)")

# after two people have filled reviewer_verdict:
# r = pd.read_csv(path); display(pd.crosstab(r["bucket"], r["reviewer_verdict"], normalize="index").round(2))
# What good looks like: "prompt error" -> mostly "PS wrong"; "ruling: ..." -> mostly "both defensible";
# "MDRi inconsistent" -> mostly "MDRi wrong" or "both defensible"; "unexplained" -> a mix, and the share to shrink next.


# %% 7. 3.3 vs 3.6 by survey question (uses the v11 tags in scored_u; the codeframe defines 3.3 per question)
# Bank NPS: rewards as part of overall value | Journey: effort to manage / register / redeem | Channel: finding or using rewards digitally
t33 = [("3.3" in _d(a)) for a in S["mdri_drivers"]]
p33 = [("3.3" in _d(b)) for b in S["llm_tags"]]
view = S.assign(mdri_33=t33, ps_33=p33)
display(view[view["mdri_33"]].groupby("no_qtn").agg(mdri_3_3=("mdri_33", "size"), ps_also_3_3=("ps_33", "mean")).round(3))
swap = [("3.3" in _d(a)) and ("3.6" in _d(b)) and ("3.3" not in _d(b)) and ("3.6" not in _d(a))
        for a, b in zip(S["mdri_drivers"], S["llm_tags"])]
x = S[swap]
print("MDRi 3.3 -> PS 3.6, by survey question:")
display(x.groupby("no_qtn").size())
for label, pat in [("quota", r"額度|限額|额度|限额"), ("miles", r"miles|里數|里数|哩"),
                   ("instalment", r"分期"), ("merchant acceptance", r"商戶|商户|接受")]:
    sub = x[x["verbatim"].str.contains(pat, case=False, regex=True)]
    print(f"--- {label}: {len(sub)} of those responses")
    display(sub.groupby("no_qtn").size())


# %% 8. Inspect one half: what v12 fixed and broke, and what sits in "unexplained" (no PS calls, a minute to run)
from collections import Counter


def inspect_half(split_name="dev", n_show=25, seed=0):
    lib = load_library()
    rows = S[S["split"] == split_name].reset_index(drop=True)
    ok = (score(rows, PV_BASE, lib)["llm_tags"].notna() & score(rows, PV, lib)["llm_tags"].notna()).values
    rows = rows[ok].reset_index(drop=True)                     # same order of steps as compare()
    sa, sb = score(rows, PV_BASE, lib).reset_index(drop=True), score(rows, PV, lib).reset_index(drop=True)
    assert len(sa) == len(sb) == len(rows) and (sa["verbatim"].values == sb["verbatim"].values).all(), \
        "v11 and v12 rows are not lined up"
    t = [set(_d(x)) for x in sa["mdri_drivers"]]
    p11 = [set(_d(x)) for x in sa["llm_tags"]]
    p12 = [set(_d(x)) for x in sb["llm_tags"]]
    e11, e12 = sa["exact_match"].astype(int).values, sb["exact_match"].astype(int).values
    fixed = [int(i) for i in np.where((e11 == 0) & (e12 == 1))[0]]      # same definition as compare()
    broken = [int(i) for i in np.where((e11 == 1) & (e12 == 0))[0]]
    chk = [i for i in range(len(t)) if (p11[i] == t[i]) != bool(e11[i])]
    if chk:
        print(f"warning: exact_match and a plain set comparison disagree on {len(chk)} v11 rows (e.g. sentiment-blind or "
              "normalisation differences); the counts above follow exact_match, as in compare()")

    def codes(idx, pred):       # +X = PS tagged X and MDRi did not | -X = MDRi has X and PS missed it
        c = Counter()
        for i in idx:
            c.update("+" + k for k in pred[i] - t[i])
            c.update("-" + k for k in t[i] - pred[i])
        return pd.Series(c, dtype=int)
    tab = pd.concat({"fixed by v12": codes(fixed, p11), "broken by v12": codes(broken, p12)}, axis=1).fillna(0).astype(int)
    tab["net"] = tab.iloc[:, 0] - tab.iloc[:, 1]
    tab = tab.sort_values("net")
    print(f"{split_name}: {len(fixed)} fixed | {len(broken)} broken. By code (worst first, then best):")
    display(pd.concat([tab.head(8), tab.tail(8)]).loc[lambda d: ~d.index.duplicated()])
    print("a sample of the BROKEN responses (v11 matched MDRi, v12 does not):")
    display(sb.iloc[broken][["verbatim", "no_qtn", "mdri_drivers"]].assign(
        v11=[sa["llm_tags"].iloc[i] for i in broken], v12=[sb["llm_tags"].iloc[i] for i in broken])
        .sample(min(n_show, len(broken)), random_state=seed))

    odd = odd_one_out(with_tags(S[S["group"].notna()], PV, lib))
    b = buckets(sb, odd)
    u = sb[b == "unexplained"]
    print(f"UNEXPLAINED under {PV}: {len(u)} of {len(sb)} responses ({len(u) / len(sb):.1%}), "
          f"{len(u) / max(1, int((b != 'agree').sum())):.0%} of all disagreements")

    def sig(a, c):
        a, c = set(_d(a)), set(_d(c))
        return (", ".join(sorted(a - c)) or "-", ", ".join(sorted(c - a)) or "-")
    sigs = pd.Series([sig(a, c) for a, c in zip(u["mdri_drivers"], u["llm_tags"])])
    top = sigs.value_counts().head(15)
    display(pd.DataFrame({"MDRi only": [k[0] for k in top.index], "PS only": [k[1] for k in top.index],
                          "responses": top.values, "share of unexplained": (top.values / len(u)).round(3)}))
    for k in top.index[:5]:
        ex = u[[s_ == k for s_ in sigs]]
        print(f"--- MDRi only [{k[0]}] vs PS only [{k[1]}]")
        display(ex[["verbatim", "no_qtn", "mdri_drivers", "llm_tags"]].sample(min(6, len(ex)), random_state=seed))
    print("note: 'MDRi inconsistent' can only be judged on texts that repeat 3+ times, so it is a floor, not a measure.")


inspect_half("dev")


# %% 9. Three quick checks on one half: MDRi vs v11 vs v12 code shares (no PS calls)
def _aligned(split_name):
    """Responses that have both v11 and v12 tags, as two row-aligned tables (v11, v12)."""
    lib = load_library()
    rows = S[S["split"] == split_name].reset_index(drop=True)
    ok = (score(rows, PV_BASE, lib)["llm_tags"].notna() & score(rows, PV, lib)["llm_tags"].notna()).values
    rows = rows[ok].reset_index(drop=True)
    a, b = score(rows, PV_BASE, lib).reset_index(drop=True), score(rows, PV, lib).reset_index(drop=True)
    assert len(a) == len(b) == len(rows) and (a["verbatim"].values == b["verbatim"].values).all(), "rows not lined up"
    return lib, rows, a, b


def _share(tags, code, m):
    return round(float(np.mean([code in _d(x) for x in tags[m]])), 3) if m.sum() else float("nan")


def code_share_checks(split_name="dev"):
    _, _, sa, sb = _aligned(split_name)
    v = sa["verbatim"]

    def check(label, mask, codes):
        print(f"--- {label}: {int(mask.sum())} responses (share tagged with each code)")
        display(pd.DataFrame({c: {"MDRi": _share(sa["mdri_drivers"], c, mask),
                                  PV_BASE: _share(sa["llm_tags"], c, mask),
                                  PV: _share(sb["llm_tags"], c, mask)} for c in codes}))
    svc = v.str.contains(SERVICE_RE, case=False, regex=True).values
    check("service texts", svc, ["2.4", "2.5", "4.1", "4.3"])
    check("short generic service verdicts (15 chars or fewer)", svc & (v.str.len() <= 15).values, ["2.5", "4.1", "4.3"])
    check("interface / user friendly", v.str.contains("介面|界面|interface|user.?friendly", case=False, regex=True).values,
          ["2.1", "2.3"])


code_share_checks("dev")


# %% 10. Audit trail: one row per response with both versions' tags, the status and the bucket (the way back later)
# Contains customer verbatims: keep the CSV local, do not upload it or paste it into chats.
def audit_trail(split_name="dev", path=None):
    lib, rows, sa, sb = _aligned(split_name)
    odd = odd_one_out(with_tags(S[S["group"].notna()], PV, lib))
    e11, e12 = sa["exact_match"].astype(int).values, sb["exact_match"].astype(int).values
    status = np.select([(e11 == 0) & (e12 == 1), (e11 == 1) & (e12 == 0), (e11 == 1) & (e12 == 1)],
                       ["fixed by v12", "broken by v12", "right in both"], "wrong in both")
    out = pd.DataFrame({
        "split": split_name, "group": rows["group"].values, "verbatim": sa["verbatim"].values,
        "no_qtn": sa["no_qtn"].values, "no_qtn_detail": sa["no_qtn_detail"].values,
        "mdri": sa["mdri_drivers"].astype(str).values,
        PV_BASE: sa["llm_tags"].astype(str).values, PV: sb["llm_tags"].astype(str).values,
        "status": status, "bucket_" + PV_BASE: buckets(sa, odd).values, "bucket_" + PV: buckets(sb, odd).values,
        "mdri_share": rows["mdri_share"].values})
    path = path or f"v12_audit_{split_name}.csv"
    out.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"{len(out)} rows written to {path}")
    print(out["status"].value_counts().to_string())
    return out


audit_dev = audit_trail("dev")
# later, once the TEST run is done:  audit_test = audit_trail("test")


# %% 11. Code-pair patterns per bucket, from the audit trail of block 10 (no PS calls, nothing to photograph)
import re


def _codes(x):
    return set(re.findall(r"(\d\.\d+)", str(x)))          # works on a dict or on its text form


def bucket_signatures(audit, version=PV, top=12, examples=3, seed=0):
    col = "bucket_" + version
    d = audit[audit[col] != "agree"].copy()
    pairs = [(", ".join(sorted(_codes(a) - _codes(c))) or "-", ", ".join(sorted(_codes(c) - _codes(a))) or "-")
             for a, c in zip(d["mdri"], d[version])]
    d["MDRi only"], d["PS only"] = [p[0] for p in pairs], [p[1] for p in pairs]
    d["short"] = d["verbatim"].str.len() <= 15
    for b, g in d.groupby(col):
        print(f"=== {b}: {len(g)} responses ({len(g) / len(audit):.1%} of all), {g['short'].mean():.0%} are 15 characters or fewer")
        t = g.groupby(["MDRi only", "PS only"]).size().sort_values(ascending=False).head(top)
        display(t.rename("responses").reset_index().assign(share=lambda x: (x["responses"] / len(g)).round(3)))
        for (m, p) in list(t.index)[:4]:
            ex = g[(g["MDRi only"] == m) & (g["PS only"] == p)]
            print(f"  e.g. MDRi only [{m}] vs PS only [{p}]")
            display(ex[["verbatim", "no_qtn", "no_qtn_detail", "mdri", version]].sample(min(examples, len(ex)), random_state=seed))


bucket_signatures(audit_dev)


# %% 12. Follow-ups from the audit trail (no PS calls): the unexplained bucket, over- vs under-tagging, 5.2 vs 2.5, 4.3 on service texts
def _sent(x, code):
    m = re.search(rf"'{re.escape(code)}': '(\w+)'", str(x))
    return m.group(1) if m else None


def follow_ups(audit, version=PV, base=PV_BASE):
    col = "bucket_" + version
    d = audit[audit[col] != "agree"].copy()
    M, P = d["mdri"].map(_codes), d[version].map(_codes)
    d["kind"] = np.select([(M < P), (P < M)], ["PS adds codes", "PS misses codes"], "swap or mixed")
    print("--- how the disagreements look, by bucket (share of the bucket's responses)")
    display(pd.crosstab(d[col], d["kind"], normalize="index").round(3).join(d[col].value_counts().rename("n")))

    u = d[d[col] == "unexplained"]
    cm, cp = Counter(), Counter()
    for a, b in zip(u["mdri"].map(_codes), u[version].map(_codes)):
        cm.update(a - b)
        cp.update(b - a)
    print(f"--- unexplained ({len(u)} responses): codes PS adds that MDRi lacks | codes MDRi has that PS misses")
    display(pd.DataFrame({"PS adds": pd.Series(cp), "PS misses": pd.Series(cm)}).fillna(0).astype(int)
            .sort_values("PS adds", ascending=False).head(15))
    print("(for the pair-by-pair view with examples:  bucket_signatures(audit[audit['bucket_v12'] == 'unexplained']) )")

    both = d[(d["mdri"].map(_codes) == {"5.2"}) & (d[version].map(_codes) == {"2.5"})]
    rev = d[(d["mdri"].map(_codes) == {"2.5"}) & (d[version].map(_codes) == {"5.2"})]
    print(f"--- 5.2 vs 2.5: MDRi 5.2 / PS 2.5 = {len(both)}, MDRi 2.5 / PS 5.2 = {len(rev)}; sentiment on MDRi's tag")
    display(pd.DataFrame({"MDRi 5.2, PS 2.5": both["mdri"].map(lambda x: _sent(x, "5.2")).value_counts(),
                          "MDRi 2.5, PS 5.2": rev["mdri"].map(lambda x: _sent(x, "2.5")).value_counts()}).fillna(0).astype(int))

    svc = audit["verbatim"].str.contains(SERVICE_RE, case=False, regex=True)
    print(f"--- 4.3 on service texts ({int(svc.sum())} responses): share tagged with 4.3")
    display(pd.Series({"MDRi": audit.loc[svc, "mdri"].map(lambda x: "4.3" in _codes(x)).mean(),
                       base: audit.loc[svc, base].map(lambda x: "4.3" in _codes(x)).mean(),
                       version: audit.loc[svc, version].map(lambda x: "4.3" in _codes(x)).mean()}).round(3).to_frame("share"))


follow_ups(audit_dev)


# %% 13. Is PS simply tagging more codes than MDRi? (no PS calls, uses the audit trail)
def depth_checks(audit, version=PV, base=PV_BASE, seed=0):
    n_m = audit["mdri"].map(lambda x: len(_codes(x)))
    n_b, n_v = audit[base].map(lambda x: len(_codes(x))), audit[version].map(lambda x: len(_codes(x)))
    L = pd.cut(audit["verbatim"].str.len(), [0, 15, 40, 10_000], labels=["<=15 chars", "16-40", ">40"])
    print("--- average number of codes per response")
    out = pd.DataFrame({"MDRi": n_m, base: n_b, version: n_v})
    display(pd.concat({"all": out.mean().to_frame().T.rename(index={0: "all"}),
                       "by group": out.groupby(audit["group"]).mean(),
                       "by length": out.groupby(L, observed=True).mean()}).droplevel(0).round(2))
    print(f"--- {version} vs MDRi, number of codes: more {(n_v > n_m).mean():.1%} | same {(n_v == n_m).mean():.1%} | fewer {(n_v < n_m).mean():.1%}")

    # does a neutral, service-only verdict go to 2.5 or 5.2 in MDRi? (the decider for the 5.2 vs 2.5 convention)
    only25 = audit[audit[version].map(_codes).eq({"2.5"}) & audit[version].map(lambda x: _sent(x, "2.5") == "neutral")]
    print(f"--- {version} tagged only 2.5 with neutral sentiment: {len(only25)} responses. What MDRi has on them:")
    display(only25["mdri"].map(lambda x: ", ".join(sorted(_codes(x)))).value_counts().head(8).rename("responses").to_frame()
            .assign(share=lambda x: (x["responses"] / len(only25)).round(3)))

    # is the over-tagging only a feature of the service-keyed slice?
    u = audit[audit["bucket_" + version] == "unexplained"]
    rows = []
    for code in ["2.5", "2.4", "2.1", "2.3", "4.3", "3.5", "3.7", "1.12", "4.4"]:
        for g, gg in u.groupby("group"):
            add = int(sum(code in _codes(b) and code not in _codes(a) for a, b in zip(gg["mdri"], gg[version])))
            mis = int(sum(code in _codes(a) and code not in _codes(b) for a, b in zip(gg["mdri"], gg[version])))
            rows.append({"code": code, "group": g, "PS adds": add, "PS misses": mis, "net": add - mis,
                         "net per 100 responses": round(100 * (add - mis) / max(1, int((audit["group"] == g).sum())), 1)})
    print("--- unexplained: net over-tagging by group (service = service-keyed slice, control = random slice)")
    display(pd.DataFrame(rows).pivot(index="code", columns="group", values=["net", "net per 100 responses"]))

    for code in ["1.12", "3.7"]:
        ex = u[[(code in _codes(b)) and (code not in _codes(a)) for a, b in zip(u["mdri"], u[version])]]
        print(f"--- PS added {code}, MDRi did not: {len(ex)} responses")
        display(ex[["verbatim", "no_qtn", "no_qtn_detail", "mdri", version]].sample(min(8, len(ex)), random_state=seed))


depth_checks(audit_dev)


# %% 14. Where does PS add 2.5 / 2.4 / 4.3 that MDRi does not tag? (service-keyed slice, unexplained bucket; no PS calls)
COMPOUND_RE = r"(?:金融|銀行|投資|理財|保險|整體|各項|各類|多種|跨境|電話|網上|網絡|數碼|專業)服務|financial services|banking services"


def added_code_samples(audit, codes=("2.5", "2.4", "4.3"), version=PV, n=10, seed=0):
    u = audit[(audit["bucket_" + version] == "unexplained") & (audit["group"] == "service")]
    for code in codes:
        ex = u[[(code in _codes(b)) and (code not in _codes(a)) for a, b in zip(u["mdri"], u[version])]]
        comp = ex["verbatim"].str.contains(COMPOUND_RE, case=False, regex=True)
        print(f"--- PS added {code}, MDRi did not: {len(ex)} responses in the service slice; "
              f"{comp.mean():.0%} contain 服務 inside a compound like 金融服務 / 銀行服務 / 整體服務")
        display(ex[["verbatim", "no_qtn", "no_qtn_detail", "mdri", version]].sample(min(n, len(ex)), random_state=seed))


added_code_samples(audit_dev)


# %% 15. Why does PS add 2.5, 2.4 and 4.3? Three tests on the audit trail (no PS calls)
SPEED_RE = r"快|慢|速度|即時|等候|等待|時間|回覆|回复|回應|反應|quick|fast|slow|wait|prompt|respon"
PRO_RE = r"專業|专业|professional|expert"


def why_added(audit, version=PV, base=PV_BASE):
    svc = audit[audit["group"] == "service"]
    M, P = svc["mdri"].map(_codes), svc[version].map(_codes)

    # 1) does MDRi drop the general service code (2.5) when the text has other themes?
    has25 = P.map(lambda x: "2.5" in x)
    k = P[has25].map(len).clip(upper=4)
    agree = [("2.5" in m) for m in M[has25]]
    print(f"--- service slice, {int(has25.sum())} responses where {version} tagged 2.5: how often MDRi also has 2.5, by number of {version} codes")
    display(pd.DataFrame({"n_codes": k.values, "mdri_has_2.5": agree}).groupby("n_codes")["mdri_has_2.5"].agg(["mean", "size"]).round(3))

    # 2) speed wording: who tags it as 2.4, and what does MDRi use instead?
    sp = svc["verbatim"].str.contains(SPEED_RE, case=False, regex=True)
    print(f"--- texts with speed / waiting wording ({int(sp.sum())} responses): share tagged with each code")
    display(pd.DataFrame({c: {"MDRi": M[sp].map(lambda x: c in x).mean(), version: P[sp].map(lambda x: c in x).mean()}
                          for c in ["2.4", "4.5", "4.1", "4.2", "4.3"]}).round(3))
    added = sp & P.map(lambda x: "2.4" in x) & M.map(lambda x: "2.4" not in x)
    c = Counter()
    for m in M[added]:
        c.update(m)
    print(f"--- {int(added.sum())} speed-wording responses where PS has 2.4 and MDRi does not: MDRi's codes on them")
    display(pd.Series(c).sort_values(ascending=False).head(8).rename("responses").to_frame())

    # 3) "professional" wording and 4.3
    pro = svc["verbatim"].str.contains(PRO_RE, case=False, regex=True)
    print(f"--- texts with 專業 / professional ({int(pro.sum())} responses): share tagged with each code")
    display(pd.DataFrame({c: {"MDRi": M[pro].map(lambda x: c in x).mean(), version: P[pro].map(lambda x: c in x).mean()}
                          for c in ["4.3", "1.14", "1.15", "2.5"]}).round(3))


why_added(audit_dev)


# %% Block 16: split the unexplained bucket by code overlap (test half)
a = audit_test if "audit_test" in globals() else audit_trail("test")
u = a[a.bucket_v12 == "unexplained"].copy()
m = u.mdri.map(lambda x: set(_codes(x)))
p = u.v12.map(lambda x: set(_codes(x)))

def kind(mi, pi):
    if not (mi & pi): return "disjoint (no shared code)"
    if mi < pi:       return "PS adds codes on top of MDRi"
    if pi < mi:       return "PS misses a code MDRi has"
    return "both have codes the other lacks"

u["overlap"] = [kind(x, y) for x, y in zip(m, p)]
print(f"n unexplained = {len(u)}")
print((u.overlap.value_counts(normalize=True) * 100).round(1))
print("\nPoints of ALL responses (x ~25):")
print((u.overlap.value_counts(normalize=True) * 25).round(1))


# %% Block 17: how much of the unexplained bucket is a known boundary clash?
PAIRS = {frozenset(p) for p in [
    ("4.1","4.3"), ("3.3","3.6"),
    ("1.14","1.15"), ("1.14","1.2"), ("1.15","1.2"),
    ("2.4","4.5"), ("2.4","4.1"), ("4.5","4.1"),
    ("2.5","5.2"), ("4.3","1.14"),
]}

def boundary(mi, pi):
    mo, po = mi - pi, pi - mi
    if not mo or not po:               # subset cases: one side only adds/misses
        return False
    return (all(any(frozenset((a, b)) in PAIRS for b in po) for a in mo) and
            all(any(frozenset((a, b)) in PAIRS for a in mo) for b in po))

u["boundary"] = [boundary(x, y) for x, y in zip(m, p)]
print(pd.crosstab(u.overlap, u.boundary, normalize="all").mul(25).round(1))
print("\nTotal points that are a known boundary clash:",
      round(u.boundary.mean() * 25, 1))

# %% Block 18: MDRi-only pair extract (4.1 vs 4.3, 3.3 vs 3.6): do they appear together, or mostly one or the other?
# MDRi tags only, no PS calls. The CSVs contain customer verbatims: keep them local.
def extract_pair(df, a, b, tags_col="mdri_drivers", n_per_group=30, seed=1, path=None,
                 period_col="year_default_dimension"):
    name_to_code = {v.lower(): k for k, v in SUBDRIVER_NAMES.items()}     # accepts codes or sub-driver names
    codes = df[tags_col].map(lambda x: {name_to_code.get(str(k).lower(), str(k)) for k in (to_dict(x) or {})})
    has_a, has_b = codes.map(lambda c: a in c), codes.map(lambda c: b in c)
    group = pd.Series(np.select([has_a & has_b, has_a, has_b], ["both", f"only {a}", f"only {b}"], "neither"),
                      index=df.index)

    def stats(m):
        n, na, nb, nab = int(m.sum()), int(has_a[m].sum()), int(has_b[m].sum()), int((has_a & has_b)[m].sum())
        either = na + nb - nab
        return {"responses": n, f"only {a}": na - nab, f"only {b}": nb - nab, "both": nab,
                "both as % of either": round(100 * nab / either, 1) if either else np.nan,
                "times vs chance": round(nab * n / (na * nb), 2) if na and nb else np.nan}

    tables = {"all": stats(pd.Series(True, index=df.index))}
    for col in [period_col, "no_qtn"]:                                    # MDRi: manual to 2025 1H, AI after
        if col in df.columns:
            for value in df[col].dropna().unique():
                tables[f"{col} = {value}"] = stats(df[col] == value)
    summary = pd.DataFrame(tables).T
    print(f"--- MDRi {a} {SUBDRIVER_NAMES.get(a, '')} vs {b} {SUBDRIVER_NAMES.get(b, '')}")
    display(summary)

    # one row per unique text + question context, then a sample from each group
    keep = [c for c in ["verbatim", "no_qtn", "no_qtn_detail", period_col] if c in df.columns]
    d = df[keep].assign(group=group, mdri=codes.map(lambda c: ", ".join(sorted(c))))
    d = d[d["group"] != "neither"]
    d = d.drop_duplicates([c for c in ["verbatim", "no_qtn_detail", "group"] if c in d.columns])
    out = pd.concat([g.sample(min(n_per_group, len(g)), random_state=seed) for _, g in d.groupby("group")])
    out["your_call"] = ""                                                 # a | b | both | cannot tell
    review = out.drop(columns=["group", "mdri"]).sample(frac=1, random_state=seed)   # blind: no MDRi answer shown
    path = path or OUTPUT_DIR / f"pair_{a}_vs_{b}".replace(".", "_")
    review.to_csv(f"{path}_review.csv", index_label="row_id", encoding="utf-8-sig")
    out[["group", "mdri"]].to_csv(f"{path}_key.csv", index_label="row_id", encoding="utf-8-sig")
    print(f"{len(review)} rows to review: {path}_review.csv | MDRi answers: {path}_key.csv (open after)")
    return summary


pair_41_43 = extract_pair(scored_u, "4.1", "4.3")
pair_33_36 = extract_pair(scored_u, "3.3", "3.6")
