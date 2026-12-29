"""
sNPS_PS_Validation  --  working script, laid out like the notebook (one "# %%" block = one cell)
=============================================================================================

Run it in VS Code / Jupyter (cells split on "# %%") or top to bottom with python.
  cell 0   Imports + Config (values copied from your notebook's config cell)
  cell 1   Pipeline functions   (from snps_tagging_pipeline.py)
  cell 2   MDRi dictionary functions (from mdri_dictionary.py)
  cell 3   Build the MDRi dictionary and load it into the library  (nothing goes to PS)

Not included, because it lives elsewhere: ps_utils (PSRunner, mask_profanity) and the cell
that loads df_true. Load df_true before running cell 3.
The pipeline functions are the ones saved in this folder; if your notebook's copies have
changed since, the notebook's versions win -- paste them over cell 1.
"""

# %% 0. Imports + Config
import os
import re
import ast
import json
import shutil
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

# ---- prompt / library -------------------------------------------------
PROMPT_V11 = "../sNPS PS-Assisted Insights/prompt_copilot_tagging_v11.md"   # the exact file the tests used (it loaded as 16,121 chars)
PROD_VERSION = "v11"
PROMPT_VERSION = "v11"
LIB_PATH = "data/verbatim_library.csv"
LIB = LIB_PATH                                                  # the main library, data/verbatim_library.csv
AUDIT_PATH = os.path.join(os.path.dirname(LIB) or ".", "mdri_inconsistency.csv")
PERIOD_COL = "year_default_dimension"                           # string period label, e.g. "2025 1H", "2026 3Q YTD Interim"
DICT_START, DICT_END = "2025", "2026 1H"                        # inclusive. Labels seen so far: "2025" (closed year, final),
                                                                # "2026 1H" (closed half, final), "2026 YTD Q3 interim" (provisional).
                                                                # More will appear over time: "2026 2H" once it closes, "2026" once the
                                                                # full year closes, and interim labels for other quarters -- the parser
                                                                # below (_period_ordinal) handles all of these without needing to be touched again.
FLAG = "[MDRi inconsistent"

# How final a period label is, within one year. Interim (provisional) < the half it leads into <
# that half's own close < the next interim < that half's close < the whole year closed out. Quarter number,
# where given, only breaks ties among interim labels; it does not change whether something counts as
# "before" or "after" a half that has already closed.
_TIER_INTERIM_UNK = -1                 # an interim label with no quarter number, e.g. "2026 YTD interim"
_TIER_Q = {1: 0, 2: 1, 3: 3, 4: 4}
_TIER_H1, _TIER_H2, _TIER_YEAR = 2, 5, 6
_TIER_START, _TIER_END = -2, 7         # for parsing DICT_START / DICT_END when given as a bare year

OUTPUT_DIR = Path(r"notebook\data")
USER_DATA_DIR = Path.home() / "Documents" / "USER_DATA"

try:
    from ps_utils import PSRunner, mask_profanity       # your PS helper module
    runner = PSRunner(output_path=OUTPUT_DIR / f"tagged_{PROD_VERSION}.jsonl",
                      user_data_dir=USER_DATA_DIR)
except ImportError:
    runner = None
    print("ps_utils not found: PSRunner is not created (fine for cell 3, which does not call PS)")

NON_ACTIONABLE = "5.2"

# A verbatim is identified by its text + question context
# (e.g. "利息高" under savings = 3.4, under a mortgage = 3.1).
CACHE_KEY = ["normalized_verbatim", "no_qtn_detail"]
LIBRARY_COLS = (["verbatim_id"] + CACHE_KEY
                + ["source", "prompt_version", "tags", "rationale", "date_tagged"])

# Columns that uniquely identify one survey response (evaluation / long format)
ID_COLS = ["year_default_dimension", "bank_mapped", "no_qtn", "no_qtn_detail", "seq_ref", "journey__individual_"]

# columns that describe the response and must stay constant within one ID group
CONSTANT_COLS = ["year", "half_in_year", "verbatim"]

SUBDRIVER_NAMES = {
    "1.11": "Feeling Secure",
    "1.12": "Cross-border",
    "1.13": "International",
    "1.14": "Stability",
    "1.15": "Trustworthy",
    "1.2": "Other brand elements",   # 1.11-1.2: old Brand L3s, kept so MDRi / v11 history still reads
    "1.31": "Reliable",              # 1.31-1.39: new Brand L3s from v13 (L1 "1" = Brand)
    "1.32": "Capable",
    "1.33": "Partner",
    "1.34": "Integrity",
    "1.35": "Secure",
    "1.39": "Brand Others",
    "2.1": "Ease & Convenience",
    "2.2": "Informative",
    "2.3": "Digital Capability & Design",
    "2.4": "Efficiency",
    "2.5": "(Digital) Service Quality",
    "2.6": "Easy Logon",
    "3.1": "Fees & Charges",
    "3.2": "(Fees & Rewards) Transparency",
    "3.3": "Benefits & Rewards",
    "3.4": "Level of Return",
    "3.5": "Product Range",
    "3.6": "Product Features & Design",
    "3.7": "Product Fit",
    "4.1": "Personalized & Helpful Service",
    "4.2": "Proactive Staff",
    "4.3": "Professional Staff",
    "4.4": "Accessibility",
    "4.5": "Queue Time",
    "5.1": "Missing",          # MDRi-only placeholder, not used in the prompt
    "5.2": "Non-Actionable",
}
DRIVER_NAMES = {"1": "Brand", "2": "Journey", "3": "Product", "4": "Distribution", "5": "Other"}
SUBDRIVER_TO_DRIVER = {code: code.split(".")[0] for code in SUBDRIVER_NAMES}
VALID_SUBDRIVERS = set(SUBDRIVER_NAMES)

# Codes the LLM is allowed to return (5.1 is MDRi-only)
OLD_BRAND_CODES = {"1.11", "1.12", "1.13", "1.14", "1.15", "1.2"}   # not returned by the v13 prompt
PROMPT_CODES = VALID_SUBDRIVERS - {"5.1"} - OLD_BRAND_CODES
VALID_SENTIMENTS = {"positive", "negative", "neutral", "missing"}
SENTIMENT_ALIASES = {"pos": "positive", "neg": "negative", "neu": "neutral", "missing": "missing"}

