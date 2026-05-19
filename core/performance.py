from __future__ import annotations

import json
import math
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Generator, Iterable, List, Optional

import pandas as pd

try:
    import streamlit as st  # type: ignore
except Exception:
    st = None


HEAVY_COLUMN_HINTS = {
    "text_raw",
    "raw_text",
    "text",
    "text_clean",
    "article_text",
    "content",
    "body",
    "formula_trace_json",
    "context_detail_json",
    "highlighted_text_html",
    "removed_elements",
    "agency_evidence",
    "salience_evidence",
    "inputs_json",
    "marker_trace_json",
}

DISPLAY_HEAVY_COLUMNS = {
    "formula_trace_json",
    "context_detail_json",
    "highlighted_text_html",
    "text_raw",
    "raw_text",
    "article_text",
    "content",
    "body",
}


def cache_data_safe(**cache_kwargs):
    """Safe wrapper around st.cache_data; no-op decorator outside Streamlit runtime."""

    def _decorator(func):
        if st is not None and hasattr(st, "cache_data"):
            try:
                return st.cache_data(**cache_kwargs)(func)
            except Exception:
                return func
        return func

    return _decorator


def cache_resource_safe(**cache_kwargs):
    """Safe wrapper around st.cache_resource; no-op decorator outside Streamlit runtime."""

    def _decorator(func):
        if st is not None and hasattr(st, "cache_resource"):
            try:
                return st.cache_resource(**cache_kwargs)(func)
            except Exception:
                return func
        return func

    return _decorator


def _is_text_like_col(col: str) -> bool:
    c = str(col).casefold()
    return any(x in c for x in ["text", "content", "body", "title", "summary", "context", "lead", "headline"])


