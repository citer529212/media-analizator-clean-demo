from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


DICTIONARY_FILES: List[str] = [
    "ideological_markers.csv",
    "emotional_markers.csv",
    "metaphor_markers.csv",
    "evi_lexicon.csv",
    "actor_actions.csv",
    "consequence_markers.csv",
    "ideological_frames.csv",
    "salience_patterns.csv",
    "technical_mention_patterns.csv",
    "candidate_terms.csv",
    "verified_terms.csv",
    "rejected_terms.csv",
    "dictionary_change_log.csv",
]

BOOL_ALLOWED = {"yes", "no", "true", "false", "1", "0"}
POLARITY_ALLOWED = {"positive", "negative", "mixed", "context_dependent"}
POLARITY_HINT_ALLOWED = {"positive", "negative", "neutral", "mixed", "context_dependent"}
INTENSITY_ALLOWED = {"weak", "medium", "strong"}
S_ALLOWED = {0.0, 0.25, 0.5, 1.0}


def load_dictionary_file(path) -> pd.DataFrame:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return pd.DataFrame()

    ext = p.suffix.lower()
    if ext in {".xlsx", ".xls"}:
        try:
            return pd.read_excel(p)
        except Exception:
            return pd.DataFrame()

    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(p, encoding=enc)
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
        except Exception:
            continue
    return pd.DataFrame()


def normalize_dictionary_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [re.sub(r"\s+", "_", str(c).strip().lower()) for c in out.columns]
    return out


def _schema_base() -> Dict[str, Any]:
    return {
        "required_columns": [],
        "required_any": [],
        "recommended_columns": [],
        "critical_columns": [],
        "allowed_values": {},
    }


def get_dictionary_schema(dictionary_name: str) -> dict:
    name = Path(dictionary_name).name.casefold()
    s = _schema_base()

    if name == "ideological_markers.csv":
        s.update(
            {
                "required_columns": ["term", "lemma", "language", "verified"],
                "recommended_columns": [
                    "category",
                    "semantic_zone",
                    "polarity_hint",
                    "strength_hint",
                    "context_dependent",
                    "examples",
                    "exclude_patterns",
                    "source",
                ],
                "critical_columns": ["term", "language", "verified", "examples", "context_dependent", "semantic_zone", "polarity_hint"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "polarity_hint": POLARITY_HINT_ALLOWED,
                },
            }
        )
    elif name == "emotional_markers.csv":
        s.update(
            {
                "required_columns": ["term", "lemma", "language", "emotion_type", "intensity_level", "weight", "verified"],
                "recommended_columns": ["polarity_hint", "context_dependent", "examples", "exclude_patterns", "source"],
                "critical_columns": [
                    "term",
                    "language",
                    "verified",
                    "examples",
                    "context_dependent",
                    "emotion_type",
                    "intensity_level",
                    "weight",
                    "polarity_hint",
                ],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "intensity_level": INTENSITY_ALLOWED,
                    "polarity_hint": POLARITY_HINT_ALLOWED,
                },
            }
        )
    elif name == "metaphor_markers.csv":
        s.update(
            {
                "required_columns": ["term", "lemma", "language", "metaphor_model", "verified"],
                "recommended_columns": [
                    "source_domain",
                    "target_domain",
                    "conventionality",
                    "default_strength",
                    "context_dependent",
                    "examples",
                    "exclude_patterns",
                    "source",
                ],
                "critical_columns": ["term", "language", "verified", "examples", "context_dependent", "metaphor_model"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                },
            }
        )
    elif name == "evi_lexicon.csv":
        s.update(
            {
                "required_columns": ["term", "lemma", "language", "polarity", "verified"],
                "recommended_columns": [
                    "evaluative_strength",
                    "semantic_domain",
                    "context_dependent",
                    "examples",
                    "exclude_patterns",
                    "source",
                ],
                "critical_columns": ["term", "language", "verified", "examples", "context_dependent", "polarity"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "polarity": POLARITY_ALLOWED,
                },
            }
        )
    elif name == "actor_actions.csv":
        s.update(
            {
                "required_columns": ["action_term", "language", "default_polarity", "verified"],
                "recommended_columns": [
                    "lemma",
                    "action_type",
                    "default_strength",
                    "actor_role",
                    "patient_role",
                    "context_dependent",
                    "examples",
                    "exclude_patterns",
                    "source",
                ],
                "critical_columns": ["action_term", "language", "verified", "examples", "context_dependent", "default_polarity"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "default_polarity": POLARITY_ALLOWED,
                },
            }
        )
    elif name == "consequence_markers.csv":
        s.update(
            {
                "required_columns": ["term", "language", "polarity", "verified"],
                "recommended_columns": ["lemma", "consequence_type", "strength", "affected_domain", "context_dependent", "examples", "source"],
                "critical_columns": ["term", "language", "verified", "examples", "context_dependent", "polarity"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "polarity": POLARITY_ALLOWED,
                },
            }
        )
    elif name == "ideological_frames.csv":
        s.update(
            {
                "required_columns": ["frame_term", "language", "verified"],
                "recommended_columns": [
                    "lemma",
                    "frame_type",
                    "ideological_zone",
                    "polarity_hint",
                    "strength_hint",
                    "context_dependent",
                    "examples",
                    "source",
                ],
                "critical_columns": ["frame_term", "language", "verified", "examples", "context_dependent", "polarity_hint"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                    "context_dependent": BOOL_ALLOWED,
                    "polarity_hint": POLARITY_HINT_ALLOWED,
                },
            }
        )
    elif name == "salience_patterns.csv":
        s.update(
            {
                "required_columns": ["pattern", "pattern_type", "s_r", "verified"],
                "recommended_columns": ["salience_label", "explanation", "examples", "source"],
                "critical_columns": ["pattern", "s_r", "verified", "examples"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                },
            }
        )
    elif name == "technical_mention_patterns.csv":
        s.update(
            {
                "required_columns": ["pattern", "pattern_type", "s_r", "verified"],
                "recommended_columns": ["technical_segment", "explanation", "examples", "source"],
                "critical_columns": ["pattern", "s_r", "verified", "examples"],
                "allowed_values": {
                    "verified": BOOL_ALLOWED,
                },
            }
        )
    elif name == "candidate_terms.csv":
        s.update(
            {
                "required_columns": ["candidate_term"],
                "recommended_columns": ["language", "proposed_dictionary", "status", "examples"],
                "critical_columns": ["candidate_term"],
                "allowed_values": {},
            }
        )
    elif name == "verified_terms.csv":
        s.update(
            {
                "required_columns": ["term"],
                "recommended_columns": ["language", "source_dictionary", "verified"],
                "critical_columns": ["term"],
                "allowed_values": {"verified": BOOL_ALLOWED},
            }
        )
    elif name == "rejected_terms.csv":
        s.update(
            {
                "required_columns": ["term"],
                "recommended_columns": ["language", "reason", "status"],
                "critical_columns": ["term"],
                "allowed_values": {},
            }
        )
    elif name == "dictionary_change_log.csv":
        s.update(
            {
                "required_columns": ["action"],
                "recommended_columns": ["term", "dictionary_name", "timestamp"],
                "critical_columns": ["action"],
                "allowed_values": {},
            }
        )

    return s