# MDRi's "Missing" (5.1) means no tag was assigned. It is not a theme, so an MDRi entry
# that holds only placeholder codes is treated as untagged.
MDRI_PLACEHOLDERS = {"5.1"}

RETRY_WAIT_SECONDS = 5            # wait before retrying a call that raised an exception

SUB_DRIVER_DICT = {}              # name -> code
for k, v in SUBDRIVER_NAMES.items():
    SUB_DRIVER_DICT[v] = SUB_DRIVER_DICT.get(v, k)


# %% 1. Pipeline functions  (from snps_tagging_pipeline.py)
# =====================================================================
# 1. Parsing and normalization helpers
# =====================================================================

def to_dict(x):
    """
    Converts a tags value into a clean dict: {"3.1": "negative"}.
    Accepts a dict, JSON text, or Python-style dict text. Returns None if empty/unparseable.
    Strips whitespace from keys and lowercases sentiments.
    """
    if isinstance(x, dict):
        parsed = x
    elif x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    else:
        s = str(x).strip()
        if not s:
            return None
        try:
            parsed = json.loads(s)
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(s)
            except (ValueError, SyntaxError):
                return None
    if not isinstance(parsed, dict):
        return None
    return {str(k).strip(): str(v).strip().lower() for k, v in parsed.items()}


def _d(x):
    """dict-or-empty, for safe use on columns that may hold NaN."""
    return x if isinstance(x, dict) else {}


def normalize_verbatim(text):
    """Light normalization only: whitespace + full-width punctuation. Order and content untouched."""
    if pd.isna(text):
        return ""
    text = str(text).strip()
    text = (text.replace("，", ",").replace("。", ".").replace("！", "!")
                .replace("？", "?").replace("：", ":").replace("；", ";"))
    text = re.sub(r"\s+", " ", text)
    return text


def _prep_keys(df, verbatim_col="verbatim", context_col="no_qtn_detail"):
    """Builds the key columns. Blank context is stored as '' (NaN never matches in a merge)."""
    df = df.copy()
    df["normalized_verbatim"] = df[verbatim_col].apply(normalize_verbatim)
    df["no_qtn_detail"] = df[context_col].fillna("").astype(str).str.strip()
    return df


def clean_tags(tags):
    """
    Validates and normalizes one row's tags. Returns (clean_dict, None) or (None, reason).
    - codes must be in the prompt taxonomy ("Non-Actionable" is mapped to 5.2)
    - sentiments must be positive / negative / neutral
    - 5.2 is never combined with another code (dropped if it is)
    """
    d = to_dict(tags)
    if not d:
        return None, "empty or unparseable tags"
    out = {}
    for code, sent in d.items():
        is_na = code.lower().replace(" ", "").replace("-", "") == "nonactionable"
        c = NON_ACTIONABLE if is_na else code
        s = SENTIMENT_ALIASES.get(sent, sent)
        if c not in PROMPT_CODES:
            return None, f"unknown code {code!r}"
        if s not in VALID_SENTIMENTS:
            return None, f"unknown sentiment {sent!r} for {code}"
        out[c] = s
    if NON_ACTIONABLE in out and len(out) > 1:
        out.pop(NON_ACTIONABLE)
    return out, None


# =====================================================================
# 2. Library: load / save / ids
# =====================================================================

def load_library(path=LIB_PATH):
    """Loads the library. Tags are stored as JSON text and converted back to dicts."""
    try:
        lib = pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except FileNotFoundError:
        return pd.DataFrame(columns=LIBRARY_COLS)
    if "verbatim_id" not in lib.columns:
        raise ValueError(f"{path} is in the old library format — point LIB_PATH at a new file")
    lib["tags"] = lib["tags"].apply(to_dict)
    return lib


def _check_ids(lib):
    """Every verbatim_id must map to exactly one verbatim + context, and vice versa."""
    pairs = lib[["verbatim_id"] + CACHE_KEY].drop_duplicates()
    if pairs["verbatim_id"].duplicated().any() or pairs.duplicated(CACHE_KEY).any():
        raise ValueError("verbatim_id is not unique: one id maps to several verbatims, "
                         "or one verbatim has several ids. Library NOT saved.")


def save_library(lib, path=LIB_PATH):
    """Checks id uniqueness, then saves (utf-8-sig so Chinese displays correctly in Excel)."""
    _check_ids(lib)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    out = lib.copy()
    out["tags"] = out["tags"].apply(lambda d: json.dumps(d, ensure_ascii=False))
    out.to_csv(path, index=False, encoding="utf-8-sig")


def assign_ids(keys, lib):
    """
    Adds verbatim_id to a table of unique verbatim + context keys.
    A key already in the library keeps its id (whichever source it came from, or reserved);
    a new key gets the next number after the highest id in the library, so an id that is in
    the library is never reused.
    """
    known = lib[["verbatim_id"] + CACHE_KEY].drop_duplicates(CACHE_KEY)
    out = keys.merge(known, on=CACHE_KEY, how="left")
    nums = pd.to_numeric(lib["verbatim_id"].str[1:], errors="coerce").dropna()
    next_n = int(nums.max()) + 1 if len(nums) else 0
    new = out["verbatim_id"].isna()
    out.loc[new, "verbatim_id"] = [f"T{next_n + i:05d}" for i in range(new.sum())]
    return out


def reserve_ids(lib, keys):
    """
    Adds rows with no source and no tags, just to hold each key's id. They disappear
    once the key gets real tags (see add_to_library). A verbatim PS rejects keeps its
    reserved row, so its id stays meaningful in PSRunner's rejected/failed logs.
    """
    new = keys[["verbatim_id"] + CACHE_KEY].copy()
    new["source"], new["prompt_version"], new["tags"] = "", "", None
    new["rationale"], new["date_tagged"] = "", str(date.today())
    new = new[LIBRARY_COLS]
    return new if lib.empty else pd.concat([lib, new], ignore_index=True)