def _is_json_like_col(col: str) -> bool:
    c = str(col).casefold()
    return any(x in c for x in ["json", "trace", "evidence", "warnings", "removed_elements", "inputs"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def estimate_dataframe_memory(df) -> dict:
    if not isinstance(df, pd.DataFrame):
        return {
            "rows": 0,
            "columns": 0,
            "memory_bytes": 0,
            "memory_mb": 0.0,
            "memory_by_column": pd.DataFrame(columns=["column", "memory_bytes", "memory_mb"]),
            "top_heavy_columns": pd.DataFrame(columns=["column", "memory_bytes", "memory_mb", "share_pct"]),
            "text_like_columns": [],
            "json_like_columns": [],
            "warnings": ["Input is not a pandas DataFrame."],
        }

    rows, cols = int(df.shape[0]), int(df.shape[1])
    mem_by_col = df.memory_usage(deep=True)
    if "Index" in mem_by_col.index:
        mem_by_col = mem_by_col.drop("Index")

    total_bytes = int(mem_by_col.sum()) if not mem_by_col.empty else int(df.memory_usage(deep=True).sum())
    total_mb = float(total_bytes / (1024.0 * 1024.0))

    mbc = (
        mem_by_col.rename_axis("column")
        .reset_index(name="memory_bytes")
        .assign(memory_mb=lambda x: x["memory_bytes"] / (1024.0 * 1024.0))
    )
    if not mbc.empty:
        mbc = mbc.sort_values("memory_bytes", ascending=False).reset_index(drop=True)

    if total_bytes > 0 and not mbc.empty:
        mbc["share_pct"] = (mbc["memory_bytes"] / float(total_bytes) * 100.0).round(3)
    else:
        mbc["share_pct"] = 0.0

    top_heavy = mbc.head(20).copy()
    text_like_cols = [c for c in df.columns if _is_text_like_col(c) or str(c) in HEAVY_COLUMN_HINTS]
    json_like_cols = [c for c in df.columns if _is_json_like_col(c)]

    warnings: List[str] = []
    if total_mb > 100:
        warnings.append("DataFrame memory exceeds 100 MB; interactive operations may slow down.")
    if total_mb > 500:
        warnings.append("High memory usage (>500 MB). Prefer compact mode and chunked exports.")

    if not mbc.empty:
        very_heavy = mbc[mbc["memory_mb"] > 100]
        for _, row in very_heavy.iterrows():
            warnings.append(f"Column '{row['column']}' exceeds 100 MB ({row['memory_mb']:.2f} MB).")

    obj_cols = int(sum(str(dt) == "object" for dt in df.dtypes))
    if cols > 0 and obj_cols / float(cols) > 0.5:
        warnings.append("Many object columns detected; dtype optimization may reduce memory usage.")

    for c in ["formula_trace_json", "context_detail_json"]:
        if c in df.columns and not mbc.empty:
            row = mbc[mbc["column"] == c]
            if not row.empty and float(row.iloc[0]["memory_mb"]) > 25:
                warnings.append(f"{c} is heavy; use export files instead of full interactive rendering.")

    return {
        "rows": rows,
        "columns": cols,
        "memory_bytes": total_bytes,
        "memory_mb": round(total_mb, 4),
        "memory_by_column": mbc,
        "top_heavy_columns": top_heavy,
        "text_like_columns": text_like_cols,
        "json_like_columns": json_like_cols,
        "warnings": warnings,
    }


def suggest_memory_optimizations(df) -> List[dict]:
    est = estimate_dataframe_memory(df)
    suggestions: List[dict] = []

    suggestions.append(
        {
            "priority": "high",
            "recommendation": "Use compact mode for interactive work on large corpora.",
            "reason": "Compact mode limits rows/columns and avoids heavy JSON rendering.",
        }
    )

    if est.get("memory_mb", 0.0) > 100:
        suggestions.append(
            {
                "priority": "high",
                "recommendation": "Preview top N rows only and avoid rendering full dataframe.",
                "reason": f"Estimated memory is {est.get('memory_mb', 0.0):.2f} MB.",
            }
        )

    heavy_cols = est.get("top_heavy_columns", pd.DataFrame())
    if isinstance(heavy_cols, pd.DataFrame) and not heavy_cols.empty:
        heavy_names = [str(x) for x in heavy_cols.head(5)["column"].tolist()]
        suggestions.append(
            {
                "priority": "medium",
                "recommendation": "Export heavy columns separately and keep display dataframe lightweight.",
                "reason": "Heavy columns detected: " + ", ".join(heavy_names),
            }
        )

    if any(c in getattr(df, "columns", []) for c in ["formula_trace_json", "context_detail_json"]):
        suggestions.append(
            {
                "priority": "high",
                "recommendation": "Avoid interactive rendering of formula/context JSON columns.",
                "reason": "These columns can dominate memory and slow Streamlit reruns.",
            }
        )

    suggestions.append(
        {
            "priority": "medium",
            "recommendation": "Convert low-cardinality object columns to category in analytical copies.",
            "reason": "Category dtype usually reduces memory for repeated labels.",
        }
    )

    if any(c in getattr(df, "columns", []) for c in ["raw_text", "text_raw"]):
        suggestions.append(
            {
                "priority": "medium",
                "recommendation": "Drop raw text columns from interactive dataframe after export.",
                "reason": "Raw text duplicates cleaned text and increases memory footprint.",
            }
        )

    suggestions.append(
        {
            "priority": "medium",
            "recommendation": "Use chunked CSV export for very large dataframes.",
            "reason": "Chunked writes are more stable than one-shot exports on large corpora.",
        }
    )

    return suggestions


def optimize_dataframe_for_display(df, max_rows: int = 100, max_cols: int = 30, drop_heavy: bool = True) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        return pd.DataFrame()

    out = df.copy()

    if drop_heavy and not out.empty:
        keep = [c for c in out.columns if c not in DISPLAY_HEAVY_COLUMNS]
        if keep:
            out = out[keep]

    if max_cols and out.shape[1] > int(max_cols):
        out = out.iloc[:, : int(max_cols)].copy()

    if max_rows and len(out) > int(max_rows):
        out = out.head(int(max_rows)).copy()

    return out


def _maybe_bool_series(s: pd.Series) -> Optional[pd.Series]:
    if str(s.dtype) == "bool":
        return s
    if str(s.dtype) != "object":
        return None
    vals = s.dropna().astype(str).str.strip().str.casefold()
    if vals.empty:
        return None
    allowed = {"true", "false", "1", "0", "yes", "no"}
    uniq = set(vals.unique().tolist())
    if not uniq.issubset(allowed):
        return None

    mapper = {
        "true": True,
        "1": True,
        "yes": True,
        "false": False,
        "0": False,
        "no": False,
    }
    return s.astype(str).str.strip().str.casefold().map(mapper)


def optimize_dataframe_dtypes(df, categorical_threshold: float = 0.1) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        return pd.DataFrame()

    out = df.copy()
    n = max(len(out), 1)

    for c in out.columns:
        s = out[c]

        # Preserve clearly text-heavy columns from aggressive conversion
        if _is_text_like_col(c) or str(c) in HEAVY_COLUMN_HINTS:
            continue

        bool_s = _maybe_bool_series(s)
        if bool_s is not None:
            out[c] = bool_s.astype("boolean")
            continue

        if pd.api.types.is_integer_dtype(s):
            try:
                out[c] = pd.to_numeric(s, downcast="integer")
            except Exception:
                out[c] = s
            continue

        if pd.api.types.is_float_dtype(s):
            try:
                out[c] = pd.to_numeric(s, downcast="float")
            except Exception:
                out[c] = s
            continue

        if str(s.dtype) == "object":
            nunique = int(s.nunique(dropna=True))
            if nunique <= max(1, int(categorical_threshold * n)):
                try:
                    out[c] = s.astype("category")
                except Exception:
                    pass

    return out


def chunk_dataframe(df: pd.DataFrame, chunk_size: int = 1000) -> Generator[pd.DataFrame, None, None]:
    if not isinstance(df, pd.DataFrame) or df.empty:
        return
    size = max(1, int(chunk_size))
    for start in range(0, len(df), size):
        yield df.iloc[start : start + size].copy()


def _call_progress(progress_callback: Optional[Callable], **kwargs) -> None:
    if progress_callback is None:
        return
    try:
        progress_callback(**kwargs)
    except TypeError:
        try:
            progress_callback(kwargs)
        except Exception:
            return
    except Exception:
        return


def process_dataframe_in_chunks(
    df: pd.DataFrame,
    func: Callable[[pd.DataFrame], Any],
    chunk_size: int = 1000,
    progress_callback: Optional[Callable] = None,
    combine: str = "concat",
):
    if not isinstance(df, pd.DataFrame):
        if combine == "list":
            return []
        if combine == "none":
            return None
        return pd.DataFrame()

    results: List[Any] = []
    total = int(len(df))
    processed = 0

    for idx, ch in enumerate(chunk_dataframe(df, chunk_size=max(1, int(chunk_size)))):
        out = None
        try:
            out = func(ch)
        except Exception as exc:
            out = {"warning": str(exc), "chunk_index": idx, "chunk_rows": int(len(ch))}
        results.append(out)

        processed += int(len(ch))
        _call_progress(progress_callback, chunk_index=idx, processed=processed, total=total)

    mode = str(combine or "concat").casefold()
    if mode == "list":
        return results
    if mode == "none":
        return None

    # default concat
    dfs: List[pd.DataFrame] = []
    for r in results:
        if isinstance(r, pd.DataFrame):
            dfs.append(r)
    if not dfs:
        return pd.DataFrame()
    return pd.concat(dfs, ignore_index=True)


def safe_export_large_dataframe(df: pd.DataFrame, path, file_format: str = "csv", chunk_size: int = 5000) -> dict:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not isinstance(df, pd.DataFrame):
        return {
            "status": "failed",
            "path": str(out_path),
            "rows_exported": 0,
            "file_format": str(file_format),
            "warnings": ["Input is not a DataFrame."],
        }

    fmt = str(file_format or "csv").casefold()
    warnings: List[str] = []

    if fmt == "csv":
        first = True
        for ch in chunk_dataframe(df, chunk_size=max(1, int(chunk_size))):
            ch.to_csv(out_path, index=False, mode="w" if first else "a", header=first)
            first = False
        return {
            "status": "ok",
            "path": str(out_path),
            "rows_exported": int(len(df)),
            "file_format": "csv",
            "warnings": warnings,
        }

    if fmt == "xlsx":
        try:
            max_excel_rows = 1_048_000
            if len(df) <= max_excel_rows:
                df.to_excel(out_path, index=False)
            else:
                warnings.append("DataFrame exceeds one Excel sheet limit; split into multiple sheets.")
                with pd.ExcelWriter(out_path) as xw:
                    sheet_n = 1
                    for ch in chunk_dataframe(df, chunk_size=min(max_excel_rows, max(10000, int(chunk_size)))):
                        ch.to_excel(xw, index=False, sheet_name=f"sheet_{sheet_n}")
                        sheet_n += 1
            return {
                "status": "ok",
                "path": str(out_path),
                "rows_exported": int(len(df)),
                "file_format": "xlsx",
                "warnings": warnings,
            }
        except Exception as exc:
            fallback = out_path.with_suffix(".csv")
            try:
                first = True
                for ch in chunk_dataframe(df, chunk_size=max(1, int(chunk_size))):
                    ch.to_csv(fallback, index=False, mode="w" if first else "a", header=first)
                    first = False
                warnings.append(f"XLSX export failed ({exc}); exported CSV fallback.")
                return {
                    "status": "fallback_csv",
                    "path": str(fallback),
                    "rows_exported": int(len(df)),
                    "file_format": "csv",
                    "warnings": warnings,
                }
            except Exception as exc2:
                return {
                    "status": "failed",
                    "path": str(out_path),
                    "rows_exported": 0,
                    "file_format": "xlsx",
                    "warnings": [f"XLSX export failed: {exc}", f"CSV fallback failed: {exc2}"],
                }

    return {
        "status": "failed",
        "path": str(out_path),
        "rows_exported": 0,
        "file_format": str(file_format),
        "warnings": [f"Unsupported format: {file_format}"],
    }


def get_progress_stages() -> list[dict]:
    return [
        {"stage_id": "init", "start": 0, "end": 5, "label": "initialization"},
        {"stage_id": "corpus_loading", "start": 5, "end": 10, "label": "corpus loading"},
        {"stage_id": "cleaning", "start": 10, "end": 15, "label": "cleaning"},
        {"stage_id": "sentence_context_preparation", "start": 15, "end": 25, "label": "sentence/context preparation"},
        {"stage_id": "reference_detection", "start": 25, "end": 35, "label": "reference detection"},
        {"stage_id": "context_extraction_canonical_mapping", "start": 35, "end": 45, "label": "context extraction / canonical mapping"},
        {"stage_id": "salience_detection", "start": 45, "end": 52, "label": "salience detection"},
        {"stage_id": "agency_metadata_enrichment", "start": 52, "end": 60, "label": "agency origin / metadata enrichment"},
        {"stage_id": "idi", "start": 60, "end": 68, "label": "IDI"},
        {"stage_id": "emi", "start": 68, "end": 76, "label": "EMI"},
        {"stage_id": "mti", "start": 76, "end": 84, "label": "MTI"},
        {"stage_id": "evi", "start": 84, "end": 90, "label": "EVI"},
        {"stage_id": "ip", "start": 90, "end": 94, "label": "IP"},
        {"stage_id": "calibration_percentiles", "start": 94, "end": 97, "label": "calibration percentiles"},
        {"stage_id": "final_aggregation_export", "start": 97, "end": 99, "label": "final aggregation/export"},
        {"stage_id": "done", "start": 99, "end": 100, "label": "done"},
    ]


def create_progress_tracker(total_steps: Optional[int] = None) -> dict:
    now = time.time()
    return {
        "current_stage": "init",
        "percent": 0,
        "message": "initialization",
        "processed": 0,
        "total": int(total_steps) if total_steps is not None else None,
        "started_at": now,
        "elapsed_seconds": 0.0,
        "estimated_remaining_seconds": None,
    }


def update_progress_tracker(
    tracker: dict,
    stage_id: Optional[str] = None,
    processed: Optional[int] = None,
    total: Optional[int] = None,
    message: Optional[str] = None,
) -> dict:
    tr = dict(tracker or {})
    stages = {s["stage_id"]: s for s in get_progress_stages()}

    if stage_id and stage_id in stages:
        tr["current_stage"] = stage_id
        tr["percent"] = int(stages[stage_id]["end"])
        tr["message"] = str(message or stages[stage_id]["label"])
    elif message is not None:
        tr["message"] = str(message)

    if processed is not None:
        tr["processed"] = int(processed)
    if total is not None:
        tr["total"] = int(total)

    start_ts = float(tr.get("started_at", time.time()))
    elapsed = max(0.0, time.time() - start_ts)
    tr["elapsed_seconds"] = elapsed

    proc = tr.get("processed")
    ttl = tr.get("total")
    if isinstance(proc, int) and isinstance(ttl, int) and ttl > 0 and proc > 0:
        speed = proc / max(elapsed, 1e-6)
        remaining = max(ttl - proc, 0)
        tr["estimated_remaining_seconds"] = float(remaining / speed) if speed > 0 else None
    else:
        tr["estimated_remaining_seconds"] = None

    return tr


def format_progress_message(tracker) -> str:
    tr = dict(tracker or {})
    percent = int(tr.get("percent", 0))
    msg = str(tr.get("message", ""))
    processed = tr.get("processed")
    total = tr.get("total")
    elapsed = float(tr.get("elapsed_seconds", 0.0) or 0.0)
    remain = tr.get("estimated_remaining_seconds")

    parts = [f"{percent}%", msg]
    if isinstance(processed, int) and isinstance(total, int):
        parts.append(f"{processed}/{total}")
    parts.append(f"elapsed={elapsed:.1f}s")
    if isinstance(remain, (int, float)):
        parts.append(f"eta={float(remain):.1f}s")
    return " | ".join(parts)


def performance_smoke_test(df: pd.DataFrame, max_rows: int = 1000) -> dict:
    result = {
        "status": "ok",
        "sample_size": 0,
        "memory_mb": 0.0,
        "optimization_suggestions": [],
        "errors": [],
        "warnings": [],
    }

    if not isinstance(df, pd.DataFrame) or df.empty:
        result["status"] = "failed"
        result["errors"].append("Input dataframe is empty or invalid.")
        return result

    sample = df.head(max(1, int(max_rows))).copy()
    result["sample_size"] = int(len(sample))

    try:
        est = estimate_dataframe_memory(sample)
        result["memory_mb"] = est.get("memory_mb", 0.0)
        result["warnings"].extend(est.get("warnings", []))
    except Exception as exc:
        result["errors"].append(f"memory_estimate_failed: {exc}")

    try:
        _ = optimize_dataframe_for_display(sample, max_rows=min(100, len(sample)), max_cols=30, drop_heavy=True)
    except Exception as exc:
        result["errors"].append(f"display_optimization_failed: {exc}")

    try:
        _ = optimize_dataframe_dtypes(sample)
    except Exception as exc:
        result["errors"].append(f"dtype_optimization_failed: {exc}")

    try:
        chunks = list(chunk_dataframe(sample, chunk_size=max(1, min(100, len(sample)))))
        if not chunks:
            result["warnings"].append("Chunking produced no chunks.")
    except Exception as exc:
        result["errors"].append(f"chunking_failed: {exc}")

    try:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "perf_smoke_sample.csv"
            exp = safe_export_large_dataframe(sample, out, file_format="csv", chunk_size=250)
            if exp.get("status") not in {"ok", "fallback_csv"}:
                result["warnings"].append("Sample export returned non-ok status.")
    except Exception as exc:
        result["errors"].append(f"export_failed: {exc}")

    try:
        result["optimization_suggestions"] = suggest_memory_optimizations(sample)
    except Exception as exc:
        result["warnings"].append(f"suggestions_failed: {exc}")

    if result["errors"]:
        result["status"] = "failed"
    elif result["warnings"]:
        result["status"] = "ok_with_warnings"

    return result


def _as_df(v: Any) -> pd.DataFrame:
    return v if isinstance(v, pd.DataFrame) else pd.DataFrame()


def compute_performance_diagnostics(session_state_or_dict) -> dict:
    ss = dict(session_state_or_dict or {})
    df_keys = [
        "corpus_inventory",
        "stratified_corpus_df",
        "agency_origin_df",
        "referent_mapping_df",
        "salience_df",
        "cleaning_df",
        "percentile_enriched_df",
        "formula_trace_df",
        "context_detail_df",
        "final_analysis_df",
    ]

    rows: List[dict] = []
    heavy_rows: List[dict] = []
    recommendations: List[dict] = []
    warnings: List[str] = []

    total_mb = 0.0
    largest_name = "none"
    largest_mb = -1.0

    for key in df_keys:
        df = _as_df(ss.get(key))
        if df.empty:
            continue

        est = estimate_dataframe_memory(df)
        total_mb += float(est.get("memory_mb", 0.0) or 0.0)

        mem_mb = float(est.get("memory_mb", 0.0) or 0.0)
        if mem_mb > largest_mb:
            largest_mb = mem_mb
            largest_name = key

        rows.append(
            {
                "dataframe": key,
                "rows": est.get("rows", 0),
                "columns": est.get("columns", 0),
                "memory_mb": mem_mb,
                "warnings_count": len(est.get("warnings", [])),
                "heavy_columns_count": len(est.get("top_heavy_columns", pd.DataFrame())),
            }
        )

        th = est.get("top_heavy_columns", pd.DataFrame())
        if isinstance(th, pd.DataFrame) and not th.empty:
            for _, r in th.head(10).iterrows():
                heavy_rows.append(
                    {
                        "dataframe": key,
                        "column": str(r.get("column", "")),
                        "memory_mb": float(r.get("memory_mb", 0.0) or 0.0),
                        "share_pct": float(r.get("share_pct", 0.0) or 0.0),
                    }
                )

        warnings.extend([f"[{key}] {w}" for w in est.get("warnings", [])])
        recommendations.extend([{"dataframe": key, **rec} for rec in suggest_memory_optimizations(df)])

    mem_df = pd.DataFrame(rows).sort_values("memory_mb", ascending=False) if rows else pd.DataFrame(
        columns=["dataframe", "rows", "columns", "memory_mb", "warnings_count", "heavy_columns_count"]
    )
    heavy_df = pd.DataFrame(heavy_rows).sort_values("memory_mb", ascending=False) if heavy_rows else pd.DataFrame(
        columns=["dataframe", "column", "memory_mb", "share_pct"]
    )
    rec_df = pd.DataFrame(recommendations)

    largest_columns = heavy_df[heavy_df["dataframe"] == largest_name].head(5) if not heavy_df.empty else pd.DataFrame()

    if largest_name != "none":
        largest_rows = int(mem_df[mem_df["dataframe"] == largest_name]["rows"].iloc[0]) if not mem_df.empty else 0
        if largest_rows > 30000:
            warnings.append("Large corpus detected. Use compact mode, stratified corpus mode, and avoid rendering full JSON/text columns.")

    if total_mb > 500:
        warnings.append("High memory usage. Consider exporting heavy columns and using stratified sample for interactive analysis.")

    if not heavy_df.empty:
        has_heavy_json = heavy_df[heavy_df["column"].astype(str).isin(["formula_trace_json", "context_detail_json"])]
        if not has_heavy_json.empty:
            warnings.append("Formula/context JSON columns are heavy. Use exports instead of interactive display.")

    compact_mode = bool(ss.get("compact_mode", False))
    if not compact_mode and total_mb > 100:
        warnings.append("Compact mode is recommended for large corpus.")

    diag = {
        "generated_at": _now_iso(),
        "total_session_dataframes": int(len(mem_df)),
        "estimated_total_memory_mb": round(float(total_mb), 4),
        "largest_dataframe": largest_name,
        "largest_dataframe_memory_mb": round(float(largest_mb if largest_mb >= 0 else 0.0), 4),
        "largest_columns": largest_columns.reset_index(drop=True),
        "memory_by_dataframe": mem_df.reset_index(drop=True),
        "heavy_columns": heavy_df.reset_index(drop=True),
        "optimization_recommendations": rec_df.reset_index(drop=True),
        "warnings": warnings,
        "recommendations": rec_df,
    }
    return diag


def export_performance_diagnostics(diagnostics, output_dir) -> dict:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    diag = dict(diagnostics or {})
    mem_df = diag.get("memory_by_dataframe", pd.DataFrame())
    heavy_df = diag.get("heavy_columns", pd.DataFrame())
    rec_df = diag.get("optimization_recommendations", pd.DataFrame())

    paths: Dict[str, str] = {}

    mem_csv = out / "memory_by_dataframe.csv"
    heavy_csv = out / "heavy_columns.csv"
    rec_csv = out / "optimization_recommendations.csv"

    pd.DataFrame(mem_df).to_csv(mem_csv, index=False)
    pd.DataFrame(heavy_df).to_csv(heavy_csv, index=False)
    pd.DataFrame(rec_df).to_csv(rec_csv, index=False)

    paths["memory_by_dataframe_csv"] = str(mem_csv)
    paths["heavy_columns_csv"] = str(heavy_csv)
    paths["optimization_recommendations_csv"] = str(rec_csv)

    report_md = out / "performance_report.md"
    report_md.write_text(generate_performance_report(diag), encoding="utf-8")
    paths["performance_report_md"] = str(report_md)

    xlsx = out / "performance_diagnostics.xlsx"
    try:
        with pd.ExcelWriter(xlsx) as xw:
            pd.DataFrame(
                [
                    {
                        "generated_at": diag.get("generated_at", ""),
                        "total_session_dataframes": diag.get("total_session_dataframes", 0),
                        "estimated_total_memory_mb": diag.get("estimated_total_memory_mb", 0.0),
                        "largest_dataframe": diag.get("largest_dataframe", "none"),
                        "largest_dataframe_memory_mb": diag.get("largest_dataframe_memory_mb", 0.0),
                    }
                ]
            ).to_excel(xw, sheet_name="overview", index=False)
            pd.DataFrame(mem_df).to_excel(xw, sheet_name="memory_by_dataframe", index=False)
            pd.DataFrame(heavy_df).to_excel(xw, sheet_name="heavy_columns", index=False)
            pd.DataFrame(rec_df).to_excel(xw, sheet_name="recommendations", index=False)
            pd.DataFrame({"warning": diag.get("warnings", [])}).to_excel(xw, sheet_name="warnings", index=False)
        paths["performance_diagnostics_xlsx"] = str(xlsx)
    except Exception as exc:
        fallback = out / "performance_diagnostics_overview.csv"
        pd.DataFrame(
            [
                {
                    "generated_at": diag.get("generated_at", ""),
                    "total_session_dataframes": diag.get("total_session_dataframes", 0),
                    "estimated_total_memory_mb": diag.get("estimated_total_memory_mb", 0.0),
                    "largest_dataframe": diag.get("largest_dataframe", "none"),
                    "largest_dataframe_memory_mb": diag.get("largest_dataframe_memory_mb", 0.0),
                    "xlsx_error": str(exc),
                }
            ]
        ).to_csv(fallback, index=False)
        paths["performance_diagnostics_overview_csv"] = str(fallback)

    return paths


def generate_performance_report(diagnostics) -> str:
    diag = dict(diagnostics or {})
    total_df = int(diag.get("total_session_dataframes", 0) or 0)
    total_mb = float(diag.get("estimated_total_memory_mb", 0.0) or 0.0)
    largest = str(diag.get("largest_dataframe", "none"))
    largest_mb = float(diag.get("largest_dataframe_memory_mb", 0.0) or 0.0)

    warn = [str(w) for w in (diag.get("warnings") or []) if str(w).strip()]

    lines: List[str] = []
    lines.append("# Performance Report")
    lines.append("")
    lines.append("## 1. Performance overview")
    lines.append(f"- Total dataframes in session: {total_df}")
    lines.append(f"- Estimated total memory: {total_mb:.2f} MB")
    lines.append(f"- Largest dataframe: {largest} ({largest_mb:.2f} MB)")
    lines.append("")
    lines.append("## 2. DataFrame memory usage")
    lines.append("- See `memory_by_dataframe.csv` and `performance_diagnostics.xlsx`.")
    lines.append("")
    lines.append("## 3. Heavy columns")
    lines.append("- See `heavy_columns.csv` for per-column memory pressure.")
    lines.append("")
    lines.append("## 4. Session state pressure")
    lines.append("- Multiple large dataframe layers can increase rerun latency and memory usage.")
    lines.append("")
    lines.append("## 5. Large corpus risks")
    if warn:
        for w in warn[:20]:
            lines.append(f"- {w}")
    else:
        lines.append("- No critical performance warnings detected.")
    lines.append("")
    lines.append("## 6. Recommended optimizations")
    lines.append("- Use compact mode for interactive inspection.")
    lines.append("- Avoid full JSON/text rendering in UI; use exports for deep inspection.")
    lines.append("- Use chunked CSV/XLSX export for large tables.")
    lines.append("")
    lines.append("## 7. Safe display settings")
    lines.append("- Preview limited rows/columns in UI.")
    lines.append("- Keep heavy columns hidden by default.")
    lines.append("")
    lines.append("## 8. Export strategy")
    lines.append("- Export large outputs in chunks and keep interactive previews lightweight.")
    lines.append("")
    lines.append("## 9. Remaining risks")
    lines.append("- Very large JSON/text fields may still require external review via exported files.")
    lines.append("")
    lines.append(
        "Performance diagnostics не изменяет результаты анализа. Его задача — оценить вычислительную нагрузку, объем памяти, тяжелые текстовые и JSON-колонки, а также предложить безопасные способы отображения и экспорта больших корпусных данных без влияния на формулы IDI, EMI, MTI, EVI и IP."
    )

    return "\n".join(lines).strip() + "\n"
