from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


INDICATOR_ALIASES: Dict[str, List[str]] = {
    "IDI": ["IDI", "idi", "IDI_raw", "idi_raw"],
    "EMI": ["EMI", "emi", "EMI_raw", "emi_raw"],
    "MTI": ["MTI", "mti", "MTI_raw", "mti_raw"],
    "EVI": ["EVI", "evi", "EVI_raw", "evi_raw"],
    "EVI_norm": ["EVI_norm", "evi_norm"],
    "IP": ["IP", "ip", "IP_i", "ip_i"],
    "IP_abs": ["IP_abs", "ip_abs", "IP_abs_i", "ip_abs_i"],
    "IP_final": ["IP_final", "ip_final"],
    "IP_abs_final": ["IP_abs_final", "ip_abs_final"],
}

CALIBRATION_TYPES_REQUIRED: List[str] = [
    "neutral_news",
    "standard_political_news",
    "analytical_article",
    "crisis_report",
    "opinion_editorial",
    "ideological_mobilization",
    "propaganda_like_text",
    "highly_emotional_text",
    "highly_metaphorical_text",
]


def _normalize_col_name(name: str) -> str:
    s = str(name or "").strip()
    s = re.sub(r"\s+", "_", s)
    return s


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [_normalize_col_name(c) for c in out.columns]
    lower_map = {str(c).casefold(): c for c in out.columns}

    # Common synonyms
    rename_map: Dict[str, str] = {}
    if "text_type" in out.columns and "calibration_type" not in out.columns:
        rename_map["text_type"] = "calibration_type"
    if "source_name" in out.columns and "outlet" not in out.columns:
        rename_map["source_name"] = "outlet"
    if "publication_date" in out.columns and "date" not in out.columns:
        rename_map["publication_date"] = "date"

    for canonical, variants in {
        "calibration_id": ["calibration_id", "id", "cal_id"],
        "calibration_type": ["calibration_type", "text_type", "type"],
        "country_media_system": ["country_media_system", "media_country", "source_country"],
        "referents_present": ["referents_present", "ref_country", "canonical_ref_country"],
        "text": ["text", "body", "content", "article_text", "context_text"],
        "text_clean": ["text_clean", "clean_text", "text_clean_stage6"],
    }.items():
        if canonical in out.columns:
            continue
        for v in variants:
            col = lower_map.get(v.casefold())
            if col is not None:
                rename_map[col] = canonical
                break

    if rename_map:
        out = out.rename(columns=rename_map)

    if "calibration_type" not in out.columns and "text_type" in out.columns:
        out["calibration_type"] = out["text_type"].astype(str)

    if "calibration_id" not in out.columns:
        out["calibration_id"] = [f"cal_{i+1:06d}" for i in range(len(out))]

    if "text_clean" not in out.columns and "text" in out.columns:
        out["text_clean"] = out["text"].astype(str)

    return out


def _pick_first_col(df: pd.DataFrame, candidates: Iterable[str]) -> Optional[str]:
    lower = {str(c).casefold(): c for c in df.columns}
    for c in candidates:
        got = lower.get(str(c).casefold())
        if got is not None:
            return got
    return None


def _resolve_indicator_col(df: pd.DataFrame, indicator: str) -> Optional[str]:
    aliases = INDICATOR_ALIASES.get(indicator, [indicator])
    return _pick_first_col(df, aliases)


def _value_counts_table(df: pd.DataFrame, col: Optional[str], label: str) -> pd.DataFrame:
    if not col or col not in df.columns:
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


