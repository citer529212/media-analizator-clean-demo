from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


TEXT_FIELD_PRIORITY = [
    "context_text",
    "referent_context",
    "text_clean",
    "text_clean_stage6",
    "text",
    "raw_text",
    "article_text",
    "content",
    "body",
]

MARKER_FIELD_MAP = {
    "idi_markers": ["idi_markers", "ideological_markers", "ideol_markers", "marker_trace_idi", "ideological_terms", "found_ideol_markers"],
    "emi_markers": ["emi_markers", "emotional_markers", "emotion_markers", "marker_trace_emi", "emotional_terms", "found_emotional_markers"],
    "mti_markers": ["mti_markers", "metaphor_markers", "marker_trace_mti", "metaphorical_terms", "found_metaphor_markers"],
    "evi_evidence": [
        "evi_evidence",
        "evaluative_markers",
        "positive_evidence",
        "negative_evidence",
        "p_evidence",
        "n_evidence",
        "actor_actions",
        "consequence_markers",
        "ideological_frames",
        "evi_pos_markers",
        "evi_neg_markers",
    ],
}

REFERENT_FIELD_ALIASES = ["canonical_ref_country", "ref_country", "primary_referent", "referent"]


def _series(row: Any) -> pd.Series:
    if isinstance(row, pd.Series):
        return row
    if isinstance(row, dict):
        return pd.Series(row)
    if hasattr(row, "to_dict"):
        return pd.Series(row.to_dict())
    return pd.Series(dtype="object")


def _pick(row: pd.Series, aliases: Iterable[str], default: Any = None) -> Any:
    for a in aliases:
        if a in row.index:
            return row.get(a)
        for c in row.index:
            if str(c).casefold() == str(a).casefold():
                return row.get(c)
    return default


def _safe_float(v: Any, default: Optional[float] = None) -> Optional[float]:
    if v is None:
        return default
    if isinstance(v, (int, float)):
        try:
            if pd.isna(v):
                return default
        except Exception:
            pass
        return float(v)
    s = str(v).strip()
    if not s or s.casefold() in {"na", "nan", "none", "null"}:
        return default
    try:
        return float(s)
    except Exception:
        return default


def _as_str(v: Any) -> str:
    if v is None:
        return ""
    s = str(v)
    if s.casefold() in {"nan", "none", "null"}:
        return ""
    return s