def validate_dictionary_schema(df: pd.DataFrame, dictionary_name: str) -> dict:
    schema = get_dictionary_schema(dictionary_name)
    cols = [str(c) for c in df.columns]
    colset = set(cols)

    required = schema.get("required_columns", [])
    rec = schema.get("recommended_columns", [])
    critical = schema.get("critical_columns", [])

    missing_required = [c for c in required if c not in colset]
    missing_recommended = [c for c in rec if c not in colset]
    missing_critical = [c for c in critical if c not in colset]

    known = set(required + rec + critical)
    unexpected = sorted([c for c in cols if c not in known])

    if missing_required or missing_critical:
        status = "invalid" if missing_critical else "incomplete"
    elif missing_recommended or unexpected:
        status = "valid_with_warnings"
    else:
        status = "valid"

    return {
        "dictionary_name": dictionary_name,
        "schema_status": status,
        "missing_required_columns": missing_required,
        "missing_recommended_columns": missing_recommended,
        "missing_critical_columns": missing_critical,
        "unexpected_columns": unexpected,
        "required_columns": required,
        "recommended_columns": rec,
        "critical_columns": critical,
    }


def _is_empty(v: Any) -> bool:
    if v is None:
        return True
    s = str(v).strip()
    return s == "" or s.casefold() in {"nan", "none", "null"}


def _primary_value(row: pd.Series) -> str:
    for c in ["term", "pattern", "action_term", "frame_term", "candidate_term", "lemma"]:
        if c in row.index and not _is_empty(row.get(c)):
            return str(row.get(c))
    return ""


def check_missing_values(df: pd.DataFrame, dictionary_name: str) -> pd.DataFrame:
    schema = get_dictionary_schema(dictionary_name)
    critical = [c for c in schema.get("critical_columns", []) if c in df.columns]
    issues: List[dict] = []

    for idx, row in df.iterrows():
        t = _primary_value(row)
        for c in critical:
            if _is_empty(row.get(c)):
                sev = "critical" if c in {"term", "pattern", "action_term", "frame_term", "language", "verified"} else "high"
                issues.append(
                    {
                        "dictionary_name": dictionary_name,
                        "row_index": int(idx),
                        "term_or_pattern": t,
                        "field": c,
                        "issue_type": "missing_value",
                        "severity": sev,
                        "details": "",
                    }
                )

    return pd.DataFrame(issues)


