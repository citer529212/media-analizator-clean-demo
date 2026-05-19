from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import pandas as pd


NUM_TOL = 1e-6


@dataclass
class FormulaTrace:
    formula_id: str
    context_id: str
    doc_id: str
    scope: str
    group_key: str
    formula_name: str
    formula_symbolic: str
    formula_substitution: str
    result_raw: Optional[float]
    result_percent: Optional[float]
    result_display: str
    interpretation_short: str
    inputs_json: str
    warnings: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    if value is None:
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return default
        return float(value)
    s = str(value).strip()
    if not s:
        return default
    try:
        x = float(s)
    except Exception:
        return default
    if math.isnan(x) or math.isinf(x):
        return default
    return x


def format_number(value: Any, digits: int = 6) -> str:
    x = safe_float(value)
    if x is None:
        return "NA"
    return f"{x:.{int(digits)}f}"


def format_percent(value: Any, digits: int = 4) -> str:
    x = safe_float(value)
    if x is None:
        return "NA"
    return f"{x * 100.0:.{int(digits)}f} %"


def _trace_uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _series_from(row: Any) -> pd.Series:
    if isinstance(row, pd.Series):
        return row
    if isinstance(row, dict):
        return pd.Series(row)
    if hasattr(row, "to_dict"):
        return pd.Series(row.to_dict())
    return pd.Series(dtype="object")


def _pick_col_name(columns: Sequence[str], aliases: Iterable[str]) -> Optional[str]:
    cmap = {str(c).casefold(): str(c) for c in columns}
    for a in aliases:
        got = cmap.get(str(a).casefold())
        if got is not None:
            return got
    return None


def _pick_value(row: Union[pd.Series, dict], aliases: Iterable[str], default: Any = None) -> Any:
    s = _series_from(row)
    for a in aliases:
        if a in s.index:
            return s.get(a)
        for c in s.index:
            if str(c).casefold() == str(a).casefold():
                return s.get(c)
    return default


def _row_context_id(row: Union[pd.Series, dict]) -> str:
    return str(_pick_value(row, ["context_id", "ctx_id", "id"], "" ) or "")


def _row_doc_id(row: Union[pd.Series, dict]) -> str:
    return str(_pick_value(row, ["doc_id", "document_id", "article_id", "id"], "") or "")


def _create_trace(
    *,
    formula_name: str,
    formula_symbolic: str,
    formula_substitution: str,
    result_raw: Optional[float],
    result_percent: Optional[float],
    interpretation_short: str,
    inputs: Dict[str, Any],
    warnings: List[str],
    scope: str = "context",
    context_id: str = "",
    doc_id: str = "",
    group_key: str = "",
    formula_id: Optional[str] = None,
) -> Dict[str, Any]:
    tr = FormulaTrace(
        formula_id=formula_id or _trace_uid(formula_name.upper().replace(" ", "_")),
        context_id=str(context_id or ""),
        doc_id=str(doc_id or ""),
        scope=str(scope or "context"),
        group_key=str(group_key or ""),
        formula_name=formula_name,
        formula_symbolic=formula_symbolic,
        formula_substitution=formula_substitution,
        result_raw=safe_float(result_raw),
        result_percent=safe_float(result_percent),
        result_display=(
            f"{format_number(result_raw, 6)} ({format_percent(result_raw, 4)})"
            if result_percent is not None
            else format_number(result_raw, 6)
        ),
        interpretation_short=interpretation_short,
        inputs_json=json.dumps(inputs, ensure_ascii=False),
        warnings="; ".join([w for w in warnings if w]),
    )
    return tr.to_dict()


def create_trace(**kwargs) -> Dict[str, Any]:
    return _create_trace(**kwargs)


