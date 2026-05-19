from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd

try:
    import streamlit as st  # type: ignore
except Exception:
    st = None


DEFAULT_IMPORTANT_COLUMNS: List[str] = [
    "doc_id",
    "context_id",
    "title",
    "source",
    "outlet",
    "country_media_system",
    "media_country",
    "canonical_ref_country",
    "mini_referent",
    "referent_type",
    "agency_origin",
    "text_origin_type",
    "S_r",
    "salience_label",
    "valid_for_aggregation",
    "IDI",
    "EMI",
    "MTI",
    "EVI",
    "EVI_norm",
    "IP",
    "IP_abs",
    "IP_final",
    "IP_abs_final",
    "percentile_base",
]

TECHNICAL_COLUMNS_HIDE: List[str] = [
    "formula_trace_json",
    "context_detail_json",
    "highlighted_text_html",
    "text_raw",
    "raw_text",
    "article_text",
    "content",
    "body",
    "removed_elements",
    "cleaning_warnings",
    "agency_evidence",
    "salience_evidence",
    "inputs_json",
    "warnings",
    "marker_trace",
    "marker_trace_json",
    "context_detail_warnings",
]


def is_compact_mode_enabled(session_state=None) -> bool:
    if session_state is None and st is not None:
        session_state = st.session_state
    if session_state is None:
        return False
    return bool(session_state.get("compact_mode", False))


def render_compact_mode_toggle():
    if st is None:
        return False
    if "compact_mode" not in st.session_state:
        st.session_state["compact_mode"] = False
    val = st.checkbox(
        "Компактный режим / Mobile-friendly view",
        value=bool(st.session_state.get("compact_mode", False)),
        help="Скрывает технические колонки, ограничивает большие таблицы и переносит подробности в раскрывающиеся блоки.",
    )
    st.session_state["compact_mode"] = bool(val)
    return bool(val)


def get_display_limits(compact_mode: bool) -> dict:
    if compact_mode:
        return {
            "table_rows_preview": 25,
            "chart_top_n": 10,
            "text_preview_chars": 1500,
            "json_preview_chars": 3000,
            "warnings_preview_n": 10,
            "columns_max": 12,
        }
    return {
        "table_rows_preview": 100,
        "chart_top_n": 20,
        "text_preview_chars": 5000,
        "json_preview_chars": 10000,
        "warnings_preview_n": 50,
        "columns_max": 30,
    }


def truncate_text(text: str, limit: int) -> str:
    s = str(text or "")
    lim = max(0, int(limit))
    if len(s) <= lim:
        return s
    return s[:lim] + "…"


def _pick_existing(df: pd.DataFrame, cols: Iterable[str]) -> List[str]:
    return [c for c in cols if c in df.columns]


def compact_dataframe(
    df: pd.DataFrame,
    compact_mode: bool = True,
    important_columns: Optional[List[str]] = None,
    max_rows: Optional[int] = None,
    max_cols: Optional[int] = None,
) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    out = df.copy()
    if out.empty:
        return out

    imp = important_columns or DEFAULT_IMPORTANT_COLUMNS
    limits = get_display_limits(bool(compact_mode))

    rlim = int(max_rows if max_rows is not None else limits["table_rows_preview"])
    clim = int(max_cols if max_cols is not None else limits["columns_max"])

    if compact_mode:
        keep_imp = _pick_existing(out, imp)
        hidden = set(TECHNICAL_COLUMNS_HIDE)
        keep_other = [c for c in out.columns if c not in hidden and c not in keep_imp]
        ordered = keep_imp + keep_other
        if not ordered:
            ordered = list(out.columns)
        out = out[ordered]

    if clim > 0 and out.shape[1] > clim:
        keep_imp = _pick_existing(out, imp)
        extra = [c for c in out.columns if c not in keep_imp]
        allowed_extra_n = max(0, clim - len(keep_imp))
        cols = keep_imp + extra[:allowed_extra_n]
        out = out[cols]

    if rlim > 0 and len(out) > rlim:
        out = out.head(rlim).copy()

    return out