def _as_list(v: Any) -> List[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if isinstance(v, tuple):
        return [str(x).strip() for x in v if str(x).strip()]

    s = str(v).strip()
    if not s or s.casefold() in {"nan", "none", "null", "[]"}:
        return []

    if s.startswith("[") and s.endswith("]"):
        try:
            arr = json.loads(s)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except Exception:
            pass

    if "|" in s:
        parts = [x.strip() for x in s.split("|")]
    elif ";" in s:
        parts = [x.strip() for x in s.split(";")]
    elif "," in s:
        parts = [x.strip() for x in s.split(",")]
    else:
        parts = [s]
    return [p for p in parts if p]


def select_best_text_field(row) -> dict:
    r = _series(row)
    for fld in TEXT_FIELD_PRIORITY:
        if fld in r.index:
            txt = _as_str(r.get(fld)).strip()
            if txt:
                return {
                    "text": txt,
                    "text_field_used": fld,
                    "text_available": True,
                    "warning": "",
                }
    return {
        "text": "",
        "text_field_used": "none",
        "text_available": False,
        "warning": "No text field available for context detail.",
    }


def get_row_identifier(row) -> dict:
    r = _series(row)
    context_id = _as_str(_pick(r, ["context_id", "ctx_id", "id"]))
    doc_id = _as_str(_pick(r, ["doc_id", "document_id", "article_id", "source_file"]))
    source_file = _as_str(_pick(r, ["source_file", "file_name", "filename", "path"]))
    url = _as_str(_pick(r, ["url", "source_url", "link"]))

    if not context_id:
        if doc_id:
            context_id = doc_id
        elif source_file:
            context_id = source_file
        elif url:
            context_id = url
        else:
            context_id = f"row_{abs(hash(str(r.to_dict()))) % 10_000_000}"

    return {
        "context_id": context_id,
        "doc_id": doc_id,
        "source_file": source_file,
        "url": url,
    }


def extract_marker_lists(row) -> dict:
    r = _series(row)
    out = {
        "idi_markers": [],
        "emi_markers": [],
        "mti_markers": [],
        "evi_evidence": [],
        "marker_parse_warnings": [],
    }

    for key, aliases in MARKER_FIELD_MAP.items():
        merged: List[str] = []
        for a in aliases:
            if a in r.index:
                try:
                    merged.extend(_as_list(r.get(a)))
                except Exception as exc:
                    out["marker_parse_warnings"].append(f"Failed to parse {a}: {exc}")
        dedup = []
        seen = set()
        for t in merged:
            k = t.casefold()
            if k in seen:
                continue
            seen.add(k)
            dedup.append(t)
        out[key] = dedup

    return out


def _span_style(category: str) -> str:
    styles = {
        "referent": "background: rgba(80,170,255,.28); border-radius:3px; padding:0 2px;",
        "idi": "background: rgba(170,120,255,.28); border-radius:3px; padding:0 2px;",
        "emi": "background: rgba(255,120,170,.28); border-radius:3px; padding:0 2px;",
        "mti": "background: rgba(255,220,110,.35); border-radius:3px; padding:0 2px;",
        "evi_positive": "background: rgba(120,220,140,.30); border-radius:3px; padding:0 2px;",
        "evi_negative": "background: rgba(255,120,120,.30); border-radius:3px; padding:0 2px;",
        "technical": "background: rgba(160,160,160,.28); border-radius:3px; padding:0 2px;",
    }
    return styles.get(category, styles["technical"])


def highlight_terms_in_text(text, terms_by_category) -> dict:
    raw = _as_str(text)
    if not raw:
        return {
            "highlighted_html": "",
            "matched_terms_summary": {},
            "highlight_warnings": ["No text for highlighting."],
        }

    all_terms = []
    for cat, terms in (terms_by_category or {}).items():
        for t in _as_list(terms):
            t2 = t.strip()
            if not t2:
                continue
            all_terms.append((cat, t2))

    if not all_terms:
        return {
            "highlighted_html": html.escape(raw),
            "matched_terms_summary": {},
            "highlight_warnings": [],
        }

    all_terms.sort(key=lambda x: len(x[1]), reverse=True)

    intervals: List[Tuple[int, int, str, str]] = []
    occupied = [False] * len(raw)
    matched_summary: Dict[str, List[str]] = {}

    for cat, term in all_terms:
        pat = re.compile(re.escape(term), flags=re.IGNORECASE)
        for m in pat.finditer(raw):
            s, e = m.span()
            if s == e:
                continue
            if any(occupied[i] for i in range(s, e)):
                continue
            for i in range(s, e):
                occupied[i] = True
            txt = raw[s:e]
            intervals.append((s, e, cat, txt))
            matched_summary.setdefault(cat, [])
            if txt not in matched_summary[cat]:
                matched_summary[cat].append(txt)

    intervals.sort(key=lambda x: x[0])

    parts = []
    pos = 0
    for s, e, cat, txt in intervals:
        if pos < s:
            parts.append(html.escape(raw[pos:s]))
        style = _span_style(cat)
        parts.append(f"<span style=\"{style}\" title=\"{html.escape(cat)}\">{html.escape(txt)}</span>")
        pos = e
    if pos < len(raw):
        parts.append(html.escape(raw[pos:]))

    return {
        "highlighted_html": "".join(parts),
        "matched_terms_summary": {k: v for k, v in matched_summary.items()},
        "highlight_warnings": [],
    }


def _collect_percentiles(row: pd.Series) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for c in row.index:
        cs = str(c)
        csl = cs.casefold()
        if "percentile" in csl or csl.endswith("_empirical_level") or csl.endswith("_empirical_level_ru") or csl == "percentile_base":
            out[cs] = row.get(c)
    return out


def _collect_indicators(row: pd.Series) -> Dict[str, Any]:
    aliases = {
        "N_content": ["N_content", "n_content", "content_word_count"],
        "N_ideol": ["N_ideol", "n_ideol"],
        "N_e_w": ["N_e_w", "n_e_w"],
        "N_e_m": ["N_e_m", "n_e_m"],
        "N_e_s": ["N_e_s", "n_e_s"],
        "N_met": ["N_met", "n_met"],
        "IDI": ["IDI", "idi", "IDI_raw"],
        "EMI": ["EMI", "emi", "EMI_raw"],
        "MTI": ["MTI", "mti", "MTI_raw"],
        "P_r": ["P_r", "P_score", "positive_score"],
        "N_r": ["N_r", "N_score", "negative_score"],
        "EVI": ["EVI", "evi", "EVI_raw"],
        "EVI_norm": ["EVI_norm", "evi_norm"],
        "IP_i": ["IP_i", "ip_i", "IP", "ip", "IP_context"],
        "IP_abs": ["IP_abs", "ip_abs", "IP_abs_i", "ip_abs_i"],
        "IP_final": ["IP_final", "ip_final"],
        "IP_abs_final": ["IP_abs_final", "ip_abs_final"],
    }
    out = {}
    for key, als in aliases.items():
        out[key] = _pick(row, als)
    return out


def _parse_formula_traces(row: pd.Series) -> Tuple[List[dict], List[str]]:
    warns = []
    v = _pick(row, ["formula_trace_json", "formula_traces", "formula_trace"])
    if v is None:
        return [], warns
    if isinstance(v, list):
        return [x for x in v if isinstance(x, dict)], warns
    s = _as_str(v).strip()
    if not s:
        return [], warns
    try:
        obj = json.loads(s)
        if isinstance(obj, list):
            return [x for x in obj if isinstance(x, dict)], warns
        if isinstance(obj, dict):
            return [obj], warns
    except Exception as exc:
        warns.append(f"formula_trace_json parse failed: {exc}")
    return [], warns


def build_context_detail(row, include_highlight: bool = True) -> dict:
    r = _series(row)
    warnings: List[str] = []

    ids = get_row_identifier(r)
    if not ids.get("context_id"):
        warnings.append("Missing context_id.")

    text_sel = select_best_text_field(r)
    if text_sel.get("warning"):
        warnings.append(text_sel["warning"])

    markers = extract_marker_lists(r)
    if markers.get("marker_parse_warnings"):
        warnings.extend(markers["marker_parse_warnings"])

    referent = {
        "canonical_ref_country": _as_str(_pick(r, ["canonical_ref_country", "ref_country", "primary_referent", "referent"])),
        "mini_referent": _as_str(_pick(r, ["mini_referent", "matched_term", "keyword", "matched_keyword"])),
        "referent_type": _as_str(_pick(r, ["referent_type"])),
        "matched_term": _as_str(_pick(r, ["matched_term", "mini_referent"])),
        "referent_confidence": _pick(r, ["referent_confidence", "confidence"]),
        "false_positive_risk": _as_str(_pick(r, ["false_positive_risk"])),
        "needs_context_filter": _pick(r, ["needs_context_filter"]),
    }
    if not referent["canonical_ref_country"]:
        warnings.append("Missing canonical_ref_country.")

    salience = {
        "S_r": _pick(r, ["S_r", "S_i", "referent_salience"]),
        "salience_label": _as_str(_pick(r, ["salience_label"])),
        "salience_explanation": _as_str(_pick(r, ["salience_explanation"])),
        "salience_evidence": _as_str(_pick(r, ["salience_evidence"])),
        "valid_for_aggregation": _pick(r, ["valid_for_aggregation"]),
        "technical_pattern_matched": _as_str(_pick(r, ["technical_pattern_matched"])),
    }
    if _pick(r, ["S_r", "S_i", "referent_salience"]) is None:
        warnings.append("Missing S_r value.")

    metadata = {
        "source": _as_str(_pick(r, ["source", "outlet", "source_name", "outlet_name"])),
        "outlet": _as_str(_pick(r, ["outlet", "source", "source_name", "outlet_name"])),
        "country_media_system": _as_str(_pick(r, ["country_media_system", "media_country", "source_country"])),
        "media_country": _as_str(_pick(r, ["media_country", "country_media_system", "source_country"])),
        "publication_date": _as_str(_pick(r, ["publication_date", "date", "published_at"])),
        "year": _pick(r, ["year"]),
        "domain": _as_str(_pick(r, ["domain", "topic", "thematic_domain"])),
        "title": _as_str(_pick(r, ["title", "headline"])),
        "url": ids.get("url", ""),
        "doc_id": ids.get("doc_id", ""),
        "context_id": ids.get("context_id", ""),
        "source_file": ids.get("source_file", ""),
    }

    agency = {
        "agency_origin": _as_str(_pick(r, ["agency_origin"])),
        "text_origin_type": _as_str(_pick(r, ["text_origin_type"])),
        "agency_confidence": _pick(r, ["agency_confidence"]),
        "agency_evidence": _as_str(_pick(r, ["agency_evidence"])),
        "dateline_location": _as_str(_pick(r, ["dateline_location"])),
    }
    if agency["agency_origin"].casefold() in {"", "unknown"}:
        warnings.append("agency_origin unknown.")

    cleaning = {
        "cleaning_status": _as_str(_pick(r, ["cleaning_status"])),
        "cleaning_removed_ratio": _pick(r, ["cleaning_removed_ratio", "removed_ratio"]),
        "cleaning_warnings": _as_str(_pick(r, ["cleaning_warnings"])),
    }
    if cleaning["cleaning_status"].casefold() == "excessive_removal":
        warnings.append("Cleaning status: excessive_removal.")

    indicators = _collect_indicators(r)
    evi = _safe_float(indicators.get("EVI"))
    evi_norm = _safe_float(indicators.get("EVI_norm"))
    if evi is not None and (evi < -10 or evi > 10):
        warnings.append("EVI out of range [-10, 10].")
    if evi is not None and evi_norm is not None and abs(evi_norm - (evi / 10.0)) > 1e-4:
        warnings.append("EVI_norm mismatch with EVI/10.")

    traces, trace_warnings = _parse_formula_traces(r)
    warnings.extend(trace_warnings)
    if traces:
        for tr in traces:
            w = _as_str(tr.get("warnings"))
            if w:
                warnings.append(f"Formula warning: {w}")

    percentiles = _collect_percentiles(r)

    text_obj = {
        "text_field_used": text_sel["text_field_used"],
        "plain_text": text_sel["text"],
        "highlighted_html": html.escape(text_sel["text"]),
        "text_available": bool(text_sel["text_available"]),
    }

    if include_highlight and text_sel["text"]:
        terms_by_category = {
            "referent": [referent.get("mini_referent", ""), referent.get("matched_term", "")],
            "idi": markers.get("idi_markers", []),
            "emi": markers.get("emi_markers", []),
            "mti": markers.get("mti_markers", []),
            "evi_positive": markers.get("evi_evidence", []),
            "evi_negative": markers.get("evi_evidence", []),
            "technical": [salience.get("technical_pattern_matched", "")],
        }
        hl = highlight_terms_in_text(text_sel["text"], terms_by_category)
        text_obj["highlighted_html"] = hl["highlighted_html"]
        text_obj["matched_terms_summary"] = hl.get("matched_terms_summary", {})
        warnings.extend(hl.get("highlight_warnings", []))

    has_markers = any(
        len(markers.get(k, [])) > 0
        for k in ["idi_markers", "emi_markers", "mti_markers", "evi_evidence"]
    )
    if not has_markers:
        warnings.append("No marker evidence in row-level fields.")

    detail = {
        "identifiers": ids,
        "metadata": metadata,
        "referent": referent,
        "agency": agency,
        "salience": salience,
        "cleaning": cleaning,
        "indicators": indicators,
        "percentiles": percentiles,
        "markers": markers,
        "formula_traces": traces,
        "text": text_obj,
        "warnings": sorted(list({w for w in warnings if w})),
    }
    return detail


def build_context_details_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(columns=["context_detail_json", "context_detail_warnings", "has_context_detail", "highlighted_text_html"])
    out = df.copy()
    if out.empty:
        out["context_detail_json"] = []
        out["context_detail_warnings"] = ""
        out["has_context_detail"] = False
        out["highlighted_text_html"] = ""
        return out

    details = []
    warnings_col = []
    has_col = []
    html_col = []
    for _, row in out.iterrows():
        d = build_context_detail(row, include_highlight=True)
        details.append(json.dumps(d, ensure_ascii=False))
        ws = d.get("warnings", []) or []
        warnings_col.append(" | ".join(ws))
        has_col.append(bool(d.get("text", {}).get("text_available", False)))
        html_col.append(d.get("text", {}).get("highlighted_html", ""))

    out["context_detail_json"] = details
    out["context_detail_warnings"] = warnings_col
    out["has_context_detail"] = has_col
    out["highlighted_text_html"] = html_col
    return out


def filter_contexts_for_review(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=list(df.columns) if isinstance(df, pd.DataFrame) else [])
    out = df.copy()
    filters = filters or {}

    def _apply_in(col_aliases: List[str], values):
        nonlocal out
        if not values:
            return
        vals = set([str(v) for v in values])
        col = None
        for c in col_aliases:
            if c in out.columns:
                col = c
                break
        if col is None:
            return
        out = out[out[col].astype(str).isin(vals)]

    _apply_in(["canonical_ref_country", "ref_country"], filters.get("canonical_ref_country"))
    _apply_in(["source", "outlet", "source_name", "outlet_name"], filters.get("source"))
    _apply_in(["agency_origin"], filters.get("agency_origin"))
    _apply_in(["salience_label"], filters.get("salience_label"))
    _apply_in(["year"], filters.get("year"))
    _apply_in(["domain", "topic", "thematic_domain"], filters.get("domain"))

    if filters.get("valid_for_aggregation") is True and "valid_for_aggregation" in out.columns:
        out = out[out["valid_for_aggregation"].astype(str).str.casefold().isin({"true", "1", "yes"})]

    if filters.get("formula_warnings_only") is True and "context_detail_warnings" in out.columns:
        out = out[out["context_detail_warnings"].astype(str).str.contains("formula", case=False, regex=False)]

    if filters.get("cleaning_warnings_only") is True and "cleaning_warnings" in out.columns:
        out = out[out["cleaning_warnings"].astype(str).str.strip() != ""]

    if filters.get("technical_mentions_only") is True:
        if "salience_label" in out.columns:
            out = out[out["salience_label"].astype(str).str.casefold() == "technical_mention"]
        elif "S_r" in out.columns:
            out = out[pd.to_numeric(out["S_r"], errors="coerce").fillna(0).eq(0)]

    if filters.get("high_ip_abs") is True:
        ip_abs_col = None
        for c in ["IP_abs", "ip_abs", "IP_abs_i", "ip_abs_i"]:
            if c in out.columns:
                ip_abs_col = c
                break
        if ip_abs_col is not None:
            s = pd.to_numeric(out[ip_abs_col], errors="coerce")
            thr = float(s.quantile(0.9)) if s.notna().any() else None
            if thr is not None:
                out = out[s >= thr]

    def _threshold_filter(key: str, enabled: bool):
        nonlocal out
        if not enabled:
            return
        cands = [f"{key}_calibration_percentile", f"{key}_internal_percentile", f"{key.lower()}_calibration_percentile", f"{key.lower()}_internal_percentile"]
        col = None
        for c in cands:
            if c in out.columns:
                col = c
                break
        if col is None:
            return
        s = pd.to_numeric(out[col], errors="coerce")
        out = out[s >= 80]

    _threshold_filter("EMI", bool(filters.get("high_emi_percentile")))
    _threshold_filter("IDI", bool(filters.get("high_idi_percentile")))
    _threshold_filter("MTI", bool(filters.get("high_mti_percentile")))

    evi_sign = _as_str(filters.get("evi_sign"))
    if evi_sign:
        col = "EVI" if "EVI" in out.columns else ("evi" if "evi" in out.columns else None)
        if col:
            s = pd.to_numeric(out[col], errors="coerce")
            if evi_sign == "positive":
                out = out[s > 0]
            elif evi_sign == "negative":
                out = out[s < 0]
            elif evi_sign == "neutral":
                out = out[s == 0]

    search = _as_str(filters.get("text_search")).strip()
    if search:
        txt_col = None
        for c in ["context_text", "text_clean", "text", "body", "content", "title"]:
            if c in out.columns:
                txt_col = c
                break
        if txt_col:
            out = out[out[txt_col].astype(str).str.contains(search, case=False, na=False)]

    return out


def compute_context_detail_diagnostics(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {
            "total_rows": 0,
            "rows_with_context_id": 0,
            "rows_without_context_id": 0,
            "rows_with_text": 0,
            "rows_without_text": 0,
            "rows_with_markers": 0,
            "rows_without_markers": 0,
            "rows_with_formula_trace": 0,
            "rows_without_formula_trace": 0,
            "rows_with_percentiles": 0,
            "rows_without_percentiles": 0,
            "rows_with_salience": 0,
            "rows_without_salience": 0,
            "rows_with_canonical_ref": 0,
            "rows_without_canonical_ref": 0,
            "high_priority_review_count": 0,
            "warnings": ["No rows for context detail diagnostics."],
        }

    w = df.copy()
    total = int(len(w))

    cid = w.get("context_id", pd.Series([""] * total)).astype(str).str.strip()
    rows_with_cid = int((cid != "").sum())

    text_ok = pd.Series([False] * total)
    for c in TEXT_FIELD_PRIORITY:
        if c in w.columns:
            text_ok = text_ok | w[c].fillna("").astype(str).str.strip().ne("")
    rows_with_text = int(text_ok.sum())

    marker_cols = []
    for vals in MARKER_FIELD_MAP.values():
        marker_cols.extend(vals)
    marker_cols = [c for c in marker_cols if c in w.columns]
    if marker_cols:
        has_markers = pd.Series([False] * total)
        for c in marker_cols:
            has_markers = has_markers | w[c].fillna("").astype(str).str.strip().ne("")
        rows_with_markers = int(has_markers.sum())
    else:
        rows_with_markers = 0

    ftrace_col = "formula_trace_json" if "formula_trace_json" in w.columns else None
    rows_with_formula = int(w[ftrace_col].fillna("").astype(str).str.strip().ne("").sum()) if ftrace_col else 0

    pct_cols = [c for c in w.columns if "percentile" in str(c).casefold()]
    rows_with_pct = int(w[pct_cols].notna().any(axis=1).sum()) if pct_cols else 0

    sal_col = "S_r" if "S_r" in w.columns else ("salience_label" if "salience_label" in w.columns else None)
    rows_with_salience = int(w[sal_col].notna().sum()) if sal_col else 0

    cref_col = "canonical_ref_country" if "canonical_ref_country" in w.columns else ("ref_country" if "ref_country" in w.columns else None)
    rows_with_cref = int(w[cref_col].fillna("").astype(str).str.strip().ne("").sum()) if cref_col else 0

    high_priority = pd.Series([False] * total)
    if "context_detail_warnings" in w.columns:
        s = w["context_detail_warnings"].fillna("").astype(str)
        high_priority = high_priority | s.str.contains("out of range|mismatch|missing|formula|excessive_removal", case=False, regex=True)

    if "valid_for_aggregation" in w.columns:
        invalid = ~w["valid_for_aggregation"].astype(str).str.casefold().isin({"true", "1", "yes"})
        ip_col = "IP_i" if "IP_i" in w.columns else ("IP" if "IP" in w.columns else None)
        if ip_col is not None:
            ip = pd.to_numeric(w[ip_col], errors="coerce").abs().fillna(0)
            high_priority = high_priority | (invalid & ip.gt(0.2))

    warnings = []
    if rows_with_text == 0:
        warnings.append("No rows with text.")
    if rows_with_formula == 0:
        warnings.append("No rows with formula trace.")
    if rows_with_salience == 0:
        warnings.append("No salience fields found.")
    if rows_with_cref == 0:
        warnings.append("No canonical referent fields found.")
    if rows_with_markers == 0:
        warnings.append("No marker evidence columns populated.")

    return {
        "total_rows": total,
        "rows_with_context_id": rows_with_cid,
        "rows_without_context_id": total - rows_with_cid,
        "rows_with_text": rows_with_text,
        "rows_without_text": total - rows_with_text,
        "rows_with_markers": rows_with_markers,
        "rows_without_markers": total - rows_with_markers,
        "rows_with_formula_trace": rows_with_formula,
        "rows_without_formula_trace": total - rows_with_formula,
        "rows_with_percentiles": rows_with_pct,
        "rows_without_percentiles": total - rows_with_pct,
        "rows_with_salience": rows_with_salience,
        "rows_without_salience": total - rows_with_salience,
        "rows_with_canonical_ref": rows_with_cref,
        "rows_without_canonical_ref": total - rows_with_cref,
        "high_priority_review_count": int(high_priority.sum()),
        "warnings": warnings,
    }


def _sanitize_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_object_dtype(out[c]):
            out[c] = out[c].map(lambda v: re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", v) if isinstance(v, str) else v)
    return out


def generate_context_detail_report(diagnostics: dict) -> str:
    lines = [
        "# Context Detail Report",
        "",
        f"- Total rows: {int(diagnostics.get('total_rows', 0))}",
        f"- Rows with context_id: {int(diagnostics.get('rows_with_context_id', 0))}",
        f"- Rows with text: {int(diagnostics.get('rows_with_text', 0))}",
        f"- Rows with formula trace: {int(diagnostics.get('rows_with_formula_trace', 0))}",
        f"- Rows with salience: {int(diagnostics.get('rows_with_salience', 0))}",
        f"- Rows with canonical referent: {int(diagnostics.get('rows_with_canonical_ref', 0))}",
        f"- High priority review count: {int(diagnostics.get('high_priority_review_count', 0))}",
        "",
        "Context Detail View используется как аудиторский слой анализа. Он позволяет перейти от агрегированного числового результата к конкретному референтно связанному контексту и проверить, какие номинации референта, маркеры, значения S_r, оценочные признаки, формульные подстановки и процентильные интерпретации участвовали в формировании результата. Это повышает воспроизводимость и интерпретируемость корпусного анализа.",
        "",
        "## Warnings",
    ]
    ws = diagnostics.get("warnings", []) or []
    if ws:
        lines.extend([f"- {w}" for w in ws])
    else:
        lines.append("- no major warnings")
    return "\n".join(lines)


def export_context_detail_outputs(df: pd.DataFrame, diagnostics: dict, output_dir) -> Dict[str, Path]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "contexts_with_details_csv": out_dir / "contexts_with_details.csv",
        "contexts_with_details_xlsx": out_dir / "contexts_with_details.xlsx",
        "context_detail_diagnostics_xlsx": out_dir / "context_detail_diagnostics.xlsx",
        "context_detail_report_md": out_dir / "context_detail_report.md",
        "contexts_for_manual_review_csv": out_dir / "contexts_for_manual_review.csv",
        "high_ip_contexts_csv": out_dir / "high_ip_contexts.csv",
        "technical_contexts_csv": out_dir / "technical_contexts.csv",
        "missing_context_detail_cases_csv": out_dir / "missing_context_detail_cases.csv",
    }

    w = _sanitize_for_excel(df.copy())
    w.to_csv(paths["contexts_with_details_csv"], index=False, encoding="utf-8")
    w.to_excel(paths["contexts_with_details_xlsx"], index=False)

    # Manual review: warnings or missing key fields
    review = pd.DataFrame()
    if not w.empty:
        warn_mask = pd.Series([False] * len(w), index=w.index)
        if "context_detail_warnings" in w.columns:
            warn_mask = warn_mask | w["context_detail_warnings"].fillna("").astype(str).str.strip().ne("")
        if "canonical_ref_country" in w.columns:
            warn_mask = warn_mask | w["canonical_ref_country"].fillna("").astype(str).str.strip().eq("")
        review = w[warn_mask].copy()

    ip_abs_col = None
    for c in ["IP_abs", "ip_abs", "IP_abs_i", "ip_abs_i"]:
        if c in w.columns:
            ip_abs_col = c
            break
    if ip_abs_col is not None and not w.empty:
        s = pd.to_numeric(w[ip_abs_col], errors="coerce")
        thr = float(s.quantile(0.9)) if s.notna().any() else None
        high_ip = w[s >= thr].copy() if thr is not None else pd.DataFrame(columns=w.columns)
    else:
        high_ip = pd.DataFrame(columns=w.columns)

    if "salience_label" in w.columns:
        technical = w[w["salience_label"].astype(str).str.casefold() == "technical_mention"].copy()
    elif "S_r" in w.columns:
        technical = w[pd.to_numeric(w["S_r"], errors="coerce").fillna(0).eq(0)].copy()
    else:
        technical = pd.DataFrame(columns=w.columns)

    missing_cases = pd.DataFrame()
    if not w.empty:
        txt_ok = pd.Series([False] * len(w), index=w.index)
        for c in TEXT_FIELD_PRIORITY:
            if c in w.columns:
                txt_ok = txt_ok | w[c].fillna("").astype(str).str.strip().ne("")
        cid_ok = w["context_id"].fillna("").astype(str).str.strip().ne("") if "context_id" in w.columns else pd.Series([False] * len(w), index=w.index)
        missing_cases = w[~(txt_ok & cid_ok)].copy()

    review.to_csv(paths["contexts_for_manual_review_csv"], index=False, encoding="utf-8")
    high_ip.to_csv(paths["high_ip_contexts_csv"], index=False, encoding="utf-8")
    technical.to_csv(paths["technical_contexts_csv"], index=False, encoding="utf-8")
    missing_cases.to_csv(paths["missing_context_detail_cases_csv"], index=False, encoding="utf-8")

    paths["context_detail_report_md"].write_text(generate_context_detail_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["context_detail_diagnostics_xlsx"], engine="openpyxl") as wr:
        pd.DataFrame(
            [
                ["total_rows", diagnostics.get("total_rows", 0)],
                ["rows_with_context_id", diagnostics.get("rows_with_context_id", 0)],
                ["rows_without_context_id", diagnostics.get("rows_without_context_id", 0)],
                ["rows_with_text", diagnostics.get("rows_with_text", 0)],
                ["rows_without_text", diagnostics.get("rows_without_text", 0)],
                ["rows_with_markers", diagnostics.get("rows_with_markers", 0)],
                ["rows_without_markers", diagnostics.get("rows_without_markers", 0)],
                ["rows_with_formula_trace", diagnostics.get("rows_with_formula_trace", 0)],
                ["rows_without_formula_trace", diagnostics.get("rows_without_formula_trace", 0)],
                ["rows_with_percentiles", diagnostics.get("rows_with_percentiles", 0)],
                ["rows_without_percentiles", diagnostics.get("rows_without_percentiles", 0)],
                ["rows_with_salience", diagnostics.get("rows_with_salience", 0)],
                ["rows_without_salience", diagnostics.get("rows_without_salience", 0)],
                ["rows_with_canonical_ref", diagnostics.get("rows_with_canonical_ref", 0)],
                ["rows_without_canonical_ref", diagnostics.get("rows_without_canonical_ref", 0)],
                ["high_priority_review_count", diagnostics.get("high_priority_review_count", 0)],
            ],
            columns=["metric", "value"],
        ).to_excel(wr, sheet_name="summary", index=False)
        pd.DataFrame({"warning": diagnostics.get("warnings", []) or []}).to_excel(wr, sheet_name="warnings", index=False)

    return paths
