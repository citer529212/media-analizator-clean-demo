from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


LAYER_PRIORITY: List[Tuple[str, str]] = [
    ("context_detail_df", "context_detail_df"),
    ("formula_trace_df", "formula_trace_df"),
    ("percentile_enriched_df", "percentile_enriched_df"),
    ("salience_df", "salience_df"),
    ("referent_mapping_df", "referent_mapping_df"),
    ("agency_origin_df", "agency_origin_df"),
    ("cleaning_df", "cleaning_df"),
    ("stratified_corpus_df", "stratified_corpus_df"),
    ("corpus_inventory", "corpus_inventory"),
]

DIAG_LAYER_KEYS: List[str] = [
    "corpus_diag",
    "stratification_diag",
    "agency_origin_diag",
    "referent_mapping_diag",
    "salience_diag",
    "cleaning_diag",
    "calibration_diag",
    "percentile_diag",
    "formula_trace_diag",
    "dictionary_diag",
    "context_detail_diag",
]


def _as_dict(ss: Any) -> Dict[str, Any]:
    if ss is None:
        return {}
    if isinstance(ss, dict):
        return ss
    try:
        return dict(ss)
    except Exception:
        return {}


def _safe_float(v: Any, default: Optional[float] = None) -> Optional[float]:
    if v is None:
        return default
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        try:
            if pd.isna(v):
                return default
        except Exception:
            pass
        return float(v)
    s = str(v).strip()
    if not s or s.casefold() in {"none", "nan", "na", "null"}:
        return default
    try:
        return float(s)
    except Exception:
        return default


def _pick_existing(df: pd.DataFrame, aliases: Iterable[str]) -> Optional[str]:
    cmap = {str(c).casefold(): c for c in df.columns}
    for a in aliases:
        got = cmap.get(str(a).casefold())
        if got is not None:
            return got
    return None


def _as_text(s: Any) -> str:
    if s is None:
        return ""
    x = str(s)
    if x.casefold() in {"none", "nan", "na", "null"}:
        return ""
    return x


def _extract_year_series(df: pd.DataFrame) -> pd.Series:
    year_col = _pick_existing(df, ["year"])
    if year_col:
        return pd.to_numeric(df[year_col], errors="coerce")
    date_col = _pick_existing(df, ["publication_date", "date", "published_at"])
    if date_col:
        dt = pd.to_datetime(df[date_col], errors="coerce")
        return pd.to_numeric(dt.dt.year, errors="coerce")
    return pd.Series([pd.NA] * len(df), index=df.index, dtype="Float64")


def _to_value_counts(df: pd.DataFrame, col: str, label: str) -> pd.DataFrame:
    if col not in df.columns:
        return pd.DataFrame(columns=[label, "count", "share_pct"])
    vc = (
        df[col]
        .fillna("unknown")
        .astype(str)
        .replace("", "unknown")
        .value_counts(dropna=False)
        .rename_axis(label)
        .reset_index(name="count")
    )
    vc["share_pct"] = (vc["count"] / max(len(df), 1) * 100.0).round(2)
    return vc


def _weighted_ip(group: pd.DataFrame, ip_col: Optional[str], s_col: Optional[str]) -> Tuple[Optional[float], Optional[float], int, int]:
    if ip_col is None or s_col is None or ip_col not in group.columns or s_col not in group.columns:
        return None, None, 0, 0

    w = group.copy()
    s = pd.to_numeric(w[s_col], errors="coerce").fillna(0.0)
    ip = pd.to_numeric(w[ip_col], errors="coerce")

    valid_col = _pick_existing(w, ["valid_for_aggregation"])
    if valid_col is not None:
        valid_mask = w[valid_col].fillna(False).astype(bool)
    else:
        valid_mask = s.gt(0)

    mask = valid_mask & s.gt(0) & ip.notna()
    if not mask.any():
        return 0.0, 0.0, int(len(group)), 0

    s_use = s[mask]
    ip_use = ip[mask]
    den = float(s_use.sum())
    if den <= 0:
        return 0.0, 0.0, int(len(group)), int(mask.sum())

    ip_final = float((s_use * ip_use).sum() / den)
    ip_abs_final = float((s_use * ip_use.abs()).sum() / den)
    return ip_final, ip_abs_final, int(len(group)), int(mask.sum())


def _dominant_level(series: pd.Series) -> str:
    if series.empty:
        return ""
    vc = series.fillna("").astype(str).replace("", pd.NA).dropna().value_counts()
    if vc.empty:
        return ""
    return str(vc.index[0])


def _mean_safe(df: pd.DataFrame, aliases: List[str]) -> Optional[float]:
    col = _pick_existing(df, aliases)
    if not col:
        return None
    s = pd.to_numeric(df[col], errors="coerce")
    if s.dropna().empty:
        return None
    return float(s.mean())


def select_best_available_results(session_state_or_dict) -> dict:
    ss = _as_dict(session_state_or_dict)
    warnings: List[str] = []
    chosen_df = pd.DataFrame()
    chosen_name = "none"

    for key, label in LAYER_PRIORITY:
        df = ss.get(key)
        if isinstance(df, pd.DataFrame) and not df.empty:
            chosen_df = df.copy()
            chosen_name = label
            break

    available_layers = [k for k in DIAG_LAYER_KEYS if ss.get(k) is not None]
    missing_layers = [k for k in DIAG_LAYER_KEYS if ss.get(k) is None]

    if chosen_df.empty:
        warnings.append("No available dataframe for final exports.")
    if chosen_name in {"corpus_inventory", "stratified_corpus_df"}:
        warnings.append("Final export is based on pre-analysis corpus layer; some analytical fields may be missing.")

    return {
        "df": chosen_df,
        "df_name": chosen_name,
        "available_layers": available_layers,
        "missing_layers": missing_layers,
        "warnings": warnings,
    }