def check_duplicate_terms(df: pd.DataFrame, dictionary_name: str) -> pd.DataFrame:
    issues: List[dict] = []
    for col, dtype in [("term", "duplicate_term"), ("lemma", "duplicate_lemma"), ("pattern", "duplicate_pattern")]:
        if col not in df.columns:
            continue
        s = df[col].fillna("").astype(str).str.strip()
        norm = s.str.casefold()
        dup_vals = norm[(norm != "") & norm.duplicated(keep=False)].unique().tolist()
        for dv in dup_vals:
            idxs = df.index[norm == dv].tolist()
            raw = s[norm == dv].iloc[0] if any(norm == dv) else dv
            issues.append(
                {
                    "dictionary_name": dictionary_name,
                    "duplicate_type": dtype,
                    "duplicate_value": str(raw),
                    "row_indices": json.dumps([int(i) for i in idxs], ensure_ascii=False),
                    "severity": "medium",
                }
            )
    return pd.DataFrame(issues)


def _bool_like(v: Any) -> Optional[bool]:
    if _is_empty(v):
        return None
    s = str(v).strip().casefold()
    if s in {"yes", "true", "1"}:
        return True
    if s in {"no", "false", "0"}:
        return False
    return None


def _s_like(v: Any) -> Optional[float]:
    if _is_empty(v):
        return None
    s = str(v).strip()
    try:
        return float(s)
    except Exception:
        if "/" in s:
            parts = s.split("/")
            if len(parts) == 2:
                try:
                    a = float(parts[0])
                    b = float(parts[1])
                    if b != 0:
                        return a / b
                except Exception:
                    return None
    return None


def check_allowed_values(df: pd.DataFrame, dictionary_name: str) -> pd.DataFrame:
    issues: List[dict] = []

    def add_issue(idx: int, row: pd.Series, field: str, val: Any, details: str) -> None:
        issues.append(
            {
                "dictionary_name": dictionary_name,
                "row_index": int(idx),
                "term_or_pattern": _primary_value(row),
                "field": field,
                "issue_type": "invalid_allowed_value",
                "severity": "high",
                "details": f"{val} ({details})",
            }
        )

    for idx, row in df.iterrows():
        if "verified" in df.columns:
            v = str(row.get("verified", "")).strip().casefold()
            if v and v not in BOOL_ALLOWED:
                add_issue(idx, row, "verified", row.get("verified"), "expected yes/no/true/false/1/0")

        if "context_dependent" in df.columns:
            v = str(row.get("context_dependent", "")).strip().casefold()
            if v and v not in BOOL_ALLOWED:
                add_issue(idx, row, "context_dependent", row.get("context_dependent"), "expected yes/no/true/false/1/0")

        if "intensity_level" in df.columns:
            v = str(row.get("intensity_level", "")).strip().casefold()
            if v and v not in INTENSITY_ALLOWED:
                add_issue(idx, row, "intensity_level", row.get("intensity_level"), "expected weak/medium/strong")

        if "polarity" in df.columns:
            v = str(row.get("polarity", "")).strip().casefold()
            if v and v not in POLARITY_ALLOWED:
                add_issue(idx, row, "polarity", row.get("polarity"), "expected positive/negative/mixed/context_dependent")

        if "polarity_hint" in df.columns:
            v = str(row.get("polarity_hint", "")).strip().casefold()
            if v and v not in POLARITY_HINT_ALLOWED:
                add_issue(idx, row, "polarity_hint", row.get("polarity_hint"), "expected positive/negative/neutral/mixed/context_dependent")

        if "s_r" in df.columns:
            s = _s_like(row.get("s_r"))
            if s is None or all(abs(s - a) > 1e-9 for a in S_ALLOWED):
                add_issue(idx, row, "s_r", row.get("s_r"), "expected one of 0, 0.25, 0.5, 1")

    return pd.DataFrame(issues)


