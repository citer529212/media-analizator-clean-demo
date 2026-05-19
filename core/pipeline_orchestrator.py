from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

try:
    from core.agency_origin import add_agency_origin_columns
except Exception:
    add_agency_origin_columns = None

try:
    from core.referents import add_canonical_referent_columns
except Exception:
    add_canonical_referent_columns = None

try:
    from core.salience import add_salience_columns
except Exception:
    add_salience_columns = None

try:
    from core.cleaning import add_clean_text_columns
except Exception:
    add_clean_text_columns = None

try:
    from core.formula_trace import add_formula_trace_columns, build_formula_traces_for_row
except Exception:
    add_formula_trace_columns = None
    build_formula_traces_for_row = None

try:
    from core.context_detail import build_context_details_df
except Exception:
    build_context_details_df = None


PIPELINE_STAGES_ORDER = [
    "corpus_diagnostics",
    "stratification",
    "agency_origin",
    "canonical_referents",
    "salience",
    "cleaning",
    "calibration_percentiles",
    "formula_trace",
    "dictionary_diagnostics",
    "context_detail",
    "final_exports",
]


def _as_dict(x: Any) -> Dict[str, Any]:
    if x is None:
        return {}
    if isinstance(x, dict):
        return x
    try:
        return dict(x)
    except Exception:
        return {}


def _as_df(v: Any) -> pd.DataFrame:
    if isinstance(v, pd.DataFrame):
        return v
    return pd.DataFrame()


def _has_df(ss: Dict[str, Any], key: str) -> bool:
    df = _as_df(ss.get(key))
    return not df.empty


def _has_any_df(ss: Dict[str, Any], keys: List[str]) -> bool:
    return any(_has_df(ss, k) for k in keys)