def normalize_final_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    out = df.copy()

    alias_map = {
        "doc_id": ["doc_id", "document_id", "article_id", "id", "source_file"],
        "context_id": ["context_id", "ctx_id", "id"],
        "source": ["source", "source_name", "outlet", "outlet_name"],
        "outlet": ["outlet", "outlet_name", "source", "source_name"],
        "media_country": ["media_country", "country_media_system", "source_country", "country_context"],
        "country_media_system": ["country_media_system", "media_country", "source_country", "country_context"],
        "agency_origin": ["agency_origin"],
        "text_origin_type": ["text_origin_type"],
        "canonical_ref_country": ["canonical_ref_country", "ref_country", "primary_referent", "referent"],
        "mini_referent": ["mini_referent", "matched_term", "keyword", "matched_keyword", "referent"],
        "referent_type": ["referent_type"],
        "S_r": ["S_r", "S_i", "referent_salience", "salience"],
        "salience_label": ["salience_label"],
        "valid_for_aggregation": ["valid_for_aggregation"],
        "title": ["title", "headline"],
        "publication_date": ["publication_date", "date", "published_at"],
        "year": ["year"],
        "domain": ["domain", "topic", "thematic_domain"],
        "topic": ["topic", "domain", "thematic_domain"],
        "language": ["language", "lang"],
        "genre": ["genre", "text_type", "calibration_type"],
        "url": ["url", "source_url", "link"],
        "text_clean": ["text_clean", "text_clean_stage6", "context_text", "text", "raw_text", "article_text", "content", "body"],
        "N_content": ["N_content", "N_content_r", "content_words", "content_word_count"],
        "N_ideol": ["N_ideol", "N_ideol_r", "ideol_count", "ideological_count"],
        "N_e_w": ["N_e_w", "N_e_w_r", "weak_emotion_count"],
        "N_e_m": ["N_e_m", "N_e_m_r", "medium_emotion_count"],
        "N_e_s": ["N_e_s", "N_e_s_r", "strong_emotion_count"],
        "N_met": ["N_met", "N_met_r", "metaphor_count"],
        "IDI": ["IDI", "idi", "IDI_raw", "idi_raw"],
        "EMI": ["EMI", "emi", "EMI_raw", "emi_raw"],
        "MTI": ["MTI", "mti", "MTI_raw", "mti_raw"],
        "P_r": ["P_r", "P_score", "positive_score"],
        "N_r": ["N_r", "N_score", "negative_score"],
        "EVI": ["EVI", "evi", "EVI_raw", "evi_raw"],
        "EVI_norm": ["EVI_norm", "evi_norm"],
        "IP": ["IP", "IP_i", "ip", "ip_i"],
        "IP_i": ["IP_i", "IP", "ip_i", "ip"],
        "IP_abs": ["IP_abs", "IP_abs_i", "ip_abs", "ip_abs_i"],
        "IP_final": ["IP_final", "ip_final"],
        "IP_abs_final": ["IP_abs_final", "ip_abs_final"],
        "percentile_base": ["percentile_base"],
        "formula_trace_json": ["formula_trace_json"],
        "context_detail_json": ["context_detail_json"],
    }

    for canonical, aliases in alias_map.items():
        if canonical in out.columns:
            continue
        got = _pick_existing(out, aliases)
        if got is not None:
            out[canonical] = out[got]

    if "year" not in out.columns or pd.to_numeric(out["year"], errors="coerce").dropna().empty:
        out["year"] = _extract_year_series(out)

    if "valid_for_aggregation" in out.columns:
        out["valid_for_aggregation"] = out["valid_for_aggregation"].fillna(False).astype(bool)
    elif "S_r" in out.columns:
        s = pd.to_numeric(out["S_r"], errors="coerce").fillna(0.0)
        out["valid_for_aggregation"] = s.gt(0)
    else:
        out["valid_for_aggregation"] = False

    return out


def compute_summary_by_canonical_ref(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    w = normalize_final_columns(df)
    ref_col = _pick_existing(w, ["canonical_ref_country", "ref_country"])
    if ref_col is None:
        return pd.DataFrame()

    ip_col = _pick_existing(w, ["IP", "IP_i", "ip", "ip_i"])
    s_col = _pick_existing(w, ["S_r", "S_i", "referent_salience"])

    rows: List[Dict[str, Any]] = []
    for ref, g in w.groupby(ref_col, dropna=False):
        g2 = g.copy()
        ref_name = _as_text(ref) or "unknown"

        valid_mask = g2["valid_for_aggregation"].fillna(False).astype(bool) if "valid_for_aggregation" in g2.columns else pd.Series([False] * len(g2), index=g2.index)
        if s_col and s_col in g2.columns:
            svals = pd.to_numeric(g2[s_col], errors="coerce").fillna(0.0)
        else:
            svals = pd.Series([0.0] * len(g2), index=g2.index)

        ip_final_w, ip_abs_final_w, total_ctx, valid_ctx = _weighted_ip(g2, ip_col, s_col)

        level_col = _pick_existing(g2, ["IP_empirical_level", "IP_empirical_level_ru", "IP_internal_empirical_level"])
        dom_level = _dominant_level(g2[level_col]) if level_col else ""

        row = {
            "canonical_ref_country": ref_name,
            "contexts_total": int(total_ctx),
            "valid_contexts": int(valid_ctx),
            "technical_contexts": int((svals <= 0).sum()),
            "unique_docs": int(g2["doc_id"].astype(str).replace("", pd.NA).dropna().nunique()) if "doc_id" in g2.columns else int(len(g2)),
            "sources_count": int(g2["source"].astype(str).replace("", pd.NA).dropna().nunique()) if "source" in g2.columns else 0,
            "mean_IDI": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["IDI", "idi"]),
            "mean_EMI": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["EMI", "emi"]),
            "mean_MTI": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["MTI", "mti"]),
            "mean_EVI": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["EVI", "evi", "EVI_raw"]),
            "median_EVI": float(pd.to_numeric(g2["EVI"], errors="coerce").median()) if "EVI" in g2.columns and not pd.to_numeric(g2["EVI"], errors="coerce").dropna().empty else None,
            "mean_EVI_norm": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["EVI_norm", "evi_norm"]),
            "mean_IP": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["IP", "IP_i", "ip", "ip_i"]),
            "mean_IP_abs": _mean_safe(g2[valid_mask] if valid_mask.any() else g2, ["IP_abs", "IP_abs_i", "ip_abs", "ip_abs_i"]),
            "IP_final_weighted": ip_final_w,
            "IP_abs_final_weighted": ip_abs_final_w,
            "mean_S_r": float(svals.mean()) if not svals.empty else None,
            "central_share": float((svals == 1.0).mean() * 100.0) if not svals.empty else 0.0,
            "secondary_share": float((svals == 0.5).mean() * 100.0) if not svals.empty else 0.0,
            "background_share": float((svals == 0.25).mean() * 100.0) if not svals.empty else 0.0,
            "technical_share": float((svals == 0.0).mean() * 100.0) if not svals.empty else 0.0,
            "dominant_empirical_levels": dom_level,
        }

        for ind in ["IDI", "EMI", "MTI", "IP", "IP_abs", "EVI", "EVI_norm"]:
            c1 = _pick_existing(g2, [f"{ind}_calibration_percentile", f"{ind}_internal_percentile"])
            if c1:
                row[f"mean_{ind}_percentile"] = float(pd.to_numeric(g2[c1], errors="coerce").mean()) if not pd.to_numeric(g2[c1], errors="coerce").dropna().empty else None
            else:
                row[f"mean_{ind}_percentile"] = None

        rows.append(row)

    return pd.DataFrame(rows).sort_values(by=["canonical_ref_country"], na_position="last").reset_index(drop=True)