def add_to_library(lib, tagged, source, prompt_version="", tagged_on=None, verbose=True):
    """
    Adds tagged rows (verbatim_id, normalized_verbatim, no_qtn_detail, tags, rationale).
    One entry per verbatim + source + prompt_version; re-tagging the same one keeps the newest.
    """
    has_tags = tagged["tags"].apply(lambda d: isinstance(d, dict))
    new = tagged.loc[has_tags, ["verbatim_id"] + CACHE_KEY + ["tags", "rationale"]].copy()
    new["source"] = source
    new["prompt_version"] = prompt_version
    new["date_tagged"] = str(tagged_on or date.today())
    new = new[LIBRARY_COLS]

    lib = new if lib.empty else pd.concat([lib, new], ignore_index=True)
    lib = lib.drop_duplicates(subset=["verbatim_id", "source", "prompt_version"], keep="last")
    real_ids = set(lib.loc[lib["source"] != "", "verbatim_id"])            # drop reserved rows that
    lib = lib[(lib["source"] != "") | ~lib["verbatim_id"].isin(real_ids)]  # now have real tags
    if verbose:
        print(f"Library: {len(new)} {source} entries added | {len(lib)} rows total")
    return lib.reset_index(drop=True)


def _has_real_code(tags):
    return bool(set(_d(tags)) - MDRI_PLACEHOLDERS)


def _mdri_rows(lib):
    """MDRi entries that carry at least one real code (placeholder-only entries don't count)."""
    m = lib[lib["source"] == "mdri"]
    return m[m["tags"].apply(_has_real_code)]


def add_mdri_to_library(lib, df, tags_col="mdri_drivers",
                        verbatim_col="verbatim", context_col="no_qtn_detail"):
    """
    Loads MDRi's tags into the library (source "mdri"). Call save_library afterwards.
    df: response-level table with an MDRi tags column ({"3.1": "negative", ...}).
        Filter it first if you only want some periods (e.g. drop the untagged latest period).
    Responses with no tags, or only the 5.1 "Missing" placeholder, are skipped.
    MDRi tags per response, but the library is per verbatim + context, so when the same
    verbatim + context was tagged differently across responses, the most common tag set is kept.
    """
    d = _prep_keys(df, verbatim_col, context_col)
    n_all = len(d)
    d = d[d[tags_col].apply(_has_real_code)].copy()          # skip untagged and placeholder-only (5.1 Missing)
    d["tags_json"] = d[tags_col].apply(lambda x: json.dumps(_d(x), sort_keys=True, ensure_ascii=False))

    grp = d.groupby(CACHE_KEY)["tags_json"]
    mdri = grp.agg(lambda s: s.value_counts().index[0]).rename("tags_json").reset_index()
    print(f"MDRi: {len(d)} tagged responses ({n_all - len(d)} untagged or placeholder-only skipped) "
          f"-> {len(mdri)} unique verbatim + context "
          f"({int((grp.nunique() > 1).sum())} had different tags across responses; most common kept)")

    mdri["tags"] = mdri["tags_json"].apply(json.loads)
    mdri["rationale"] = ""
    mdri = assign_ids(mdri[CACHE_KEY + ["tags", "rationale"]], lib)
    return add_to_library(lib, mdri, source="mdri")


# =====================================================================
# 3. Prompt loading
# =====================================================================

def load_prompt(path, start_marker="You are classifying"):
    """
    Loads the prompt template from a markdown file.
    Keeps the text from `start_marker` up to and including the {text_block} placeholder,
    so any usage note before it or changelog after it is dropped. The placeholder is
    searched for AFTER the start marker (a usage note above may mention it too).
    """
    raw = open(path, encoding="utf-8").read()
    start = raw.find(start_marker)
    if start == -1:
        print(f"Warning: start marker {start_marker!r} not found; using the whole file")
        start = 0
    idx = raw.find("{text_block}", start)
    if idx == -1:
        raise ValueError("No {text_block} placeholder found after the start marker")
    prompt = raw[start: idx + len("{text_block}")]

    if len(prompt) < 2000:
        raise ValueError(f"Prompt looks too short ({len(prompt)} chars) — check start_marker")
    print(f"Loaded prompt: {len(prompt)} chars, starts {prompt[:50]!r}")
    return prompt


# =====================================================================
# 4. What still needs tagging?
# =====================================================================

def split_batch(df, lib, prompt_version=PROMPT_VERSION, use_mdri=False, lib_path=LIB_PATH,
                verbatim_col="verbatim", context_col="no_qtn_detail", extra_context_col="no_qtn"):
    """
    Returns (to_tag, lib).
    to_tag: the unique verbatim + no_qtn_detail pairs that still need PS tagging; its `id`
            column is the permanent verbatim_id.
    lib:    the library with ids reserved (and saved) for verbatims it hasn't seen before.

    Skipped: pairs that already have a PS tag under this prompt_version.
    With use_mdri=True, pairs that have an MDRi tag are skipped too (MDRi is used instead).
    Tags from older prompt versions are never reused; they stay in the library for audit.
    """
    keys = _prep_keys(df, verbatim_col, context_col)
    keep = CACHE_KEY + ([extra_context_col] if extra_context_col in keys.columns else [])
    keys = assign_ids(keys[keep].drop_duplicates(CACHE_KEY), lib)

    unseen = keys[~keys["verbatim_id"].isin(lib["verbatim_id"])]
    if len(unseen):
        lib = reserve_ids(lib, unseen)
        save_library(lib, lib_path)

    have = lib[(lib["source"] == "ps") & (lib["prompt_version"] == prompt_version)]
    if use_mdri:
        have = pd.concat([have, _mdri_rows(lib)])
    to_tag = keys[~keys["verbatim_id"].isin(have["verbatim_id"])]
    to_tag = to_tag.rename(columns={"verbatim_id": "id"})[["id"] + keep].reset_index(drop=True)

    print(f"{len(df)} rows | {len(keys)} unique verbatim + context | "
          f"{len(keys) - len(to_tag)} already tagged | {len(to_tag)} to tag under {prompt_version}"
          + (" (MDRi reference ON)" if use_mdri else ""))
    return to_tag, lib


# =====================================================================
# 5. PS: input lines, runner output, saving to the library
# =====================================================================

