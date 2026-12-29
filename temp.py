# =====================================================================
# v13: back up, tag a 2,000-response sample (4 groups x 500), compare with MDRi, then run the rest
# Paste each "# %%" block into its own cell of the sNPS_PS_Validation notebook, in order.
#
# RESTART THE KERNEL first, then run the notebook's setup and pipeline cells and build `scored_u`
# (needs columns verbatim, no_qtn, no_qtn_detail, mdri_drivers). Block 1 changes the code list
# for this kernel only; the pipeline files are not edited.
# Files: sNPS_verbatim_tagging_prompt_v13.md next to the notebook.
# Scoring: all Brand L3s count as one code "1" (L1), everything else at L3. MDRi 1.15 + 3.5 vs PS 1.34 + 3.5 is a match.
# CSV outputs contain customer verbatims: keep them local.
# =====================================================================

# %% 0. Back up the library (run once)
import contextlib, io, re, shutil, hashlib
from datetime import datetime
import numpy as np
import pandas as pd
from IPython.display import display

PV, PV_BASE = "v13", "v11"
PROMPT_V13 = "sNPS_verbatim_tagging_prompt_v13.md"
PER_GROUP = 500
SEED = 13

backup = f"{LIB_PATH}.bak_before_{PV}_{datetime.now():%Y%m%d_%H%M}"
shutil.copy2(LIB_PATH, backup)
print("library backed up to", backup)


# %% 1. New Brand codes for this kernel
NEW_BRAND = {"1.31": "Reliable", "1.32": "Capable", "1.33": "Partner",
             "1.34": "Integrity", "1.35": "Secure", "1.39": "Brand Others"}
OLD_BRAND = {"1.11", "1.12", "1.13", "1.14", "1.15", "1.2"}

_g = clean_tags.__globals__                      # the namespace the validation function actually reads
print("code-list names visible to clean_tags:",
      sorted(k for k in _g if "SUBDRIVER" in k or "PROMPT_CODES" in k or "VALID" in k))
# touch only the names that exist in this kernel; old names stay so MDRi history still reads
if isinstance(_g.get("SUBDRIVER_NAMES"), dict):
    _g["SUBDRIVER_NAMES"].update(NEW_BRAND)
if isinstance(_g.get("SUBDRIVER_TO_DRIVER"), dict):
    _g["SUBDRIVER_TO_DRIVER"].update({c: "1" for c in NEW_BRAND})
if "VALID_SUBDRIVERS" in _g:
    _g["VALID_SUBDRIVERS"] = set(_g["VALID_SUBDRIVERS"]) | set(NEW_BRAND)
if "PROMPT_CODES" in _g:
    _g["PROMPT_CODES"] = (set(_g["PROMPT_CODES"]) - OLD_BRAND) | set(NEW_BRAND)

# one names table for this script, whatever the kernel calls it
CODE_NAMES = {}
for _src in (_g, globals()):
    if isinstance(_src.get("SUBDRIVER_NAMES"), dict):
        CODE_NAMES.update(_src["SUBDRIVER_NAMES"])
CODE_NAMES.update(NEW_BRAND)
print("code names found:", len(CODE_NAMES))

assert clean_tags({"1.34": "positive"})[0] and clean_tags({"1.15": "positive"})[0] is None
prompt_text = open(PROMPT_V13, encoding="utf-8").read()
assert "(v13)" in prompt_text and "| 1.39 |" in prompt_text and "T00023" in prompt_text, "this is not the final v13 prompt"
print("prompt md5:", hashlib.md5(prompt_text.encode("utf-8")).hexdigest())

V13_JSONL = OUTPUT_DIR / f"ps_snps_{PV}.txt"


# %% 2. Pick the four groups and draw the sample (no PS calls)
# CHECK the printed values: each group must list what you expect.
_name_to_code = {v.lower(): k for k, v in CODE_NAMES.items()}


def codes_of(x):
    return {_name_to_code.get(str(k).strip().lower(), str(k).strip()) for k in (to_dict(x) or {})}


