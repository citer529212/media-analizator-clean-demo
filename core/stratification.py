from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd


CANONICAL_COLS = {
    "media_country": ["media_country", "country_media_system", "source_country", "country_context"],
    "source": ["source", "source_name", "outlet", "outlet_name"],
    "ref_country": ["ref_country", "canonical_ref_country", "primary_referent", "referent"],
    "year": ["year"],
    "domain": ["domain", "topic", "thematic_domain"],
    "publication_date": ["publication_date", "date", "published_at"],
}


@dataclass
class StratificationResult:
    sampled_df: pd.DataFrame
    actual_stratify_by: List[str]
    missing_columns: List[str]
    warnings: List[str]


def _pick_col(df: pd.DataFrame, aliases: List[str]) -> Optional[str]:
    cols = {c.casefold(): c for c in df.columns}
    for a in aliases:
        if a.casefold() in cols:
            return cols[a.casefold()]
    return None


def _ensure_year(df: pd.DataFrame) -> Tuple[pd.DataFrame, bool]:
    out = df.copy()
    if "year" in out.columns:
        return out, False
    pub_col = _pick_col(out, CANONICAL_COLS["publication_date"])
    if pub_col is None:
        return out, False
    y = pd.to_datetime(out[pub_col], errors="coerce").dt.year
    out["year"] = y
    return out, True


def _resolve_stratify_columns(df: pd.DataFrame, requested: List[str]) -> Tuple[pd.DataFrame, Dict[str, str], List[str], List[str]]:
    w = df.copy()
    added_year = False
    mapping: Dict[str, str] = {}
    missing: List[str] = []
    warnings: List[str] = []

    if "year" in requested and "year" not in w.columns:
        w, added_year = _ensure_year(w)
        if added_year:
            warnings.append("year extracted from publication_date")

    for key in requested:
        aliases = CANONICAL_COLS.get(key, [key])
        col = _pick_col(w, aliases)
        if col is None:
            missing.append(key)
            warnings.append(f"missing stratification field: {key}")
            continue
        mapping[key] = col
        if col != key:
            warnings.append(f"using column '{col}' as '{key}'")
        if key != col:
            w[key] = w[col]

    return w, mapping, missing, warnings


def _cell_id(row: pd.Series, cols: List[str]) -> str:
    return " | ".join(f"{c}={row.get(c, 'Unknown')}" for c in cols)