def add_ps_input(to_tag, mask=True):
    """
    Adds the ps_input column PSRunner sends: id|verbatim|no_qtn|no_qtn_detail
    IMPORTANT: this must match the Input section of your prompt.
    With mask=True, profanity is masked in the text sent to PS only (ps_utils.mask_profanity,
    English only); the library keeps the original wording.
    """
    from ps_utils import mask_profanity
    out = to_tag.copy()
    text = out["normalized_verbatim"].astype(str)
    if mask:
        text = text.map(mask_profanity)
    text = text.str.replace("|", "/", regex=False)
    no_qtn = out["no_qtn"].astype(str).str.replace("|", "/", regex=False) if "no_qtn" in out.columns else ""
    ctx = out["no_qtn_detail"].astype(str).str.replace("|", "/", regex=False)
    out["ps_input"] = out["id"].astype(str) + "|" + text + "|" + no_qtn + "|" + ctx
    return out


def read_ps_output(path):
    """
    Reads PSRunner's JSONL output and validates each row with clean_tags.
    Returns (results, invalid): results = id | tags | rationale; invalid = {id: reason}.
    """
    rows, invalid = {}, {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                    rid = str(obj["id"]).strip()
                except (json.JSONDecodeError, KeyError):
                    continue
                tags, reason = clean_tags(obj.get("tags"))
                if tags is None:
                    invalid[rid] = reason
                else:
                    rows[rid] = {"id": rid, "tags": tags, "rationale": str(obj.get("rationale", "")).strip()}
    return pd.DataFrame(list(rows.values()), columns=["id", "tags", "rationale"]), invalid


def _drop_from_jsonl(path, ids):
    """Removes rows by id from the output file so the runner retries them; copies go to <path>.invalid."""
    keep, drop = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rid = str(json.loads(line)["id"]).strip()
            except (json.JSONDecodeError, KeyError):
                keep.append(line)
                continue
            (drop if rid in ids else keep).append(line)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(keep)
    with open(str(path) + ".invalid", "a", encoding="utf-8") as f:
        f.writelines(drop)


def ingest_ps_output(lib, output_path, prompt_version=PROMPT_VERSION, lib_path=LIB_PATH):
    """
    Saves the runner's validated results to the library as PS tags for prompt_version.
    Safe to run any time and as often as you like (e.g. after an interrupted run).
    Rows that fail our checks (unknown code, bad sentiment) are removed from the output file
    so the next run retries them. Returns (lib, invalid).
    """
    results, invalid = read_ps_output(output_path)
    if invalid:
        _drop_from_jsonl(output_path, set(invalid))
        print(f"{len(invalid)} rows failed validation and were removed from the output file "
              f"(copies in *.invalid) — they are retried on the next run")

    ids = lib.loc[lib["verbatim_id"] != "", ["verbatim_id"] + CACHE_KEY].drop_duplicates("verbatim_id")
    rows = results.rename(columns={"id": "verbatim_id"}).merge(ids, on="verbatim_id", how="inner")
    if len(rows) < len(results):
        print(f"Warning: {len(results) - len(rows)} ids in the output file are not in the library — ignored")

    lib = add_to_library(lib, rows, "ps", prompt_version, verbose=False)
    save_library(lib, lib_path)
    return lib, invalid


def _check_runner(runner, prompt_version):
    """The runner skips ids already in its output file, so that file must belong to this prompt version."""
    if prompt_version not in runner.output_path.name:
        raise ValueError(f"Put the prompt version in the runner's output file name "
                         f"(e.g. tagged_{prompt_version}.jsonl). Otherwise a rerun under a new "
                         f"version would treat old results as already done.")


def _unresolved(to_tag, lib, runner, prompt_version, invalid):
    """to_tag rows with no PS tag yet, with the reason (from validation and the runner's logs)."""
    done = set(lib.loc[(lib["source"] == "ps") & (lib["prompt_version"] == prompt_version), "verbatim_id"])
    left = to_tag[~to_tag["id"].isin(done)]

    reasons = {}
    for name in ["failed_rows.csv", "rejected_rows.csv"]:
        path = runner.log_dir / name
        if path.exists():
            r = pd.read_csv(path, dtype=str)
            reasons.update(dict(zip(r["id"], r["reason"])))
    reasons.update({k: f"invalid output: {v} (retried on next run)" for k, v in invalid.items()})

    return pd.DataFrame({
        "id": left["id"].values,
        "verbatim": left["normalized_verbatim"].values,
        "reason": [reasons.get(i, "not processed yet (rerun to continue)") for i in left["id"]],
    })


# =====================================================================
# 6. Workflow
# =====================================================================

def batch_qc(results):
    """
    Quick health check on freshly tagged rows (needs tags + rationale columns).
    MDRi averages ~1.35-1.4 tags per response. A 5.2 rate that jumps, avg tags that drift up,
    or low rationale diversity means something went wrong (e.g. the model started
    templating or over-tagging).
    """
    if len(results) == 0:
        return
    tags = results["tags"].apply(_d)
    n = len(results)
    print(f"QC: {n} rows | 5.2 rate {tags.apply(lambda d: NON_ACTIONABLE in d).mean():.1%} "
          f"| avg tags {tags.apply(len).mean():.2f} (MDRi ~1.35-1.4) "
          f"| distinct rationales {results['rationale'].nunique() / n:.0%}")


def tag_with_ps(to_tag, runner, prompt, lib, lib_path=LIB_PATH,
                prompt_version=PROMPT_VERSION, step=50, mask=True):
    """
    Sends to_tag through PS with the runner (ps_utils.PSRunner), then validates the runner's
    output file and saves it to the library. Interrupted runs are fine: the runner resumes
    from its output file, and results are saved to the library every time this runs.
    Returns (lib, flagged): flagged = rows without a PS tag, with the reason.
    """
    _check_runner(runner, prompt_version)
    if len(to_tag):
        runner.run(add_ps_input(to_tag, mask), prompt, step=step)

    lib, invalid = ingest_ps_output(lib, runner.output_path, prompt_version, lib_path)
    flagged = _unresolved(to_tag, lib, runner, prompt_version, invalid)

    print(f"Done: {len(to_tag) - len(flagged)} of {len(to_tag)} tagged and saved | {len(flagged)} unresolved")
    fresh = lib[(lib["source"] == "ps") & (lib["prompt_version"] == prompt_version)
                & lib["verbatim_id"].isin(to_tag["id"])]
    batch_qc(fresh)
    return lib, flagged


def apply_library(df, lib, prompt_version=PROMPT_VERSION, use_mdri=False,
                  verbatim_col="verbatim", context_col="no_qtn_detail"):
    """
    Attaches tags to every row of the full batch as llm_tags / llm_rationale
    (named so they don't clash with MDRi's own tags column), plus tag_source ("ps" / "mdri").
    Uses PS tags for prompt_version. With use_mdri=True, MDRi's tags take priority where they exist.
    """
    df = df.drop(columns=["llm_tags", "llm_rationale", "tag_source"], errors="ignore").reset_index(drop=True)
    keys = _prep_keys(df, verbatim_col, context_col)[CACHE_KEY]

    cols = CACHE_KEY + ["tags", "rationale", "source"]
    parts = [lib.loc[(lib["source"] == "ps") & (lib["prompt_version"] == prompt_version), cols]]
    if use_mdri:
        parts.insert(0, _mdri_rows(lib)[cols])                        # MDRi first = priority
    pool = pd.concat(parts).drop_duplicates(CACHE_KEY, keep="first")

    mapped = keys.merge(pool, on=CACHE_KEY, how="left")               # left merge keeps row order
    out = df.copy()
    out["llm_tags"] = mapped["tags"].values
    out["llm_rationale"] = mapped["rationale"].values
    out["tag_source"] = mapped["source"].values

    missing = out["llm_tags"].isna().sum()
    if missing:
        print(f"Warning: {missing} rows still have no tags under {prompt_version}")
    return out


def run_ps_pipeline(df_new, prompt_path, runner, lib_path=LIB_PATH,
                    prompt_version=PROMPT_VERSION, use_mdri=False, step=50):
    """
    Whole flow in one call: load prompt + library -> find what needs tagging -> PS -> map back.
    Returns (df_tagged, flagged).
    use_mdri=False: MDRi tags are ignored (compare PS vs MDRi).
    use_mdri=True:  verbatims MDRi already covers reuse its tags; only the rest go to PS.
    """
    prompt = load_prompt(prompt_path)
    lib = load_library(lib_path)
    to_tag, lib = split_batch(df_new, lib, prompt_version, use_mdri, lib_path)
    lib, flagged = tag_with_ps(to_tag, runner, prompt, lib, lib_path, prompt_version, step)
    df_tagged = apply_library(df_new, lib, prompt_version, use_mdri)
    return df_tagged, flagged


def step3_apply(df_new, lib_path=LIB_PATH, prompt_version=PROMPT_VERSION, use_mdri=False):
    """Map the saved library tags onto a batch (no tagging)."""
    return apply_library(df_new, load_library(lib_path), prompt_version, use_mdri)


def attach_llm_output(to_tag, llm_output, tags_col="tags", rationale_col="rationale"):
    """
    Joins results (id, tags, rationale, e.g. from read_ps_output) back onto to_tag via id,
    keyed by normalized_verbatim + no_qtn_detail. For prompt experiments; the main pipeline
    saves to the library instead.
    """
    out = llm_output.copy()
    for c in [tags_col, rationale_col]:
        if c not in out.columns:
            out[c] = None
    out = out.rename(columns={tags_col: "tags", rationale_col: "rationale"})
    out["id"] = out["id"].astype(str).str.strip()
    out["tags"] = out["tags"].apply(to_dict)
    out = out[["id", "tags", "rationale"]].drop_duplicates("id", keep="last")

    base = (to_tag.rename(columns={"verbatim": "normalized_verbatim"})
                  .drop(columns=["tags", "rationale"], errors="ignore"))
    base["id"] = base["id"].astype(str).str.strip()
    tagged = base.merge(out, on="id", how="left")

    missing = tagged["tags"].isna().sum()
    if missing:
        print(f"Warning: {missing} ids have no parseable tags in the LLM output")
    return tagged


def rationale_diversity(df, rationale_col="llm_rationale", top_n=10):
    """
    Low ratio / the same few strings repeated = templated output, i.e. the LLM likely
    classified with a script instead of reading each row.
    """
    s = df[rationale_col].dropna()
    ratio = s.nunique() / max(len(s), 1)
    print(f"Distinct rationales: {s.nunique()} of {len(s)} ({ratio:.0%})")
    return s.value_counts().head(top_n)


# =====================================================================
# 7. Evaluation vs MDRi ground truth
# =====================================================================
# `merged` = one row per response with two dict columns:
#   mdri_drivers (ground truth) and llm_tags (prediction), both {"3.1": "negative", ...}
# Evaluate with use_mdri=False, otherwise llm_tags is MDRi's own tags for covered verbatims.

def score_predictions(merged, true_col="mdri_drivers", pred_col="llm_tags", sentiment_exclude=()):
    """
    exact_match / jaccard (sentiment-blind) + sentiment_accuracy on overlapping tags.
    sentiment_exclude: codes to leave out of sentiment scoring, e.g. ("5.2",) —
    Non-Actionable has no real sentiment, so MDRi and the LLM use different placeholders
    and it drags the sentiment number down. Default () keeps earlier numbers comparable.
    """
    out = merged.copy()
    skip = set(sentiment_exclude)

    def jaccard(a, b):
        a, b = set(a), set(b)
        return 1.0 if not a and not b else len(a & b) / len(a | b)

    def sentiment_acc(t, p):
        overlap = (set(t) & set(p)) - skip
        if not overlap:
            return float("nan")
        return sum(t[c] == p[c] for c in overlap) / len(overlap)

    t = out[true_col].apply(_d)
    p = out[pred_col].apply(_d)
    out["exact_match"] = [int(set(a) == set(b)) for a, b in zip(t, p)]
    out["jaccard"] = [jaccard(a, b) for a, b in zip(t, p)]
    out["sentiment_accuracy"] = [sentiment_acc(a, b) for a, b in zip(t, p)]
    out["n_true"] = t.apply(len)
    out["n_pred"] = p.apply(len)
    return out


def summarize_accuracy(scored_df, jaccard_threshold=0.75):
    return {
        "n_responses": len(scored_df),
        "exact_match_pct": round(scored_df["exact_match"].mean() * 100, 1),
        f"jaccard_ge_{int(jaccard_threshold * 100)}pct":
            round((scored_df["jaccard"] >= jaccard_threshold).mean() * 100, 1),
        "avg_jaccard": round(scored_df["jaccard"].mean(), 3),
        "avg_sentiment_accuracy": round(scored_df["sentiment_accuracy"].mean(), 3),
    }


def subdriver_disagreement(merged, true_col="mdri_drivers", pred_col="llm_tags",
                           all_subdrivers=VALID_SUBDRIVERS):
    """FN = true but missed; FP = predicted but not true. Sorted by total disagreement."""
    t = merged[true_col].apply(_d)
    p = merged[pred_col].apply(_d)
    rows = []
    for code in sorted(all_subdrivers):
        fn = sum(code in a and code not in b for a, b in zip(t, p))
        fp = sum(code not in a and code in b for a, b in zip(t, p))
        rows.append({"subdriver": code, "false_negative": fn,
                     "false_positive": fp, "total_disagreement": fn + fp})
    return pd.DataFrame(rows).sort_values("total_disagreement", ascending=False)


def find_confusion_pairs(merged, true_col="mdri_drivers", pred_col="llm_tags", min_count=3):
    """When a true code is missed, what was tagged instead? Frequent pairs = systematic confusion."""
    counts = {}
    for a, b in zip(merged[true_col].apply(_d), merged[pred_col].apply(_d)):
        for m in set(a) - set(b):
            for x in set(b) - set(a):
                counts[(m, x)] = counts.get((m, x), 0) + 1
    df = pd.DataFrame([{"true_code": m, "predicted_instead": x, "count": c}
                       for (m, x), c in counts.items()])
    if df.empty:
        return df
    return df.sort_values("count", ascending=False).query("count >= @min_count")


def subdriver_sentiment_mismatch(merged, true_col="mdri_drivers", pred_col="llm_tags",
                                 all_subdrivers=VALID_SUBDRIVERS):
    """Sentiment errors only where both sides agree the tag applies."""
    t = merged[true_col].apply(_d)
    p = merged[pred_col].apply(_d)
    rows = []
    for code in sorted(all_subdrivers):
        pairs = [(a[code], b[code]) for a, b in zip(t, p) if code in a and code in b]
        mism = sum(x != y for x, y in pairs)
        rows.append({"subdriver": code, "n_overlap": len(pairs), "sentiment_mismatch": mism,
                     "mismatch_rate": mism / len(pairs) if pairs else float("nan")})
    return pd.DataFrame(rows).sort_values("mismatch_rate", ascending=False)


def add_readable_names(df, code_col, subdriver_names=SUBDRIVER_NAMES, driver_names=DRIVER_NAMES):
    """Adds <code_col>_name. Detects sub-driver ("3.1") vs driver ("3") codes automatically."""
    out = df.copy()
    sample = str(out[code_col].dropna().iloc[0]) if len(out) else ""
    lookup = subdriver_names if "." in sample else driver_names
    out[f"{code_col}_name"] = out[code_col].map(lookup)
    unmapped = out[f"{code_col}_name"].isna().sum()
    if unmapped:
        print(f"Note: {unmapped} codes not found in the name lookup")
    return out


def show_mismatches(scored, subdriver, model="llm", other_code=None, n=10,
                    true_col="mdri_drivers", pred_col="llm_tags",
                    verbatim_col="verbatim", rationale_col="llm_rationale",
                    extra_cols=("nps_gp", "no_qtn_detail"), seed=42):
    """
    Shows sample rows where the LLM and MDRi disagree on one sub-driver.

    subdriver:  the code to inspect, e.g. "2.5"
    model:      which side HAS the code
                  "llm"  -> LLM tagged it, MDRi didn't  (false positives)
                  "mdri" -> MDRi tagged it, LLM didn't  (false negatives)
    other_code: optional — narrow to one confusion pair (the code the other side used)
    n:          sample size (None = show all)
    For a different prediction column, e.g. an experiment: pred_col="ps_v6_tags".
    """
    if model not in ("llm", "mdri"):
        raise ValueError('model must be "llm" or "mdri"')

    t = scored[true_col].apply(_d)
    p = scored[pred_col].apply(_d)
    has, lacks = (p, t) if model == "llm" else (t, p)

    mask = [subdriver in h and subdriver not in l for h, l in zip(has, lacks)]
    if other_code:
        mask = [m and other_code in l and other_code not in h
                for m, h, l in zip(mask, has, lacks)]

    hits = scored[mask]
    other_side = "MDRi" if model == "llm" else "LLM"
    desc = f"{model.upper()} tagged {subdriver}, {other_side} did not"
    if other_code:
        desc += f" ({other_side} used {other_code} instead)"
    print(f"{desc}: {len(hits)} rows" + (f" | showing {min(n, len(hits))}" if n else ""))

    if hits.empty:
        return hits

    cols = [verbatim_col, true_col, pred_col, rationale_col] + list(extra_cols)
    cols = [c for c in cols if c in hits.columns]
    sample = hits if n is None or n >= len(hits) else hits.sample(n, random_state=seed)
    sample = sample[cols].rename(columns={true_col: "mdri", pred_col: "llm"})

    try:
        from IPython.display import display
        with pd.option_context("display.max_colwidth", None, "display.max_rows", None):
            display(sample.style.set_properties(**{"white-space": "pre-wrap", "text-align": "left"}))
    except Exception:
        with pd.option_context("display.max_colwidth", None):
            print(sample.to_string())
    return sample


# =====================================================================
# 8. Long format (for the waterfall comparison)
# =====================================================================

def to_long_format(df, id_cols=ID_COLS, true_col="mdri_drivers", pred_col="llm_tags",
                   true_label="mdri", pred_label="llm", keep_cols=("nps_gp",)):
    """
    One row per (response, sub-driver, model):
      id | subdriver | sentiment | model  (+ any keep_cols, e.g. nps_gp for the NPS calc)
    Filter to Promoters/Detractors BEFORE calling this if that's the scope.
    """
    id_cols = [id_cols] if isinstance(id_cols, str) else list(id_cols)
    keep_cols = [c for c in keep_cols if c in df.columns]

    rows = []
    for r in df.to_dict("records"):
        response_id = "|".join(str(r[c]) for c in id_cols)
        extras = {c: r[c] for c in keep_cols}
        for col, label in [(true_col, true_label), (pred_col, pred_label)]:
            for code, sentiment in _d(r.get(col)).items():
                rows.append({"id": response_id, "subdriver": code,
                             "sentiment": sentiment, "model": label, **extras})
    return pd.DataFrame(rows)


# %% 2. MDRi dictionary functions  (from mdri_dictionary.py)
# =====================================================================
# Sub-driver names -> codes
# =====================================================================
# df_true's mdri_drivers column holds sub-driver NAMES ({"Fees & Charges": "negative"});
# the library stores CODES ({"3.1": "negative"}). Convert before comparing or saving.

NAME_TO_CODE = {name.lower(): code for code, name in SUBDRIVER_NAMES.items()}


def names_to_codes(tags):
    """{"Fees & Charges": "negative"} -> {"3.1": "negative"}. Keys that are already codes are kept.
    Names are matched ignoring case and surrounding spaces. Unrecognised keys are left as they are
    (the caller checks for them and stops)."""
    out = {}
    for k, v in tags.items():
        k = str(k).strip()
        out[k if k in VALID_SUBDRIVERS else NAME_TO_CODE.get(k.lower(), k)] = v
    return out


# =====================================================================
# Period labels
# =====================================================================

def _period_ordinal(label, *, boundary=None):
    """Turns a period label into a sortable (year, tier) pair. Recognises:
      - half-year: "2025 1H" / "2025H1" / "H1 2025" (with or without a space/dash)
      - interim: any label containing "INTERIM" and a 4-digit year, with an optional "Q1".."Q4"
      - a bare year: as an actual label ("2025") it means that year, closed out and finalised;
        as DICT_START/DICT_END (boundary="start"/"end") it means the very start or very end of that year,
        so every label for that year is included regardless of how it is later labelled.
    Returns None for anything else, which is then excluded and reported in the cell 1 printout."""
    s = str(label).strip().upper()

    m = (re.match(r"^(\d{4})\s*[- ]?\s*(1H|2H|H1|H2)$", s) or
         re.match(r"^(1H|2H|H1|H2)\s*[- ]?\s*(\d{4})$", s))
    if m:
        g = m.groups()
        year, half = (g[0], g[1]) if g[0].isdigit() else (g[1], g[0])
        return (int(year), _TIER_H1 if "1" in half else _TIER_H2)

    if "INTERIM" in s:
        ym = re.search(r"\d{4}", s)
        if not ym:
            return None                     # an interim label needs a year to be placed at all
        qm = re.search(r"Q\s*([1-4])", s) or re.search(r"([1-4])\s*Q\b", s)
        tier = _TIER_Q[int(qm.group(1))] if qm else _TIER_INTERIM_UNK
        return (int(ym.group()), tier)

    if re.match(r"^\d{4}$", s):
        if boundary == "start":
            return (int(s), _TIER_START)
        if boundary == "end":
            return (int(s), _TIER_END)
        return (int(s), _TIER_YEAR)         # a bare year as a real label = that year, closed out

    return None


# =====================================================================
# Build the dictionary
# =====================================================================

def build_mdri_dictionary(frames, period_col, start, end, tags_col="mdri_drivers"):
    """One row per verbatim + context: the newest (latest-period) MDRi tags in range,
    plus how consistent MDRi was."""
    df = pd.concat(frames, ignore_index=True)
    if not period_col or period_col not in df.columns:
        raise ValueError(f"Set PERIOD_COL in cell 0; {period_col!r} is not a column. "
                         f"Columns with 'year' or 'period' in the name: "
                         f"{[c for c in df.columns if 'year' in c.lower() or 'period' in c.lower()]}")
    start_ord, end_ord = _period_ordinal(start, boundary="start"), _period_ordinal(end, boundary="end")
    assert start_ord and end_ord, f"Could not parse DICT_START={start!r} / DICT_END={end!r} as a year or 'YYYY 1H'/'YYYY 2H'"

    d = _prep_keys(df)
    labels = df[period_col].astype(str)
    ords = labels.apply(_period_ordinal)
    in_range = ords.apply(lambda o: o is not None and start_ord <= o <= end_ord)
    n_all, n_unparsed = len(d), int(ords.isna().sum())
    seen = (pd.DataFrame({"label": labels, "ord": ords, "in_range": in_range}).drop_duplicates("label")
            .sort_values("label"))
    print("Distinct period labels found (check these before trusting the dictionary):")
    for _, r in seen.iterrows():
        tag = "in range" if r["in_range"] else ("unparsed, excluded" if r["ord"] is None else "out of range")
        print(f"  {r['label']!r:30s} {tag}")

    d = d[in_range.values].copy()
    d["_ord"] = ords[in_range.values].values
    d["_label"] = labels[in_range.values].values
    d = d.assign(_tags=d[tags_col].apply(to_dict))
    d["_tags"] = d["_tags"].apply(lambda t: names_to_codes(t) if isinstance(t, dict) else t)
    unknown = sorted({k for t in d["_tags"] if isinstance(t, dict) for k in t if k not in VALID_SUBDRIVERS})
    if unknown:
        raise ValueError(f"{len(unknown)} tag keys are neither a sub-driver code nor a known name: {unknown[:15]}. "
                         f"Fix them or add them to SUBDRIVER_NAMES before building.")
    d = d[d["_tags"].apply(lambda t: isinstance(t, dict) and _has_real_code(t))].copy()   # skip untagged / placeholder-only
    d["_json"] = d["_tags"].apply(lambda t: json.dumps(t, sort_keys=True, ensure_ascii=False))
    d["_codes"] = d["_tags"].apply(lambda t: ",".join(sorted(t)))
    d = d.sort_values("_ord", kind="mergesort")       # stable: within the same period, the later row in the file wins

    dic = (d.groupby(CACHE_KEY, sort=False)
             .agg(tags_json=("_json", "last"), kept_period=("_label", "last"), first_period=("_label", "first"),
                  n_responses=("_json", "size"), n_tag_sets=("_json", "nunique"), n_code_sets=("_codes", "nunique"),
                  majority_json=("_json", lambda s: s.value_counts().index[0]),
                  max_n=("_json", lambda s: s.value_counts().iloc[0]),
                  kept_n=("_json", lambda s: int((s == s.iloc[-1]).sum())))
             .reset_index())
    dic["kind"] = np.where(dic.n_code_sets > 1, "codes differ", np.where(dic.n_tag_sets > 1, "sentiment only", "consistent"))
    dic["newest_is_majority"] = dic.kept_n == dic.max_n          # a tie for most common counts as yes

    bad = dic[dic.kind != "consistent"]                          # detail for the inconsistent ones: every tag set, how often, latest period
    detail = {}
    if len(bad):
        in_bad = pd.MultiIndex.from_frame(d[CACHE_KEY]).isin(pd.MultiIndex.from_frame(bad[CACHE_KEY]))
        for key, grp in d[in_bad].groupby(CACHE_KEY, sort=False):
            detail[key] = " | ".join(f"{js} x{len(s)} (latest {s['_label'].iloc[-1]})"
                                     for js, s in grp.groupby("_json", sort=False))
    dic["other_tag_sets"] = [detail.get(k, "") for k in zip(dic.normalized_verbatim, dic.no_qtn_detail)]
    dic["tags"] = dic["tags_json"].apply(json.loads)
    dic["rationale"] = [f"{FLAG}: [{k}] {s} tag sets over {n} responses; kept newest ({t})" if k != "consistent" else ""
                        for k, s, n, t in zip(dic.kind, dic.n_tag_sets, dic.n_responses, dic.kept_period)]

    n_codes, n_sent = int((dic.kind == "codes differ").sum()), int((dic.kind == "sentiment only").sum())
    print(f"\nMDRi {start} to {end}: {len(d)} tagged responses (of {n_all}; {n_unparsed} with an unparsed period label "
          f"were left out) -> {len(dic)} unique verbatim + context")
    print(f"  inconsistent: {n_codes} with different codes ({n_codes / len(dic):.1%}) | {n_sent} sentiment only | "
          f"newest differs from the most common set in {int((~dic.newest_is_majority).sum())}")
    return dic


# =====================================================================
# Load it into the library
# =====================================================================

def load_mdri_dictionary(lib, dic, lib_path=LIB, audit_path=AUDIT_PATH):
    """Adds/updates mdri rows from this build. An existing mdri entry whose verbatim + context is
    NOT in this build (because it falls outside DICT_START/DICT_END, or its df_true row is gone, e.g.
    an interim label that got replaced) is left exactly as it was -- nothing is ever deleted here.

    MDRi's tag can also change between two runs of this cell for a verbatim that IS in both builds --
    MDRi corrected something, or a more final period came in with a different tag. That is flagged too
    (kind "retagged since last build"), separately from inconsistency WITHIN one build's responses."""
    if os.path.exists(lib_path):
        backup = f"{lib_path}.bak_{datetime.now():%Y%m%d_%H%M%S}"      # timestamped: never overwrites an earlier backup
        shutil.copy(lib_path, backup)
        print(f"Library backed up to {backup}")
    old_mdri = lib[lib["source"] == "mdri"]
    old_tags_by_key = {k: t for k, t in zip(old_mdri[CACHE_KEY].itertuples(index=False, name=None), old_mdri["tags"])}
    old_mdri_keys = set(old_tags_by_key)

    dic = assign_ids(dic, lib)                                  # a verbatim already in the library (any
                                                                # source) keeps its existing id
    key_tuples = list(dic[CACHE_KEY].itertuples(index=False, name=None))
    dic["prev_tags"] = [old_tags_by_key.get(k) for k in key_tuples]
    dic["retagged"] = [p is not None and p != t for p, t in zip(dic["prev_tags"], dic["tags"])]
    dic["kind"] = [" + ".join(filter(None, [None if k == "consistent" else k,
                                            "retagged since last build" if r else None])) or "consistent"
                   for k, r in zip(dic["kind"], dic["retagged"])]
    dic["rationale"] = [
        (f"{FLAG}: [{k}] " + " | ".join(filter(None, [
            f"{n_sets} tag sets over {resp} responses; kept newest ({kp})" if n_codes > 1 or n_sets > 1 else None,
            (f"was {json.dumps(p, ensure_ascii=False, sort_keys=True)}, now {tj}") if retag else None,
        ]))) if k != "consistent" else ""
        for k, n_codes, n_sets, resp, kp, p, tj, retag in zip(
            dic["kind"], dic["n_code_sets"], dic["n_tag_sets"], dic["n_responses"], dic["kept_period"],
            dic["prev_tags"], dic["tags_json"], dic["retagged"])
    ]

    new_keys = set(key_tuples)
    lib2 = add_to_library(lib, dic[["verbatim_id"] + CACHE_KEY + ["tags", "rationale"]], source="mdri", verbose=False)
    save_library(lib2, lib_path)

    cols = ["verbatim_id"] + CACHE_KEY + ["kind", "n_responses", "n_tag_sets", "tags_json", "kept_period",
                                          "majority_json", "newest_is_majority", "other_tag_sets", "prev_tags", "retagged"]
    audit = dic.loc[dic.kind != "consistent", cols].rename(columns={"tags_json": "kept_tags", "majority_json": "most_common_tags"})
    audit.sort_values(["retagged", "kind", "n_responses"], ascending=[False, True, False]).to_csv(
        audit_path, index=False, encoding="utf-8-sig")
    print(f"Library: {int((lib2.source == 'mdri').sum())} mdri entries total | this build: {len(new_keys)} "
          f"({len(new_keys - old_mdri_keys)} new, {len(new_keys & old_mdri_keys)} updated) | "
          f"{len(old_mdri_keys - new_keys)} earlier mdri entries kept unchanged (outside this build) | "
          f"{int(dic['retagged'].sum())} retagged since the last build | "
          f"audit file: {audit_path} ({len(audit)} flagged verbatims)")
    return lib2


def import_ps_tags(lib, other_lib_path, prompt_version):
    """Copies PS tags for one prompt version from another library (e.g. the non-wealth test library),
    matched by verbatim + context."""
    other = load_library(other_lib_path)
    src = other[(other["source"] == "ps") & (other["prompt_version"] == prompt_version)]
    keys = assign_ids(src[CACHE_KEY + ["tags", "rationale"]].drop_duplicates(CACHE_KEY), lib)
    return add_to_library(lib, keys, source="ps", prompt_version=prompt_version)


# %% 3. Build the MDRi dictionary and load it into the library (nothing goes to PS)
# needs df_true (the response-level table with verbatim, no_qtn_detail, mdri_drivers, year_default_dimension)
import shutil
print(f"df_true: {len(df_true)} responses")
mdri_dict = build_mdri_dictionary([df_true], PERIOD_COL, DICT_START, DICT_END)
lib = load_mdri_dictionary(load_library(LIB), mdri_dict)