def check_context_dependent_markers(df: pd.DataFrame, dictionary_name: str) -> pd.DataFrame:
    if "context_dependent" not in df.columns:
        return pd.DataFrame(columns=["dictionary_name", "row_index", "term_or_pattern", "field", "issue_type", "severity", "details"])

    issues: List[dict] = []
    for idx, row in df.iterrows():
        is_ctx = _bool_like(row.get("context_dependent"))
        if is_ctx is not True:
            continue

        if "examples" not in df.columns or _is_empty(row.get("examples")):
            issues.append(
                {
                    "dictionary_name": dictionary_name,
                    "row_index": int(idx),
                    "term_or_pattern": _primary_value(row),
                    "field": "examples",
                    "issue_type": "context_dependent_without_examples",
                    "severity": "high",
                    "details": "context_dependent marker without examples",
                }
            )

        if "exclude_patterns" in df.columns and _is_empty(row.get("exclude_patterns")):
            issues.append(
                {
                    "dictionary_name": dictionary_name,
                    "row_index": int(idx),
                    "term_or_pattern": _primary_value(row),
                    "field": "exclude_patterns",
                    "issue_type": "context_dependent_recommended_missing",
                    "severity": "medium",
                    "details": "exclude_patterns recommended for context-dependent marker",
                }
            )

        if "source" in df.columns and _is_empty(row.get("source")):
            issues.append(
                {
                    "dictionary_name": dictionary_name,
                    "row_index": int(idx),
                    "term_or_pattern": _primary_value(row),
                    "field": "source",
                    "issue_type": "context_dependent_recommended_missing",
                    "severity": "medium",
                    "details": "source recommended for context-dependent marker",
                }
            )

    return pd.DataFrame(issues)


def check_verified_status(df: pd.DataFrame, dictionary_name: str) -> Dict[str, Any]:
    if "verified" not in df.columns:
        return {
            "verified_count": 0,
            "unverified_count": int(len(df)),
            "candidate_count": int((df.get("status", pd.Series([], dtype=str)).astype(str).str.casefold() == "candidate").sum()) if "status" in df.columns else 0,
            "rejected_count": int((df.get("status", pd.Series([], dtype=str)).astype(str).str.casefold() == "rejected").sum()) if "status" in df.columns else 0,
            "issues": pd.DataFrame(
                [
                    {
                        "dictionary_name": dictionary_name,
                        "row_index": -1,
                        "term_or_pattern": "",
                        "field": "verified",
                        "issue_type": "missing_verified_column",
                        "severity": "critical",
                        "details": "verified column missing",
                    }
                ]
            ),
        }

    verified = 0
    unverified = 0
    issues: List[dict] = []
    for idx, row in df.iterrows():
        v = row.get("verified")
        b = _bool_like(v)
        if b is True:
            verified += 1
        elif b is False:
            unverified += 1
        else:
            issues.append(
                {
                    "dictionary_name": dictionary_name,
                    "row_index": int(idx),
                    "term_or_pattern": _primary_value(row),
                    "field": "verified",
                    "issue_type": "invalid_verified_value",
                    "severity": "high",
                    "details": f"invalid verified value: {v}",
                }
            )

    status_col = df["status"].astype(str).str.casefold() if "status" in df.columns else pd.Series([], dtype=str)
    return {
        "verified_count": int(verified),
        "unverified_count": int(unverified),
        "candidate_count": int((status_col == "candidate").sum()) if not status_col.empty else 0,
        "rejected_count": int((status_col == "rejected").sum()) if not status_col.empty else 0,
        "issues": pd.DataFrame(issues),
    }


def compute_dictionary_quality_score(validation_results) -> dict:
    score = 100
    score -= 15 * int(validation_results.get("missing_required_columns_count", 0))
    score -= 15 * int(validation_results.get("missing_critical_columns_count", 0))
    score -= min(25, int(validation_results.get("missing_critical_values_count", 0)))
    score -= min(20, int(validation_results.get("duplicate_terms_count", 0)) * 2)
    score -= min(20, int(validation_results.get("invalid_allowed_values_count", 0)) * 2)
    score -= min(20, int(validation_results.get("context_dependent_without_examples_count", 0)) * 2)

    total_rows = int(validation_results.get("rows", 0))
    unverified = int(validation_results.get("unverified_count", 0))
    if total_rows > 0:
        share = unverified / total_rows
        if share > 0.5:
            score -= 10
        elif share > 0.3:
            score -= 6
        elif share > 0.15:
            score -= 3

    score = max(0, min(100, int(round(score))))
    if score >= 90:
        level = "excellent"
    elif score >= 75:
        level = "good"
    elif score >= 60:
        level = "acceptable"
    elif score >= 40:
        level = "weak"
    else:
        level = "critical"

    return {"quality_score": score, "quality_level": level}


def _find_dictionary_file(dictionary_dir: Path, filename: str) -> Optional[Path]:
    p = dictionary_dir / filename
    if p.exists() and p.is_file():
        return p
    xlsx_p = dictionary_dir / filename.replace(".csv", ".xlsx")
    if xlsx_p.exists() and xlsx_p.is_file():
        return xlsx_p
    xls_p = dictionary_dir / filename.replace(".csv", ".xls")
    if xls_p.exists() and xls_p.is_file():
        return xls_p
    return None