def group_of(no_qtn, detail):
    q, d = str(no_qtn).lower(), str(detail).lower()
    if q.startswith("bank"):
        return "Bank"
    if "mobile" in d:
        return "Mobile app"
    if q.startswith("product") and "credit card" in d:
        return "Credit Card"
    if q.startswith("product") and ("investment" in d or "wealth" in d):
        return "Wealth"
    return None


S = scored_u.reset_index(drop=True).copy()
S["grp"] = [group_of(a, b) for a, b in zip(S["no_qtn"], S["no_qtn_detail"])]
S["_k"] = S["verbatim"].map(normalize_verbatim)
S["_c"] = S["no_qtn_detail"].fillna("").astype(str).str.strip()
display(S.groupby(["grp", "no_qtn", "no_qtn_detail"], dropna=False).size().rename("responses").to_frame())

# MDRi-tagged responses only; the prompt's own example texts are left out
_examples = {normalize_verbatim(t).lower() for t in re.findall(r"\"rationale\": \"'([^']+)'", prompt_text)}
POP = S[S["grp"].notna() & S["mdri_drivers"].map(lambda x: bool(codes_of(x) - {"5.1"}))
        & ~S["_k"].str.lower().isin(_examples)]
assert POP["grp"].nunique() == 4, f"expected 4 groups, got {sorted(POP['grp'].unique())}: fix group_of"
pop_share = POP["grp"].value_counts(normalize=True)

SAMPLE = pd.concat([g.sample(min(PER_GROUP, len(g)), random_state=SEED) for _, g in POP.groupby("grp")])
# dev / test by text, so the same verbatim never sits in both halves
SAMPLE["split"] = ["dev" if int(hashlib.md5(f"{k}||{SEED}".encode("utf-8")).hexdigest(), 16) % 2 == 0 else "test"
                   for k in SAMPLE["_k"]]
display(SAMPLE.groupby(["grp", "split"]).size().unstack())
display((pop_share * 100).round(1).rename("% of the real mix (used as weights)").to_frame())


# %% 3. Smoke test: 50 verbatims first. Check there are no 'unknown code' rows before going on.
def tag(rows):
    u = rows.drop_duplicates(["_k", "_c"])[["verbatim", "no_qtn", "no_qtn_detail"]]
    print(f"{len(u)} unique keys, about {len(u) / 50 * 48 / 60:.0f} minutes at 48 s per 50")
    runner = PSRunner(BINARY_PATH, output_path=V13_JSONL, user_data_dir=USER_DATA_DIR)
    _, flagged = run_ps_pipeline(u, PROMPT_V13, runner, prompt_version=PV)
    return flagged


flagged = tag(SAMPLE.sample(50, random_state=SEED))
flagged


# %% 4. Tag the whole sample
flagged = tag(SAMPLE)
flagged


# %% 5. Compare with MDRi. SPLIT = "dev" while you may still change the prompt; "test" once at the end.
SPLIT = "dev"


def tags_for(rows, pv):
    lib = load_library()
    with contextlib.redirect_stdout(io.StringIO()):
        t = apply_library(rows, lib, pv)
    return [codes_of(x) if isinstance(x, dict) else None for x in t["llm_tags"]]


rows = SAMPLE[SAMPLE["split"] == SPLIT].reset_index(drop=True)
mdri = [codes_of(x) - {"5.1"} for x in rows["mdri_drivers"]]
P = {PV: tags_for(rows, PV), PV_BASE: tags_for(rows, PV_BASE)}
ok = np.array([P[PV][i] is not None and P[PV_BASE][i] is not None for i in range(len(rows))])
print(f"{SPLIT}: {len(rows)} responses | left out because a version has no tags: {int((~ok).sum())}")


def brand_l1(c):
    """Every Brand L3 (old or new) becomes "1"; other codes stay at L3."""
    return {"1" if x.startswith("1.") else x for x in c}