def trace_idi(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    n_ideol = safe_float(_pick_value(row, ["N_ideol", "N_ideol_r", "ideol_count", "ideological_count"]))
    n_content = safe_float(_pick_value(row, ["N_content", "N_content_r", "content_words", "content_word_count"]))
    idi = safe_float(_pick_value(row, ["IDI", "idi", "IDI_raw", "idi_raw"]))

    warnings: List[str] = []
    if n_ideol is not None and n_content not in (None, 0):
        calc = n_ideol / n_content
        result = calc
        subst = f"IDI = {int(n_ideol)} / {int(n_content)} = {format_number(result, 6)} = {format_percent(result, 4)}"
    else:
        result = idi
        subst = f"IDI = {format_number(idi, 6)}"
        warnings.append("Source counts missing; trace based on existing IDI value only.")

    return _create_trace(
        formula_name="IDI",
        formula_symbolic="IDI = N_ideol / N_content",
        formula_substitution=subst,
        result_raw=result,
        result_percent=(safe_float(result) * 100.0 if safe_float(result) is not None else None),
        interpretation_short="Плотность идеологических маркеров в содержательной лексике контекста.",
        inputs={"N_ideol": n_ideol, "N_content": n_content, "IDI_existing": idi},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def trace_emi(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    n_ew = safe_float(_pick_value(row, ["N_e_w", "N_e_w_r", "weak_emotion_count"]))
    n_em = safe_float(_pick_value(row, ["N_e_m", "N_e_m_r", "medium_emotion_count"]))
    n_es = safe_float(_pick_value(row, ["N_e_s", "N_e_s_r", "strong_emotion_count"]))
    n_content = safe_float(_pick_value(row, ["N_content", "N_content_r", "content_words", "content_word_count"]))
    emi = safe_float(_pick_value(row, ["EMI", "emi", "EMI_raw", "emi_raw"]))

    warnings: List[str] = []
    if None not in (n_ew, n_em, n_es) and n_content not in (None, 0):
        weighted = (n_ew / 3.0) + (2.0 * n_em / 3.0) + n_es
        result = weighted / n_content
        subst = (
            f"EMI = (1/3 × {int(n_ew)} + 2/3 × {int(n_em)} + {int(n_es)}) / {int(n_content)}"
            f" = {weighted:.4f} / {int(n_content)} = {format_number(result, 6)} = {format_percent(result, 4)}"
        )
    else:
        result = emi
        subst = f"EMI = {format_number(emi, 6)}"
        warnings.append("Source counts missing; trace based on existing EMI value only.")

    return _create_trace(
        formula_name="EMI",
        formula_symbolic="EMI = (1/3 × N_e_w + 2/3 × N_e_m + N_e_s) / N_content",
        formula_substitution=subst,
        result_raw=result,
        result_percent=(safe_float(result) * 100.0 if safe_float(result) is not None else None),
        interpretation_short="Взвешенная плотность эмоциональных маркеров в контексте.",
        inputs={"N_e_w": n_ew, "N_e_m": n_em, "N_e_s": n_es, "N_content": n_content, "EMI_existing": emi},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def trace_mti(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    n_met = safe_float(_pick_value(row, ["N_met", "N_met_r", "metaphor_count"]))
    n_content = safe_float(_pick_value(row, ["N_content", "N_content_r", "content_words", "content_word_count"]))
    mti = safe_float(_pick_value(row, ["MTI", "mti", "MTI_raw", "mti_raw"]))

    warnings: List[str] = []
    if n_met is not None and n_content not in (None, 0):
        result = n_met / n_content
        subst = f"MTI = {int(n_met)} / {int(n_content)} = {format_number(result, 6)} = {format_percent(result, 4)}"
    else:
        result = mti
        subst = f"MTI = {format_number(mti, 6)}"
        warnings.append("Source counts missing; trace based on existing MTI value only.")

    return _create_trace(
        formula_name="MTI",
        formula_symbolic="MTI = N_met / N_content",
        formula_substitution=subst,
        result_raw=result,
        result_percent=(safe_float(result) * 100.0 if safe_float(result) is not None else None),
        interpretation_short="Плотность метафорических маркеров в контексте.",
        inputs={"N_met": n_met, "N_content": n_content, "MTI_existing": mti},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def trace_evi(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    p_r = safe_float(_pick_value(row, ["P_r", "P_score", "positive_score"]))
    n_r = safe_float(_pick_value(row, ["N_r", "N_score", "negative_score"]))
    evi = safe_float(_pick_value(row, ["EVI", "evi", "EVI_raw", "evi_raw"]))
    warnings: List[str] = []

    if p_r is not None and n_r is not None:
        result = p_r - n_r
        subst = f"EVI = {p_r:.4f} - {n_r:.4f} = {result:.4f}"
    else:
        result = evi
        subst = f"EVI = {format_number(evi, 6)}"
        warnings.append("P_r/N_r missing; trace based on existing EVI value only.")

    rv = safe_float(result)
    if rv is not None and (rv < -10.0 or rv > 10.0):
        warnings.append("EVI out of expected range [-10, 10].")

    return _create_trace(
        formula_name="EVI",
        formula_symbolic="EVI = P_r - N_r",
        formula_substitution=subst,
        result_raw=rv,
        result_percent=None,
        interpretation_short="Направление и сила оценочного вектора референта.",
        inputs={"P_r": p_r, "N_r": n_r, "EVI_existing": evi},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def trace_evi_norm(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    evi = safe_float(_pick_value(row, ["EVI", "evi", "EVI_raw", "evi_raw"]))
    evi_norm = safe_float(_pick_value(row, ["EVI_norm", "evi_norm"]))
    warnings: List[str] = []

    if evi is not None:
        calc = evi / 10.0
        result = calc
        subst = f"EVI_norm = {evi:.4f} / 10 = {calc:.6f}"
        if evi_norm is not None and abs(evi_norm - calc) > 1e-4:
            warnings.append("EVI_norm mismatch: existing value differs from EVI/10.")
    else:
        result = evi_norm
        subst = f"EVI_norm = {format_number(evi_norm, 6)}"
        warnings.append("EVI missing; trace based on existing EVI_norm value only.")

    rv = safe_float(result)
    if rv is not None and (rv < -1.0 or rv > 1.0):
        warnings.append("EVI_norm out of expected range [-1, 1].")

    return _create_trace(
        formula_name="EVI_norm",
        formula_symbolic="EVI_norm = EVI / 10",
        formula_substitution=subst,
        result_raw=rv,
        result_percent=None,
        interpretation_short="Нормированный оценочный вектор в диапазоне [-1, 1].",
        inputs={"EVI": evi, "EVI_norm_existing": evi_norm},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def trace_ip_i(row: Union[pd.Series, dict], scope: str = "context") -> Dict[str, Any]:
    evi_norm = safe_float(_pick_value(row, ["EVI_norm", "evi_norm"]))
    idi = safe_float(_pick_value(row, ["IDI", "idi", "IDI_raw", "idi_raw"]))
    emi = safe_float(_pick_value(row, ["EMI", "emi", "EMI_raw", "emi_raw"]))
    mti = safe_float(_pick_value(row, ["MTI", "mti", "MTI_raw", "mti_raw"]))
    ip_existing = safe_float(_pick_value(row, ["IP_i", "ip_i", "IP", "ip", "IP_context"]))

    warnings: List[str] = []
    if None not in (evi_norm, idi, emi, mti):
        result = evi_norm * (1.0 + idi + emi + mti)
        subst = (
            f"IP_i = {evi_norm:.6f} × (1 + {idi:.6f} + {emi:.6f} + {mti:.6f})"
            f" = {result:.6f}"
        )
        if ip_existing is not None and abs(ip_existing - result) > 1e-4:
            warnings.append("IP formula mismatch: existing IP differs from recomputed IP_i.")
    else:
        result = ip_existing
        subst = f"IP_i = {format_number(ip_existing, 6)}"
        warnings.append("Inputs for IP_i missing; trace based on existing IP value only.")

    return _create_trace(
        formula_name="IP_i",
        formula_symbolic="IP_i = EVI_norm_i × (1 + IDI_i + EMI_i + MTI_i)",
        formula_substitution=subst,
        result_raw=safe_float(result),
        result_percent=None,
        interpretation_short="Контекстный воздействующий потенциал на базе EVI_norm и индексов плотности.",
        inputs={"EVI_norm": evi_norm, "IDI": idi, "EMI": emi, "MTI": mti, "IP_existing": ip_existing},
        warnings=warnings,
        scope=scope,
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def _df_from_rows(rows_or_df: Union[pd.DataFrame, List[dict], List[pd.Series]]) -> pd.DataFrame:
    if isinstance(rows_or_df, pd.DataFrame):
        return rows_or_df.copy()
    if isinstance(rows_or_df, list):
        if not rows_or_df:
            return pd.DataFrame()
        out_rows: List[dict] = []
        for r in rows_or_df:
            if isinstance(r, pd.Series):
                out_rows.append(r.to_dict())
            elif isinstance(r, dict):
                out_rows.append(r)
            elif hasattr(r, "to_dict"):
                out_rows.append(r.to_dict())
        return pd.DataFrame(out_rows)
    return pd.DataFrame()


def _resolve_ip_series(df: pd.DataFrame) -> pd.Series:
    c = _pick_col_name(df.columns, ["IP_i", "ip_i", "IP", "ip", "IP_context"])
    if c is None:
        return pd.Series([None] * len(df), index=df.index)
    return pd.to_numeric(df[c], errors="coerce")


def _resolve_s_series(df: pd.DataFrame) -> pd.Series:
    c = _pick_col_name(df.columns, ["S_r", "S_i", "referent_salience"])
    if c is None:
        return pd.Series([0.0] * len(df), index=df.index)
    return pd.to_numeric(df[c], errors="coerce").fillna(0.0)


def _valid_mask_for_agg(df: pd.DataFrame, s: pd.Series) -> pd.Series:
    if "valid_for_aggregation" in df.columns:
        v = df["valid_for_aggregation"]
        if v.dtype == bool:
            return v & s.gt(0)
        return v.astype(str).str.casefold().isin(["true", "1", "yes"]) & s.gt(0)
    return s.gt(0)


def trace_ip_final(rows_or_df: Union[pd.DataFrame, List[dict], List[pd.Series]], group_key: Optional[str] = None) -> Dict[str, Any]:
    df = _df_from_rows(rows_or_df)
    warnings: List[str] = []
    if df.empty:
        warnings.append("No rows for aggregate IP_final trace.")
        return _create_trace(
            formula_name="IP_final",
            formula_symbolic="IP_final = Σ(S_i × IP_i) / ΣS_i",
            formula_substitution="IP_final = NA",
            result_raw=None,
            result_percent=None,
            interpretation_short="Агрегированный воздействующий потенциал.",
            inputs={},
            warnings=warnings,
            scope="aggregate",
            group_key=str(group_key or "all"),
        )

    ip = _resolve_ip_series(df)
    s = _resolve_s_series(df)
    valid = _valid_mask_for_agg(df, s)
    s_valid = s[valid]
    ip_valid = ip[valid]

    den = float(s_valid.sum()) if not s_valid.empty else 0.0
    if den <= 0:
        warnings.append("ΣS_i = 0; IP_final cannot be computed.")
        return _create_trace(
            formula_name="IP_final",
            formula_symbolic="IP_final = Σ(S_i × IP_i) / ΣS_i",
            formula_substitution="IP_final = Σ(S_i × IP_i) / ΣS_i = NA / 0 = NA",
            result_raw=None,
            result_percent=None,
            interpretation_short="Агрегирование невозможно без содержательных контекстов (S_i > 0).",
            inputs={"rows_total": int(len(df)), "rows_used": int(valid.sum()), "sum_S": den},
            warnings=warnings,
            scope="aggregate",
            group_key=str(group_key or "all"),
        )

    num = float((s_valid * ip_valid).sum())
    result = num / den
    subst = f"IP_final = Σ(S_i × IP_i) / ΣS_i = {num:.6f} / {den:.6f} = {result:.6f}"
    return _create_trace(
        formula_name="IP_final",
        formula_symbolic="IP_final = Σ(S_i × IP_i) / ΣS_i",
        formula_substitution=subst,
        result_raw=result,
        result_percent=None,
        interpretation_short="Взвешенное среднее контекстных IP_i по референтной значимости.",
        inputs={"rows_total": int(len(df)), "rows_used": int(valid.sum()), "sum_S": den, "numerator": num},
        warnings=warnings,
        scope="aggregate",
        group_key=str(group_key or "all"),
    )


def trace_ip_abs_final(rows_or_df: Union[pd.DataFrame, List[dict], List[pd.Series]], group_key: Optional[str] = None) -> Dict[str, Any]:
    df = _df_from_rows(rows_or_df)
    warnings: List[str] = []
    if df.empty:
        warnings.append("No rows for aggregate IP_abs_final trace.")
        return _create_trace(
            formula_name="IP_abs_final",
            formula_symbolic="IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i",
            formula_substitution="IP_abs_final = NA",
            result_raw=None,
            result_percent=None,
            interpretation_short="Сила воздействия без учета знака.",
            inputs={},
            warnings=warnings,
            scope="aggregate",
            group_key=str(group_key or "all"),
        )

    ip = _resolve_ip_series(df)
    s = _resolve_s_series(df)
    valid = _valid_mask_for_agg(df, s)
    s_valid = s[valid]
    ip_valid = ip[valid]

    den = float(s_valid.sum()) if not s_valid.empty else 0.0
    if den <= 0:
        warnings.append("ΣS_i = 0; IP_abs_final cannot be computed.")
        return _create_trace(
            formula_name="IP_abs_final",
            formula_symbolic="IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i",
            formula_substitution="IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i = NA / 0 = NA",
            result_raw=None,
            result_percent=None,
            interpretation_short="Агрегирование невозможно без содержательных контекстов (S_i > 0).",
            inputs={"rows_total": int(len(df)), "rows_used": int(valid.sum()), "sum_S": den},
            warnings=warnings,
            scope="aggregate",
            group_key=str(group_key or "all"),
        )

    num = float((s_valid * ip_valid.abs()).sum())
    result = num / den
    subst = f"IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i = {num:.6f} / {den:.6f} = {result:.6f}"
    return _create_trace(
        formula_name="IP_abs_final",
        formula_symbolic="IP_abs_final = Σ(S_i × |IP_i|) / ΣS_i",
        formula_substitution=subst,
        result_raw=result,
        result_percent=None,
        interpretation_short="Взвешенная абсолютная сила воздействия.",
        inputs={"rows_total": int(len(df)), "rows_used": int(valid.sum()), "sum_S": den, "numerator": num},
        warnings=warnings,
        scope="aggregate",
        group_key=str(group_key or "all"),
    )


def trace_percentile(
    row: Union[pd.Series, dict],
    indicator: str,
    percentile_column: Optional[str] = None,
    base: str = "calibration_corpus",
) -> Dict[str, Any]:
    s = _series_from(row)
    ind = str(indicator)
    if percentile_column is None:
        guesses = [
            f"{ind}_calibration_percentile",
            f"{ind}_internal_percentile",
            f"{ind.lower()}_calibration_percentile",
            f"{ind.lower()}_internal_percentile",
        ]
        percentile_column = _pick_col_name(s.index.astype(str).tolist(), guesses)

    pct_val = safe_float(_pick_value(s, [percentile_column] if percentile_column else [])) if percentile_column else None
    ind_val = safe_float(_pick_value(s, [ind, ind.lower(), f"{ind}_raw", f"{ind.lower()}_raw"]))
    warnings: List[str] = []
    if pct_val is None:
        warnings.append("Percentile value is missing for this indicator.")

    subst = (
        f"Percentile({ind}) = {pct_val:.2f}"
        if pct_val is not None
        else f"Percentile({ind}) = NA"
    )
    warnings.append("Distribution counts not available in row-level trace.")

    return _create_trace(
        formula_name=f"Percentile_{ind}",
        formula_symbolic="Percentile(x) = 100 × count(values ≤ x) / N",
        formula_substitution=subst,
        result_raw=pct_val,
        result_percent=None,
        interpretation_short=f"Позиция {ind} относительно базы процентилей ({base}).",
        inputs={"indicator": ind, "value": ind_val, "percentile_column": percentile_column, "base": base},
        warnings=warnings,
        scope="percentile",
        context_id=_row_context_id(row),
        doc_id=_row_doc_id(row),
    )


def build_formula_traces_for_row(row: Union[pd.Series, dict], scope: str = "context") -> List[Dict[str, Any]]:
    traces = [
        trace_idi(row, scope=scope),
        trace_emi(row, scope=scope),
        trace_mti(row, scope=scope),
        trace_evi(row, scope=scope),
        trace_evi_norm(row, scope=scope),
        trace_ip_i(row, scope=scope),
    ]

    s = _series_from(row)
    for ind in ["IDI", "EMI", "MTI", "EVI", "EVI_norm", "IP", "IP_abs", "IP_final", "IP_abs_final"]:
        cand = _pick_col_name(
            s.index.astype(str).tolist(),
            [f"{ind}_calibration_percentile", f"{ind}_internal_percentile", f"{ind.lower()}_calibration_percentile", f"{ind.lower()}_internal_percentile"],
        )
        if cand is not None:
            base = "calibration_corpus" if "calibration" in cand else "current_corpus_internal"
            traces.append(trace_percentile(s, ind, percentile_column=cand, base=base))
    return traces


def build_aggregate_formula_traces(df: pd.DataFrame, group_cols: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    if df is None or df.empty:
        return [trace_ip_final(pd.DataFrame(), group_key="all"), trace_ip_abs_final(pd.DataFrame(), group_key="all")]

    traces: List[Dict[str, Any]] = []
    if not group_cols:
        traces.append(trace_ip_final(df, group_key="all"))
        traces.append(trace_ip_abs_final(df, group_key="all"))
        return traces

    actual_cols = [c for c in group_cols if c in df.columns]
    if not actual_cols:
        traces.append(trace_ip_final(df, group_key="all"))
        traces.append(trace_ip_abs_final(df, group_key="all"))
        return traces

    for keys, grp in df.groupby(actual_cols, dropna=False, sort=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        gk = " | ".join([f"{c}={k}" for c, k in zip(actual_cols, keys)])
        traces.append(trace_ip_final(grp, group_key=gk))
        traces.append(trace_ip_abs_final(grp, group_key=gk))

        evi_col = _pick_col_name(grp.columns, ["EVI", "evi", "EVI_raw", "evi_raw"])
        s_col = _pick_col_name(grp.columns, ["S_r", "S_i", "referent_salience"])
        if evi_col and s_col:
            evi = pd.to_numeric(grp[evi_col], errors="coerce")
            s = pd.to_numeric(grp[s_col], errors="coerce").fillna(0.0)
            valid = s.gt(0)
            den = float(s[valid].sum()) if valid.any() else 0.0
            warnings: List[str] = []
            if den > 0:
                num = float((s[valid] * evi[valid]).sum())
                res = num / den
                subst = f"WeightedMean(EVI) = Σ(S_i × EVI_i) / ΣS_i = {num:.6f} / {den:.6f} = {res:.6f}"
            else:
                num = None
                res = None
                subst = "WeightedMean(EVI) = NA (ΣS_i = 0)"
                warnings.append("ΣS_i = 0; weighted EVI mean unavailable.")
            traces.append(
                _create_trace(
                    formula_name="EVI_weighted_mean",
                    formula_symbolic="WeightedMean(EVI) = Σ(S_i × EVI_i) / ΣS_i",
                    formula_substitution=subst,
                    result_raw=res,
                    result_percent=None,
                    interpretation_short="Взвешенное среднее EVI в группе.",
                    inputs={"group_key": gk, "sum_S": den, "numerator": num},
                    warnings=warnings,
                    scope="aggregate",
                    group_key=gk,
                )
            )

    return traces


def add_formula_trace_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(columns=["formula_trace_json", "formula_trace_count", "formula_trace_warnings"])
    out = df.copy()
    if out.empty:
        out["formula_trace_json"] = []
        out["formula_trace_count"] = 0
        out["formula_trace_warnings"] = ""
        return out

    traces_json: List[str] = []
    trace_counts: List[int] = []
    warn_texts: List[str] = []

    for _, row in out.iterrows():
        row_traces = build_formula_traces_for_row(row, scope="context")
        traces_json.append(json.dumps(row_traces, ensure_ascii=False))
        trace_counts.append(len(row_traces))
        warns = []
        for tr in row_traces:
            w = str(tr.get("warnings", "") or "").strip()
            if w:
                warns.append(w)
        warn_texts.append(" | ".join(warns))

    out["formula_trace_json"] = traces_json
    out["formula_trace_count"] = trace_counts
    out["formula_trace_warnings"] = warn_texts
    return out


def _traces_to_df(traces_or_df: Union[List[Dict[str, Any]], pd.DataFrame]) -> pd.DataFrame:
    if isinstance(traces_or_df, pd.DataFrame):
        if {"formula_name", "formula_substitution", "result_raw"}.issubset(traces_or_df.columns):
            return traces_or_df.copy()
        if "formula_trace_json" in traces_or_df.columns:
            rows: List[Dict[str, Any]] = []
            for v in traces_or_df["formula_trace_json"].fillna(""):
                s = str(v).strip()
                if not s:
                    continue
                try:
                    items = json.loads(s)
                except Exception:
                    continue
                if isinstance(items, list):
                    for it in items:
                        if isinstance(it, dict):
                            rows.append(it)
            return pd.DataFrame(rows)
        return pd.DataFrame()
    if isinstance(traces_or_df, list):
        return pd.DataFrame([x for x in traces_or_df if isinstance(x, dict)])
    return pd.DataFrame()


def compute_formula_trace_diagnostics(traces_or_df: Union[List[Dict[str, Any]], pd.DataFrame]) -> Dict[str, Any]:
    tdf = _traces_to_df(traces_or_df)
    warnings: List[str] = []

    total = int(len(tdf))
    if tdf.empty:
        return {
            "total_traces": 0,
            "traces_by_formula": pd.DataFrame(columns=["formula_name", "count"]),
            "traces_by_scope": pd.DataFrame(columns=["scope", "count"]),
            "rows_with_missing_counts": 0,
            "rows_with_formula_warnings": 0,
            "validation_warnings_count": 0,
            "missing_formula_trace_rows": 0,
            "formula_coverage": pd.DataFrame(columns=["formula_name", "present"]),
            "warnings": ["No formula traces found."],
        }

    by_formula = tdf["formula_name"].fillna("unknown").astype(str).value_counts().rename_axis("formula_name").reset_index(name="count")
    by_scope = tdf["scope"].fillna("unknown").astype(str).value_counts().rename_axis("scope").reset_index(name="count")

    warn_series = tdf.get("warnings", pd.Series([""] * len(tdf))).fillna("").astype(str)
    rows_with_warnings = int((warn_series.str.strip() != "").sum())
    validation_warn_count = int(
        warn_series.str.contains(
            r"out of expected range|mismatch|ΣS_i = 0|cannot be computed|Source counts missing",
            case=False,
            regex=True,
        ).sum()
    )
    missing_counts = int(warn_series.str.contains("Source counts missing", case=False, regex=False).sum())

    expected = ["IDI", "EMI", "MTI", "EVI", "EVI_norm", "IP_i", "IP_final", "IP_abs_final"]
    present = set(by_formula["formula_name"].astype(str).tolist())
    coverage_rows = []
    for f in expected:
        has = f in present
        coverage_rows.append({"formula_name": f, "present": has})
        if not has:
            warnings.append(f"missing {f} trace")

    if warn_series.str.contains("EVI out of expected range", case=False, regex=False).any():
        warnings.append("EVI out of range warnings present.")
    if warn_series.str.contains("EVI_norm mismatch", case=False, regex=False).any():
        warnings.append("EVI_norm mismatch warnings present.")
    if warn_series.str.contains("IP formula mismatch", case=False, regex=False).any():
        warnings.append("IP formula mismatch warnings present.")
    if warn_series.str.contains("ΣS_i = 0", case=False, regex=False).any():
        warnings.append("ΣS_i = 0 found in aggregate traces.")

    return {
        "total_traces": total,
        "traces_by_formula": by_formula,
        "traces_by_scope": by_scope,
        "rows_with_missing_counts": missing_counts,
        "rows_with_formula_warnings": rows_with_warnings,
        "validation_warnings_count": validation_warn_count,
        "missing_formula_trace_rows": 0,
        "formula_coverage": pd.DataFrame(coverage_rows),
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


def generate_formula_trace_report(diagnostics: dict) -> str:
    lines = [
        "# Formula Trace Report",
        "",
        "Formula Trace обеспечивает воспроизводимость количественного анализа: каждое значение индикатора сопровождается символической формулой, числовой подстановкой, результатом и перечнем исходных величин. Это позволяет проверить, каким образом рассчитаны IDI, EMI, MTI, EVI, EVI_norm, IP_i, IP_final, IP_abs_final и процентильные интерпретации.",
        "",
        f"- Total traces: {int(diagnostics.get('total_traces', 0))}",
        f"- Rows with formula warnings: {int(diagnostics.get('rows_with_formula_warnings', 0))}",
        f"- Validation warnings count: {int(diagnostics.get('validation_warnings_count', 0))}",
        "",
        "## Warnings",
    ]
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")
    return "\n".join(lines)


def export_formula_trace_outputs(
    df: pd.DataFrame,
    traces: Union[List[Dict[str, Any]], pd.DataFrame],
    diagnostics: dict,
    output_dir: Path,
) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    traces_df = _traces_to_df(traces)

    paths: Dict[str, Path] = {
        "corpus_with_formula_traces_csv": output_dir / "corpus_with_formula_traces.csv",
        "formula_traces_json": output_dir / "formula_traces.json",
        "formula_traces_xlsx": output_dir / "formula_traces.xlsx",
        "formula_trace_diag_xlsx": output_dir / "formula_trace_diagnostics.xlsx",
        "formula_trace_report_md": output_dir / "formula_trace_report.md",
        "aggregate_formula_traces_xlsx": output_dir / "aggregate_formula_traces.xlsx",
    }

    _sanitize_for_excel(df).to_csv(paths["corpus_with_formula_traces_csv"], index=False, encoding="utf-8")

    with paths["formula_traces_json"].open("w", encoding="utf-8") as f:
        json.dump(traces_df.to_dict(orient="records"), f, ensure_ascii=False, indent=2)

    _sanitize_for_excel(traces_df).to_excel(paths["formula_traces_xlsx"], index=False)
    paths["formula_trace_report_md"].write_text(generate_formula_trace_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["formula_trace_diag_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("traces_by_formula", pd.DataFrame())).to_excel(
            wr, sheet_name="traces_by_formula", index=False
        )
        _sanitize_for_excel(diagnostics.get("traces_by_scope", pd.DataFrame())).to_excel(
            wr, sheet_name="traces_by_scope", index=False
        )
        _sanitize_for_excel(diagnostics.get("formula_coverage", pd.DataFrame())).to_excel(
            wr, sheet_name="formula_coverage", index=False
        )
        pd.DataFrame(
            [
                ["total_traces", diagnostics.get("total_traces", 0)],
                ["rows_with_missing_counts", diagnostics.get("rows_with_missing_counts", 0)],
                ["rows_with_formula_warnings", diagnostics.get("rows_with_formula_warnings", 0)],
                ["validation_warnings_count", diagnostics.get("validation_warnings_count", 0)],
                ["missing_formula_trace_rows", diagnostics.get("missing_formula_trace_rows", 0)],
            ],
            columns=["metric", "value"],
        ).to_excel(wr, sheet_name="summary", index=False)
        pd.DataFrame({"warning": diagnostics.get("warnings", []) or []}).to_excel(
            wr, sheet_name="warnings", index=False
        )

    agg_df = traces_df[traces_df.get("scope", pd.Series(dtype=str)).astype(str).str.casefold().eq("aggregate")].copy() if not traces_df.empty else pd.DataFrame()
    _sanitize_for_excel(agg_df).to_excel(paths["aggregate_formula_traces_xlsx"], index=False)

    return paths