def validate_all_dictionaries(dictionary_dir="data/dictionaries") -> dict:
    ddir = Path(dictionary_dir)
    summaries: List[dict] = []
    issues_frames: List[pd.DataFrame] = []
    duplicate_frames: List[pd.DataFrame] = []
    unverified_frames: List[pd.DataFrame] = []
    context_dep_wo_examples_frames: List[pd.DataFrame] = []
    missing_files: List[str] = []
    warnings: List[str] = []

    if not ddir.exists() or not ddir.is_dir():
        warnings.append("Dictionary directory not found. Provide data/dictionaries or upload dictionaries.")
        return {
            "dictionary_summaries": pd.DataFrame(),
            "issues_df": pd.DataFrame(),
            "missing_dictionary_files": DICTIONARY_FILES.copy(),
            "quality_scores": pd.DataFrame(),
            "global_quality_score": 0,
            "global_warnings": warnings,
            "duplicate_terms_df": pd.DataFrame(),
            "unverified_markers_df": pd.DataFrame(),
            "context_dependent_without_examples_df": pd.DataFrame(),
        }

    for fname in DICTIONARY_FILES:
        fpath = _find_dictionary_file(ddir, fname)
        if fpath is None:
            missing_files.append(fname)
            warnings.append(f"Missing dictionary file: {fname}")
            continue

        raw = load_dictionary_file(fpath)
        if raw is None:
            raw = pd.DataFrame()
        df = normalize_dictionary_columns(raw)

        schema = validate_dictionary_schema(df, fname)
        miss_vals = check_missing_values(df, fname)
        dups = check_duplicate_terms(df, fname)
        allowed = check_allowed_values(df, fname)
        ctxdep = check_context_dependent_markers(df, fname)
        ver = check_verified_status(df, fname)

        # collect rows for unverified markers export
        if "verified" in df.columns:
            mask_unv = df["verified"].map(_bool_like) == False
            if mask_unv.any():
                u = df[mask_unv].copy()
                u.insert(0, "dictionary_name", fname)
                unverified_frames.append(u)

        ctx_only = ctxdep[ctxdep["issue_type"] == "context_dependent_without_examples"].copy() if not ctxdep.empty else pd.DataFrame()
        if not ctx_only.empty:
            context_dep_wo_examples_frames.append(ctx_only)

        issues_parts = [x for x in [miss_vals, allowed, ctxdep, ver.get("issues", pd.DataFrame())] if isinstance(x, pd.DataFrame) and not x.empty]
        dict_issues = pd.concat(issues_parts, ignore_index=True) if issues_parts else pd.DataFrame(
            columns=["dictionary_name", "row_index", "term_or_pattern", "field", "issue_type", "severity", "details"]
        )

        if not dict_issues.empty:
            issues_frames.append(dict_issues)
        if not dups.empty:
            duplicate_frames.append(dups)

        quality_inputs = {
            "rows": len(df),
            "missing_required_columns_count": len(schema.get("missing_required_columns", [])),
            "missing_critical_columns_count": len(schema.get("missing_critical_columns", [])),
            "missing_critical_values_count": len(miss_vals),
            "duplicate_terms_count": len(dups),
            "invalid_allowed_values_count": len(allowed),
            "context_dependent_without_examples_count": len(ctx_only),
            "unverified_count": int(ver.get("unverified_count", 0)),
        }
        quality = compute_dictionary_quality_score(quality_inputs)

        summaries.append(
            {
                "dictionary_name": fname,
                "file_path": str(fpath),
                "rows": int(len(df)),
                "schema_status": schema.get("schema_status", "invalid"),
                "missing_required_columns": ", ".join(schema.get("missing_required_columns", [])),
                "missing_critical_columns": ", ".join(schema.get("missing_critical_columns", [])),
                "missing_recommended_columns": ", ".join(schema.get("missing_recommended_columns", [])),
                "verified_count": int(ver.get("verified_count", 0)),
                "unverified_count": int(ver.get("unverified_count", 0)),
                "issues_count": int(len(dict_issues)) + int(len(dups)),
                "duplicate_count": int(len(dups)),
                "quality_score": int(quality["quality_score"]),
                "quality_level": quality["quality_level"],
            }
        )

    summaries_df = pd.DataFrame(summaries)
    issues_df = pd.concat(issues_frames, ignore_index=True) if issues_frames else pd.DataFrame(
        columns=["dictionary_name", "row_index", "term_or_pattern", "field", "issue_type", "severity", "details"]
    )
    dups_df = pd.concat(duplicate_frames, ignore_index=True) if duplicate_frames else pd.DataFrame(
        columns=["dictionary_name", "duplicate_type", "duplicate_value", "row_indices", "severity"]
    )
    unverified_df = pd.concat(unverified_frames, ignore_index=True) if unverified_frames else pd.DataFrame()
    ctxdep_wo_examples_df = (
        pd.concat(context_dep_wo_examples_frames, ignore_index=True)
        if context_dep_wo_examples_frames
        else pd.DataFrame(columns=["dictionary_name", "row_index", "term_or_pattern", "field", "issue_type", "severity", "details"])
    )

    if summaries_df.empty:
        global_q = 0
    else:
        global_q = int(round(pd.to_numeric(summaries_df["quality_score"], errors="coerce").fillna(0).mean()))

    quality_scores = summaries_df[["dictionary_name", "quality_score", "quality_level"]].copy() if not summaries_df.empty else pd.DataFrame(
        columns=["dictionary_name", "quality_score", "quality_level"]
    )

    return {
        "dictionary_summaries": summaries_df,
        "issues_df": issues_df,
        "missing_dictionary_files": missing_files,
        "quality_scores": quality_scores,
        "global_quality_score": global_q,
        "global_warnings": warnings,
        "duplicate_terms_df": dups_df,
        "unverified_markers_df": unverified_df,
        "context_dependent_without_examples_df": ctxdep_wo_examples_df,
    }