def create_full_corpus_view(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["corpus_mode"] = "full_corpus"
    out["sample_included"] = True
    out["sampling_reason"] = "full corpus includes all rows"
    return out


def create_stratified_sample(
    df: pd.DataFrame,
    stratify_by: Optional[List[str]] = None,
    cap_per_cell: int = 50,
    min_per_cell: int = 1,
    random_state: int = 42,
    preserve_small_cells: bool = True,
) -> StratificationResult:
    if stratify_by is None:
        stratify_by = ["media_country", "source", "ref_country", "year", "domain"]

    if df is None or df.empty:
        empty = pd.DataFrame(columns=list(df.columns) if isinstance(df, pd.DataFrame) else [])
        return StratificationResult(empty, [], list(stratify_by), ["input dataframe is empty"])

    w, mapping, missing, warnings = _resolve_stratify_columns(df, stratify_by)
    actual = [k for k in stratify_by if k in mapping]
    if not actual:
        out = w.copy()
        out["corpus_mode"] = "stratified"
        out["sample_included"] = True
        out["sampling_reason"] = "fallback: no stratification columns available"
        out["sampling_cell_id"] = "all_rows"
        out["sampling_cell_size_original"] = len(out)
        out["sampling_cell_size_selected"] = len(out)
        warnings.append("fallback to all rows because no stratification columns were available")
        return StratificationResult(out, actual, missing, warnings)

    groups = w.groupby(actual, dropna=False, sort=False)
    chunks: List[pd.DataFrame] = []
    for _, g in groups:
        g2 = g.copy()
        orig_n = len(g2)
        if orig_n <= cap_per_cell:
            sel = g2.copy()
            reason = "cell <= cap_per_cell"
        else:
            sel = g2.sample(n=cap_per_cell, random_state=random_state)
            reason = f"capped to {cap_per_cell}"

        if orig_n < min_per_cell and not preserve_small_cells:
            sel = sel.iloc[0:0].copy()
            reason = f"dropped small cell (<{min_per_cell})"

        if sel.empty:
            continue
        sel["sampling_cell_id"] = sel.apply(lambda r: _cell_id(r, actual), axis=1)
        sel["sampling_cell_size_original"] = orig_n
        sel["sampling_cell_size_selected"] = len(sel)
        sel["sampling_reason"] = reason
        chunks.append(sel)

    out = pd.concat(chunks, ignore_index=True) if chunks else w.iloc[0:0].copy()
    out["corpus_mode"] = "stratified"
    out["sample_included"] = True
    return StratificationResult(out, actual, missing, warnings)


def create_2026_expanded_slice(df: pd.DataFrame, year: int = 2026) -> StratificationResult:
    if df is None or df.empty:
        return StratificationResult(pd.DataFrame(), [], ["year"], ["input dataframe is empty"])
    w, _, _, warnings = _resolve_stratify_columns(df, ["year"])
    if "year" not in w.columns:
        warnings.append("year is unavailable; cannot build expanded slice")
        return StratificationResult(w.iloc[0:0].copy(), [], ["year"], warnings)
    y = pd.to_numeric(w["year"], errors="coerce")
    out = w[y == int(year)].copy()
    if out.empty:
        warnings.append(f"no rows found for year={year}")
    out["corpus_mode"] = "expanded_2026_slice"
    out["sample_included"] = True
    out["sampling_reason"] = f"year == {year}"
    return StratificationResult(out, ["year"], [], warnings)


def compute_source_weights(df: pd.DataFrame, method: str = "inverse_source_share") -> pd.DataFrame:
    out = df.copy()
    src_col = _pick_col(out, CANONICAL_COLS["source"]) or "source"
    if src_col not in out.columns:
        out["source_share"] = 1.0
        out["source_weight"] = 1.0
        out["source_weight_method"] = "none"
        return out
    shares = out[src_col].fillna("Unknown").astype(str).value_counts(normalize=True)
    out["source_share"] = out[src_col].fillna("Unknown").astype(str).map(shares).fillna(0.0)

    if method == "none":
        out["source_weight"] = 1.0
    elif method == "sqrt_inverse_source_share":
        out["source_weight"] = (1.0 / out["source_share"].clip(lower=1e-9)).pow(0.5)
    else:
        out["source_weight"] = 1.0 / out["source_share"].clip(lower=1e-9)
    out["source_weight_method"] = method
    return out


def _distribution(df: pd.DataFrame, col: str, name: str) -> pd.DataFrame:
    if col not in df.columns or df.empty:
        return pd.DataFrame(columns=[name, "count", "share_pct"])
    d = (
        df[col]
        .fillna("Unknown")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis(name)
        .reset_index(name="count")
    )
    d["share_pct"] = (d["count"] / max(len(df), 1) * 100.0).round(2)
    return d


def compute_sample_diagnostics(original_df: pd.DataFrame, sampled_df: pd.DataFrame, mode: str) -> Dict[str, object]:
    original_total = int(len(original_df))
    sampled_total = int(len(sampled_df))
    retention_rate = float((sampled_total / max(original_total, 1)) * 100.0)

    src_col = _pick_col(original_df, CANONICAL_COLS["source"]) or "source"
    media_col = _pick_col(original_df, CANONICAL_COLS["media_country"]) or "media_country"
    ref_col = _pick_col(original_df, CANONICAL_COLS["ref_country"]) or "ref_country"
    year_col = "year" if "year" in original_df.columns else None
    domain_col = _pick_col(original_df, CANONICAL_COLS["domain"]) or "domain"

    warnings: List[str] = []
    missing_fields: List[str] = []
    for need, col in [("source", src_col), ("media_country", media_col), ("ref_country", ref_col), ("domain", domain_col)]:
        if col not in original_df.columns:
            missing_fields.append(need)
            warnings.append(f"missing field: {need}")

    if year_col is None:
        tmp, added = _ensure_year(original_df)
        if added:
            original_df = tmp
            year_col = "year"
        else:
            missing_fields.append("year")
            warnings.append("missing field: year")
    if year_col and "year" not in sampled_df.columns:
        tmp2, added2 = _ensure_year(sampled_df)
        if added2:
            sampled_df = tmp2

    src_before = _distribution(original_df, src_col, "source") if src_col in original_df.columns else pd.DataFrame()
    src_after = _distribution(sampled_df, src_col, "source") if src_col in sampled_df.columns else pd.DataFrame()
    media_before = _distribution(original_df, media_col, "media_country") if media_col in original_df.columns else pd.DataFrame()
    media_after = _distribution(sampled_df, media_col, "media_country") if media_col in sampled_df.columns else pd.DataFrame()
    ref_before = _distribution(original_df, ref_col, "ref_country") if ref_col in original_df.columns else pd.DataFrame()
    ref_after = _distribution(sampled_df, ref_col, "ref_country") if ref_col in sampled_df.columns else pd.DataFrame()
    year_before = _distribution(original_df, "year", "year") if "year" in original_df.columns else pd.DataFrame()
    year_after = _distribution(sampled_df, "year", "year") if "year" in sampled_df.columns else pd.DataFrame()
    dom_before = _distribution(original_df, domain_col, "domain") if domain_col in original_df.columns else pd.DataFrame()
    dom_after = _distribution(sampled_df, domain_col, "domain") if domain_col in sampled_df.columns else pd.DataFrame()

    if sampled_total < 100:
        warnings.append("sampled_total < 100; sample may be too small for robust comparison")
    if not src_after.empty and float(src_after["share_pct"].max()) > 40.0:
        top_src = str(src_after.iloc[0]["source"])
        warnings.append(f"after sampling, source {top_src} still > 40% (source bias may remain)")

    if not media_after.empty and len(media_after) >= 2:
        if float(media_after["share_pct"].min()) < 5.0:
            warnings.append("one media_country is nearly absent in sampled corpus")

    if not ref_after.empty:
        needed_refs = {"USA", "China", "Russia"}
        present = set(ref_after["ref_country"].astype(str))
        miss = sorted(list(needed_refs - present))
        if miss:
            warnings.append(f"missing referents in sample: {', '.join(miss)}")
        for ref in ["USA", "China", "Russia"]:
            m = ref_after[ref_after["ref_country"].astype(str) == ref]
            if not m.empty and int(m["count"].iloc[0]) < 20:
                warnings.append(f"referent {ref} has low sample size ({int(m['count'].iloc[0])})")

    if src_after[src_after["source"].astype(str) == "Astro Awani"].empty and src_before[src_before["source"].astype(str) == "Astro Awani"].shape[0] > 0:
        warnings.append("Astro Awani exists in original corpus but absent in sampled corpus")
    edge_row = src_after[src_after["source"].astype(str) == "The Edge Malaysia"]
    if not edge_row.empty and float(edge_row["share_pct"].iloc[0]) < 1.0:
        warnings.append("The Edge Malaysia remains a small business source (<1%)")

    return {
        "mode": mode,
        "original_total": original_total,
        "sampled_total": sampled_total,
        "retention_rate": round(retention_rate, 2),
        "source_distribution_before": src_before,
        "source_distribution_after": src_after,
        "media_country_distribution_before": media_before,
        "media_country_distribution_after": media_after,
        "ref_country_distribution_before": ref_before,
        "ref_country_distribution_after": ref_after,
        "year_distribution_before": year_before,
        "year_distribution_after": year_after,
        "domain_distribution_before": dom_before,
        "domain_distribution_after": dom_after,
        "largest_source_before": str(src_before.iloc[0]["source"]) if not src_before.empty else "Unknown",
        "largest_source_after": str(src_after.iloc[0]["source"]) if not src_after.empty else "Unknown",
        "missing_fields": missing_fields,
        "warnings": warnings,
    }


def generate_stratification_report(diagnostics: Dict[str, object]) -> str:
    mode = str(diagnostics.get("mode", "unknown"))
    lines = [
        "# Stratification Report",
        "",
        f"- Mode: {mode}",
        f"- Original total: {int(diagnostics.get('original_total', 0))}",
        f"- Sampled total: {int(diagnostics.get('sampled_total', 0))}",
        f"- Retention rate: {float(diagnostics.get('retention_rate', 0.0)):.2f}%",
        f"- Largest source before: {diagnostics.get('largest_source_before', 'Unknown')}",
        f"- Largest source after: {diagnostics.get('largest_source_after', 'Unknown')}",
        "",
        "## Missing fields",
    ]
    missing = diagnostics.get("missing_fields", []) or []
    if missing:
        lines.extend([f"- {m}" for m in missing])
    else:
        lines.append("- none")
    lines.extend(
        [
            "",
            "## Warnings",
        ]
    )
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")
    lines.extend(
        [
            "",
            "Полный корпус используется для общей карты медиарепрезентаций и проверки устойчивости результатов. "
            "Стратифицированный аналитический корпус используется для основных сопоставительных выводов, поскольку он "
            "снижает риск смешения source bias с дискурсивными характеристиками образа государства. "
            "Расширенный срез 2026 года используется отдельно, поскольку часть источников представлена преимущественно "
            "или исключительно в последнем периоде.",
        ]
    )
    return "\n".join(lines)


def export_stratification_outputs(
    original_df: pd.DataFrame,
    sampled_df: pd.DataFrame,
    diagnostics: Dict[str, object],
    output_dir: Path,
) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    full_view = create_full_corpus_view(original_df)
    exp_2026 = create_2026_expanded_slice(original_df, year=2026).sampled_df

    paths = {
        "stratified_csv": output_dir / "stratified_corpus.csv",
        "stratified_xlsx": output_dir / "stratified_corpus.xlsx",
        "full_csv": output_dir / "full_corpus_view.csv",
        "expanded_2026_csv": output_dir / "expanded_2026_slice.csv",
        "diag_xlsx": output_dir / "stratification_diagnostics.xlsx",
        "report_md": output_dir / "stratification_report.md",
        "source_before_after_csv": output_dir / "source_distribution_before_after.csv",
        "media_before_after_csv": output_dir / "media_country_distribution_before_after.csv",
        "ref_before_after_csv": output_dir / "ref_distribution_before_after.csv",
    }

    sampled_df.to_csv(paths["stratified_csv"], index=False, encoding="utf-8")
    sampled_df.to_excel(paths["stratified_xlsx"], index=False)
    full_view.to_csv(paths["full_csv"], index=False, encoding="utf-8")
    exp_2026.to_csv(paths["expanded_2026_csv"], index=False, encoding="utf-8")
    paths["report_md"].write_text(generate_stratification_report(diagnostics), encoding="utf-8")

    src_before = diagnostics.get("source_distribution_before", pd.DataFrame())
    src_after = diagnostics.get("source_distribution_after", pd.DataFrame())
    media_before = diagnostics.get("media_country_distribution_before", pd.DataFrame())
    media_after = diagnostics.get("media_country_distribution_after", pd.DataFrame())
    ref_before = diagnostics.get("ref_country_distribution_before", pd.DataFrame())
    ref_after = diagnostics.get("ref_country_distribution_after", pd.DataFrame())

    source_cmp = src_before.merge(src_after, on="source", how="outer", suffixes=("_before", "_after")).fillna(0)
    media_cmp = media_before.merge(media_after, on="media_country", how="outer", suffixes=("_before", "_after")).fillna(0)
    ref_cmp = ref_before.merge(ref_after, on="ref_country", how="outer", suffixes=("_before", "_after")).fillna(0)

    source_cmp.to_csv(paths["source_before_after_csv"], index=False, encoding="utf-8")
    media_cmp.to_csv(paths["media_before_after_csv"], index=False, encoding="utf-8")
    ref_cmp.to_csv(paths["ref_before_after_csv"], index=False, encoding="utf-8")

    with pd.ExcelWriter(paths["diag_xlsx"], engine="openpyxl") as wr:
        pd.DataFrame(
            [
                {"metric": "mode", "value": diagnostics.get("mode", "")},
                {"metric": "original_total", "value": diagnostics.get("original_total", 0)},
                {"metric": "sampled_total", "value": diagnostics.get("sampled_total", 0)},
                {"metric": "retention_rate", "value": diagnostics.get("retention_rate", 0.0)},
                {"metric": "largest_source_before", "value": diagnostics.get("largest_source_before", "")},
                {"metric": "largest_source_after", "value": diagnostics.get("largest_source_after", "")},
            ]
        ).to_excel(wr, sheet_name="summary", index=False)
        src_before.to_excel(wr, sheet_name="source_before", index=False)
        src_after.to_excel(wr, sheet_name="source_after", index=False)
        media_before.to_excel(wr, sheet_name="media_before", index=False)
        media_after.to_excel(wr, sheet_name="media_after", index=False)
        ref_before.to_excel(wr, sheet_name="ref_before", index=False)
        ref_after.to_excel(wr, sheet_name="ref_after", index=False)
        (diagnostics.get("year_distribution_before", pd.DataFrame())).to_excel(wr, sheet_name="year_before", index=False)
        (diagnostics.get("year_distribution_after", pd.DataFrame())).to_excel(wr, sheet_name="year_after", index=False)
        (diagnostics.get("domain_distribution_before", pd.DataFrame())).to_excel(wr, sheet_name="domain_before", index=False)
        (diagnostics.get("domain_distribution_after", pd.DataFrame())).to_excel(wr, sheet_name="domain_after", index=False)
        pd.DataFrame({"warning": diagnostics.get("warnings", [])}).to_excel(wr, sheet_name="warnings", index=False)

    return paths