def _safe_list(v: Any) -> List[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    return [str(v)] if str(v).strip() else []


def _diag_warnings(ss: Dict[str, Any], key: str) -> List[str]:
    obj = ss.get(key)
    if obj is None:
        return []
    if isinstance(obj, dict):
        return _safe_list(obj.get("warnings"))
    if hasattr(obj, "warnings"):
        try:
            return _safe_list(getattr(obj, "warnings"))
        except Exception:
            return []
    return []


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_pipeline_stage_specs() -> List[dict]:
    return [
        {
            "stage_id": "corpus_diagnostics",
            "stage_name": "Corpus Diagnostics",
            "required_inputs": ["corpus_inventory|uploaded_files|best_dataframe"],
            "outputs_expected": ["corpus_diag", "corpus_diag_export_paths"],
            "output_keys": ["corpus_diag", "corpus_diag_export_paths"],
            "run_hint": "Загрузите корпус и запустите диагностику.",
        },
        {
            "stage_id": "stratification",
            "stage_name": "Stratification",
            "required_inputs": ["corpus_inventory|corpus_diag"],
            "outputs_expected": ["stratified_corpus_df", "stratification_diag"],
            "output_keys": ["stratified_corpus_df", "stratification_diag"],
            "run_hint": "Сформируйте аналитический корпус (stratified/full/2026).",
        },
        {
            "stage_id": "agency_origin",
            "stage_name": "Agency Origin",
            "required_inputs": ["dataframe_with_text_or_text_clean"],
            "outputs_expected": ["agency_origin_df", "agency_origin_diag"],
            "output_keys": ["agency_origin_df", "agency_origin_diag"],
            "run_hint": "Запустите определение agency origin.",
        },
        {
            "stage_id": "canonical_referents",
            "stage_name": "Canonical Referents",
            "required_inputs": ["dataframe_with_matched_term_or_text"],
            "outputs_expected": ["referent_mapping_df", "referent_mapping_diag"],
            "output_keys": ["referent_mapping_df", "referent_mapping_diag"],
            "run_hint": "Запустите нормализацию референтов.",
        },
        {
            "stage_id": "salience",
            "stage_name": "Salience",
            "required_inputs": ["dataframe_with_context_text"],
            "outputs_expected": ["salience_df", "salience_diag"],
            "output_keys": ["salience_df", "salience_diag"],
            "run_hint": "Рассчитайте S_r и valid_for_aggregation.",
        },
        {
            "stage_id": "cleaning",
            "stage_name": "Cleaning",
            "required_inputs": ["dataframe_with_raw_text"],
            "outputs_expected": ["cleaning_df", "cleaning_diag"],
            "output_keys": ["cleaning_df", "cleaning_diag"],
            "run_hint": "Выполните очистку текстов.",
        },
        {
            "stage_id": "calibration_percentiles",
            "stage_name": "Calibration / Percentiles",
            "required_inputs": ["dataframe_with_indicators", "calibration_df_optional"],
            "outputs_expected": ["percentile_enriched_df", "percentile_diag"],
            "output_keys": ["percentile_enriched_df", "percentile_diag"],
            "run_hint": "Проверьте калибровку и рассчитайте процентили.",
        },
        {
            "stage_id": "formula_trace",
            "stage_name": "Formula Trace",
            "required_inputs": ["dataframe_with_indicators"],
            "outputs_expected": ["formula_trace_df", "formula_trace_diag"],
            "output_keys": ["formula_trace_df", "formula_trace_diag"],
            "run_hint": "Сгенерируйте формульные подстановки.",
        },
        {
            "stage_id": "dictionary_diagnostics",
            "stage_name": "Dictionary Diagnostics",
            "required_inputs": ["dictionary_dir_optional"],
            "outputs_expected": ["dictionary_diag"],
            "output_keys": ["dictionary_diag", "dictionary_export_paths"],
            "run_hint": "Проверьте маркерную базу.",
        },
        {
            "stage_id": "context_detail",
            "stage_name": "Context Detail",
            "required_inputs": ["dataframe_with_text_and_metadata"],
            "outputs_expected": ["context_detail_df", "context_detail_diag"],
            "output_keys": ["context_detail_df", "context_detail_diag"],
            "run_hint": "Постройте детальный просмотр контекстов.",
        },
        {
            "stage_id": "final_exports",
            "stage_name": "Final Exports",
            "required_inputs": ["best_available_dataframe"],
            "outputs_expected": ["final_export_paths", "final_export_diag"],
            "output_keys": ["final_export_paths", "final_export_diag"],
            "run_hint": "Соберите финальный пакет анализа.",
        },
    ]


def _best_df_name(ss: Dict[str, Any]) -> str:
    for name in [
        "context_detail_df",
        "formula_trace_df",
        "percentile_enriched_df",
        "salience_df",
        "referent_mapping_df",
        "agency_origin_df",
        "cleaning_df",
        "stratified_corpus_df",
        "corpus_inventory",
    ]:
        if _has_df(ss, name):
            return name
    return "none"


def _available_layer_keys(ss: Dict[str, Any]) -> List[str]:
    layers = []
    for key in [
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
        "final_export_diag",
    ]:
        if ss.get(key) is not None:
            layers.append(key)
    return layers


def determine_stage_status(stage_spec: dict, session_state_or_dict) -> dict:
    ss = _as_dict(session_state_or_dict)
    stage_id = stage_spec.get("stage_id", "unknown")

    available_inputs: List[str] = []
    missing_inputs: List[str] = []
    outputs_available: List[str] = []
    warnings: List[str] = []
    critical_issues: List[str] = []

    if stage_id == "corpus_diagnostics":
        has_input = _has_any_df(ss, ["corpus_inventory", "stratified_corpus_df", "cleaning_df", "agency_origin_df", "referent_mapping_df", "salience_df"]) 
        if has_input:
            available_inputs.append("corpus_dataframe")
        else:
            missing_inputs.append("corpus_dataframe")
        if ss.get("corpus_diag") is not None:
            outputs_available.append("corpus_diag")
        if isinstance(ss.get("corpus_diag_export_paths"), dict) and ss.get("corpus_diag_export_paths"):
            outputs_available.append("corpus_diag_export_paths")

    elif stage_id == "stratification":
        if _has_df(ss, "corpus_inventory") or ss.get("corpus_diag") is not None:
            available_inputs.append("corpus_inventory_or_corpus_diag")
        else:
            missing_inputs.append("corpus_inventory_or_corpus_diag")
        if _has_df(ss, "stratified_corpus_df"):
            outputs_available.append("stratified_corpus_df")
        if ss.get("stratification_diag") is not None:
            outputs_available.append("stratification_diag")

    elif stage_id == "agency_origin":
        if _has_any_df(ss, ["stratified_corpus_df", "corpus_inventory", "cleaning_df", "salience_df"]):
            available_inputs.append("dataframe_with_text")
        else:
            missing_inputs.append("dataframe_with_text")
        if _has_df(ss, "agency_origin_df"):
            outputs_available.append("agency_origin_df")
        if ss.get("agency_origin_diag") is not None:
            outputs_available.append("agency_origin_diag")

    elif stage_id == "canonical_referents":
        if _has_any_df(ss, ["agency_origin_df", "stratified_corpus_df", "corpus_inventory", "salience_df"]):
            available_inputs.append("dataframe_with_referent_or_text")
        else:
            missing_inputs.append("dataframe_with_referent_or_text")
        if _has_df(ss, "referent_mapping_df"):
            outputs_available.append("referent_mapping_df")
        if ss.get("referent_mapping_diag") is not None:
            outputs_available.append("referent_mapping_diag")

    elif stage_id == "salience":
        if _has_any_df(ss, ["referent_mapping_df", "agency_origin_df", "stratified_corpus_df", "corpus_inventory"]):
            available_inputs.append("dataframe_with_context")
        else:
            missing_inputs.append("dataframe_with_context")
        if _has_df(ss, "salience_df"):
            outputs_available.append("salience_df")
        if ss.get("salience_diag") is not None:
            outputs_available.append("salience_diag")

    elif stage_id == "cleaning":
        if _has_any_df(ss, ["salience_df", "referent_mapping_df", "agency_origin_df", "stratified_corpus_df", "corpus_inventory"]):
            available_inputs.append("dataframe_with_text")
        else:
            missing_inputs.append("dataframe_with_text")
        if _has_df(ss, "cleaning_df"):
            outputs_available.append("cleaning_df")
        if ss.get("cleaning_diag") is not None:
            outputs_available.append("cleaning_diag")

    elif stage_id == "calibration_percentiles":
        if _has_any_df(ss, ["salience_df", "referent_mapping_df", "agency_origin_df", "cleaning_df", "stratified_corpus_df"]):
            available_inputs.append("dataframe_with_indicators_possible")
        else:
            missing_inputs.append("dataframe_with_indicators_possible")
        if _has_df(ss, "percentile_enriched_df"):
            outputs_available.append("percentile_enriched_df")
        if ss.get("percentile_diag") is not None:
            outputs_available.append("percentile_diag")
        if _has_df(ss, "calibration_df"):
            available_inputs.append("calibration_df")

    elif stage_id == "formula_trace":
        if _has_any_df(ss, ["percentile_enriched_df", "salience_df", "referent_mapping_df", "cleaning_df", "stratified_corpus_df"]):
            available_inputs.append("dataframe_with_indicators")
        else:
            missing_inputs.append("dataframe_with_indicators")
        if _has_df(ss, "formula_trace_df"):
            outputs_available.append("formula_trace_df")
        if ss.get("formula_trace_diag") is not None:
            outputs_available.append("formula_trace_diag")

    elif stage_id == "dictionary_diagnostics":
        available_inputs.append("dictionary_dir_optional")
        if ss.get("dictionary_diag") is not None:
            outputs_available.append("dictionary_diag")

    elif stage_id == "context_detail":
        if _has_any_df(ss, ["formula_trace_df", "percentile_enriched_df", "salience_df", "referent_mapping_df", "agency_origin_df", "cleaning_df", "stratified_corpus_df", "corpus_inventory"]):
            available_inputs.append("dataframe_with_text_and_metadata")
        else:
            missing_inputs.append("dataframe_with_text_and_metadata")
        if _has_df(ss, "context_detail_df"):
            outputs_available.append("context_detail_df")
        if ss.get("context_detail_diag") is not None:
            outputs_available.append("context_detail_diag")

    elif stage_id == "final_exports":
        if _best_df_name(ss) != "none":
            available_inputs.append("best_available_dataframe")
        else:
            missing_inputs.append("best_available_dataframe")
        if isinstance(ss.get("final_export_paths"), dict) and ss.get("final_export_paths"):
            outputs_available.append("final_export_paths")
        if ss.get("final_export_diag") is not None:
            outputs_available.append("final_export_diag")

    outputs_expected = stage_spec.get("outputs_expected", []) or []
    all_outputs_present = all(any(exp == got or exp in got for got in outputs_available) for exp in outputs_expected)
    can_run = len(missing_inputs) == 0

    diag_key_map = {
        "corpus_diagnostics": "corpus_diag",
        "stratification": "stratification_diag",
        "agency_origin": "agency_origin_diag",
        "canonical_referents": "referent_mapping_diag",
        "salience": "salience_diag",
        "cleaning": "cleaning_diag",
        "calibration_percentiles": "percentile_diag",
        "formula_trace": "formula_trace_diag",
        "dictionary_diagnostics": "dictionary_diag",
        "context_detail": "context_detail_diag",
        "final_exports": "final_export_diag",
    }
    diag_key = diag_key_map.get(stage_id)
    if diag_key:
        warnings.extend(_diag_warnings(ss, diag_key))

    if all_outputs_present:
        status = "completed_with_warnings" if warnings else "completed"
    elif can_run:
        status = "ready"
    else:
        status = "blocked"

    if status == "blocked" and missing_inputs:
        critical_issues.append(f"Missing inputs: {', '.join(missing_inputs)}")

    return {
        "stage_id": stage_id,
        "stage_name": stage_spec.get("stage_name", stage_id),
        "status": status,
        "required_inputs": stage_spec.get("required_inputs", []),
        "available_inputs": available_inputs,
        "missing_inputs": missing_inputs,
        "outputs_expected": outputs_expected,
        "outputs_available": outputs_available,
        "warnings": warnings,
        "critical_issues": critical_issues,
        "can_run": can_run,
        "last_run_at": _now_iso() if status.startswith("completed") else "",
        "recommended_action": stage_spec.get("run_hint", ""),
    }


def compute_quality_gates(session_state_or_dict) -> dict:
    ss = _as_dict(session_state_or_dict)

    best_df_name = _best_df_name(ss)
    best_df = _as_df(ss.get(best_df_name)) if best_df_name != "none" else pd.DataFrame()

    gates: List[Dict[str, Any]] = []

    def add(gid: int, name: str, status: str, evidence: str, message: str, action: str) -> None:
        gates.append(
            {
                "gate_id": gid,
                "gate_name": name,
                "status": status,
                "evidence": evidence,
                "message": message,
                "recommended_action": action,
            }
        )

    g1_pass = _has_any_df(ss, ["corpus_inventory", "stratified_corpus_df", "agency_origin_df", "referent_mapping_df", "salience_df", "cleaning_df", "percentile_enriched_df", "formula_trace_df", "context_detail_df"]) 
    add(1, "Corpus loaded", "pass" if g1_pass else "fail", f"best_df={best_df_name}", "Корпус должен быть загружен.", "Загрузите корпус и запустите анализ.")

    g2_pass = ss.get("corpus_diag") is not None
    add(2, "Corpus diagnostics completed", "pass" if g2_pass else "fail", f"corpus_diag={'yes' if g2_pass else 'no'}", "Диагностика корпуса обязательна.", "Запустите диагностику корпуса.")

    g3_pass = ss.get("stratification_diag") is not None or ss.get("corpus_diag") is not None
    add(3, "Source bias assessed", "pass" if g3_pass else "fail", "stratification_diag/corpus_diag", "Нужен контроль source bias.", "Выполните стратификацию и проверьте source bias.")

    g4_pass = ss.get("agency_origin_diag") is not None
    add(4, "Agency origin assessed", "pass" if g4_pass else "warn", f"agency_origin_diag={'yes' if g4_pass else 'no'}", "Желателен контроль agency-origin.", "Запустите Agency Origin stage.")

    has_canonical_col = not best_df.empty and ("canonical_ref_country" in best_df.columns)
    g5_pass = ss.get("referent_mapping_diag") is not None or has_canonical_col
    add(5, "Canonical referents mapped", "pass" if g5_pass else "fail", f"canonical_col={'yes' if has_canonical_col else 'no'}", "Нужна каноническая нормализация референтов.", "Запустите Canonical Referents stage.")

    has_sr = not best_df.empty and ("S_r" in best_df.columns)
    g6_pass = ss.get("salience_diag") is not None or has_sr
    add(6, "Salience calculated", "pass" if g6_pass else "fail", f"S_r_col={'yes' if has_sr else 'no'}", "Нужна salience-разметка.", "Запустите Salience stage.")

    has_valid = not best_df.empty and ("valid_for_aggregation" in best_df.columns)
    g7_status = "pass" if has_valid else ("warn" if has_sr else "fail")
    add(7, "Technical mentions controlled", g7_status, f"valid_for_aggregation={'yes' if has_valid else 'no'}", "S_r=0 должны контролироваться в агрегатах.", "Проверьте valid_for_aggregation/S_r.")

    has_clean = not best_df.empty and ("text_clean" in best_df.columns)
    g8_pass = ss.get("cleaning_diag") is not None or has_clean
    add(8, "Text cleaning completed", "pass" if g8_pass else "warn", f"text_clean={'yes' if has_clean else 'no'}", "Очистка текста желательна для плотностных индексов.", "Запустите Cleaning stage.")

    pct_cols = []
    if not best_df.empty:
        pct_cols = [c for c in best_df.columns if str(c).endswith("_calibration_percentile") or str(c).endswith("_internal_percentile")]
    has_pct = ss.get("percentile_diag") is not None or len(pct_cols) > 0
    only_internal = False
    if not best_df.empty and "percentile_base" in best_df.columns:
        vals = {str(v) for v in best_df["percentile_base"].dropna().astype(str).unique().tolist()}
        if vals and all("internal" in x for x in vals):
            only_internal = True
    g9_status = "pass" if has_pct and not only_internal else ("warn" if has_pct else "fail")
    add(9, "Calibration or internal percentiles available", g9_status, f"pct_cols={len(pct_cols)}", "Калибровочные процентили предпочтительны, internal — вспомогательные.", "Загрузите calibration corpus или используйте internal с оговоркой.")

    has_trace_col = not best_df.empty and ("formula_trace_json" in best_df.columns)
    g10_pass = ss.get("formula_trace_diag") is not None or has_trace_col
    add(10, "Formula trace available", "pass" if g10_pass else "warn", f"formula_trace_json={'yes' if has_trace_col else 'no'}", "Формульная проверка повышает воспроизводимость.", "Запустите Formula Trace stage.")

    g11_status = "pass" if ss.get("dictionary_diag") is not None else "warn"
    add(11, "Dictionary diagnostics completed", g11_status, f"dictionary_diag={'yes' if ss.get('dictionary_diag') is not None else 'no'}", "Аудит словарей желателен.", "Запустите Dictionary Diagnostics stage.")

    has_ctx_json = not best_df.empty and ("context_detail_json" in best_df.columns)
    g12_pass = ss.get("context_detail_diag") is not None or has_ctx_json
    add(12, "Context detail available", "pass" if g12_pass else "warn", f"context_detail_json={'yes' if has_ctx_json else 'no'}", "Нужен аудиторский просмотр контекстов.", "Запустите Context Detail stage.")

    has_final_exports = isinstance(ss.get("final_export_paths"), dict) and bool(ss.get("final_export_paths"))
    add(13, "Final exports created", "pass" if has_final_exports else "warn", f"final_export_paths={'yes' if has_final_exports else 'no'}", "Финальный пакет нужен для диссертационных таблиц/приложений.", "Соберите Final Analysis Package.")

    gates_df = pd.DataFrame(gates)
    return {
        "quality_gates": gates_df,
        "warnings": [str(m) for m in gates_df[gates_df["status"].astype(str).eq("warn")]["message"].tolist()],
        "fails": [str(m) for m in gates_df[gates_df["status"].astype(str).eq("fail")]["message"].tolist()],
    }


def compute_overall_readiness(quality_gates, pipeline_state) -> dict:
    gates_df = quality_gates.get("quality_gates", pd.DataFrame()) if isinstance(quality_gates, dict) else pd.DataFrame()
    state = pipeline_state or {}

    fails = []
    warns = []
    if isinstance(gates_df, pd.DataFrame) and not gates_df.empty:
        fails = gates_df[gates_df["status"].astype(str).eq("fail")]["gate_name"].astype(str).tolist()
        warns = gates_df[gates_df["status"].astype(str).eq("warn")]["gate_name"].astype(str).tolist()

    g = {int(r["gate_id"]): str(r["status"]) for _, r in gates_df.iterrows()} if isinstance(gates_df, pd.DataFrame) and not gates_df.empty else {}

    if g.get(1) == "fail" or g.get(2) == "fail":
        level = "not_ready"
        label_ru = "не готово"
        explanation = "Корпус или базовая диагностика отсутствуют."
    else:
        key_completed = all(g.get(i) == "pass" for i in [3, 4, 5, 6, 7, 8])
        advanced_available = all(g.get(i) in {"pass", "warn"} for i in [9, 10, 11, 12])
        final_done = g.get(13) == "pass"

        if key_completed and advanced_available and final_done:
            level = "ready_for_final_export"
            label_ru = "готово к финальному экспорту"
            explanation = "Ключевые слои и финальный пакет экспортов доступны."
        elif key_completed and advanced_available:
            level = "ready_for_dissertation_tables"
            label_ru = "готово для диссертационных таблиц"
            explanation = "Ключевые аналитические и audit-слои в основном завершены."
        elif key_completed:
            level = "ready_for_exploratory_analysis"
            label_ru = "готово для исследовательского анализа"
            explanation = "Базовые аналитические слои доступны, но часть audit-слоёв неполна."
        else:
            completed_n = len(state.get("completed_stages", [])) if isinstance(state, dict) else 0
            level = "partial" if completed_n > 0 else "not_ready"
            label_ru = "частично готово" if completed_n > 0 else "не готово"
            explanation = "Pipeline выполнен частично; есть блокирующие этапы."

    blockers = fails
    recommended_next_steps: List[str] = []
    if fails:
        recommended_next_steps.extend([f"Закрыть fail gate: {x}" for x in fails])
    if not fails and warns:
        recommended_next_steps.extend([f"Проверить warn gate: {x}" for x in warns[:5]])
    if not recommended_next_steps:
        recommended_next_steps.append("Поддерживать воспроизводимость: сохранить exports и checklist.")

    return {
        "readiness_level": level,
        "readiness_label_ru": label_ru,
        "explanation": explanation,
        "blockers": blockers,
        "recommended_next_steps": recommended_next_steps,
    }


def inspect_pipeline_state(session_state_or_dict) -> dict:
    ss = _as_dict(session_state_or_dict)
    specs = get_pipeline_stage_specs()
    stages = [determine_stage_status(sp, ss) for sp in specs]

    completed = [s["stage_id"] for s in stages if str(s.get("status", "")).startswith("completed")]
    blocked = [s["stage_id"] for s in stages if s.get("status") == "blocked"]
    warnings = []
    critical_blockers = []
    for s in stages:
        warnings.extend(_safe_list(s.get("warnings")))
        critical_blockers.extend(_safe_list(s.get("critical_issues")))

    available_layers = _available_layer_keys(ss)
    missing_layers = [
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
        "final_export_diag",
    ]
    missing_layers = [x for x in missing_layers if x not in available_layers]

    best_name = _best_df_name(ss)

    # provisional readiness; refined later by gates
    if best_name == "none":
        overall = "not_ready"
    elif blocked:
        overall = "partial"
    else:
        overall = "ready_for_exploratory_analysis"

    return {
        "stages": stages,
        "completed_stages": completed,
        "blocked_stages": blocked,
        "available_layers": available_layers,
        "missing_layers": missing_layers,
        "best_available_df_name": best_name,
        "overall_readiness": overall,
        "critical_blockers": list(dict.fromkeys([x for x in critical_blockers if x])),
        "warnings": list(dict.fromkeys([x for x in warnings if x])),
    }


def build_pipeline_checklist(pipeline_state, quality_gates) -> pd.DataFrame:
    state = pipeline_state or {}
    gates_df = quality_gates.get("quality_gates", pd.DataFrame()) if isinstance(quality_gates, dict) else pd.DataFrame()

    rows: List[Dict[str, Any]] = []
    if isinstance(gates_df, pd.DataFrame) and not gates_df.empty:
        for _, r in gates_df.sort_values(by=["gate_id"]).iterrows():
            rows.append(
                {
                    "order": int(r.get("gate_id", 0)),
                    "item": str(r.get("gate_name", "")),
                    "status": str(r.get("status", "")),
                    "evidence": str(r.get("evidence", "")),
                    "recommended_action": str(r.get("recommended_action", "")),
                    "required_for_dissertation": bool(int(r.get("gate_id", 0)) <= 12),
                }
            )

    # Add stage completion checklist
    stage_status = {s.get("stage_id"): s.get("status") for s in state.get("stages", [])}
    for i, sid in enumerate(PIPELINE_STAGES_ORDER, start=100):
        rows.append(
            {
                "order": i,
                "item": f"stage::{sid}",
                "status": str(stage_status.get(sid, "not_started")),
                "evidence": "session_state",
                "recommended_action": "run stage button if needed",
                "required_for_dissertation": sid not in {"dictionary_diagnostics"},
            }
        )

    return pd.DataFrame(rows)


def generate_pipeline_audit_report(pipeline_state, quality_gates, readiness) -> str:
    state = pipeline_state or {}
    gates_df = quality_gates.get("quality_gates", pd.DataFrame()) if isinstance(quality_gates, dict) else pd.DataFrame()
    readiness = readiness or {}

    lines = [
        "# Pipeline Audit Report",
        "",
        "Pipeline audit не изменяет результаты анализа, а проверяет воспроизводимость и полноту исследовательского workflow. Его задача — показать, какие этапы подготовки корпуса, нормализации референтов, контроля источников, очистки текста, калибровки, формульной проверки и итогового экспорта уже выполнены, а какие требуют ручной проверки.",
        "",
        "## 1. Pipeline overview",
        f"- Best available dataframe: {state.get('best_available_df_name', 'none')}",
        f"- Overall readiness (pre-gates): {state.get('overall_readiness', 'unknown')}",
        "",
        "## 2. Completed stages",
    ]

    completed = state.get("completed_stages", []) or []
    if completed:
        lines.extend([f"- {x}" for x in completed])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 3. Blocked stages",
    ])
    blocked = state.get("blocked_stages", []) or []
    if blocked:
        lines.extend([f"- {x}" for x in blocked])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 4. Available layers",
    ])
    available_layers = state.get("available_layers", []) or []
    if available_layers:
        lines.extend([f"- {x}" for x in available_layers])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 5. Missing layers",
    ])
    missing_layers = state.get("missing_layers", []) or []
    if missing_layers:
        lines.extend([f"- {x}" for x in missing_layers])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 6. Quality gates",
    ])
    if isinstance(gates_df, pd.DataFrame) and not gates_df.empty:
        for _, r in gates_df.sort_values(by=["gate_id"]).iterrows():
            lines.append(f"- Gate {int(r['gate_id'])}: {r['gate_name']} -> {r['status']}")
    else:
        lines.append("- no gates")

    lines.extend([
        "",
        "## 7. Critical blockers",
    ])
    blockers = readiness.get("blockers", []) or []
    if blockers:
        lines.extend([f"- {x}" for x in blockers])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 8. Warnings",
    ])
    warns = state.get("warnings", []) or []
    if warns:
        lines.extend([f"- {x}" for x in warns[:50]])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 9. Readiness assessment",
        f"- Level: {readiness.get('readiness_level', 'unknown')} ({readiness.get('readiness_label_ru', 'n/a')})",
        f"- Explanation: {readiness.get('explanation', '')}",
        "",
        "## 10. Recommended next steps",
    ])

    steps = readiness.get("recommended_next_steps", []) or []
    if steps:
        lines.extend([f"- {x}" for x in steps])
    else:
        lines.append("- none")

    lines.extend([
        "",
        "## 11. Manual checks before dissertation use",
        "- Проверить строки с missing canonical_ref_country/S_r/text_clean.",
        "- Проверить source bias и coverage по media_country × canonical_ref_country.",
        "- Проверить percentile base (calibration vs internal).",
        "- Проверить formula trace warnings и технические упоминания (S_r=0).",
    ])

    return "\n".join(lines) + "\n"