def render_dataframe_safely(
    df: pd.DataFrame,
    title: Optional[str] = None,
    compact_mode: bool = True,
    important_columns: Optional[List[str]] = None,
    key: Optional[str] = None,
):
    if st is None:
        return
    if title:
        st.markdown(f"**{title}**")

    if df is None:
        st.info("No data")
        return

    total_rows, total_cols = df.shape if isinstance(df, pd.DataFrame) else (0, 0)
    preview = compact_dataframe(df, compact_mode=compact_mode, important_columns=important_columns)
    shown_rows, shown_cols = preview.shape if isinstance(preview, pd.DataFrame) else (0, 0)

    st.dataframe(preview, use_container_width=True)
    st.caption(f"Показано {shown_rows} из {total_rows} строк, {shown_cols} из {total_cols} колонок.")

    if compact_mode and isinstance(df, pd.DataFrame) and (shown_cols < total_cols):
        with st.expander("Показать все колонки", expanded=False):
            st.dataframe(df.head(get_display_limits(False)["table_rows_preview"]), use_container_width=True)


def render_metric_cards(metrics: dict, compact_mode: bool = True):
    if st is None:
        return
    if not metrics:
        return
    items = list(metrics.items())
    ncols = 2 if compact_mode else (4 if len(items) >= 4 else max(1, len(items)))
    cols = st.columns(ncols)
    for i, (k, v) in enumerate(items):
        cols[i % ncols].metric(str(k), str(v))


def render_warnings(warnings, compact_mode: bool = True, title: str = "Warnings"):
    if st is None:
        return
    ws = [str(w) for w in (warnings or []) if str(w).strip()]
    if not ws:
        return
    st.markdown(f"**{title}**")
    n = get_display_limits(compact_mode)["warnings_preview_n"]
    for w in ws[:n]:
        st.warning(w)
    if len(ws) > n:
        with st.expander(f"Показать ещё warnings ({len(ws)-n})", expanded=False):
            for w in ws[n:]:
                st.warning(w)


def render_json_expander(obj, title: str = "JSON", compact_mode: bool = True):
    if st is None:
        return
    try:
        raw = json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        raw = str(obj)
    limit = get_display_limits(compact_mode)["json_preview_chars"]
    preview = truncate_text(raw, limit)
    with st.expander(title, expanded=False):
        st.code(preview, language="json")
        if len(raw) > len(preview):
            with st.expander("Полный JSON", expanded=False):
                st.code(raw, language="json")


def render_text_preview(text, title: str = "Text", compact_mode: bool = True):
    if st is None:
        return
    raw = str(text or "")
    limit = get_display_limits(compact_mode)["text_preview_chars"]
    preview = truncate_text(raw, limit)
    st.markdown(f"**{title}**")
    st.write(preview)
    if len(raw) > len(preview):
        with st.expander("Показать полный текст", expanded=False):
            st.write(raw)


def render_top_n_table_or_chart(df_or_series, title, compact_mode: bool = True, top_n: Optional[int] = None):
    if st is None:
        return
    st.markdown(f"**{title}**")
    n = int(top_n or get_safe_chart_top_n(compact_mode, default=20))
    if isinstance(df_or_series, pd.Series):
        data = df_or_series.head(n)
        st.dataframe(data.reset_index(), use_container_width=True)
        if len(df_or_series) > n:
            with st.expander("Показать все", expanded=False):
                st.dataframe(df_or_series.reset_index(), use_container_width=True)
        return
    if isinstance(df_or_series, pd.DataFrame):
        data = df_or_series.head(n)
        st.dataframe(data, use_container_width=True)
        if len(df_or_series) > n:
            with st.expander("Показать все", expanded=False):
                st.dataframe(df_or_series, use_container_width=True)
        return
    st.caption("No data")


def inject_mobile_css():
    if st is None:
        return
    st.markdown(
        """
<style>
.stCode, pre, code { overflow-x: auto !important; }
div[data-testid="stDataFrame"] { overflow-x: auto !important; }
.block-container { padding-top: 1rem !important; padding-bottom: 1rem !important; }
.mobile-small-text { font-size: 0.9rem; }
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li,
[data-testid="stCaptionContainer"] {
  overflow-wrap: anywhere;
  word-break: break-word;
}
</style>
        """,
        unsafe_allow_html=True,
    )


def get_safe_chart_top_n(compact_mode, default: int = 20) -> int:
    return 10 if bool(compact_mode) else int(default)