def compute_summary_by_source(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    w = normalize_final_columns(df)
    src_col = _pick_existing(w, ["source", "outlet"])
    if src_col is None:
        return pd.DataFrame()

    s_col = _pick_existing(w, ["S_r", "S_i", "referent_salience"])
    ip_col = _pick_existing(w, ["IP", "IP_i", "ip", "ip_i"])

    rows: List[Dict[str, Any]] = []
    for src, g in w.groupby(src_col, dropna=False):
        g2 = g.copy()
        valid = g2["valid_for_aggregation"].fillna(False).astype(bool) if "valid_for_aggregation" in g2.columns else pd.Series([False] * len(g2), index=g2.index)
        svals = pd.to_numeric(g2[s_col], errors="coerce").fillna(0.0) if s_col and s_col in g2.columns else pd.Series([0.0] * len(g2), index=g2.index)
        ip_final, ip_abs_final, _, valid_n = _weighted_ip(g2, ip_col, s_col)

        ref_dist = _to_value_counts(g2, "canonical_ref_country", "canonical_ref_country")
        top_ref = _as_text(ref_dist.iloc[0]["canonical_ref_country"]) if not ref_dist.empty else ""

        agency_dist = _to_value_counts(g2, "agency_origin", "agency_origin")
        top_agency = _as_text(agency_dist.iloc[0]["agency_origin"]) if not agency_dist.empty else ""

        warnings = []
        if len(g2) < 100:
            warnings.append("small_source_sample")

        rows.append(
            {
                "source": _as_text(src) or "unknown",
                "contexts_total": int(len(g2)),
                "unique_docs": int(g2["doc_id"].astype(str).replace("", pd.NA).dropna().nunique()) if "doc_id" in g2.columns else int(len(g2)),
                "canonical_ref_types": int(g2["canonical_ref_country"].astype(str).replace("", pd.NA).dropna().nunique()) if "canonical_ref_country" in g2.columns else 0,
                "top_ref": top_ref,
                "top_agency_origin": top_agency,
                "valid_for_aggregation_share": float(valid.mean() * 100.0) if not valid.empty else 0.0,
                "technical_share": float((svals <= 0).mean() * 100.0) if not svals.empty else 0.0,
                "mean_IDI": _mean_safe(g2[valid] if valid.any() else g2, ["IDI", "idi"]),
                "mean_EMI": _mean_safe(g2[valid] if valid.any() else g2, ["EMI", "emi"]),
                "mean_MTI": _mean_safe(g2[valid] if valid.any() else g2, ["MTI", "mti"]),
                "mean_EVI": _mean_safe(g2[valid] if valid.any() else g2, ["EVI", "evi"]),
                "mean_IP": _mean_safe(g2[valid] if valid.any() else g2, ["IP", "IP_i", "ip", "ip_i"]),
                "mean_IP_abs": _mean_safe(g2[valid] if valid.any() else g2, ["IP_abs", "IP_abs_i", "ip_abs", "ip_abs_i"]),
                "IP_final_weighted": ip_final,
                "IP_abs_final_weighted": ip_abs_final,
                "valid_contexts": int(valid_n),
                "warnings": ";".join(warnings),
            }
        )

    return pd.DataFrame(rows).sort_values(by=["contexts_total", "source"], ascending=[False, True]).reset_index(drop=True)


def compute_summary_by_media_country(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    w = normalize_final_columns(df)
    mc_col = _pick_existing(w, ["media_country", "country_media_system"])
    if mc_col is None:
        return pd.DataFrame()

    rows: List[Dict[str, Any]] = []
    for mc, g in w.groupby(mc_col, dropna=False):
        g2 = g.copy()
        valid = g2["valid_for_aggregation"].fillna(False).astype(bool)
        s_col = _pick_existing(g2, ["S_r", "S_i", "referent_salience"])
        ip_col = _pick_existing(g2, ["IP", "IP_i", "ip", "ip_i"])
        ip_final, ip_abs_final, _, valid_n = _weighted_ip(g2, ip_col, s_col)

        rows.append(
            {
                "media_country": _as_text(mc) or "unknown",
                "contexts_total": int(len(g2)),
                "unique_docs": int(g2["doc_id"].astype(str).replace("", pd.NA).dropna().nunique()) if "doc_id" in g2.columns else int(len(g2)),
                "sources_count": int(g2["source"].astype(str).replace("", pd.NA).dropna().nunique()) if "source" in g2.columns else 0,
                "canonical_ref_types": int(g2["canonical_ref_country"].astype(str).replace("", pd.NA).dropna().nunique()) if "canonical_ref_country" in g2.columns else 0,
                "mean_IDI": _mean_safe(g2[valid] if valid.any() else g2, ["IDI", "idi"]),
                "mean_EMI": _mean_safe(g2[valid] if valid.any() else g2, ["EMI", "emi"]),
                "mean_MTI": _mean_safe(g2[valid] if valid.any() else g2, ["MTI", "mti"]),
                "mean_EVI": _mean_safe(g2[valid] if valid.any() else g2, ["EVI", "evi"]),
                "mean_IP": _mean_safe(g2[valid] if valid.any() else g2, ["IP", "IP_i", "ip", "ip_i"]),
                "mean_IP_abs": _mean_safe(g2[valid] if valid.any() else g2, ["IP_abs", "IP_abs_i", "ip_abs", "ip_abs_i"]),
                "IP_final_weighted": ip_final,
                "IP_abs_final_weighted": ip_abs_final,
                "valid_contexts": int(valid_n),
                "valid_for_aggregation_share": float(valid.mean() * 100.0) if not valid.empty else 0.0,
            }
        )

    return pd.DataFrame(rows).sort_values(by=["contexts_total", "media_country"], ascending=[False, True]).reset_index(drop=True)


def _group_summary(df: pd.DataFrame, group_cols: List[str], title_name: str) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    w = normalize_final_columns(df)
    for c in group_cols:
        if c not in w.columns:
            return pd.DataFrame()

    s_col = _pick_existing(w, ["S_r", "S_i", "referent_salience"])
    ip_col = _pick_existing(w, ["IP", "IP_i", "ip", "ip_i"])

    rows: List[Dict[str, Any]] = []
    for keys, g in w.groupby(group_cols, dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row: Dict[str, Any] = {group_cols[i]: _as_text(keys[i]) or "unknown" for i in range(len(group_cols))}
        valid = g["valid_for_aggregation"].fillna(False).astype(bool)
        ip_final, ip_abs_final, total_n, valid_n = _weighted_ip(g, ip_col, s_col)

        row.update(
            {
                "contexts_total": int(total_n),
                "valid_contexts": int(valid_n),
                "mean_IDI": _mean_safe(g[valid] if valid.any() else g, ["IDI", "idi"]),
                "mean_EMI": _mean_safe(g[valid] if valid.any() else g, ["EMI", "emi"]),
                "mean_MTI": _mean_safe(g[valid] if valid.any() else g, ["MTI", "mti"]),
                "mean_EVI": _mean_safe(g[valid] if valid.any() else g, ["EVI", "evi"]),
                "mean_IP": _mean_safe(g[valid] if valid.any() else g, ["IP", "IP_i", "ip", "ip_i"]),
                "mean_IP_abs": _mean_safe(g[valid] if valid.any() else g, ["IP_abs", "IP_abs_i", "ip_abs", "ip_abs_i"]),
                "IP_final_weighted": ip_final,
                "IP_abs_final_weighted": ip_abs_final,
                "group_name": title_name,
            }
        )
        rows.append(row)

    return pd.DataFrame(rows).sort_values(by=["contexts_total"], ascending=False).reset_index(drop=True)


def compute_summary_by_source_ref(df: pd.DataFrame) -> pd.DataFrame:
    return _group_summary(df, ["source", "canonical_ref_country"], "source_ref")


def compute_summary_by_media_country_ref(df: pd.DataFrame) -> pd.DataFrame:
    return _group_summary(df, ["media_country", "canonical_ref_country"], "media_country_ref")


def compute_summary_by_year_ref(df: pd.DataFrame) -> pd.DataFrame:
    w = normalize_final_columns(df)
    if "year" not in w.columns:
        return pd.DataFrame()
    return _group_summary(w, ["year", "canonical_ref_country"], "year_ref")


def compute_summary_by_domain_ref(df: pd.DataFrame) -> pd.DataFrame:
    w = normalize_final_columns(df)
    dom_col = "domain" if "domain" in w.columns else ("topic" if "topic" in w.columns else None)
    if dom_col is None:
        return pd.DataFrame()
    return _group_summary(w, [dom_col, "canonical_ref_country"], "domain_ref")


def _collect_diag_warnings(ss: Dict[str, Any], key: str) -> List[str]:
    obj = ss.get(key)
    if obj is None:
        return []
    if isinstance(obj, dict):
        w = obj.get("warnings", [])
        if isinstance(w, list):
            return [str(x) for x in w if str(x).strip()]
        return [str(w)] if str(w).strip() else []
    if hasattr(obj, "warnings"):
        try:
            arr = list(getattr(obj, "warnings") or [])
            return [str(x) for x in arr if str(x).strip()]
        except Exception:
            return []
    return []


def compute_final_diagnostics(session_state_or_dict, df: pd.DataFrame) -> dict:
    ss = _as_dict(session_state_or_dict)
    w = normalize_final_columns(df)
    warnings: List[str] = []

    stage_warnings: Dict[str, List[str]] = {}
    for k in DIAG_LAYER_KEYS:
        ww = _collect_diag_warnings(ss, k)
        stage_warnings[k] = ww
        warnings.extend(ww)

    checks: List[Dict[str, Any]] = []

    def add_check(name: str, status: str, details: str) -> None:
        checks.append({"check": name, "status": status, "details": details})

    if w.empty:
        add_check("final_dataframe", "critical", "No rows in selected final dataframe.")
    else:
        add_check("final_dataframe", "ok", f"rows={len(w)}")

    miss_ref = int(w["canonical_ref_country"].astype(str).replace("", pd.NA).isna().sum()) if "canonical_ref_country" in w.columns else len(w)
    add_check("missing_canonical_ref_country", "warn" if miss_ref > 0 else "ok", f"missing_rows={miss_ref}")

    if "S_r" in w.columns:
        s = pd.to_numeric(w["S_r"], errors="coerce")
        miss_s = int(s.isna().sum())
        add_check("missing_S_r", "warn" if miss_s > 0 else "ok", f"missing_rows={miss_s}")
        tech_share = float((s.fillna(0).le(0).mean()) * 100.0)
        if tech_share > 70:
            warnings.append("Too many technical mentions (S_r=0).")
            add_check("technical_share", "warn", f"technical_share_pct={tech_share:.2f}")
        else:
            add_check("technical_share", "ok", f"technical_share_pct={tech_share:.2f}")
    else:
        add_check("missing_S_r", "warn", "S_r column not found.")

    if "valid_for_aggregation" in w.columns:
        valid_share = float(w["valid_for_aggregation"].fillna(False).astype(bool).mean() * 100.0)
        if valid_share <= 0:
            warnings.append("No valid_for_aggregation contexts.")
            add_check("valid_for_aggregation", "critical", "No valid contexts.")
        else:
            add_check("valid_for_aggregation", "ok", f"valid_share_pct={valid_share:.2f}")
    else:
        add_check("valid_for_aggregation", "warn", "Column missing.")

    for col_name, lo, hi, label in [("EVI", -10.0, 10.0, "EVI"), ("EVI_norm", -1.0, 1.0, "EVI_norm")]:
        if col_name in w.columns:
            x = pd.to_numeric(w[col_name], errors="coerce")
            bad = int((x.dropna().lt(lo) | x.dropna().gt(hi)).sum())
            add_check(f"{label}_bounds", "warn" if bad > 0 else "ok", f"bad_rows={bad}")
            if bad > 0:
                warnings.append(f"{label} outside [{lo}, {hi}] detected.")
        else:
            add_check(f"{label}_bounds", "warn", f"{label} column missing.")

    if "text_clean" in w.columns:
        miss_clean = int(w["text_clean"].astype(str).str.strip().replace("", pd.NA).isna().sum())
        add_check("missing_text_clean", "warn" if miss_clean > 0 else "ok", f"missing_rows={miss_clean}")
    else:
        add_check("missing_text_clean", "warn", "text_clean column missing.")

    if "agency_origin" in w.columns:
        unknown_share = float(w["agency_origin"].fillna("unknown").astype(str).str.casefold().eq("unknown").mean() * 100.0)
        add_check("agency_origin_unknown_share", "warn" if unknown_share > 50 else "ok", f"unknown_share_pct={unknown_share:.2f}")
    else:
        add_check("agency_origin_missing", "warn", "agency_origin column missing.")

    if "formula_trace_json" in w.columns:
        miss_ft = int(w["formula_trace_json"].astype(str).str.strip().replace("", pd.NA).isna().sum())
        add_check("missing_formula_trace_json", "warn" if miss_ft > 0 else "ok", f"missing_rows={miss_ft}")
    else:
        add_check("missing_formula_trace_json", "warn", "formula_trace_json column missing.")

    pct_cols = [c for c in w.columns if c.endswith("_calibration_percentile") or c.endswith("_internal_percentile")]
    if not pct_cols:
        add_check("percentiles_present", "warn", "No percentile columns found.")
        warnings.append("Percentiles missing in final dataframe.")
    else:
        add_check("percentiles_present", "ok", f"count={len(pct_cols)}")

    if "percentile_base" in w.columns:
        base_vals = sorted({str(x) for x in w["percentile_base"].dropna().astype(str).unique().tolist()})
        if any("internal" in b for b in base_vals):
            warnings.append("Internal percentiles used; treat interpretation as auxiliary.")
        add_check("percentile_base", "ok", ", ".join(base_vals) if base_vals else "unknown")
    else:
        add_check("percentile_base", "warn", "percentile_base column missing.")

    src_col = _pick_existing(w, ["source", "outlet"])
    if src_col:
        src_dist = _to_value_counts(w, src_col, "source")
        if not src_dist.empty:
            top_share = float(src_dist.iloc[0]["share_pct"])
            top_src = str(src_dist.iloc[0]["source"])
            add_check("source_concentration", "warn" if top_share > 40 else "ok", f"top_source={top_src}, share_pct={top_share:.2f}")
            if top_share > 40:
                warnings.append(f"Source bias unresolved: {top_src} dominates with {top_share:.2f}%.")
            small_sources = src_dist[src_dist["share_pct"] < 1.0]
            if not small_sources.empty:
                warnings.append("Some sources have <1% share and are weak for quantitative conclusions.")

    if "canonical_ref_country" in w.columns:
        ref_dist = _to_value_counts(w, "canonical_ref_country", "canonical_ref_country")
        if not ref_dist.empty:
            top_ref_share = float(ref_dist.iloc[0]["share_pct"])
            if top_ref_share > 60:
                warnings.append("One canonical ref country dominates the sample.")
            russia_row = ref_dist[ref_dist["canonical_ref_country"].astype(str).str.casefold().eq("russia")]
            if not russia_row.empty:
                russia_share = float(russia_row.iloc[0]["share_pct"])
                if russia_share < 10:
                    warnings.append("Russia underrepresented compared to USA/China.")

    dict_diag = ss.get("dictionary_diag")
    if isinstance(dict_diag, dict):
        gq = _safe_float(dict_diag.get("global_quality_score"), None)
        if gq is not None and gq < 60:
            warnings.append("Dictionary quality score is low; manual dictionary review required.")

    checks_df = pd.DataFrame(checks)
    critical_n = int((checks_df["status"].astype(str) == "critical").sum()) if not checks_df.empty else 0
    warn_n = int((checks_df["status"].astype(str) == "warn").sum()) if not checks_df.empty else 0

    if critical_n > 0:
        readiness = "not_ready"
    elif warn_n > 8:
        readiness = "needs_manual_review"
    elif warn_n > 2:
        readiness = "ready_for_exploratory_analysis"
    else:
        readiness = "ready_for_dissertation_tables"

    return {
        "warnings": list(dict.fromkeys([w for w in warnings if str(w).strip()])),
        "checks": checks_df,
        "stage_warnings": stage_warnings,
        "readiness_assessment": readiness,
        "critical_warnings": checks_df[checks_df["status"].astype(str) == "critical"].copy() if not checks_df.empty else pd.DataFrame(),
    }


def create_export_manifest(export_paths_dict: Dict[str, Any], output_dir: Path) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")

    for stage, pmap in (export_paths_dict or {}).items():
        if not isinstance(pmap, dict):
            continue
        for label, path_val in pmap.items():
            p = Path(str(path_val))
            rows.append(
                {
                    "stage": str(stage),
                    "file_name": p.name,
                    "file_path": str(p),
                    "description": str(label),
                    "exists": bool(p.exists()),
                    "created_at": now,
                    "recommended_use": "Use for dissertation tables/appendices and reproducibility audit.",
                }
            )

    if not rows:
        return pd.DataFrame(columns=["stage", "file_name", "file_path", "description", "exists", "created_at", "recommended_use"])
    return pd.DataFrame(rows)


def _write_md(path: Path, content: str) -> Path:
    path.write_text(content or "", encoding="utf-8")
    return path


def generate_diagnostics_report(diagnostics: dict) -> str:
    checks = diagnostics.get("checks", pd.DataFrame())
    warnings = diagnostics.get("warnings", []) or []
    stage_warnings = diagnostics.get("stage_warnings", {}) or {}
    readiness = diagnostics.get("readiness_assessment", "needs_manual_review")

    lines = [
        "# Diagnostics Report",
        "",
        "## 1. Corpus status",
        f"- Readiness assessment: **{readiness}**",
        f"- Total checks: {int(len(checks)) if isinstance(checks, pd.DataFrame) else 0}",
        "",
        "## 2. Source balance",
        "- Проверены перекосы источников и доли малых источников.",
        "",
        "## 3. Stratification status",
        "- Учтены предупреждения по stratified/full/2026 режимам, если слой доступен.",
        "",
        "## 4. Agency origin status",
        "- Проверена доля unknown и возможная концентрация агентских перепечаток.",
        "",
        "## 5. Canonical referent mapping status",
        "- Проверено наличие canonical_ref_country и риски недомапленных референтов.",
        "",
        "## 6. Salience / S_r status",
        "- Проверены S_r, valid_for_aggregation и доля technical mentions.",
        "",
        "## 7. Cleaning status",
        "- Проверено наличие text_clean и предупреждения очистки.",
        "",
        "## 8. Calibration / percentiles status",
        "- Проверено наличие percentile columns и тип базы процентилей.",
        "",
        "## 9. Formula trace status",
        "- Проверено наличие formula_trace_json и формульных предупреждений.",
        "",
        "## 10. Dictionary diagnostics status",
        "- Учитывается global quality score словарной базы.",
        "",
        "## 11. Context detail status",
        "- Проверено покрытие context detail и критические пробелы в строках.",
        "",
        "## 12. Critical warnings",
    ]

    if warnings:
        lines.extend([f"- {w}" for w in warnings[:50]])
    else:
        lines.append("- Critical warnings not detected.")

    lines.extend([
        "",
        "## 13. Recommended manual checks",
        "- Проверить строки с missing canonical_ref_country / S_r / percentiles.",
        "- Проверить источники с высокой долей agency-origin репринтов.",
        "- Проверить группы с низким покрытием valid_for_aggregation.",
        "",
        "## 14. Readiness assessment",
        f"- **{readiness}**",
    ])

    for stage, ww in stage_warnings.items():
        if ww:
            lines.append(f"- {stage}: {len(ww)} warnings")

    return "\n".join(lines) + "\n"


def generate_analysis_report(df: pd.DataFrame, summaries: Dict[str, pd.DataFrame], diagnostics: dict) -> str:
    n_rows = int(len(df)) if isinstance(df, pd.DataFrame) else 0
    refs = summaries.get("summary_by_canonical_ref", pd.DataFrame())
    mc_ref = summaries.get("summary_by_media_country_ref", pd.DataFrame())
    src_ref = summaries.get("summary_by_source_ref", pd.DataFrame())
    readiness = diagnostics.get("readiness_assessment", "needs_manual_review")

    lines = [
        "# Analysis Report",
        "",
        "## 1. Corpus overview",
        f"- Final analytical rows: {n_rows}",
        "",
        "## 2. Analytical design",
        "- Анализ организован как многоуровневый pipeline с диагностикой, стратификацией и audit-layer проверками.",
        "",
        "## 3. Unit of analysis",
        "Единицей анализа является не статья в целом, а референтно связанный контекст, поскольку один и тот же медиатекст может содержать различные репрезентации нескольких государств-референтов.",
        "",
        "## 4. Referents and canonical mapping",
        "Различные номинации одного государства — например USA, US, U.S., United States, Washington, White House, Pentagon — объединяются в canonical_ref_country = USA и рассматриваются как mini_referents.",
        "",
        "## 5. Source and media-country structure",
        "- Основные таблицы: summary_by_source, summary_by_media_country, summary_by_media_country_ref.",
        "",
        "## 6. Agency-origin control",
        "Outlet и agency_origin рассматриваются как разные уровни корпусной разметки. Если материал опубликован в национальном СМИ, но имеет явную агентскую маркировку, его дискурсивные характеристики не должны автоматически интерпретироваться как собственная позиция данного outlet.",
        "",
        "## 7. Cleaning and inclusion criteria",
        "- Для расчета плотностных индексов используется очищенный текст (при наличии text_clean).",
        "",
        "## 8. Salience and valid analytical contexts",
        "S_r = 0 используется для технических упоминаний и исключается из агрегированных расчетов образа государства.",
        "",
        "## 9. Indicators and formulas",
        "- Формулы IDI/EMI/MTI/EVI/IP сохранены без изменений.",
        "",
        "## 10. Calibration and percentile interpretation",
        "Калибровочный корпус используется не для изменения формул, а для эмпирической интерпретации малых плотностных значений IDI, EMI и MTI.",
        "",
        "## 11. Main results by canonical_ref_country",
    ]

    if isinstance(refs, pd.DataFrame) and not refs.empty:
        for _, r in refs.head(10).iterrows():
            lines.append(
                f"- {r.get('canonical_ref_country','unknown')}: contexts={int(_safe_float(r.get('contexts_total'),0) or 0)}, "
                f"IP_final_weighted={_safe_float(r.get('IP_final_weighted'), None)}"
            )
    else:
        lines.append("- Недостаточно данных для summary_by_canonical_ref.")

    lines.extend([
        "",
        "## 12. Main results by media_country × canonical_ref_country",
        f"- Rows available: {int(len(mc_ref)) if isinstance(mc_ref, pd.DataFrame) else 0}",
        "",
        "## 13. Main results by source × canonical_ref_country",
        f"- Rows available: {int(len(src_ref)) if isinstance(src_ref, pd.DataFrame) else 0}",
        "",
        "## 14. Year/domain dynamics if available",
        "- См. таблицы summary_by_year_ref и summary_by_domain_ref.",
        "",
        "## 15. Methodological caveats",
        "Полный корпус используется для общей карты медиарепрезентаций и проверки устойчивости результатов, тогда как основные сопоставительные выводы должны строиться с учетом стратификации по источнику, году, тематическому домену и государству-референту.",
        "",
        "## 16. Interpretation limits",
        "- Интерпретация производится в рамках анализируемого корпуса и его текущего покрытия по источникам/периодам.",
        "",
        "## 17. Recommended dissertation use",
        f"- Current readiness: **{readiness}**.",
    ])

    return "\n".join(lines) + "\n"


def generate_dissertation_ready_summary(df: pd.DataFrame, summaries: Dict[str, pd.DataFrame], diagnostics: dict) -> str:
    readiness = diagnostics.get("readiness_assessment", "needs_manual_review")
    warnings = diagnostics.get("warnings", []) or []
    refs = summaries.get("summary_by_canonical_ref", pd.DataFrame())

    lines = [
        "# Dissertation-Ready Summary",
        "",
        "## 1. Описание корпуса",
        f"- В финальном слое доступно {int(len(df)) if isinstance(df, pd.DataFrame) else 0} аналитических строк.",
        "",
        "## 2. Единица анализа",
        "Единицей анализа является не статья, а референтно связанный контекст, что позволяет разделять репрезентации China / USA / Russia в пределах одного текста.",
        "",
        "## 3. Нормализация референтов",
        "- Все номинации агрегируются в canonical_ref_country; mini_referents используются как аналитическая детализация.",
        "",
        "## 4. Source bias control",
        "- Для сопоставительных выводов рекомендуется использовать стратифицированный режим и таблицы source/media-country срезов.",
        "",
        "## 5. Agency-origin control",
        "- Различается площадка публикации (outlet) и вероятный источник первичного текста (agency_origin).",
        "",
        "## 6. S_r",
        "- Технические упоминания (S_r=0) исключаются из агрегированных расчётов образа государства.",
        "",
        "## 7. Калибровочный корпус",
        "- Процентили с базой calibration_corpus предпочтительны; internal percentiles являются вспомогательными.",
        "",
        "## 8. Ограничения",
    ]
    if warnings:
        lines.extend([f"- {w}" for w in warnings[:20]])
    else:
        lines.append("- Критические ограничения не выявлены, но требуется стандартная ручная верификация ключевых срезов.")

    lines.extend([
        "",
        "## 9. Формулировки для главы методологии",
        "- В рамках анализируемого корпуса объектом сопоставления выступает образ государства-референта на уровне контекста.",
        "- В рамках анализируемого корпуса контроль source bias реализуется через диагностику и стратификацию.",
        "- В рамках анализируемого корпуса показатели интерпретируются с учетом salience, agency-origin и калибровочных ограничений.",
        "",
        "## 10. Формулировки для главы результатов",
        f"- Текущая степень готовности таблиц: **{readiness}**.",
    ])

    if isinstance(refs, pd.DataFrame) and not refs.empty:
        lines.append("- Основные агрегаты по canonical_ref_country представлены в summary_by_canonical_ref.xlsx.")

    return "\n".join(lines) + "\n"


def generate_methodology_notes() -> str:
    return (
        "# Methodology Notes\n\n"
        "- IDI = N_ideol / N_content\n"
        "- EMI = (1/3 × N_e_w + 2/3 × N_e_m + N_e_s) / N_content\n"
        "- MTI = N_met / N_content\n"
        "- EVI = P_r - N_r\n"
        "- EVI_norm = EVI / 10\n"
        "- IP_i = EVI_norm_i × (1 + IDI_i + EMI_i + MTI_i)\n"
        "- IP_final = Σ(S_i × IP_i) / ΣS_i\n"
        "- IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i\n"
        "- S_r: 0 technical, 0.25 background, 0.5 secondary, 1 central\n"
        "- calibration percentile: 100 × count(values ≤ x) / N on calibration corpus\n"
        "- internal percentile: 100 × count(values ≤ x) / N on current corpus (auxiliary)\n"
    )


def export_final_analysis_package(
    df: pd.DataFrame,
    summaries: Dict[str, pd.DataFrame],
    diagnostics: dict,
    reports: Dict[str, str],
    output_dir: Path,
    include_corpus_xlsx: bool = True,
    include_dissertation_summary: bool = True,
    include_combined_xlsx: bool = True,
) -> dict:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths: Dict[str, Path] = {}

    # Core corpus
    p_corpus_csv = output_dir / "final_analysis_corpus.csv"
    df.to_csv(p_corpus_csv, index=False, encoding="utf-8")
    paths["final_analysis_corpus_csv"] = p_corpus_csv

    if include_corpus_xlsx:
        try:
            p_corpus_xlsx = output_dir / "final_analysis_corpus.xlsx"
            with pd.ExcelWriter(p_corpus_xlsx, engine="openpyxl") as xw:
                df.to_excel(xw, sheet_name="final_analysis_corpus", index=False)
            paths["final_analysis_corpus_xlsx"] = p_corpus_xlsx
        except Exception:
            pass

    summary_file_map = {
        "summary_by_canonical_ref": "summary_by_canonical_ref.xlsx",
        "summary_by_source": "summary_by_source.xlsx",
        "summary_by_media_country": "summary_by_media_country.xlsx",
        "summary_by_source_ref": "summary_by_source_ref.xlsx",
        "summary_by_media_country_ref": "summary_by_media_country_ref.xlsx",
        "summary_by_year_ref": "summary_by_year_ref.xlsx",
        "summary_by_domain_ref": "summary_by_domain_ref.xlsx",
    }
    for key, fname in summary_file_map.items():
        sdf = summaries.get(key, pd.DataFrame())
        p = output_dir / fname
        try:
            with pd.ExcelWriter(p, engine="openpyxl") as xw:
                sdf.to_excel(xw, sheet_name=key[:31], index=False)
            paths[key + "_xlsx"] = p
        except Exception:
            # graceful CSV fallback
            p_csv = output_dir / fname.replace(".xlsx", ".csv")
            sdf.to_csv(p_csv, index=False, encoding="utf-8")
            paths[key + "_csv"] = p_csv

    checks_df = diagnostics.get("checks", pd.DataFrame())
    stage_warn_rows = []
    for stage, arr in (diagnostics.get("stage_warnings", {}) or {}).items():
        for w in arr:
            stage_warn_rows.append({"stage": stage, "warning": str(w)})
    stage_warn_df = pd.DataFrame(stage_warn_rows)

    p_diag_xlsx = output_dir / "final_diagnostics.xlsx"
    try:
        with pd.ExcelWriter(p_diag_xlsx, engine="openpyxl") as xw:
            checks_df.to_excel(xw, sheet_name="checks", index=False)
            stage_warn_df.to_excel(xw, sheet_name="stage_warnings", index=False)
        paths["final_diagnostics_xlsx"] = p_diag_xlsx
    except Exception:
        p_checks_csv = output_dir / "final_diagnostics_checks.csv"
        checks_df.to_csv(p_checks_csv, index=False, encoding="utf-8")
        paths["final_diagnostics_checks_csv"] = p_checks_csv

    p_diag_md = _write_md(output_dir / "final_diagnostics_report.md", reports.get("final_diagnostics_report", ""))
    paths["final_diagnostics_report_md"] = p_diag_md

    p_analysis = _write_md(output_dir / "analysis_report.md", reports.get("analysis_report", ""))
    paths["analysis_report_md"] = p_analysis
    p_diag2 = _write_md(output_dir / "diagnostics_report.md", reports.get("diagnostics_report", ""))
    paths["diagnostics_report_md"] = p_diag2

    if include_dissertation_summary:
        p_dis = _write_md(output_dir / "dissertation_ready_summary.md", reports.get("dissertation_ready_summary", ""))
        paths["dissertation_ready_summary_md"] = p_dis

    p_method = _write_md(output_dir / "methodology_notes.md", reports.get("methodology_notes", ""))
    paths["methodology_notes_md"] = p_method

    if include_combined_xlsx:
        p_pkg = output_dir / "final_analysis_package.xlsx"
        try:
            with pd.ExcelWriter(p_pkg, engine="openpyxl") as xw:
                df.head(5000).to_excel(xw, sheet_name="final_corpus_preview", index=False)
                summaries.get("summary_by_canonical_ref", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_canonical_ref", index=False)
                summaries.get("summary_by_source", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_source", index=False)
                summaries.get("summary_by_media_country", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_media_country", index=False)
                summaries.get("summary_by_source_ref", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_source_ref", index=False)
                summaries.get("summary_by_media_country_ref", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_media_country_ref", index=False)
                summaries.get("summary_by_year_ref", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_year_ref", index=False)
                summaries.get("summary_by_domain_ref", pd.DataFrame()).to_excel(xw, sheet_name="summary_by_domain_ref", index=False)
                checks_df.to_excel(xw, sheet_name="final_diagnostics", index=False)
            paths["final_analysis_package_xlsx"] = p_pkg
        except Exception:
            pass

    return paths


def build_full_export_package(
    session_state_or_dict,
    output_dir: Path,
    include_corpus_xlsx: bool = True,
    include_dissertation_summary: bool = True,
    include_combined_xlsx: bool = True,
) -> dict:
    ss = _as_dict(session_state_or_dict)
    selected = select_best_available_results(ss)
    base_df = selected.get("df", pd.DataFrame())
    final_df = normalize_final_columns(base_df)

    summaries = {
        "summary_by_canonical_ref": compute_summary_by_canonical_ref(final_df),
        "summary_by_source": compute_summary_by_source(final_df),
        "summary_by_media_country": compute_summary_by_media_country(final_df),
        "summary_by_source_ref": compute_summary_by_source_ref(final_df),
        "summary_by_media_country_ref": compute_summary_by_media_country_ref(final_df),
        "summary_by_year_ref": compute_summary_by_year_ref(final_df),
        "summary_by_domain_ref": compute_summary_by_domain_ref(final_df),
    }

    diagnostics = compute_final_diagnostics(ss, final_df)

    diagnostics_report = generate_diagnostics_report(diagnostics)
    analysis_report = generate_analysis_report(final_df, summaries, diagnostics)
    dissertation_summary = generate_dissertation_ready_summary(final_df, summaries, diagnostics)
    methodology_notes = generate_methodology_notes()

    reports = {
        "final_diagnostics_report": diagnostics_report,
        "diagnostics_report": diagnostics_report,
        "analysis_report": analysis_report,
        "dissertation_ready_summary": dissertation_summary,
        "methodology_notes": methodology_notes,
    }

    stage12_paths = export_final_analysis_package(
        df=final_df,
        summaries=summaries,
        diagnostics=diagnostics,
        reports=reports,
        output_dir=Path(output_dir),
        include_corpus_xlsx=bool(include_corpus_xlsx),
        include_dissertation_summary=bool(include_dissertation_summary),
        include_combined_xlsx=bool(include_combined_xlsx),
    )

    # Include previous stage export maps into manifest
    all_exports: Dict[str, Dict[str, Any]] = {
        "stage12_final": {k: str(v) for k, v in stage12_paths.items()},
    }
    for key in [
        "corpus_diag_export_paths",
        "stratification_export_paths",
        "agency_origin_export_paths",
        "referent_mapping_export_paths",
        "salience_export_paths",
        "cleaning_export_paths",
        "calibration_export_paths",
        "formula_trace_export_paths",
        "dictionary_export_paths",
        "context_detail_export_paths",
    ]:
        val = ss.get(key)
        if isinstance(val, dict) and val:
            all_exports[key] = val

    manifest_df = create_export_manifest(all_exports, Path(output_dir))
    p_manifest_xlsx = Path(output_dir) / "export_manifest.xlsx"
    p_manifest_csv = Path(output_dir) / "export_manifest.csv"
    try:
        with pd.ExcelWriter(p_manifest_xlsx, engine="openpyxl") as xw:
            manifest_df.to_excel(xw, sheet_name="export_manifest", index=False)
        stage12_paths["export_manifest_xlsx"] = p_manifest_xlsx
    except Exception:
        pass
    manifest_df.to_csv(p_manifest_csv, index=False, encoding="utf-8")
    stage12_paths["export_manifest_csv"] = p_manifest_csv

    return {
        "selected_df_name": selected.get("df_name", "none"),
        "available_layers": selected.get("available_layers", []),
        "missing_layers": selected.get("missing_layers", []),
        "selection_warnings": selected.get("warnings", []),
        "final_df": final_df,
        "summaries": summaries,
        "diagnostics": diagnostics,
        "reports": reports,
        "export_paths": {k: str(v) for k, v in stage12_paths.items()},
        "manifest": manifest_df,
    }