def export_pipeline_audit_outputs(pipeline_state, quality_gates, readiness, output_dir) -> dict:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    state = pipeline_state or {}
    gates_df = quality_gates.get("quality_gates", pd.DataFrame()) if isinstance(quality_gates, dict) else pd.DataFrame()
    checklist = build_pipeline_checklist(state, quality_gates)
    report = generate_pipeline_audit_report(state, quality_gates, readiness)

    paths: Dict[str, Path] = {}

    p_state_json = out / "pipeline_state.json"
    p_state_json.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["pipeline_state_json"] = p_state_json

    p_state_xlsx = out / "pipeline_state.xlsx"
    with pd.ExcelWriter(p_state_xlsx, engine="openpyxl") as xw:
        pd.DataFrame(state.get("stages", [])).to_excel(xw, sheet_name="stages", index=False)
        pd.DataFrame({"completed_stages": state.get("completed_stages", [])}).to_excel(xw, sheet_name="completed", index=False)
        pd.DataFrame({"blocked_stages": state.get("blocked_stages", [])}).to_excel(xw, sheet_name="blocked", index=False)
    paths["pipeline_state_xlsx"] = p_state_xlsx

    p_gates_xlsx = out / "quality_gates.xlsx"
    with pd.ExcelWriter(p_gates_xlsx, engine="openpyxl") as xw:
        gates_df.to_excel(xw, sheet_name="quality_gates", index=False)
    paths["quality_gates_xlsx"] = p_gates_xlsx

    p_readiness_json = out / "readiness_assessment.json"
    p_readiness_json.write_text(json.dumps(readiness or {}, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["readiness_assessment_json"] = p_readiness_json

    p_report_md = out / "pipeline_audit_report.md"
    p_report_md.write_text(report, encoding="utf-8")
    paths["pipeline_audit_report_md"] = p_report_md

    p_checklist_csv = out / "pipeline_checklist.csv"
    checklist.to_csv(p_checklist_csv, index=False, encoding="utf-8")
    paths["pipeline_checklist_csv"] = p_checklist_csv

    return {k: str(v) for k, v in paths.items()}


def run_small_sample_smoke_test(df: pd.DataFrame, max_rows: int = 25) -> dict:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return {
            "smoke_test_status": "failed",
            "stages_tested": [],
            "errors": ["Input dataframe is empty."],
            "warnings": [],
            "sample_size": 0,
        }

    sample = df.head(int(max_rows)).copy()
    errors: List[str] = []
    warnings: List[str] = []
    tested: List[Dict[str, Any]] = []

    def run_stage(name: str, fn):
        try:
            fn()
            tested.append({"stage": name, "status": "ok"})
        except Exception as exc:
            tested.append({"stage": name, "status": "failed", "error": str(exc)})
            errors.append(f"{name}: {exc}")

    def stage_cleaning():
        if add_clean_text_columns is None:
            warnings.append("cleaning module unavailable")
            return
        _ = add_clean_text_columns(sample.copy(), overwrite_text_clean=False, aggressive=False)

    def stage_agency():
        if add_agency_origin_columns is None:
            warnings.append("agency_origin module unavailable")
            return
        work = sample.copy()
        if "text" not in work.columns:
            if "context_text" in work.columns:
                work["text"] = work["context_text"].astype(str)
            elif "text_clean" in work.columns:
                work["text"] = work["text_clean"].astype(str)
            else:
                work["text"] = ""
        _ = add_agency_origin_columns(work)

    def stage_referents():
        if add_canonical_referent_columns is None:
            warnings.append("referents module unavailable")
            return
        _ = add_canonical_referent_columns(sample.copy(), search_in_text_if_missing=True)

    def stage_salience():
        if add_salience_columns is None:
            warnings.append("salience module unavailable")
            return
        _ = add_salience_columns(sample.copy())

    def stage_formula_trace():
        if add_formula_trace_columns is None or build_formula_traces_for_row is None:
            warnings.append("formula_trace module unavailable")
            return
        w = add_formula_trace_columns(sample.copy())
        if not w.empty:
            _ = build_formula_traces_for_row(w.iloc[0], scope="context")

    def stage_context_detail():
        if build_context_details_df is None:
            warnings.append("context_detail module unavailable")
            return
        _ = build_context_details_df(sample.copy())

    run_stage("cleaning", stage_cleaning)
    run_stage("agency_origin", stage_agency)
    run_stage("canonical_referents", stage_referents)
    run_stage("salience", stage_salience)
    run_stage("formula_trace", stage_formula_trace)
    run_stage("context_detail", stage_context_detail)

    status = "passed" if not errors else "failed"
    if status == "passed" and warnings:
        status = "passed_with_warnings"

    return {
        "smoke_test_status": status,
        "stages_tested": tested,
        "errors": errors,
        "warnings": warnings,
        "sample_size": int(len(sample)),
    }


def export_smoke_test_report(smoke_test_result: dict, output_dir) -> dict:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    res = smoke_test_result or {}
    p_json = out / "smoke_test_result.json"
    p_json.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Smoke Test Report",
        "",
        f"- Status: {res.get('smoke_test_status', 'unknown')}",
        f"- Sample size: {res.get('sample_size', 0)}",
        "",
        "## Tested stages",
    ]
    for st in res.get("stages_tested", []) or []:
        lines.append(f"- {st.get('stage')}: {st.get('status')}")
    if res.get("errors"):
        lines.append("\n## Errors")
        lines.extend([f"- {x}" for x in res.get("errors", [])])
    if res.get("warnings"):
        lines.append("\n## Warnings")
        lines.extend([f"- {x}" for x in res.get("warnings", [])])

    p_md = out / "smoke_test_report.md"
    p_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "smoke_test_result_json": str(p_json),
        "smoke_test_report_md": str(p_md),
    }