def score_l1(pv):
    out = []
    for i in range(len(rows)):
        a = brand_l1(mdri[i])
        if not ok[i] or not a:
            out.append((np.nan,) * 4)
            continue
        b = brand_l1(P[pv][i])
        out.append((float(a == b), float(bool(a & b)), len(a & b) / len(a | b), 1.0))
    return pd.DataFrame(out, columns=["exact", "share_any", "overlap", "scored"])


def summary(df):
    """Per group, plus ALL weighted back to the real mix of the four groups."""
    t = df.assign(grp=rows["grp"]).dropna(subset=["scored"]).groupby("grp")
    m = t[["exact", "share_any", "overlap"]].mean()
    w = pop_share.reindex(m.index)
    m.loc["ALL (weighted)"] = m.mul(w, axis=0).sum() / w.sum()
    m["n"] = list(t.size()) + [int(t.size().sum())]
    return m.round(3)


for pv in (PV_BASE, PV):
    print(f"\n{pv}: Brand compared at L1, other codes at L3")
    display(summary(score_l1(pv)))

# Brand or not: did both sides see a Brand point at all?
for pv in (PV_BASE, PV):
    a = pd.Series([any(c.startswith("1.") for c in mdri[i]) for i in np.where(ok)[0]], name="MDRi has Brand")
    b = pd.Series([any(c.startswith("1.") for c in P[pv][i]) for i in np.where(ok)[0]], name=f"{pv} has Brand")
    print(f"\n{pv}: Brand yes/no (responses, unweighted)")
    display(pd.crosstab(a, b))


# %% 6. 4.1 / 4.3 and the 專業 comments: v11 vs v13
def pair_table(mask):
    idx = np.where(ok & mask)[0]
    out = {}
    for c in ("4.1", "4.3"):
        m = np.array([c in mdri[i] for i in idx], dtype=bool)
        col = {"responses": len(idx), "MDRi uses it": int(m.sum())}
        for pv in (PV_BASE, PV):
            p = np.array([c in P[pv][i] for i in idx], dtype=bool)
            col[f"{pv} uses it"] = int(p.sum())
            col[f"{pv} agrees with MDRi's"] = int((m & p).sum())
        out[c] = col
    return pd.DataFrame(out)


print("all responses in this half")
display(pair_table(np.ones(len(rows), dtype=bool)))
print("responses containing 專業 / 专业")
display(pair_table(rows["verbatim"].str.contains("專業|专业", regex=True).fillna(False).values))


# %% 7. Interest only, NOT accuracy: MDRi old Brand L3 against the new elements (same responses)
pairs = [(a, b) for i in np.where(ok)[0]
         for a in mdri[i] & OLD_BRAND for b in (P[PV][i] & set(NEW_BRAND) or {"(no Brand code)"})]
x = pd.DataFrame(pairs, columns=["old", "new"])
x["old"] = x["old"].map(lambda c: f"{c} {CODE_NAMES.get(c, c)}")
x["new"] = x["new"].map(lambda c: f"{c} {NEW_BRAND.get(c, '')}".strip())
display(pd.crosstab(x["old"], x["new"]))


# %% 8. Review file for this half: mismatches (Brand at L1), plus everything v13 tagged as Brand
keep = [i for i in np.where(ok)[0]
        if brand_l1(mdri[i]) != brand_l1(P[PV][i]) or P[PV][i] & set(NEW_BRAND)]
rv = rows.iloc[keep][["grp", "verbatim", "no_qtn_detail"]].copy()
rv["mdri"] = [", ".join(sorted(mdri[i])) for i in keep]
rv[PV] = [", ".join(sorted(P[PV][i])) for i in keep]
path = OUTPUT_DIR / f"{PV}_{SPLIT}_review.csv"
rv.to_csv(path, index=False, encoding="utf-8-sig")
print(len(rv), "rows ->", path, "(contains verbatims: keep it local)")


# %% 9. Run the rest, only when you are happy. Already-tagged verbatims are not sent again.
RUN_REST = False
if RUN_REST:
    assert open(PROMPT_V13, encoding="utf-8").read() == prompt_text, "prompt changed: use a new PV and re-run the sample"
    flagged = tag(S)
    display(flagged)