def load_calibration_corpus(file_or_path) -> pd.DataFrame:
    if file_or_path is None:
        return pd.DataFrame()

    suffix = ""
    raw = None

    if isinstance(file_or_path, (str, Path)):
        p = Path(file_or_path)
        suffix = p.suffix.lower()
        if not p.exists() or not p.is_file():
            return pd.DataFrame()
        if suffix == ".csv":
            df = pd.read_csv(p)
        elif suffix in {".xlsx", ".xls"}:
            df = pd.read_excel(p)
        else:
            return pd.DataFrame()
    else:
        name = getattr(file_or_path, "name", "") or ""
        suffix = Path(name).suffix.lower()
        if hasattr(file_or_path, "getvalue"):
            raw = file_or_path.getvalue()
        elif hasattr(file_or_path, "read"):
            raw = file_or_path.read()
        if raw is None:
            return pd.DataFrame()
        bio = io.BytesIO(raw)
        if suffix == ".csv":
            df = pd.read_csv(bio)
        elif suffix in {".xlsx", ".xls"}:
            df = pd.read_excel(bio)
        else:
            # try CSV fallback
            try:
                bio.seek(0)
                df = pd.read_csv(bio)
            except Exception:
                return pd.DataFrame()

    return _normalize_columns(df)


def validate_calibration_corpus(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {
            "total_texts": 0,
            "has_required_metadata": False,
            "missing_columns": ["calibration_id", "calibration_type", "outlet", "language"],
            "missing_indicator_columns": list(INDICATOR_ALIASES.keys()),
            "calibration_type_distribution": pd.DataFrame(),
            "language_distribution": pd.DataFrame(),
            "outlet_distribution": pd.DataFrame(),
            "referents_distribution": pd.DataFrame(),
            "warnings": ["Calibration corpus is empty or missing."],
            "quality_status": "missing",
        }

    w = _normalize_columns(df)
    total = int(len(w))
    warnings: List[str] = []

    required_meta = ["calibration_id", "calibration_type", "outlet", "language"]
    missing_cols = [c for c in required_meta if c not in w.columns]
    has_required_metadata = len(missing_cols) == 0

    missing_indicators: List[str] = []
    for ind in INDICATOR_ALIASES:
        if _resolve_indicator_col(w, ind) is None:
            missing_indicators.append(ind)

    cal_type_col = _pick_first_col(w, ["calibration_type", "text_type"])  # normalized, but keep safe
    lang_col = _pick_first_col(w, ["language"])
    outlet_col = _pick_first_col(w, ["outlet", "source", "source_name", "outlet_name"])
    refs_col = _pick_first_col(w, ["referents_present", "ref_country", "canonical_ref_country"])

    cal_type_dist = _value_counts_table(w, cal_type_col, "calibration_type")
    lang_dist = _value_counts_table(w, lang_col, "language")
    outlet_dist = _value_counts_table(w, outlet_col, "outlet")
    refs_dist = _value_counts_table(w, refs_col, "referents_present")

    if total < 50:
        warnings.append("Calibration corpus has fewer than 50 texts. Percentiles should be treated as preliminary.")
    elif total < 100:
        warnings.append("Calibration corpus is acceptable as pilot calibration, but 100–150 texts are preferable.")
    else:
        warnings.append("Calibration corpus size is methodologically stronger.")

    present_types = set(cal_type_dist["calibration_type"].astype(str).tolist()) if not cal_type_dist.empty else set()
    for ct in CALIBRATION_TYPES_REQUIRED:
        if ct not in present_types:
            warnings.append(f"Calibration type missing: {ct}")

    if not outlet_dist.empty and float(outlet_dist.iloc[0]["share_pct"]) > 40.0:
        warnings.append(
            f"Outlet source bias in calibration corpus: {outlet_dist.iloc[0]['outlet']} has {float(outlet_dist.iloc[0]['share_pct']):.2f}%"
        )

    if not lang_dist.empty and float(lang_dist.iloc[0]["share_pct"]) > 80.0:
        warnings.append(
            f"Language imbalance in calibration corpus: {lang_dist.iloc[0]['language']} has {float(lang_dist.iloc[0]['share_pct']):.2f}%"
        )

    if "highly_emotional_text" not in present_types:
        warnings.append("No highly_emotional_text records. EMI upper anchor may be weak.")
    if "highly_metaphorical_text" not in present_types:
        warnings.append("No highly_metaphorical_text records. MTI upper anchor may be weak.")
    if "ideological_mobilization" not in present_types and "propaganda_like_text" not in present_types:
        warnings.append("No ideological_mobilization/propaganda_like_text records. IDI upper anchor may be weak.")

    if missing_indicators:
        warnings.append("Calibration corpus loaded, but indicators are missing. Run analysis first or provide indicator columns.")

    if total == 0:
        quality_status = "missing"
    elif len(missing_indicators) == len(INDICATOR_ALIASES):
        quality_status = "invalid"
    elif total < 50:
        quality_status = "preliminary"
    elif total < 100:
        quality_status = "pilot_ok"
    else:
        quality_status = "strong"

    return {
        "total_texts": total,
        "has_required_metadata": has_required_metadata,
        "missing_columns": missing_cols,
        "missing_indicator_columns": missing_indicators,
        "calibration_type_distribution": cal_type_dist,
        "language_distribution": lang_dist,
        "outlet_distribution": outlet_dist,
        "referents_distribution": refs_dist,
        "warnings": warnings,
        "quality_status": quality_status,
    }


def compute_calibration_distributions(df: pd.DataFrame, indicators: Optional[List[str]] = None) -> dict:
    if df is None or df.empty:
        return {"summary": pd.DataFrame(), "distributions": {}}

    w = _normalize_columns(df)
    inds = indicators or ["IDI", "EMI", "MTI", "EVI", "EVI_norm", "IP", "IP_abs", "IP_final", "IP_abs_final"]

    rows: List[dict] = []
    distributions: Dict[str, Dict[str, Any]] = {}

    for ind in inds:
        col = _resolve_indicator_col(w, ind)
        if col is None:
            continue
        vals = pd.to_numeric(w[col], errors="coerce").dropna()
        if vals.empty:
            continue
        q = vals.quantile([0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99])
        row = {
            "indicator": ind,
            "column": col,
            "count": int(vals.shape[0]),
            "min": float(vals.min()),
            "max": float(vals.max()),
            "mean": float(vals.mean()),
            "median": float(vals.median()),
            "std": float(vals.std(ddof=0)),
            "p10": float(q.loc[0.10]),
            "p25": float(q.loc[0.25]),
            "p50": float(q.loc[0.50]),
            "p75": float(q.loc[0.75]),
            "p90": float(q.loc[0.90]),
            "p95": float(q.loc[0.95]),
            "p99": float(q.loc[0.99]),
        }
        rows.append(row)
        distributions[ind] = {**row, "values": vals.tolist()}

    return {
        "summary": pd.DataFrame(rows),
        "distributions": distributions,
    }


def compute_percentile(value, distribution_values) -> Optional[float]:
    if value is None or pd.isna(value):
        return None
    vals = pd.to_numeric(pd.Series(distribution_values), errors="coerce").dropna()
    n = int(vals.shape[0])
    if n == 0:
        return None
    v = float(value)
    p = 100.0 * float((vals <= v).sum()) / float(n)
    return float(max(0.0, min(100.0, p)))


def get_empirical_level(percentile) -> dict:
    if percentile is None or pd.isna(percentile):
        return {"level": "unknown", "label_ru": "не определён", "explanation": "Недостаточно данных для интерпретации."}
    p = float(percentile)
    if p <= 10:
        lvl, ru = "minimal", "минимальный"
    elif p <= 20:
        lvl, ru = "very_low", "очень низкий"
    elif p <= 35:
        lvl, ru = "low", "низкий"
    elif p <= 50:
        lvl, ru = "moderately_low", "пониженный"
    elif p <= 65:
        lvl, ru = "medium", "средний"
    elif p <= 80:
        lvl, ru = "elevated", "повышенный"
    elif p <= 90:
        lvl, ru = "high", "высокий"
    elif p <= 97:
        lvl, ru = "very_high", "очень высокий"
    else:
        lvl, ru = "extreme", "экстремальный"
    expl = (
        f"Значение находится на уровне '{ru}' (percentile={p:.1f}). "
        "Интерпретация выполняется относительно эмпирической базы распределения."
    )
    return {"level": lvl, "label_ru": ru, "explanation": expl}


def _add_percentiles_by_base(results_df: pd.DataFrame, base_values: pd.Series, indicator: str, prefix: str) -> pd.DataFrame:
    col = _resolve_indicator_col(results_df, indicator)
    if col is None:
        return results_df
    out = results_df.copy()
    out_col = f"{indicator}_{prefix}_percentile"
    out[out_col] = pd.to_numeric(out[col], errors="coerce").map(lambda x: compute_percentile(x, base_values))

    lvl_col = f"{indicator}_empirical_level"
    lvl_ru_col = f"{indicator}_empirical_level_ru"
    out[lvl_col] = out[out_col].map(lambda x: get_empirical_level(x)["level"] if x is not None else "unknown")
    out[lvl_ru_col] = out[out_col].map(lambda x: get_empirical_level(x)["label_ru"] if x is not None else "не определён")
    return out


def add_calibration_percentiles(results_df: pd.DataFrame, calibration_df: pd.DataFrame) -> pd.DataFrame:
    if results_df is None or results_df.empty:
        return pd.DataFrame() if results_df is None else results_df.copy()

    out = results_df.copy()
    if calibration_df is None or calibration_df.empty:
        out["percentile_base"] = "missing_calibration"
        out["calibration_n"] = 0
        return out

    cal = _normalize_columns(calibration_df)
    calib_n = int(len(cal))

    for ind in INDICATOR_ALIASES:
        cal_col = _resolve_indicator_col(cal, ind)
        res_col = _resolve_indicator_col(out, ind)
        if cal_col is None or res_col is None:
            continue
        base_values = pd.to_numeric(cal[cal_col], errors="coerce").dropna()
        if base_values.empty:
            continue
        out = _add_percentiles_by_base(out, base_values, ind, "calibration")

    out["percentile_base"] = "calibration_corpus"
    out["calibration_n"] = calib_n
    return out


def add_internal_percentiles(results_df: pd.DataFrame) -> pd.DataFrame:
    if results_df is None or results_df.empty:
        return pd.DataFrame() if results_df is None else results_df.copy()
    out = results_df.copy()
    for ind in INDICATOR_ALIASES:
        col = _resolve_indicator_col(out, ind)
        if col is None:
            continue
        base_values = pd.to_numeric(out[col], errors="coerce").dropna()
        if base_values.empty:
            continue
        out = _add_percentiles_by_base(out, base_values, ind, "internal")

    out["percentile_base"] = "current_corpus_internal"
    out["internal_percentiles_note"] = (
        "Internal percentiles are auxiliary and should not replace calibration-based interpretation."
    )
    out["calibration_n"] = 0
    return out


def compare_against_calibration(results_df: pd.DataFrame, calibration_df: Optional[pd.DataFrame] = None) -> dict:
    warnings: List[str] = []
    cal_diag = validate_calibration_corpus(calibration_df) if calibration_df is not None else {
        "warnings": ["Calibration corpus not provided."],
        "quality_status": "missing",
        "total_texts": 0,
    }

    distributions = compute_calibration_distributions(calibration_df) if calibration_df is not None else {
        "summary": pd.DataFrame(),
        "distributions": {},
    }

    use_calibration = calibration_df is not None and not calibration_df.empty and cal_diag.get("quality_status") not in {"missing", "invalid"}
    if use_calibration:
        enriched_df = add_calibration_percentiles(results_df, calibration_df)
        mode = "calibration_percentiles"
    else:
        enriched_df = add_internal_percentiles(results_df)
        mode = "internal_percentiles"
        warnings.append("Calibration corpus missing or invalid. Internal percentiles are used as auxiliary reference.")

    warnings.extend(cal_diag.get("warnings", []) if isinstance(cal_diag, dict) else [])

    return {
        "enriched_df": enriched_df,
        "mode": mode,
        "warnings": warnings,
        "calibration_diagnostics": cal_diag,
        "distributions": distributions,
    }


def compute_percentile_diagnostics(enriched_df: pd.DataFrame) -> dict:
    if enriched_df is None or enriched_df.empty:
        return {
            "percentile_base_distribution": pd.DataFrame(),
            "indicators_with_percentiles": [],
            "indicators_missing_percentiles": list(INDICATOR_ALIASES.keys()),
            "empirical_level_distribution_by_indicator": pd.DataFrame(),
            "high_values_summary": pd.DataFrame(),
            "warnings": ["No rows in enriched dataframe."],
        }

    w = enriched_df.copy()
    base_dist = _value_counts_table(w, "percentile_base" if "percentile_base" in w.columns else None, "percentile_base")

    with_pct: List[str] = []
    missing_pct: List[str] = []
    level_rows: List[dict] = []

    for ind in INDICATOR_ALIASES:
        cal_col = f"{ind}_calibration_percentile"
        int_col = f"{ind}_internal_percentile"
        lvl_col = f"{ind}_empirical_level"

        used_col = cal_col if cal_col in w.columns else (int_col if int_col in w.columns else None)
        if used_col is None:
            missing_pct.append(ind)
            continue
        with_pct.append(ind)
        if lvl_col in w.columns:
            vc = (
                w[lvl_col]
                .fillna("unknown")
                .astype(str)
                .value_counts()
                .rename_axis("empirical_level")
                .reset_index(name="count")
            )
            vc["indicator"] = ind
            level_rows.extend(vc.to_dict(orient="records"))

    level_dist = pd.DataFrame(level_rows)

    high_rows: List[dict] = []
    for ind in with_pct:
        for col in (f"{ind}_calibration_percentile", f"{ind}_internal_percentile"):
            if col in w.columns:
                vals = pd.to_numeric(w[col], errors="coerce").dropna()
                if vals.empty:
                    continue
                high_rows.append(
                    {
                        "indicator": ind,
                        "percentile_column": col,
                        "mean_percentile": float(vals.mean()),
                        "share_ge_90_pct": float((vals >= 90).mean() * 100.0),
                        "share_ge_98_pct": float((vals >= 98).mean() * 100.0),
                    }
                )
                break

    high_df = pd.DataFrame(high_rows)

    warnings: List[str] = []
    if "percentile_base" not in w.columns:
        warnings.append("percentile_base column is missing.")
    elif w["percentile_base"].astype(str).str.contains("internal").any():
        warnings.append("internal percentiles used; treat as auxiliary.")

    if "calibration_n" in w.columns:
        try:
            cal_n_max = int(pd.to_numeric(w["calibration_n"], errors="coerce").fillna(0).max())
        except Exception:
            cal_n_max = 0
        if cal_n_max < 50 and cal_n_max > 0:
            warnings.append("calibration corpus < 50; interpretation is preliminary.")
        if cal_n_max == 0:
            warnings.append("calibration missing or not applied.")

    if "EVI_norm" in w.columns:
        bad = int((~pd.to_numeric(w["EVI_norm"], errors="coerce").fillna(0).between(-1, 1)).sum())
        if bad > 0:
            warnings.append(f"EVI_norm outside [-1, 1]: {bad} rows")
    if "EVI" in w.columns or "EVI_raw" in w.columns:
        evi_col = "EVI" if "EVI" in w.columns else "EVI_raw"
        bad = int((~pd.to_numeric(w[evi_col], errors="coerce").fillna(0).between(-10, 10)).sum())
        if bad > 0:
            warnings.append(f"EVI outside [-10, 10]: {bad} rows")

    if "IP_abs" not in w.columns and "IP_abs_i" not in w.columns and "IP_abs_final" not in w.columns:
        warnings.append("no IP_abs column in results")

    return {
        "percentile_base_distribution": base_dist,
        "indicators_with_percentiles": with_pct,
        "indicators_missing_percentiles": missing_pct,
        "empirical_level_distribution_by_indicator": level_dist,
        "high_values_summary": high_df,
        "warnings": warnings,
    }


def generate_calibration_report(diagnostics: dict, distributions: dict) -> str:
    lines = [
        "# Calibration Corpus Report",
        "",
        f"- total_texts: {int(diagnostics.get('total_texts', 0))}",
        f"- quality_status: {diagnostics.get('quality_status', 'unknown')}",
        f"- has_required_metadata: {bool(diagnostics.get('has_required_metadata', False))}",
        f"- missing_columns: {', '.join(diagnostics.get('missing_columns', []) or []) or 'none'}",
        f"- missing_indicator_columns: {', '.join(diagnostics.get('missing_indicator_columns', []) or []) or 'none'}",
        "",
        "## Methodological note",
        "Калибровочный корпус используется не для изменения формул IDI, EMI, MTI, EVI или IP, а для эмпирической интерпретации полученных значений. "
        "Поскольку IDI, EMI и MTI являются плотностными показателями и часто имеют малые абсолютные значения, их содержательная интерпретация "
        "требует сопоставления с распределением аналогичных показателей в калибровочном корпусе.",
        "",
        "## Warnings",
    ]
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")

    summary = distributions.get("summary", pd.DataFrame()) if isinstance(distributions, dict) else pd.DataFrame()
    if isinstance(summary, pd.DataFrame) and not summary.empty:
        lines.append("")
        lines.append("## Indicator distributions")
        for _, r in summary.iterrows():
            lines.append(
                f"- {r.get('indicator')}: n={int(r.get('count', 0))}, mean={float(r.get('mean', 0.0)):.6f}, "
                f"p50={float(r.get('p50', 0.0)):.6f}, p90={float(r.get('p90', 0.0)):.6f}, p99={float(r.get('p99', 0.0)):.6f}"
            )
    return "\n".join(lines)


def generate_percentile_report(percentile_diagnostics: dict) -> str:
    base_dist = percentile_diagnostics.get("percentile_base_distribution", pd.DataFrame())
    base_txt = "unknown"
    if isinstance(base_dist, pd.DataFrame) and not base_dist.empty and "percentile_base" in base_dist.columns:
        top = base_dist.iloc[0]
        base_txt = str(top.get("percentile_base", "unknown"))

    lines = [
        "# Percentile Interpretation Report",
        "",
        f"- percentile_base: {base_txt}",
        f"- indicators_with_percentiles: {', '.join(percentile_diagnostics.get('indicators_with_percentiles', []) or []) or 'none'}",
        f"- indicators_missing_percentiles: {', '.join(percentile_diagnostics.get('indicators_missing_percentiles', []) or []) or 'none'}",
        "",
        "## Methodological note",
        "Процентильная интерпретация показывает положение значения относительно выбранной эмпирической базы. "
        "Например, 89-й процентиль означает, что данный показатель выше или равен примерно 89 % значений в базе сравнения. "
        "Если используется current_corpus_internal, результаты следует рассматривать как вспомогательные, поскольку они отражают положение "
        "значения внутри текущего корпуса, а не относительно независимого калибровочного массива.",
        "",
        "## Warnings",
    ]
    warns = percentile_diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")
    return "\n".join(lines)


def export_calibration_outputs(
    calibration_df: pd.DataFrame,
    enriched_df: pd.DataFrame,
    diagnostics: dict,
    output_dir: Path,
) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    cal_diag = diagnostics.get("calibration_diagnostics", {}) if isinstance(diagnostics, dict) else {}
    distributions = diagnostics.get("distributions", {"summary": pd.DataFrame(), "distributions": {}}) if isinstance(diagnostics, dict) else {"summary": pd.DataFrame(), "distributions": {}}
    pdiag = diagnostics.get("percentile_diagnostics", {}) if isinstance(diagnostics, dict) else {}

    paths = {
        "calibration_validated_csv": output_dir / "calibration_corpus_validated.csv",
        "calibration_diag_xlsx": output_dir / "calibration_diagnostics.xlsx",
        "calibration_distributions_xlsx": output_dir / "calibration_distributions.xlsx",
        "results_with_percentiles_csv": output_dir / "results_with_percentiles.csv",
        "results_with_percentiles_xlsx": output_dir / "results_with_percentiles.xlsx",
        "percentile_diag_xlsx": output_dir / "percentile_diagnostics.xlsx",
        "calibration_report_md": output_dir / "calibration_report.md",
        "percentile_report_md": output_dir / "percentile_report.md",
    }

    cdf = _normalize_columns(calibration_df) if isinstance(calibration_df, pd.DataFrame) else pd.DataFrame()
    rdf = enriched_df.copy() if isinstance(enriched_df, pd.DataFrame) else pd.DataFrame()

    cdf.to_csv(paths["calibration_validated_csv"], index=False, encoding="utf-8")
    rdf.to_csv(paths["results_with_percentiles_csv"], index=False, encoding="utf-8")

    cdf.to_excel(paths["calibration_validated_csv"].with_suffix(".xlsx"), index=False)
    rdf.to_excel(paths["results_with_percentiles_xlsx"], index=False)

    with pd.ExcelWriter(paths["calibration_diag_xlsx"], engine="openpyxl") as wr:
        pd.DataFrame(
            [
                ["total_texts", cal_diag.get("total_texts", 0)],
                ["quality_status", cal_diag.get("quality_status", "unknown")],
                ["has_required_metadata", cal_diag.get("has_required_metadata", False)],
                ["missing_columns", ", ".join(cal_diag.get("missing_columns", []) or [])],
                ["missing_indicator_columns", ", ".join(cal_diag.get("missing_indicator_columns", []) or [])],
            ],
            columns=["metric", "value"],
        ).to_excel(wr, index=False, sheet_name="summary")
        pd.DataFrame({"warning": cal_diag.get("warnings", []) or []}).to_excel(wr, index=False, sheet_name="warnings")
        ctype_df = cal_diag.get("calibration_type_distribution", pd.DataFrame())
        lang_df = cal_diag.get("language_distribution", pd.DataFrame())
        outlet_df = cal_diag.get("outlet_distribution", pd.DataFrame())
        refs_df = cal_diag.get("referents_distribution", pd.DataFrame())
        (ctype_df if isinstance(ctype_df, pd.DataFrame) else pd.DataFrame()).to_excel(wr, index=False, sheet_name="calibration_types")
        (lang_df if isinstance(lang_df, pd.DataFrame) else pd.DataFrame()).to_excel(wr, index=False, sheet_name="languages")
        (outlet_df if isinstance(outlet_df, pd.DataFrame) else pd.DataFrame()).to_excel(wr, index=False, sheet_name="outlets")
        (refs_df if isinstance(refs_df, pd.DataFrame) else pd.DataFrame()).to_excel(wr, index=False, sheet_name="referents")

    with pd.ExcelWriter(paths["calibration_distributions_xlsx"], engine="openpyxl") as wr:
        summary_df = distributions.get("summary", pd.DataFrame()) if isinstance(distributions, dict) else pd.DataFrame()
        summary_df.to_excel(wr, index=False, sheet_name="summary")
        dmap = distributions.get("distributions", {}) if isinstance(distributions, dict) else {}
        for ind, item in dmap.items():
            vals = item.get("values", []) if isinstance(item, dict) else []
            pd.DataFrame({"value": vals}).to_excel(wr, index=False, sheet_name=f"{ind}_values"[:31])

    with pd.ExcelWriter(paths["percentile_diag_xlsx"], engine="openpyxl") as wr:
        base_df = pdiag.get("percentile_base_distribution", pd.DataFrame())
        (base_df if isinstance(base_df, pd.DataFrame) else pd.DataFrame()).to_excel(wr, index=False, sheet_name="base_distribution")
        pd.DataFrame(
            {
                "indicators_with_percentiles": pdiag.get("indicators_with_percentiles", []) or [],
            }
        ).to_excel(wr, index=False, sheet_name="indicators_with")
        pd.DataFrame(
            {
                "indicators_missing_percentiles": pdiag.get("indicators_missing_percentiles", []) or [],
            }
        ).to_excel(wr, index=False, sheet_name="indicators_missing")
        level_df = pdiag.get("empirical_level_distribution_by_indicator", pd.DataFrame())
        high_df = pdiag.get("high_values_summary", pd.DataFrame())
        (level_df if isinstance(level_df, pd.DataFrame) else pd.DataFrame()).to_excel(
            wr, index=False, sheet_name="empirical_levels"
        )
        (high_df if isinstance(high_df, pd.DataFrame) else pd.DataFrame()).to_excel(
            wr, index=False, sheet_name="high_values"
        )
        pd.DataFrame({"warning": pdiag.get("warnings", []) or []}).to_excel(wr, index=False, sheet_name="warnings")

    paths["calibration_report_md"].write_text(generate_calibration_report(cal_diag, distributions), encoding="utf-8")
    paths["percentile_report_md"].write_text(generate_percentile_report(pdiag), encoding="utf-8")

    return paths