def compute_dictionary_diagnostics(dictionary_dir) -> dict:
    base = validate_all_dictionaries(dictionary_dir)
    summaries = base.get("dictionary_summaries", pd.DataFrame()).copy()
    issues_df = base.get("issues_df", pd.DataFrame()).copy()
    dups_df = base.get("duplicate_terms_df", pd.DataFrame()).copy()

    if summaries.empty:
        summaries = pd.DataFrame(
            columns=[
                "dictionary_name",
                "rows",
                "verified_count",
                "unverified_count",
                "missing_required_columns",
                "missing_critical_columns",
                "quality_score",
                "quality_level",
            ]
        )
    if issues_df.empty:
        issues_df = pd.DataFrame(
            columns=["dictionary_name", "row_index", "term_or_pattern", "field", "issue_type", "severity", "details"]
        )
    if dups_df.empty:
        dups_df = pd.DataFrame(
            columns=["dictionary_name", "duplicate_type", "duplicate_value", "row_indices", "severity"]
        )

    total_dicts = int(len(summaries))
    total_markers = int(pd.to_numeric(summaries.get("rows", pd.Series([], dtype=float)), errors="coerce").fillna(0).sum()) if not summaries.empty else 0
    total_verified = int(pd.to_numeric(summaries.get("verified_count", pd.Series([], dtype=float)), errors="coerce").fillna(0).sum()) if not summaries.empty else 0
    total_unverified = int(pd.to_numeric(summaries.get("unverified_count", pd.Series([], dtype=float)), errors="coerce").fillna(0).sum()) if not summaries.empty else 0
    total_issues = int(len(issues_df) + len(dups_df))

    issues_by_dict = (
        issues_df["dictionary_name"].value_counts().rename_axis("dictionary_name").reset_index(name="count")
        if not issues_df.empty
        else pd.DataFrame(columns=["dictionary_name", "count"])
    )
    if not dups_df.empty:
        d2 = dups_df["dictionary_name"].value_counts().rename_axis("dictionary_name").reset_index(name="dup_count")
        if issues_by_dict.empty:
            issues_by_dict = d2.rename(columns={"dup_count": "count"})
        else:
            issues_by_dict = issues_by_dict.merge(d2, on="dictionary_name", how="outer").fillna(0)
            issues_by_dict["count"] = pd.to_numeric(issues_by_dict["count"], errors="coerce").fillna(0) + pd.to_numeric(issues_by_dict["dup_count"], errors="coerce").fillna(0)
            issues_by_dict = issues_by_dict[["dictionary_name", "count"]]

    issues_by_sev = (
        issues_df["severity"].fillna("unknown").astype(str).value_counts().rename_axis("severity").reset_index(name="count")
        if not issues_df.empty
        else pd.DataFrame(columns=["severity", "count"])
    )

    miss_req = (
        summaries[["dictionary_name", "missing_required_columns", "missing_critical_columns"]].copy()
        if not summaries.empty
        else pd.DataFrame(columns=["dictionary_name", "missing_required_columns", "missing_critical_columns"])
    )

    duplicate_summary = (
        dups_df.groupby(["dictionary_name", "duplicate_type"], dropna=False).size().rename("count").reset_index()
        if not dups_df.empty
        else pd.DataFrame(columns=["dictionary_name", "duplicate_type", "count"])
    )

    context_dep_without_examples_count = int(len(base.get("context_dependent_without_examples_df", pd.DataFrame())))

    empty_language_count = int((issues_df["field"] == "language").sum()) if not issues_df.empty and "field" in issues_df.columns else 0
    empty_examples_count = int((issues_df["field"] == "examples").sum()) if not issues_df.empty and "field" in issues_df.columns else 0
    empty_verified_count = int((issues_df["field"] == "verified").sum()) if not issues_df.empty and "field" in issues_df.columns else 0

    warnings = list(base.get("global_warnings", []))
    missing_files = set(base.get("missing_dictionary_files", []))

    if "ideological_markers.csv" in missing_files:
        warnings.append("ideological_markers.csv missing")
    if "emotional_markers.csv" in missing_files:
        warnings.append("emotional_markers.csv missing")
    if "metaphor_markers.csv" in missing_files:
        warnings.append("metaphor_markers.csv missing")

    if total_markers > 0 and total_unverified / max(total_markers, 1) > 0.4:
        warnings.append("High number of unverified markers")
    if empty_language_count > 0:
        warnings.append("Many markers without language")

    if not summaries.empty:
        em_row = summaries[summaries["dictionary_name"] == "emotional_markers.csv"]
        if not em_row.empty and (
            "emotion_type" in str(em_row.iloc[0].get("missing_critical_columns", ""))
            or "intensity_level" in str(em_row.iloc[0].get("missing_critical_columns", ""))
        ):
            warnings.append("Emotional markers missing emotion_type or intensity_level")
        mt_row = summaries[summaries["dictionary_name"] == "metaphor_markers.csv"]
        if not mt_row.empty and "metaphor_model" in str(mt_row.iloc[0].get("missing_critical_columns", "")):
            warnings.append("Metaphor markers missing metaphor_model")

    if context_dep_without_examples_count > 0:
        warnings.append("Context-dependent markers without examples detected")
    if not dups_df.empty:
        warnings.append("Duplicate terms detected")

    sal_row = summaries[summaries["dictionary_name"] == "salience_patterns.csv"]
    if not sal_row.empty and "s_r" in str(sal_row.iloc[0].get("missing_required_columns", "")):
        warnings.append("Salience patterns missing S_r")

    if {"dictionary_name", "field"}.issubset(issues_df.columns):
        tech_issues = issues_df[
            (issues_df["dictionary_name"].astype(str) == "technical_mention_patterns.csv")
            & (issues_df["field"].astype(str) == "examples")
        ]
    else:
        tech_issues = pd.DataFrame()
    if not tech_issues.empty:
        warnings.append("Technical mention patterns missing examples")

    diagnostics = {
        "dictionary_dir": str(dictionary_dir),
        "total_dictionaries_found": total_dicts,
        "total_markers": total_markers,
        "total_verified_markers": total_verified,
        "total_unverified_markers": total_unverified,
        "total_issues": total_issues,
        "issues_by_dictionary": issues_by_dict,
        "issues_by_severity": issues_by_sev,
        "missing_required_columns_by_dictionary": miss_req,
        "duplicate_terms_summary": duplicate_summary,
        "context_dependent_without_examples_count": context_dep_without_examples_count,
        "empty_language_count": empty_language_count,
        "empty_examples_count": empty_examples_count,
        "empty_verified_count": empty_verified_count,
        "quality_scores": base.get("quality_scores", pd.DataFrame()),
        "global_quality_score": int(base.get("global_quality_score", 0)),
        "missing_dictionary_files": base.get("missing_dictionary_files", []),
        "warnings": warnings,
        "dictionary_summaries": summaries,
        "issues_df": issues_df,
        "duplicate_terms_df": dups_df,
        "unverified_markers_df": base.get("unverified_markers_df", pd.DataFrame()),
        "context_dependent_without_examples_df": base.get("context_dependent_without_examples_df", pd.DataFrame()),
    }
    return diagnostics


def _sanitize_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_object_dtype(out[c]):
            out[c] = out[c].map(lambda v: re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", v) if isinstance(v, str) else v)
    return out


def generate_dictionary_diagnostics_report(diagnostics) -> str:
    lines = [
        "# Dictionary Diagnostics Report",
        "",
        f"- Dictionaries found: {int(diagnostics.get('total_dictionaries_found', 0))}",
        f"- Total markers: {int(diagnostics.get('total_markers', 0))}",
        f"- Verified markers: {int(diagnostics.get('total_verified_markers', 0))}",
        f"- Unverified markers: {int(diagnostics.get('total_unverified_markers', 0))}",
        f"- Global quality score: {int(diagnostics.get('global_quality_score', 0))}",
        "",
        "Маркерная база рассматривается не как произвольный список слов, а как контролируемая лексикографическая система. NLP-библиотеки используются только для технической предобработки и поиска совпадений, тогда как научная классификация маркеров задается словарями, рубрикаторами и правилами. Поэтому качество словарей должно проверяться отдельно: наличие языка, категории, polarity, intensity, примеров, статуса verified и правил исключения является условием воспроизводимости анализа.",
        "",
        "## Missing dictionary files",
    ]
    miss = diagnostics.get("missing_dictionary_files", []) or []
    if miss:
        lines.extend([f"- {m}" for m in miss])
    else:
        lines.append("- none")

    lines.append("")
    lines.append("## Warnings")
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")

    return "\n".join(lines)


def export_dictionary_diagnostics(diagnostics, output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    paths = {
        "marker_dictionary_diagnostics_xlsx": out / "marker_dictionary_diagnostics.xlsx",
        "dictionary_issues_csv": out / "dictionary_issues.csv",
        "dictionary_quality_scores_csv": out / "dictionary_quality_scores.csv",
        "missing_dictionary_files_csv": out / "missing_dictionary_files.csv",
        "duplicate_terms_csv": out / "duplicate_terms.csv",
        "unverified_markers_csv": out / "unverified_markers.csv",
        "context_dependent_without_examples_csv": out / "context_dependent_without_examples.csv",
        "dictionary_diagnostics_report_md": out / "dictionary_diagnostics_report.md",
    }

    issues_df = diagnostics.get("issues_df", pd.DataFrame())
    quality_df = diagnostics.get("quality_scores", pd.DataFrame())
    miss_df = pd.DataFrame({"missing_dictionary_file": diagnostics.get("missing_dictionary_files", []) or []})
    dups_df = diagnostics.get("duplicate_terms_df", pd.DataFrame())
    unverified_df = diagnostics.get("unverified_markers_df", pd.DataFrame())
    ctxdep_df = diagnostics.get("context_dependent_without_examples_df", pd.DataFrame())

    _sanitize_for_excel(issues_df).to_csv(paths["dictionary_issues_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(quality_df).to_csv(paths["dictionary_quality_scores_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(miss_df).to_csv(paths["missing_dictionary_files_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(dups_df).to_csv(paths["duplicate_terms_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(unverified_df).to_csv(paths["unverified_markers_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(ctxdep_df).to_csv(paths["context_dependent_without_examples_csv"], index=False, encoding="utf-8")

    paths["dictionary_diagnostics_report_md"].write_text(
        generate_dictionary_diagnostics_report(diagnostics),
        encoding="utf-8",
    )

    with pd.ExcelWriter(paths["marker_dictionary_diagnostics_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("dictionary_summaries", pd.DataFrame())).to_excel(
            wr, sheet_name="dictionary_summaries", index=False
        )
        _sanitize_for_excel(issues_df).to_excel(wr, sheet_name="issues", index=False)
        _sanitize_for_excel(diagnostics.get("issues_by_dictionary", pd.DataFrame())).to_excel(
            wr, sheet_name="issues_by_dictionary", index=False
        )
        _sanitize_for_excel(diagnostics.get("issues_by_severity", pd.DataFrame())).to_excel(
            wr, sheet_name="issues_by_severity", index=False
        )
        _sanitize_for_excel(diagnostics.get("quality_scores", pd.DataFrame())).to_excel(
            wr, sheet_name="quality_scores", index=False
        )
        _sanitize_for_excel(diagnostics.get("missing_required_columns_by_dictionary", pd.DataFrame())).to_excel(
            wr, sheet_name="missing_columns", index=False
        )
        _sanitize_for_excel(diagnostics.get("duplicate_terms_summary", pd.DataFrame())).to_excel(
            wr, sheet_name="duplicate_terms_summary", index=False
        )
        _sanitize_for_excel(diagnostics.get("duplicate_terms_df", pd.DataFrame())).to_excel(
            wr, sheet_name="duplicate_terms", index=False
        )
        _sanitize_for_excel(unverified_df).to_excel(wr, sheet_name="unverified_markers", index=False)
        _sanitize_for_excel(ctxdep_df).to_excel(wr, sheet_name="ctxdep_wo_examples", index=False)
        _sanitize_for_excel(miss_df).to_excel(wr, sheet_name="missing_files", index=False)
        pd.DataFrame({"warning": diagnostics.get("warnings", []) or []}).to_excel(
            wr, sheet_name="warnings", index=False
        )

    return paths
