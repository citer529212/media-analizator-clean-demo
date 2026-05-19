#!/usr/bin/env python3
from __future__ import annotations

import csv
import html
import hashlib
import io
import json
import re
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from docx import Document
from pypdf import PdfReader
try:
    from corpus_analyzer_webapp.formula_traces import build_context_formula_traces, traces_to_dataframe
except Exception:
    from formula_traces import build_context_formula_traces, traces_to_dataframe
try:
    from core.corpus_diagnostics import (
        compute_corpus_diagnostics,
        export_corpus_diagnostics,
        load_corpus_inventory,
    )
except Exception:
    compute_corpus_diagnostics = None
    export_corpus_diagnostics = None
    load_corpus_inventory = None
try:
    from core.stratification import (
        compute_sample_diagnostics,
        compute_source_weights,
        create_2026_expanded_slice,
        create_full_corpus_view,
        create_stratified_sample,
        export_stratification_outputs,
    )
except Exception:
    compute_sample_diagnostics = None
    compute_source_weights = None
    create_2026_expanded_slice = None
    create_full_corpus_view = None
    create_stratified_sample = None
    export_stratification_outputs = None
try:
    from core.agency_origin import (
        add_agency_origin_columns,
        compute_agency_origin_diagnostics,
        export_agency_origin_outputs,
    )
except Exception:
    add_agency_origin_columns = None
    compute_agency_origin_diagnostics = None
    export_agency_origin_outputs = None
try:
    from core.referents import (
        add_canonical_referent_columns,
        compute_referent_mapping_diagnostics,
        export_referent_mapping_outputs,
    )
except Exception:
    add_canonical_referent_columns = None
    compute_referent_mapping_diagnostics = None
    export_referent_mapping_outputs = None
try:
    from core.salience import (
        add_salience_columns,
        compute_salience_diagnostics,
        export_salience_outputs,
        filter_valid_analytical_contexts,
    )
except Exception:
    add_salience_columns = None
    compute_salience_diagnostics = None
    export_salience_outputs = None
    filter_valid_analytical_contexts = None
try:
    from core.cleaning import (
        add_clean_text_columns,
        compute_cleaning_diagnostics,
        export_cleaning_outputs,
    )
except Exception:
    add_clean_text_columns = None
    compute_cleaning_diagnostics = None
    export_cleaning_outputs = None
try:
    from core.calibration import (
        add_internal_percentiles as stage7_add_internal_percentiles,
        compare_against_calibration as stage7_compare_against_calibration,
        compute_calibration_distributions as stage7_compute_calibration_distributions,
        compute_percentile_diagnostics as stage7_compute_percentile_diagnostics,
        export_calibration_outputs as stage7_export_calibration_outputs,
        load_calibration_corpus as stage7_load_calibration_corpus,
        validate_calibration_corpus as stage7_validate_calibration_corpus,
    )
except Exception:
    stage7_load_calibration_corpus = None
    stage7_validate_calibration_corpus = None
    stage7_compute_calibration_distributions = None
    stage7_compare_against_calibration = None
    stage7_add_internal_percentiles = None
    stage7_compute_percentile_diagnostics = None
    stage7_export_calibration_outputs = None
try:
    from core.formula_trace import (
        add_formula_trace_columns as stage8_add_formula_trace_columns,
        build_aggregate_formula_traces as stage8_build_aggregate_formula_traces,
        build_formula_traces_for_row as stage8_build_formula_traces_for_row,
        compute_formula_trace_diagnostics as stage8_compute_formula_trace_diagnostics,
        export_formula_trace_outputs as stage8_export_formula_trace_outputs,
    )
except Exception:
    stage8_add_formula_trace_columns = None
    stage8_build_aggregate_formula_traces = None
    stage8_build_formula_traces_for_row = None
    stage8_compute_formula_trace_diagnostics = None
    stage8_export_formula_trace_outputs = None
try:
    from core.dictionary_diagnostics import (
        compute_dictionary_diagnostics as stage9_compute_dictionary_diagnostics,
        export_dictionary_diagnostics as stage9_export_dictionary_diagnostics,
    )
except Exception:
    stage9_compute_dictionary_diagnostics = None
    stage9_export_dictionary_diagnostics = None
try:
    from core.context_detail import (
        build_context_detail as stage10_build_context_detail,
        build_context_details_df as stage10_build_context_details_df,
        compute_context_detail_diagnostics as stage10_compute_context_detail_diagnostics,
        export_context_detail_outputs as stage10_export_context_detail_outputs,
        filter_contexts_for_review as stage10_filter_contexts_for_review,
        get_row_identifier as stage10_get_row_identifier,
    )
except Exception:
    stage10_build_context_detail = None
    stage10_build_context_details_df = None
    stage10_compute_context_detail_diagnostics = None
    stage10_export_context_detail_outputs = None
    stage10_filter_contexts_for_review = None
    stage10_get_row_identifier = None
try:
    from core.final_exports import (
        build_full_export_package as stage12_build_full_export_package,
    )
except Exception:
    stage12_build_full_export_package = None
try:
    from core.pipeline_orchestrator import (
        build_pipeline_checklist as stage13_build_pipeline_checklist,
        compute_overall_readiness as stage13_compute_overall_readiness,
        compute_quality_gates as stage13_compute_quality_gates,
        export_pipeline_audit_outputs as stage13_export_pipeline_audit_outputs,
        export_smoke_test_report as stage13_export_smoke_test_report,
        generate_pipeline_audit_report as stage13_generate_pipeline_audit_report,
        inspect_pipeline_state as stage13_inspect_pipeline_state,
        run_small_sample_smoke_test as stage13_run_small_sample_smoke_test,
    )
except Exception:
    stage13_build_pipeline_checklist = None
    stage13_compute_overall_readiness = None
    stage13_compute_quality_gates = None
    stage13_export_pipeline_audit_outputs = None
    stage13_export_smoke_test_report = None
    stage13_generate_pipeline_audit_report = None
    stage13_inspect_pipeline_state = None
    stage13_run_small_sample_smoke_test = None
try:
    from core.performance import (
        compute_performance_diagnostics as stage14_compute_performance_diagnostics,
        export_performance_diagnostics as stage14_export_performance_diagnostics,
        performance_smoke_test as stage14_performance_smoke_test,
    )
except Exception:
    stage14_compute_performance_diagnostics = None
    stage14_export_performance_diagnostics = None
    stage14_performance_smoke_test = None

# Reuse your strict analyzer core
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if compute_corpus_diagnostics is None or export_corpus_diagnostics is None or load_corpus_inventory is None:
    try:
        from core.corpus_diagnostics import (
            compute_corpus_diagnostics,
            export_corpus_diagnostics,
            load_corpus_inventory,
        )
    except Exception:
        compute_corpus_diagnostics = None
        export_corpus_diagnostics = None
        load_corpus_inventory = None
if (
    compute_sample_diagnostics is None
    or compute_source_weights is None
    or create_2026_expanded_slice is None
    or create_full_corpus_view is None
    or create_stratified_sample is None
    or export_stratification_outputs is None
):
    try:
        from core.stratification import (
            compute_sample_diagnostics,
            compute_source_weights,
            create_2026_expanded_slice,
            create_full_corpus_view,
            create_stratified_sample,
            export_stratification_outputs,
        )
    except Exception:
        compute_sample_diagnostics = None
        compute_source_weights = None
        create_2026_expanded_slice = None
        create_full_corpus_view = None
        create_stratified_sample = None
        export_stratification_outputs = None
if (
    add_agency_origin_columns is None
    or compute_agency_origin_diagnostics is None
    or export_agency_origin_outputs is None
):
    try:
        from core.agency_origin import (
            add_agency_origin_columns,
            compute_agency_origin_diagnostics,
            export_agency_origin_outputs,
        )
    except Exception:
        add_agency_origin_columns = None
        compute_agency_origin_diagnostics = None
        export_agency_origin_outputs = None
if (
    add_canonical_referent_columns is None
    or compute_referent_mapping_diagnostics is None
    or export_referent_mapping_outputs is None
):
    try:
        from core.referents import (
            add_canonical_referent_columns,
            compute_referent_mapping_diagnostics,
            export_referent_mapping_outputs,
        )
    except Exception:
        add_canonical_referent_columns = None
        compute_referent_mapping_diagnostics = None
        export_referent_mapping_outputs = None
if (
    add_salience_columns is None
    or compute_salience_diagnostics is None
    or export_salience_outputs is None
    or filter_valid_analytical_contexts is None
):
    try:
        from core.salience import (
            add_salience_columns,
            compute_salience_diagnostics,
            export_salience_outputs,
            filter_valid_analytical_contexts,
        )
    except Exception:
        add_salience_columns = None
        compute_salience_diagnostics = None
        export_salience_outputs = None
        filter_valid_analytical_contexts = None
if (
    add_clean_text_columns is None
    or compute_cleaning_diagnostics is None
    or export_cleaning_outputs is None
):
    try:
        from core.cleaning import (
            add_clean_text_columns,
            compute_cleaning_diagnostics,
            export_cleaning_outputs,
        )
    except Exception:
        add_clean_text_columns = None
        compute_cleaning_diagnostics = None
        export_cleaning_outputs = None
if (
    stage7_load_calibration_corpus is None
    or stage7_validate_calibration_corpus is None
    or stage7_compute_calibration_distributions is None
    or stage7_compare_against_calibration is None
    or stage7_add_internal_percentiles is None
    or stage7_compute_percentile_diagnostics is None
    or stage7_export_calibration_outputs is None
):
    try:
        from core.calibration import (
            add_internal_percentiles as stage7_add_internal_percentiles,
            compare_against_calibration as stage7_compare_against_calibration,
            compute_calibration_distributions as stage7_compute_calibration_distributions,
            compute_percentile_diagnostics as stage7_compute_percentile_diagnostics,
            export_calibration_outputs as stage7_export_calibration_outputs,
            load_calibration_corpus as stage7_load_calibration_corpus,
            validate_calibration_corpus as stage7_validate_calibration_corpus,
        )
    except Exception:
        stage7_load_calibration_corpus = None
        stage7_validate_calibration_corpus = None
        stage7_compute_calibration_distributions = None
        stage7_compare_against_calibration = None
        stage7_add_internal_percentiles = None
        stage7_compute_percentile_diagnostics = None
        stage7_export_calibration_outputs = None
if (
    stage8_add_formula_trace_columns is None
    or stage8_build_aggregate_formula_traces is None
    or stage8_build_formula_traces_for_row is None
    or stage8_compute_formula_trace_diagnostics is None
    or stage8_export_formula_trace_outputs is None
):
    try:
        from core.formula_trace import (
            add_formula_trace_columns as stage8_add_formula_trace_columns,
            build_aggregate_formula_traces as stage8_build_aggregate_formula_traces,
            build_formula_traces_for_row as stage8_build_formula_traces_for_row,
            compute_formula_trace_diagnostics as stage8_compute_formula_trace_diagnostics,
            export_formula_trace_outputs as stage8_export_formula_trace_outputs,
        )
    except Exception:
        stage8_add_formula_trace_columns = None
        stage8_build_aggregate_formula_traces = None
        stage8_build_formula_traces_for_row = None
        stage8_compute_formula_trace_diagnostics = None
        stage8_export_formula_trace_outputs = None
if stage9_compute_dictionary_diagnostics is None or stage9_export_dictionary_diagnostics is None:
    try:
        from core.dictionary_diagnostics import (
            compute_dictionary_diagnostics as stage9_compute_dictionary_diagnostics,
            export_dictionary_diagnostics as stage9_export_dictionary_diagnostics,
        )
    except Exception:
        stage9_compute_dictionary_diagnostics = None
        stage9_export_dictionary_diagnostics = None
if (
    stage10_build_context_detail is None
    or stage10_build_context_details_df is None
    or stage10_compute_context_detail_diagnostics is None
    or stage10_export_context_detail_outputs is None
    or stage10_filter_contexts_for_review is None
    or stage10_get_row_identifier is None
):
    try:
        from core.context_detail import (
            build_context_detail as stage10_build_context_detail,
            build_context_details_df as stage10_build_context_details_df,
            compute_context_detail_diagnostics as stage10_compute_context_detail_diagnostics,
            export_context_detail_outputs as stage10_export_context_detail_outputs,
            filter_contexts_for_review as stage10_filter_contexts_for_review,
            get_row_identifier as stage10_get_row_identifier,
        )
    except Exception:
        stage10_build_context_detail = None
        stage10_build_context_details_df = None
        stage10_compute_context_detail_diagnostics = None
        stage10_export_context_detail_outputs = None
        stage10_filter_contexts_for_review = None
        stage10_get_row_identifier = None
if stage12_build_full_export_package is None:
    try:
        from core.final_exports import (
            build_full_export_package as stage12_build_full_export_package,
        )
    except Exception:
        stage12_build_full_export_package = None
if (
    stage13_build_pipeline_checklist is None
    or stage13_compute_overall_readiness is None
    or stage13_compute_quality_gates is None
    or stage13_export_pipeline_audit_outputs is None
    or stage13_export_smoke_test_report is None
    or stage13_generate_pipeline_audit_report is None
    or stage13_inspect_pipeline_state is None
    or stage13_run_small_sample_smoke_test is None
):
    try:
        from core.pipeline_orchestrator import (
            build_pipeline_checklist as stage13_build_pipeline_checklist,
            compute_overall_readiness as stage13_compute_overall_readiness,
            compute_quality_gates as stage13_compute_quality_gates,
            export_pipeline_audit_outputs as stage13_export_pipeline_audit_outputs,
            export_smoke_test_report as stage13_export_smoke_test_report,
            generate_pipeline_audit_report as stage13_generate_pipeline_audit_report,
            inspect_pipeline_state as stage13_inspect_pipeline_state,
            run_small_sample_smoke_test as stage13_run_small_sample_smoke_test,
        )
    except Exception:
        stage13_build_pipeline_checklist = None
        stage13_compute_overall_readiness = None
        stage13_compute_quality_gates = None
        stage13_export_pipeline_audit_outputs = None
        stage13_export_smoke_test_report = None
        stage13_generate_pipeline_audit_report = None
        stage13_inspect_pipeline_state = None
        stage13_run_small_sample_smoke_test = None
if (
    stage14_compute_performance_diagnostics is None
    or stage14_export_performance_diagnostics is None
    or stage14_performance_smoke_test is None
):
    try:
        from core.performance import (
            compute_performance_diagnostics as stage14_compute_performance_diagnostics,
            export_performance_diagnostics as stage14_export_performance_diagnostics,
            performance_smoke_test as stage14_performance_smoke_test,
        )
    except Exception:
        stage14_compute_performance_diagnostics = None
        stage14_export_performance_diagnostics = None
        stage14_performance_smoke_test = None
try:
    from ui.mobile_components import (
        compact_dataframe,
        get_display_limits,
        inject_mobile_css,
        is_compact_mode_enabled,
        render_compact_mode_toggle,
        render_dataframe_safely,
        render_json_expander,
        render_text_preview,
        render_warnings,
    )
except Exception:
    def compact_dataframe(df, compact_mode=True, important_columns=None, max_rows=None, max_cols=None):
        if isinstance(df, pd.DataFrame):
            return df.head(int(max_rows or 100))
        return pd.DataFrame()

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

    def inject_mobile_css():
        return None

    def is_compact_mode_enabled(session_state=None) -> bool:
        if session_state is None:
            session_state = st.session_state
        return bool(session_state.get("compact_mode", False))

    def render_compact_mode_toggle():
        if "compact_mode" not in st.session_state:
            st.session_state["compact_mode"] = False
        st.session_state["compact_mode"] = bool(
            st.checkbox("Компактный режим / Mobile-friendly view", value=st.session_state["compact_mode"])
        )
        return st.session_state["compact_mode"]

    def render_dataframe_safely(df, title=None, compact_mode=True, important_columns=None, key=None):
        if title:
            st.markdown(f"**{title}**")
        if df is None:
            st.info("No data")
            return
        st.dataframe(df.head(100 if compact_mode else 200), use_container_width=True)

    def render_json_expander(obj, title="JSON", compact_mode=True):
        with st.expander(title, expanded=False):
            try:
                st.code(json.dumps(obj, ensure_ascii=False, indent=2), language="json")
            except Exception:
                st.code(str(obj))

    def render_text_preview(text, title="Text", compact_mode=True):
        st.markdown(f"**{title}**")
        raw = str(text or "")
        lim = int(get_display_limits(compact_mode)["text_preview_chars"])
        st.write(raw[:lim] + ("…" if len(raw) > lim else ""))

    def render_warnings(warnings, compact_mode=True, title="Warnings"):
        warn_list = [str(w) for w in (warnings or []) if str(w).strip()]
        if not warn_list:
            return
        st.markdown(f"**{title}**")
        n = int(get_display_limits(compact_mode)["warnings_preview_n"])
        for w in warn_list[:n]:
            st.warning(w)
        if len(warn_list) > n:
            with st.expander(f"Показать ещё warnings ({len(warn_list)-n})", expanded=False):
                for w in warn_list[n:]:
                    st.warning(w)
import corpus_analysis_strict_method as core
try:
    import media_analyzer_referent as referent_core
except Exception as _referent_import_exc:
    referent_core = None
try:
    from calibration.calibration_builder import CalibrationBuilder
    from calibration.calibration_lexicon_expander import apply_verified_terms_to_lexicons
    from calibration.calibration_metrics import add_percentiles as calibration_add_percentiles
    from calibration.calibration_ui import render_main_tabs as render_calibration_panel
    from calibration.calibration_ui import render_sidebar_controls as render_calibration_sidebar
    CALIBRATION_IMPORT_ERROR = ""
except Exception as _calibration_import_exc:
    CalibrationBuilder = None
    apply_verified_terms_to_lexicons = None
    calibration_add_percentiles = None
    render_calibration_panel = None
    render_calibration_sidebar = None
    CALIBRATION_IMPORT_ERROR = f"Calibration modules import failed: {_calibration_import_exc}"

APP_BUILD = "2026-05-10-21:06"
APP_DIR = Path(__file__).resolve().parent
DEFAULT_CALIBRATION_TEXTS_PATH = APP_DIR / "default_calibration_texts.csv"
DEFAULT_CALIBRATION_CONTEXTS_PATH = APP_DIR / "default_calibration_contexts.csv"
DEFAULT_CALIBRATION_DISTRIBUTIONS_PATH = APP_DIR / "default_calibration_distributions.csv"
DEFAULT_CALIBRATION_REPORT_PATH = APP_DIR / "default_calibration_report.md"
DEFAULT_CALIBRATION_CANDIDATES_PATH = APP_DIR / "default_candidate_terms.csv"
DEFAULT_CALIBRATION_FLAGS_PATH = APP_DIR / "default_calibration_quality_flags.csv"
DEFAULT_CALIBRATION_VERIFIED_PATH = APP_DIR / "default_verified_terms.csv"
DEFAULT_CALIBRATION_REJECTED_PATH = APP_DIR / "default_rejected_terms.csv"
DEFAULT_CALIBRATION_CHANGELOG_PATH = APP_DIR / "default_dictionary_change_log.csv"

PROGRESS_STAGES = {
    "init": (3, "Инициализация анализа: проверка входных данных, параметров и выбранных референтов."),
    "load": (8, "Загрузка корпуса: чтение файлов, проверка колонок, извлечение метаданных."),
    "clean": (13, "Предобработка: очистка текста, удаление пустых записей, нормализация пробелов и служебных символов."),
    "segment": (20, "Сегментация: разбиение текстов на предложения."),
    "find_refs": (30, "Поиск референтов: обнаружение упоминаний China / USA / Russia и связанных номинаций."),
    "extract_ctx": (40, "Извлечение контекстов: формирование расширенных фрагментов вокруг референта."),
    "salience": (48, "Проверка значимости: отделение технических, фоновых и центральных упоминаний."),
    "ling": (56, "Лингвистическая обработка: токенизация, лемматизация, подсчет знаменательных слов."),
    "idi": (64, "Расчет IDI: идеологические маркеры и идеологическая плотность."),
    "emi": (72, "Расчет EMI: эмоциональные маркеры и учет интенсивности."),
    "mti": (80, "Расчет MTI: метафорические маркеры и метафорическая плотность."),
    "evi": (88, "Расчет EVI: позитивный/негативный оценочный потенциал от -10 до +10."),
    "ip": (93, "Расчет IP: воздействующий потенциал каждого контекста."),
    "calib": (96, "Калибровка: сопоставление с calibration corpus и расчет процентилей."),
    "agg": (98, "Сводные результаты: агрегация по статьям, изданиям, странам СМИ и референтам."),
    "final": (100, "Готово: формирование таблиц, графиков, пояснений и файлов экспорта."),
}

REFERENT_CATEGORY_KEYWORDS: Dict[str, Dict[str, List[str]]] = {
    "China": {
        "Leadership": ["xi", "jinping", "beijing", "cpc", "ccp", "prc", "communist party"],
        "Economy": ["yuan", "renminbi", "economy", "trade", "bri", "belt and road", "huawei", "tiktok", "alibaba"],
        "Security": ["taiwan", "south china sea", "pla", "xinjiang", "sanction", "military"],
        "Culture": ["culture", "confucius", "cinema", "music", "sport", "olympic"],
    },
    "USA": {
        "Leadership": ["biden", "trump", "white house", "washington", "congress", "senate"],
        "Economy": ["dollar", "federal reserve", "treasury", "wall street", "economy", "tariff", "trade"],
        "Security": ["pentagon", "nato", "military", "sanction", "defense", "state department"],
        "Culture": ["american culture", "hollywood", "silicon valley", "music", "sport"],
    },
    "Russia": {
        "Leadership": ["putin", "kremlin", "moscow", "lavrov", "medvedev"],
        "Economy": ["ruble", "economy", "energy", "gazprom", "rosneft", "sanction"],
        "Security": ["military", "ukraine war", "csto", "eaeu", "defense"],
        "Culture": ["russian culture", "orthodox", "cinema", "sport"],
    },
}

# Fast prefilter terms for demo runtime stability (used before heavy referent pipeline).
QUICK_REF_TERMS: Dict[str, List[str]] = {
    "China": [
        "china", "chinese", "prc", "beijing", "xi jinping", "ccp", "cpc",
        "tiongkok", "cina", "taiwan strait", "belt and road", "huawei",
    ],
    "USA": [
        "usa", "u.s.", "us ", "united states", "america", "american",
        "washington", "white house", "pentagon", "congress", "biden", "trump",
        "amerika serikat", "amerika syarikat",
    ],
    "Russia": [
        "russia", "russian", "russian federation", "moscow", "kremlin",
        "putin", "lavrov", "medvedev", "ruble", "ukraine war",
        "rossiya", "россия", "rusia",
    ],
}

# Streamlit demo/beta 1.1 feature flags (stability-first)
ENABLE_ADVANCED_CALIBRATION_UI = False
ENABLE_LEGACY_STAGE_CHARTS = False
ENABLE_LEGACY_FIVE_INDICATOR_VIEW = False
ENABLE_DEBUG_RAW_TABLES = False
ENABLE_HEAVY_EXPORTS_IN_UI = False
ENABLE_EXPERIMENTAL_MINI_REFERENT_CHARTS = False


def _quick_prefilter_by_referent(input_df: pd.DataFrame, ref_country: str) -> pd.DataFrame:
    if input_df.empty or "text" not in input_df.columns:
        return input_df
    terms = QUICK_REF_TERMS.get(str(ref_country), [])
    if not terms:
        return input_df
    pattern = re.compile("|".join(re.escape(t.strip()) for t in terms if t.strip()), re.IGNORECASE)
    mask = input_df["text"].astype(str).str.contains(pattern, na=False)
    return input_df[mask].copy()


SOURCE_ALIASES = {
    "antara": "Antara",
    "astro": "Astro Awani",
    "awani": "Astro Awani",
    "bernama": "Bernama",
    "kompas": "Kompas Indonesia",
    "tempo": "Tempo",
    "jakarta_post": "The Jakarta Post",
    "jakartapost": "The Jakarta Post",
    "the_star": "The Star",
    "thestar": "The Star",
    "the_edge": "The Edge Malaysia",
    "edge": "The Edge Malaysia",
}

COUNTRY_HINTS = {
    "usa": ["usa", "united states", "america", "american", "washington", "u.s"],
    "russia": ["russia", "russian", "rusia", "moscow", "kremlin", "putin"],
    "china": ["china", "chinese", "cina", "tiongkok", "beijing", "xi jinping"],
}

_EXCEL_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0B-\x0C\x0E-\x1F]")
_EXCEL_MAX_CELL_LEN = 32767
_FORMULA_TRACES_MAX_CONTEXTS = 6000
_XLSX_CONTEXTS_MAX_ROWS = 50000
_XLSX_MARKER_TRACES_MAX_ROWS = 120000


def _excel_safe_text(value: object) -> object:
    if value is None or not isinstance(value, str):
        return value
    cleaned = _EXCEL_ILLEGAL_RE.sub("", value)
    # Excel/OpenXML cell text hard limit
    if len(cleaned) > _EXCEL_MAX_CELL_LEN:
        cleaned = cleaned[:_EXCEL_MAX_CELL_LEN]
    return cleaned


def _excel_safe_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    obj_cols = [c for c in out.columns if out[c].dtype == "object"]
    for c in obj_cols:
        out[c] = out[c].map(_excel_safe_text)
    return out


def guess_source(filename: str) -> str:
    f = filename.casefold()
    for key, source in SOURCE_ALIASES.items():
        if key in f:
            return source
    return "Unknown"


def source_from_raw(raw: str) -> str:
    m = re.search(r"^\s*Source:\s*(.+?)\s*$", raw, flags=re.IGNORECASE | re.MULTILINE)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return ""


def media_country_from_raw(raw: str) -> str:
    m = re.search(r"^\s*MediaCountry:\s*(.+?)\s*$", raw, flags=re.IGNORECASE | re.MULTILINE)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return ""


def guess_country(filename: str, text: str) -> str:
    s = (filename + "\n" + text[:4000]).casefold()
    scores = {}
    for c, hints in COUNTRY_HINTS.items():
        scores[c] = sum(1 for h in hints if h in s)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "usa"


def guess_year(filename: str, text: str) -> int:
    for src in (filename, text[:500]):
        m = re.search(r"\b(20\d{2})\b", src)
        if m:
            y = int(m.group(1))
            if 2000 <= y <= 2100:
                return y
    return 2026


def extract_title_and_body(raw: str) -> Tuple[str, str]:
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return "Untitled", ""

    title = lines[0]
    if title.casefold().startswith("title:"):
        title = title.split(":", 1)[1].strip() or "Untitled"

    body = raw
    # Strip common metadata header blocks if present
    body = re.sub(r"^\s*Title:\s*.*$", "", body, flags=re.IGNORECASE | re.MULTILINE)
    body = re.sub(r"^\s*URL:\s*.*$", "", body, flags=re.IGNORECASE | re.MULTILINE)
    body = re.sub(r"^\s*Date:\s*.*$", "", body, flags=re.IGNORECASE | re.MULTILINE)
    return title, body.strip()


def decode_text_bytes(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "cp1251", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="ignore")


def extract_raw_by_extension(name: str, data: bytes) -> str:
    low = name.casefold()
    if low.endswith((".txt", ".md", ".text")):
        return decode_text_bytes(data)
    if low.endswith(".docx"):
        doc = Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs if p.text)
    if low.endswith(".pdf"):
        pdf = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in pdf.pages)
    return ""


def _pick_col(columns: List[str], candidates: List[str]) -> Optional[str]:
    low = {c.casefold(): c for c in columns}
    for cand in candidates:
        if cand.casefold() in low:
            return low[cand.casefold()]
    for c in columns:
        cl = c.casefold()
        if any(k in cl for k in candidates):
            return c
    return None


def extract_rows_from_table_bytes(name: str, data: bytes) -> List[Tuple[str, str]]:
    ext = Path(name).suffix.casefold()
    try:
        if ext == ".csv":
            try:
                df = pd.read_csv(io.BytesIO(data))
            except Exception:
                df = pd.read_csv(io.BytesIO(data), sep=None, engine="python")
        elif ext in {".xlsx", ".xls"}:
            df = pd.read_excel(io.BytesIO(data))
        elif ext == ".json":
            obj = json.loads(decode_text_bytes(data))
            if isinstance(obj, list):
                df = pd.DataFrame(obj)
            elif isinstance(obj, dict):
                df = pd.DataFrame(obj.get("rows", obj))
            else:
                return []
        else:
            return []
    except Exception:
        return []

    if df.empty:
        return []
    df = df.fillna("")
    cols = [str(c) for c in df.columns.tolist()]
    text_col = _pick_col(cols, ["text", "content", "body", "article", "full_text", "текст", "материал"])
    if not text_col:
        return []
    title_col = _pick_col(cols, ["title", "headline", "заголовок"])
    source_col = _pick_col(cols, ["source", "outlet_name", "media", "publisher", "издание", "источник"])
    date_col = _pick_col(cols, ["date", "published_at", "datetime", "дата", "year", "год"])
    media_country_col = _pick_col(cols, ["media_country", "region", "страна_сми", "country"])

    out: List[Tuple[str, str]] = []
    for i, row in df.iterrows():
        text = str(row.get(text_col, "")).strip()
        if not text:
            continue
        title = str(row.get(title_col, "")).strip() if title_col else f"Row {i+1}"
        source = str(row.get(source_col, "")).strip() if source_col else "Table upload"
        date = str(row.get(date_col, "")).strip() if date_col else ""
        media_country = str(row.get(media_country_col, "")).strip() if media_country_col else ""
        blob = (
            f"Title: {title or f'Row {i+1}'}\n"
            f"Date: {date}\n"
            f"Source: {source}\n"
            f"MediaCountry: {media_country}\n\n"
            f"{text}"
        )
        out.append((f"{name}__row_{i+1:06d}.txt", blob))
    return out


def extract_file_items_by_extension(name: str, data: bytes) -> List[Tuple[str, str]]:
    low = name.casefold()
    if low.endswith((".csv", ".xlsx", ".xls", ".json")):
        return extract_rows_from_table_bytes(name, data)
    raw = extract_raw_by_extension(name, data)
    if not raw.strip():
        return []
    return [(name, raw)]


def read_zip_corpus_files(zip_bytes: bytes) -> List[Tuple[str, str]]:
    out = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if not name.casefold().endswith((".txt", ".md", ".text", ".docx", ".pdf", ".csv", ".xlsx", ".xls", ".json")):
                continue
            out.extend(extract_file_items_by_extension(name, zf.read(info)))
    return out


def read_uploaded_corpus_files(files) -> List[Tuple[str, str]]:
    out = []
    for f in files or []:
        name = f.name
        out.extend(extract_file_items_by_extension(name, f.getvalue()))
    return out


def build_docs(file_items: List[Tuple[str, str]], min_year: int, max_year: int, use_lemma: bool) -> List[core.Doc]:
    docs = []
    for filename, raw in file_items:
        title, body = extract_title_and_body(raw)
        if not body.strip():
            continue

        year = guess_year(filename, raw)
        if year < min_year or year > max_year:
            continue

        source = source_from_raw(raw) or guess_source(filename)
        country = guess_country(filename, raw)

        body_clean = core.strip_boilerplate(body)
        raw_toks = core.tokenize(body_clean)
        lang = core.detect_language(raw_toks, source)
        toks = core.preprocess_tokens(raw_toks, use_lemma=use_lemma)
        if not toks:
            continue

        docs.append(
            core.Doc(
                source=source,
                region="malaysia" if source in {"Astro Awani", "Bernama", "The Star", "The Edge Malaysia"} else "indonesia",
                year=year,
                primary_country=country,
                language=lang,
                title=title,
                text=body_clean,
                tokens=toks,
            )
        )
    return docs


def map_source_to_media_country(source: str) -> str:
    if source in {"Astro Awani", "Bernama", "The Star", "The Edge Malaysia"}:
        return "Malaysia"
    if source in {"Antara", "Kompas Indonesia", "Tempo", "The Jakarta Post"}:
        return "Indonesia"
    return "Unknown"


def build_referent_input_df(file_items: List[Tuple[str, str]], min_year: int, max_year: int) -> pd.DataFrame:
    rows = []
    for i, (filename, raw) in enumerate(file_items, start=1):
        title, body = extract_title_and_body(raw)
        if not body.strip():
            continue
        year = guess_year(filename, raw)
        if year < min_year or year > max_year:
            continue
        source = source_from_raw(raw) or guess_source(filename)
        media_country = media_country_from_raw(raw) or map_source_to_media_country(source)
        date_guess = str(year)
        m = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", raw[:500])
        if m:
            date_guess = m.group(1)
        rows.append(
            {
                "doc_id": f"doc_{i:06d}",
                "media_country": media_country,
                "outlet_name": source,
                "date": date_guess,
                "title": title,
                "text": core.strip_boilerplate(body),
                "language": "",
            }
        )
    return pd.DataFrame(rows)


def _empirical_level(percentile: float) -> str:
    p = float(percentile)
    if p <= 10:
        return "minimal"
    if p <= 20:
        return "very_low"
    if p <= 35:
        return "low"
    if p <= 50:
        return "moderately_low"
    if p <= 65:
        return "medium"
    if p <= 80:
        return "elevated"
    if p <= 90:
        return "high"
    if p <= 97:
        return "very_high"
    return "extreme"


def _interpret_evi(evi: float) -> str:
    v = float(evi)
    if v <= -10:
        return "Предельно негативная репрезентация."
    if v <= -8:
        return "Очень сильная делегитимация."
    if v <= -6:
        return "Выраженно негативная оценка."
    if v <= -4:
        return "Умеренно негативная оценка."
    if v < 0:
        return "Слабая негативная окраска."
    if v == 0:
        return "Нейтральная/информационная подача."
    if v <= 3:
        return "Слабая позитивная окраска."
    if v <= 5:
        return "Умеренно позитивная оценка."
    if v <= 7:
        return "Выраженно позитивная оценка."
    if v <= 9:
        return "Очень сильная легитимация."
    return "Предельно позитивная репрезентация."


def _interpret_ip(ip_final: float, ip_abs_final: float, near_zero_threshold: float = 0.05) -> str:
    ip_final = float(ip_final)
    ip_abs_final = float(ip_abs_final)
    if abs(ip_final) < near_zero_threshold and ip_abs_final < near_zero_threshold:
        return "Образ преимущественно нейтрален или слабо оценочно оформлен."
    if abs(ip_final) < near_zero_threshold and ip_abs_final >= near_zero_threshold:
        return "Среднее направление близко к нейтральному, но есть поляризация оценок."
    direction = "Преобладает позитивная направленность образа." if ip_final > 0 else "Преобладает негативная направленность образа."
    return f"{direction} Сила воздействия определяется по |IP|."


def _assign_percentiles(df: pd.DataFrame, col: str, out_col: str, basis_mode: str) -> pd.DataFrame:
    out = df.copy()
    if col not in out.columns:
        out[out_col] = 0.0
        return out
    s = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    if basis_mode == "full corpus":
        out[out_col] = s.rank(method="average", pct=True) * 100.0
        return out
    if basis_mode == "selected media_country":
        out[out_col] = out.groupby("media_country")[col].rank(method="average", pct=True) * 100.0
        return out
    if basis_mode == "selected ref_country":
        out[out_col] = out.groupby("ref_country")[col].rank(method="average", pct=True) * 100.0
        return out
    # media_country × ref_country
    out[out_col] = out.groupby(["media_country", "ref_country"])[col].rank(method="average", pct=True) * 100.0
    return out


def _distribution_stats(df: pd.DataFrame, col: str, basis_mode: str) -> pd.DataFrame:
    if col not in df.columns or df.empty:
        return pd.DataFrame([{"basis": basis_mode, "count": 0}])
    gkeys: List[str] = []
    if basis_mode == "selected media_country":
        gkeys = ["media_country"]
    elif basis_mode == "selected ref_country":
        gkeys = ["ref_country"]
    elif basis_mode == "media_country × ref_country":
        gkeys = ["media_country", "ref_country"]

    rows = []
    if not gkeys:
        groups = [("full corpus", df)]
    else:
        groups = []
        for keys, part in df.groupby(gkeys, dropna=False):
            if not isinstance(keys, tuple):
                keys = (keys,)
            label = " | ".join(f"{k}={v}" for k, v in zip(gkeys, keys))
            groups.append((label, part))

    for label, part in groups:
        s = pd.to_numeric(part[col], errors="coerce").dropna()
        if s.empty:
            rows.append({"basis": label, "count": 0})
            continue
        rows.append(
            {
                "basis": label,
                "min": float(s.min()),
                "max": float(s.max()),
                "mean": float(s.mean()),
                "median": float(s.median()),
                "std": float(s.std(ddof=0)),
                "p10": float(s.quantile(0.10)),
                "p25": float(s.quantile(0.25)),
                "p50": float(s.quantile(0.50)),
                "p75": float(s.quantile(0.75)),
                "p90": float(s.quantile(0.90)),
                "p95": float(s.quantile(0.95)),
                "p99": float(s.quantile(0.99)),
                "count": int(len(s)),
            }
        )
    return pd.DataFrame(rows)


def _read_calibration_df(path: Path) -> pd.DataFrame:
    ext = path.suffix.lower()
    try:
        if ext == ".csv":
            df = pd.read_csv(path)
        elif ext in {".xlsx", ".xls"}:
            df = pd.read_excel(path)
        else:
            return pd.DataFrame()
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except Exception:
        return pd.DataFrame()
    if df.empty:
        return df
    df = df.fillna("")
    if "text" not in df.columns:
        return pd.DataFrame()
    if "calibration_type" not in df.columns:
        df["calibration_type"] = "ordinary_political_news"
    if "calibration_id" not in df.columns:
        df["calibration_id"] = [f"cal_{i+1:06d}" for i in range(len(df))]
    return df


def _safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def _mirror_default_calibration_assets(calibration_dir: Path) -> None:
    calibration_dir.mkdir(parents=True, exist_ok=True)
    to_copy = [
        (DEFAULT_CALIBRATION_TEXTS_PATH, calibration_dir / "calibration_texts.csv"),
        (DEFAULT_CALIBRATION_CONTEXTS_PATH, calibration_dir / "calibration_contexts.csv"),
        (DEFAULT_CALIBRATION_DISTRIBUTIONS_PATH, calibration_dir / "calibration_distributions.csv"),
        (DEFAULT_CALIBRATION_REPORT_PATH, calibration_dir / "calibration_report.md"),
        (DEFAULT_CALIBRATION_CANDIDATES_PATH, calibration_dir / "candidate_terms.csv"),
        (DEFAULT_CALIBRATION_FLAGS_PATH, calibration_dir / "calibration_quality_flags.csv"),
        (DEFAULT_CALIBRATION_VERIFIED_PATH, calibration_dir / "verified_terms.csv"),
        (DEFAULT_CALIBRATION_REJECTED_PATH, calibration_dir / "rejected_terms.csv"),
        (DEFAULT_CALIBRATION_CHANGELOG_PATH, calibration_dir / "dictionary_change_log.csv"),
    ]
    for src, dst in to_copy:
        if src.exists() and not dst.exists():
            try:
                dst.write_bytes(src.read_bytes())
            except Exception:
                # Keep app resilient in read-only / transient FS modes.
                pass


def _source_has_data(src: object, base_dir: Path) -> bool:
    mode = str(getattr(src, "mode", "")).strip().lower()
    if mode == "local":
        raw_path = str(getattr(src, "path", "") or "").strip()
        if not raw_path:
            return False
        p = Path(raw_path)
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        if p.is_file():
            return True
        if not p.exists() or not p.is_dir():
            return False
        for ext in ("*.txt", "*.md", "*.docx", "*.pdf", "*.csv", "*.xlsx", "*.xls", "*.json"):
            if any(p.rglob(ext)):
                return True
        return False
    if mode == "url_list":
        raw = str(getattr(src, "url_csv_path", "") or "").strip()
        if not raw:
            return False
        p = Path(raw)
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        return p.exists() and p.is_file()
    if mode == "rss":
        return bool(str(getattr(src, "rss_url", "") or "").strip())
    return False


def _compute_calibration_report(cal_df: pd.DataFrame, dict_dir: Path, ip_formula_mode: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    if cal_df.empty:
        return pd.DataFrame(), pd.DataFrame()
    ideol_markers = referent_core.load_ideological_markers(dict_dir)
    emot_markers = referent_core.load_emotional_markers(dict_dir)
    metaphors = referent_core.load_metaphor_candidates(dict_dir)

    rows = []
    for _, r in cal_df.iterrows():
        txt = str(r.get("text", ""))
        n_content = referent_core.compute_n_content(txt)
        n_ideol, _ = referent_core.count_marker_hits(txt, ideol_markers)
        n_w, _ = referent_core.count_marker_hits(txt, emot_markers.get("weak", []))
        n_m, _ = referent_core.count_marker_hits(txt, emot_markers.get("medium", []))
        n_s, _ = referent_core.count_marker_hits(txt, emot_markers.get("strong", []))
        n_met, _ = referent_core.count_marker_hits(txt, metaphors)
        den = max(float(n_content), 1.0)
        idi = max(0.0, min(1.0, n_ideol / den))
        emi = max(0.0, min(1.0, ((n_w / 3.0) + (2.0 * n_m / 3.0) + n_s) / den))
        mti = max(0.0, min(1.0, n_met / den))
        pos_lex = len(re.findall(r"\b(partner|cooperation|support|stability|development|trust|constructive)\b", txt, flags=re.IGNORECASE))
        neg_lex = len(re.findall(r"\b(threat|aggression|pressure|crisis|interference|coercion|conflict)\b", txt, flags=re.IGNORECASE))
        evi_raw = int(max(-10, min(10, pos_lex - neg_lex)))
        evi_norm = evi_raw / 10.0
        energy = idi + emi + mti
        if ip_formula_mode.startswith("updated"):
            ip_i = evi_norm * (1.0 + energy)
        else:
            ip_i = evi_norm * energy
        rows.append(
            {
                "calibration_id": str(r.get("calibration_id", "")),
                "calibration_type": str(r.get("calibration_type", "ordinary_political_news")),
                "IDI_raw": idi,
                "EMI_raw": emi,
                "MTI_raw": mti,
                "EVI_raw": evi_raw,
                "EVI_norm": evi_norm,
                "IP_i": ip_i,
                "IP_abs_i": abs(ip_i),
            }
        )
    detailed = pd.DataFrame(rows)
    report = (
        detailed.groupby("calibration_type", as_index=False)
        .agg(
            count=("calibration_id", "count"),
            mean_IDI=("IDI_raw", "mean"),
            mean_EMI=("EMI_raw", "mean"),
            mean_MTI=("MTI_raw", "mean"),
            mean_EVI_raw=("EVI_raw", "mean"),
            mean_IP_abs=("IP_abs_i", "mean"),
            p75_IDI=("IDI_raw", lambda x: float(pd.Series(x).quantile(0.75))),
            p75_EMI=("EMI_raw", lambda x: float(pd.Series(x).quantile(0.75))),
            p75_MTI=("MTI_raw", lambda x: float(pd.Series(x).quantile(0.75))),
            p75_IP_abs=("IP_abs_i", lambda x: float(pd.Series(x).quantile(0.75))),
        )
        .sort_values("count", ascending=False)
    )
    return detailed, report


def run_referent_analysis(
    input_df: pd.DataFrame,
    out_dir: Path,
    evi_mode: str,
    exclude_technical_mentions: bool,
    evi_manual_path: Optional[Path] = None,
    metaphor_review_path: Optional[Path] = None,
    calibration_path: Optional[Path] = None,
    ip_formula_mode: str = "updated",
    aggregation_mode: str = "weighted by S_r",
    percentile_basis: str = "full corpus",
    calibration_texts_df: Optional[pd.DataFrame] = None,
    calibration_contexts_df: Optional[pd.DataFrame] = None,
    calibration_filter: str = "full_calibration_corpus",
    use_empirical_percentile_interpretation: bool = True,
    lexicon_version: str = "default",
    target_ref_country: Optional[str] = None,
):
    if referent_core is None:
        raise RuntimeError("referent analyzer module is unavailable")
    if str(evi_mode).strip().lower() == "calibration-assisted":
        evi_mode = "suggested"

    dict_dir = out_dir / "referent_dicts"
    referent_core.ensure_default_dictionaries(dict_dir)
    docs = referent_core.ensure_required_fields(input_df)
    ref_keywords = referent_core.load_ref_keywords(dict_dir)
    ref_patterns = referent_core.compile_keyword_patterns(ref_keywords)
    contexts = referent_core.extract_context_rows(docs, ref_patterns)
    if target_ref_country and "ref_country" in contexts.columns:
        contexts = contexts[contexts["ref_country"].astype(str) == str(target_ref_country)].copy()
    if contexts.empty:
        raise RuntimeError("Не удалось извлечь референтные контексты (China/USA/Russia).")

    scored_payload = referent_core.apply_metrics(
        contexts=contexts,
        dict_dir=dict_dir,
        evi_mode=evi_mode,
        evi_manual_path=evi_manual_path,
        metaphor_review_path=metaphor_review_path,
        return_traces=True,
    )
    if isinstance(scored_payload, tuple):
        scored, marker_traces = scored_payload
    else:
        scored = scored_payload
        marker_traces = pd.DataFrame()
    scored = referent_core.add_multicountry_flags(scored)
    ref_countries_allowed = set(getattr(referent_core, "REF_COUNTRIES", ["China", "USA", "Russia"]))
    scored = scored[scored["ref_country"].isin(ref_countries_allowed)].copy()
    if target_ref_country:
        scored = scored[scored["ref_country"].astype(str) == str(target_ref_country)].copy()
    if scored.empty:
        raise RuntimeError("После фильтрации не осталось валидных референтных контекстов.")
    # Backward compatibility with older referent modules / column schemas.
    if "EVI" not in scored.columns:
        scored["EVI"] = 0.0
    if "EVI_raw" not in scored.columns:
        scored["EVI_raw"] = pd.to_numeric(scored["EVI"], errors="coerce").fillna(0.0)
    if "EVI_norm" not in scored.columns:
        scored["EVI_norm"] = pd.to_numeric(scored["EVI_raw"], errors="coerce").fillna(0.0) / 10.0
    if "IP" not in scored.columns:
        scored["IP"] = 0.0
    for col in ["IDI", "EMI", "MTI", "N_content", "referent_salience"]:
        if col not in scored.columns:
            scored[col] = 0.0 if col != "N_content" else 0
    legacy_norm_mask = (
        (pd.to_numeric(scored["EVI_norm"], errors="coerce").fillna(0.0) - (pd.to_numeric(scored["EVI_raw"], errors="coerce").fillna(0.0) / 5.0)).abs()
        < 1e-9
    ) & (
        (pd.to_numeric(scored["EVI_norm"], errors="coerce").fillna(0.0) - (pd.to_numeric(scored["EVI_raw"], errors="coerce").fillna(0.0) / 10.0)).abs()
        > 1e-9
    )
    if legacy_norm_mask.any():
        scored["migration_warning"] = "Detected legacy EVI_norm. Recalculated using EVI_norm = EVI / 10."
    else:
        scored["migration_warning"] = ""
    scored.loc[(scored["N_content"] <= 0), ["IDI", "EMI", "MTI", "IP"]] = 0.0
    scored["EVI"] = pd.to_numeric(scored["EVI"], errors="coerce").fillna(0.0)
    scored.loc[(~scored["EVI_raw"].between(-10, 10)), ["EVI_raw", "EVI_norm", "IP"]] = [0, 0.0, 0.0]
    scored.loc[(scored["referent_salience"] == 0), "IP"] = 0.0
    scored.loc[(scored["EVI_raw"] == 0), "IP"] = 0.0
    for col in ["IDI", "EMI", "MTI"]:
        scored[col] = scored[col].clip(lower=0.0, upper=1.0)
    scored["EVI_norm"] = scored["EVI_raw"] / 10.0
    scored["Discursive_energy"] = scored["IDI"] + scored["EMI"] + scored["MTI"]
    if str(ip_formula_mode).startswith("legacy"):
        scored["IP_i"] = scored["EVI_norm"] * scored["Discursive_energy"]
        formula_ver = "legacy_energy_times_evi_norm"
    else:
        scored["IP_i"] = scored["EVI_norm"] * (1.0 + scored["Discursive_energy"])
        formula_ver = "updated_evi_norm_times_1_plus_energy"
    scored.loc[scored["EVI_norm"] == 0.0, "IP_i"] = 0.0
    scored["IP_abs_i"] = scored["IP_i"].abs()
    scored["IP_context"] = scored["IP_i"]
    scored["IP_context_abs"] = scored["IP_abs_i"]
    scored["IP_abs_context"] = scored["IP_abs_i"]
    scored["IP"] = scored["IP_i"]
    scored["IP_formula_version"] = formula_ver
    scored["IP_old_context"] = scored["EVI_norm"] * scored["Discursive_energy"]

    # Raw and percent aliases
    scored["IDI_raw"] = scored["IDI"]
    scored["EMI_raw"] = scored["EMI"]
    scored["MTI_raw"] = scored["MTI"]
    scored["IDI_r"] = scored["IDI_raw"]
    scored["EMI_r"] = scored["EMI_raw"]
    scored["MTI_r"] = scored["MTI_raw"]
    scored["EVI_raw_r"] = scored["EVI_raw"]
    scored["EVI_norm_r"] = scored["EVI_norm"]
    scored["S_r"] = scored["referent_salience"]
    scored["IP_abs_i"] = scored["IP_abs_i"]
    scored["IDI_percent_value"] = scored["IDI_raw"] * 100.0
    scored["EMI_percent_value"] = scored["EMI_raw"] * 100.0
    scored["MTI_percent_value"] = scored["MTI_raw"] * 100.0
    scored["IDI_percent"] = scored["IDI_percent_value"]
    scored["EMI_percent"] = scored["EMI_percent_value"]
    scored["MTI_percent"] = scored["MTI_percent_value"]
    scored["EVI_explanation"] = scored.get("evi_explanation", "")
    scored["lexicon_version_used"] = str(lexicon_version)
    scored["EVI_P_score"] = pd.to_numeric(scored.get("positive_score", 0), errors="coerce").fillna(0)
    scored["EVI_N_score"] = pd.to_numeric(scored.get("negative_score", 0), errors="coerce").fillna(0)

    # Aggregation weights
    if str(aggregation_mode).startswith("weighted"):
        scored["aggregation_weight"] = pd.to_numeric(scored["referent_salience"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    else:
        scored["aggregation_weight"] = 1.0
    if exclude_technical_mentions and "is_technical_mention" in scored.columns:
        scored.loc[scored["is_technical_mention"] == True, "aggregation_weight"] = 0.0
    if str(aggregation_mode).startswith("unweighted"):
        scored.loc[pd.to_numeric(scored["N_content"], errors="coerce").fillna(0) <= 0, "aggregation_weight"] = 0.0

    # Percentiles
    baseline_df = None
    if calibration_contexts_df is not None and not calibration_contexts_df.empty:
        baseline_df = calibration_contexts_df.copy()
    elif calibration_texts_df is not None and not calibration_texts_df.empty:
        baseline_df = calibration_texts_df.copy()

    if (
        use_empirical_percentile_interpretation
        and calibration_add_percentiles is not None
        and baseline_df is not None
        and not baseline_df.empty
    ):
        base = baseline_df.copy()
        if calibration_filter == "neutral_news_only":
            base = base[base.get("calibration_type", "") == "neutral_news"]
        elif calibration_filter == "political_news_only":
            base = base[base.get("calibration_type", "") == "standard_political_news"]
        elif calibration_filter == "same_language_only" and "language" in scored.columns and "language" in base.columns:
            lang_mode = str(scored["language"].mode().iloc[0]) if not scored["language"].dropna().empty else ""
            base = base[base["language"] == lang_mode]
        elif calibration_filter == "same_ref_country_only" and "ref_country" in scored.columns and "ref_country" in base.columns:
            refs = set(scored["ref_country"].dropna().astype(str).tolist())
            base = base[base["ref_country"].astype(str).isin(refs)]
        if base.empty:
            base = baseline_df.copy()

        # Require indicator columns in baseline, otherwise fallback to corpus percentile ranking.
        needed = {"IDI_raw", "EMI_raw", "MTI_raw", "IP_context", "IP_abs_context"}
        if not needed.issubset(set(base.columns)):
            base = pd.DataFrame()

        if not base.empty:
            scored = calibration_add_percentiles(scored, base)
        else:
            scored = _assign_percentiles(scored, "IDI_raw", "IDI_percentile", percentile_basis)
            scored = _assign_percentiles(scored, "EMI_raw", "EMI_percentile", percentile_basis)
            scored = _assign_percentiles(scored, "MTI_raw", "MTI_percentile", percentile_basis)
            scored = _assign_percentiles(scored, "IP_i", "IP_percentile", percentile_basis)
            scored = _assign_percentiles(scored, "IP_abs_i", "IP_abs_percentile", percentile_basis)
            scored["IDI_empirical_level"] = scored["IDI_percentile"].map(_empirical_level)
            scored["EMI_empirical_level"] = scored["EMI_percentile"].map(_empirical_level)
            scored["MTI_empirical_level"] = scored["MTI_percentile"].map(_empirical_level)
            scored["IP_empirical_level"] = scored["IP_percentile"].map(_empirical_level)
            scored["IP_abs_empirical_level"] = scored["IP_abs_percentile"].map(_empirical_level)
        # alias naming used in dashboard
        rename_map = {
            "IDI_percentile": "IDI_percentile",
            "EMI_percentile": "EMI_percentile",
            "MTI_percentile": "MTI_percentile",
            "IP_percentile": "IP_percentile",
            "IP_abs_percentile": "IP_abs_percentile",
            "IDI_empirical_level": "IDI_empirical_level",
            "EMI_empirical_level": "EMI_empirical_level",
            "MTI_empirical_level": "MTI_empirical_level",
            "IP_empirical_level": "IP_empirical_level",
            "IP_abs_empirical_level": "IP_abs_empirical_level",
        }
        for k, v in rename_map.items():
            if k in scored.columns and v not in scored.columns:
                scored[v] = scored[k]
    else:
        scored = _assign_percentiles(scored, "IDI_raw", "IDI_percentile", percentile_basis)
        scored = _assign_percentiles(scored, "EMI_raw", "EMI_percentile", percentile_basis)
        scored = _assign_percentiles(scored, "MTI_raw", "MTI_percentile", percentile_basis)
        scored = _assign_percentiles(scored, "IP_i", "IP_percentile", percentile_basis)
        scored = _assign_percentiles(scored, "IP_abs_i", "IP_abs_percentile", percentile_basis)
        scored["IDI_empirical_level"] = scored["IDI_percentile"].map(_empirical_level)
        scored["EMI_empirical_level"] = scored["EMI_percentile"].map(_empirical_level)
        scored["MTI_empirical_level"] = scored["MTI_percentile"].map(_empirical_level)
        scored["IP_empirical_level"] = scored["IP_percentile"].map(_empirical_level)
        scored["IP_abs_empirical_level"] = scored["IP_abs_percentile"].map(_empirical_level)

    # Backward-compatible level aliases
    if "IDI_level_empirical" not in scored.columns and "IDI_empirical_level" in scored.columns:
        scored["IDI_level_empirical"] = scored["IDI_empirical_level"]
    if "EMI_level_empirical" not in scored.columns and "EMI_empirical_level" in scored.columns:
        scored["EMI_level_empirical"] = scored["EMI_empirical_level"]
    if "MTI_level_empirical" not in scored.columns and "MTI_empirical_level" in scored.columns:
        scored["MTI_level_empirical"] = scored["MTI_empirical_level"]
    if "IP_level_empirical" not in scored.columns and "IP_empirical_level" in scored.columns:
        scored["IP_level_empirical"] = scored["IP_empirical_level"]
    if "IP_abs_level_empirical" not in scored.columns and "IP_abs_empirical_level" in scored.columns:
        scored["IP_abs_level_empirical"] = scored["IP_abs_empirical_level"]

    scored["percentile_explanation"] = scored.apply(
        lambda r: (
            f"IDI pctl={float(r.get('IDI_percentile', 0)):.1f}, "
            f"EMI pctl={float(r.get('EMI_percentile', 0)):.1f}, "
            f"MTI pctl={float(r.get('MTI_percentile', 0)):.1f}, "
            f"IP_abs pctl={float(r.get('IP_abs_percentile', 0)):.1f}"
        ),
        axis=1,
    )
    scored["interpretation_summary"] = scored.apply(
        lambda r: (
            f"EVI={float(r.get('EVI_raw', 0)):.1f}, "
            f"IP_i={float(r.get('IP_i', 0)):.6f}, "
            f"S_r={float(r.get('referent_salience', 0)):.2f}"
        ),
        axis=1,
    )

    # Round storage precision (do not visually collapse later)
    for c in ["IDI_raw", "EMI_raw", "MTI_raw", "IP_i", "IP_abs_i", "IP_context", "IP_context_abs", "EVI_norm", "Discursive_energy"]:
        scored[c] = pd.to_numeric(scored[c], errors="coerce").fillna(0.0).round(8)
    for c in ["IDI_percent_value", "EMI_percent_value", "MTI_percent_value"]:
        scored[c] = pd.to_numeric(scored[c], errors="coerce").fillna(0.0).round(6)

    # Aggregations
    def _agg_table(keys: List[str]) -> pd.DataFrame:
        rows = []
        for vals, g in scored.groupby(keys, dropna=False):
            if not isinstance(vals, tuple):
                vals = (vals,)
            row = {k: v for k, v in zip(keys, vals)}
            total = len(g)
            arts = int(g["doc_id"].nunique()) if "doc_id" in g.columns else 0
            technical_count = int(g["is_technical_mention"].fillna(False).astype(bool).sum()) if "is_technical_mention" in g.columns else 0
            gv = g[g["aggregation_weight"] > 0].copy()
            if gv.empty or float(gv["aggregation_weight"].sum()) == 0.0:
                row.update(
                    {
                        "number_of_contexts": int(total),
                        "number_of_articles": arts,
                        "contexts_analyzed": 0,
                        "contexts_excluded": int(total),
                        "mean_IDI_raw": 0.0,
                        "mean_IDI_percent_value": 0.0,
                        "mean_IDI_percentile": 0.0,
                        "mean_EMI_raw": 0.0,
                        "mean_EMI_percent_value": 0.0,
                        "mean_EMI_percentile": 0.0,
                        "mean_MTI_raw": 0.0,
                        "mean_MTI_percent_value": 0.0,
                        "mean_MTI_percentile": 0.0,
                        "mean_EVI_raw": 0.0,
                        "mean_EVI_norm": 0.0,
                        "IP_final": 0.0,
                        "IP_abs_final": 0.0,
                        "mean_IP_percentile": 0.0,
                        "mean_IP_abs_percentile": 0.0,
                        "positive_context_share": 0.0,
                        "negative_context_share": 0.0,
                        "neutral_context_share": 0.0,
                        "central_context_share": 0.0,
                        "technical_mentions_count": technical_count,
                        "technical_mentions_excluded": technical_count if exclude_technical_mentions else 0,
                        "warning": "No content-relevant referent contexts",
                    }
                )
            else:
                w = gv["aggregation_weight"]
                ip = gv["IP_i"]
                row.update(
                    {
                        "number_of_contexts": int(total),
                        "number_of_articles": arts,
                        "contexts_analyzed": int(len(gv)),
                        "contexts_excluded": int((g["aggregation_weight"] == 0).sum()),
                        "mean_IDI_raw": float(gv["IDI_raw"].mean()),
                        "mean_IDI_percent_value": float(gv["IDI_percent_value"].mean()),
                        "mean_IDI_percentile": float(gv["IDI_percentile"].mean()),
                        "mean_EMI_raw": float(gv["EMI_raw"].mean()),
                        "mean_EMI_percent_value": float(gv["EMI_percent_value"].mean()),
                        "mean_EMI_percentile": float(gv["EMI_percentile"].mean()),
                        "mean_MTI_raw": float(gv["MTI_raw"].mean()),
                        "mean_MTI_percent_value": float(gv["MTI_percent_value"].mean()),
                        "mean_MTI_percentile": float(gv["MTI_percentile"].mean()),
                        "mean_EVI_raw": float(gv["EVI_raw"].mean()),
                        "mean_EVI_norm": float(gv["EVI_norm"].mean()),
                        "IP_final": float((ip * w).sum() / w.sum()),
                        "IP_abs_final": float((gv["IP_abs_i"] * w).sum() / w.sum()),
                        "mean_IP_percentile": float(gv["IP_percentile"].mean()),
                        "mean_IP_abs_percentile": float(gv["IP_abs_percentile"].mean()),
                        "positive_context_share": float((gv["EVI_raw"] > 0).sum() / len(gv)),
                        "negative_context_share": float((gv["EVI_raw"] < 0).sum() / len(gv)),
                        "neutral_context_share": float((gv["EVI_raw"] == 0).sum() / len(gv)),
                        "central_context_share": float((gv["referent_salience"] == 1.0).sum() / len(gv)),
                        "technical_mentions_count": technical_count,
                        "technical_mentions_excluded": technical_count if exclude_technical_mentions else 0,
                        "warning": "",
                    }
                )
            rows.append(row)
        return pd.DataFrame(rows)

    by_article = _agg_table(["doc_id", "ref_country", "media_country", "outlet_name"])
    by_outlet = _agg_table(["outlet_name", "media_country", "ref_country"])
    by_media_ref = _agg_table(["media_country", "ref_country"])
    matrix = by_media_ref.copy()
    # Required summary aliases for calibrated reporting
    if "IP_final" in matrix.columns:
        matrix["mean_IP"] = matrix["IP_final"]
    if "IP_abs_final" in matrix.columns:
        matrix["mean_abs_IP"] = matrix["IP_abs_final"]
    matrix["mean_EVI"] = matrix.get("mean_EVI_raw", 0.0)
    matrix["interpretation_summary"] = matrix.apply(
        lambda r: (
            f"IDI pctl={float(r.get('mean_IDI_percentile', 0.0)):.1f}; "
            f"EMI pctl={float(r.get('mean_EMI_percentile', 0.0)):.1f}; "
            f"MTI pctl={float(r.get('mean_MTI_percentile', 0.0)):.1f}; "
            f"IP_abs pctl={float(r.get('mean_IP_abs_percentile', 0.0)):.1f}"
        ),
        axis=1,
    )

    flagged = referent_core.build_flagged_cases(scored) if hasattr(referent_core, "build_flagged_cases") else pd.DataFrame()
    if not scored.empty:
        if scored["aggregation_weight"].sum() == 0:
            flagged = pd.concat([flagged, pd.DataFrame([{"flag_case_type": "zero_salience_all_contexts"}])], ignore_index=True)
        outlier_mask = (
            (pd.to_numeric(scored["IDI_percentile"], errors="coerce").fillna(0) > 99)
            | (pd.to_numeric(scored["EMI_percentile"], errors="coerce").fillna(0) > 99)
            | (pd.to_numeric(scored["MTI_percentile"], errors="coerce").fillna(0) > 99)
            | (pd.to_numeric(scored["IP_abs_percentile"], errors="coerce").fillna(0) > 99)
        )
        if outlier_mask.any():
            extra = scored[outlier_mask].copy()
            extra["flag_case_type"] = "suspicious_percentile_outliers"
            flagged = pd.concat([flagged, extra], ignore_index=True)

    # Exports
    out_dir.mkdir(parents=True, exist_ok=True)
    all_traces = []
    trace_id_by_context: Dict[str, str] = {}
    for idx, (_, row) in enumerate(scored.iterrows()):
        if idx >= _FORMULA_TRACES_MAX_CONTEXTS:
            break
        traces = build_context_formula_traces(row)
        if traces:
            trace_id_by_context[str(row.get("context_id", ""))] = traces[-1].trace_id
            all_traces.extend(traces)
    traces_df = traces_to_dataframe(all_traces)
    if "context_id" in scored.columns:
        scored["formula_trace_id"] = scored["context_id"].astype(str).map(trace_id_by_context).fillna("")

    scored.to_csv(out_dir / "contexts_full.csv", index=False)
    by_article.to_csv(out_dir / "aggregated_by_article.csv", index=False)
    by_outlet.to_csv(out_dir / "aggregated_by_outlet.csv", index=False)
    by_media_ref.to_csv(out_dir / "aggregated_by_media_country_and_ref_country.csv", index=False)
    flagged.to_csv(out_dir / "flagged_cases.csv", index=False)
    if marker_traces is None or marker_traces.empty:
        marker_traces = pd.DataFrame(
            columns=[
                "marker_id", "context_id", "ref_country", "indicator", "term_found", "lemma", "dictionary_source",
                "category", "semantic_zone_or_model", "intensity_or_strength", "matched_span", "context_text",
                "is_context_dependent", "verification_status", "inclusion_reason", "exclusion_reason",
            ]
        )
    marker_traces.to_csv(out_dir / "marker_traces.csv", index=False)
    marker_traces.to_json(out_dir / "marker_traces.json", orient="records", force_ascii=False, indent=2)
    if ENABLE_HEAVY_EXPORTS_IN_UI:
        marker_traces_xlsx = marker_traces.head(_XLSX_MARKER_TRACES_MAX_ROWS)
        _excel_safe_df(marker_traces_xlsx).to_excel(out_dir / "marker_traces.xlsx", index=False)
        if len(marker_traces) > _XLSX_MARKER_TRACES_MAX_ROWS:
            (out_dir / "marker_traces.xlsx.note.txt").write_text(
                f"marker_traces.xlsx truncated to {_XLSX_MARKER_TRACES_MAX_ROWS} rows for performance. "
                f"Full data is in marker_traces.csv/json ({len(marker_traces)} rows).",
                encoding="utf-8",
            )

    # QA: each counted marker should have at least one trace per context.
    if not scored.empty:
        counted = (
            pd.to_numeric(scored.get("N_ideol", 0), errors="coerce").fillna(0)
            + pd.to_numeric(scored.get("N_e_w", 0), errors="coerce").fillna(0)
            + pd.to_numeric(scored.get("N_e_m", 0), errors="coerce").fillna(0)
            + pd.to_numeric(scored.get("N_e_s", 0), errors="coerce").fillna(0)
            + pd.to_numeric(scored.get("N_met", 0), errors="coerce").fillna(0)
        )
        if not marker_traces.empty:
            trace_counts = marker_traces.groupby("context_id").size().to_dict()
        else:
            trace_counts = {}
        missing_trace_mask = []
        for i, ctx_id in enumerate(scored["context_id"].astype(str).tolist()):
            c = float(counted.iloc[i]) if i < len(counted) else 0.0
            t = int(trace_counts.get(ctx_id, 0))
            missing_trace_mask.append(c > 0 and t == 0)
        if any(missing_trace_mask):
            bad = scored[pd.Series(missing_trace_mask, index=scored.index)].copy()
            bad["flag_case_type"] = "missing_marker_trace_for_counted_marker"
            flagged = pd.concat([flagged, bad], ignore_index=True)

    # Lexicon quality and workflow traces.
    if hasattr(referent_core, "validate_lexicons"):
        qdf, qmd = referent_core.validate_lexicons(dict_dir)
        qdf.to_csv(out_dir / "lexicon_quality_report.csv", index=False)
        (out_dir / "lexicon_quality_report.md").write_text(qmd, encoding="utf-8")
        chg = dict_dir / "dictionary_change_log.csv"
        if chg.exists():
            try:
                pd.read_csv(chg).to_csv(out_dir / "dictionary_change_log.csv", index=False)
            except Exception:
                (out_dir / "dictionary_change_log.csv").write_text(chg.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            pd.DataFrame(columns=["timestamp", "action", "term", "lemma", "dictionary", "category", "status", "details"]).to_csv(
                out_dir / "dictionary_change_log.csv", index=False
            )
    else:
        qdf = pd.DataFrame()
        qdf.to_csv(out_dir / "lexicon_quality_report.csv", index=False)
        (out_dir / "lexicon_quality_report.md").write_text("# lexicon_quality_report\n\n- unavailable in current core\n", encoding="utf-8")
    if not traces_df.empty:
        traces_df.to_json(out_dir / "formula_traces.json", orient="records", force_ascii=False, indent=2)
        if ENABLE_HEAVY_EXPORTS_IN_UI:
            _excel_safe_df(traces_df).to_excel(out_dir / "formula_traces.xlsx", index=False)
    if len(scored) > _FORMULA_TRACES_MAX_CONTEXTS:
        (out_dir / "formula_traces.note.txt").write_text(
            f"Formula traces generated for first {_FORMULA_TRACES_MAX_CONTEXTS} contexts "
            f"out of {len(scored)} for performance. Full numeric outputs remain in contexts_full.csv.",
            encoding="utf-8",
        )

    dist_idi = _distribution_stats(scored, "IDI_raw", percentile_basis)
    dist_emi = _distribution_stats(scored, "EMI_raw", percentile_basis)
    dist_mti = _distribution_stats(scored, "MTI_raw", percentile_basis)
    dist_ip = _distribution_stats(scored, "IP_i", percentile_basis)
    dist_ip_abs = _distribution_stats(scored, "IP_abs_i", percentile_basis)

    calibration_detailed = pd.DataFrame()
    calibration_report = pd.DataFrame()
    if calibration_path and calibration_path.exists():
        cal_df = _read_calibration_df(calibration_path)
        calibration_detailed, calibration_report = _compute_calibration_report(cal_df, dict_dir, ip_formula_mode)
        calibration_detailed.to_csv(out_dir / "calibration_detailed.csv", index=False)

    if ENABLE_HEAVY_EXPORTS_IN_UI:
        with pd.ExcelWriter(out_dir / "distribution_stats.xlsx", engine="openpyxl") as xw:
            _excel_safe_df(dist_idi).to_excel(xw, index=False, sheet_name="IDI_distribution")
            _excel_safe_df(dist_emi).to_excel(xw, index=False, sheet_name="EMI_distribution")
            _excel_safe_df(dist_mti).to_excel(xw, index=False, sheet_name="MTI_distribution")
            _excel_safe_df(dist_ip).to_excel(xw, index=False, sheet_name="IP_distribution")
            _excel_safe_df(dist_ip_abs).to_excel(xw, index=False, sheet_name="IP_abs_distribution")

        scored_xlsx = scored.head(_XLSX_CONTEXTS_MAX_ROWS)
        marker_traces_sheet = marker_traces.head(_XLSX_MARKER_TRACES_MAX_ROWS)
        with pd.ExcelWriter(out_dir / "summary_matrix.xlsx", engine="openpyxl") as xw:
            _excel_safe_df(matrix).to_excel(xw, index=False, sheet_name="summary_matrix")
            _excel_safe_df(by_media_ref).to_excel(xw, index=False, sheet_name="long_table")
            _excel_safe_df(scored_xlsx).to_excel(xw, index=False, sheet_name="contexts_full")
            _excel_safe_df(flagged).to_excel(xw, index=False, sheet_name="flagged_cases")
            _excel_safe_df(marker_traces_sheet).to_excel(xw, index=False, sheet_name="marker_traces")
            if 'qdf' in locals() and not qdf.empty:
                _excel_safe_df(qdf).to_excel(xw, index=False, sheet_name="lexicon_quality")
            if not calibration_report.empty:
                _excel_safe_df(calibration_report).to_excel(xw, index=False, sheet_name="calibration_report")
        if len(scored) > _XLSX_CONTEXTS_MAX_ROWS:
            (out_dir / "summary_matrix.xlsx.note.txt").write_text(
                f"Sheet contexts_full truncated to {_XLSX_CONTEXTS_MAX_ROWS} rows for performance. "
                f"Full data is in contexts_full.csv ({len(scored)} rows).",
                encoding="utf-8",
            )

        if not calibration_report.empty:
            _excel_safe_df(calibration_report).to_excel(out_dir / "calibration_report.xlsx", index=False)

    report_lines = [
        "# analysis_report",
        "",
        "## Corpus overview",
        f"- documents: {len(docs)}",
        f"- contexts: {len(scored)}",
        f"- technical_excluded: {int((scored['aggregation_weight'] == 0).sum()) if 'aggregation_weight' in scored.columns else 0}",
        "",
        "## Reference country overview",
    ]
    for ref in ["China", "USA", "Russia"]:
        part = scored[scored["ref_country"] == ref]
        if part.empty:
            continue
        report_lines.append(
            f"- {ref}: contexts={len(part)}, mean_EVI={float(part['EVI_raw'].mean()):.2f}, mean_IP={float(part['IP_i'].mean()):.6f}"
        )
    report_lines.extend(
        [
            "",
            "## Main formulas",
            "- IDI = N_ideol / N_content",
            "- EMI = (1/3*N_e_w + 2/3*N_e_m + N_e_s) / N_content",
            "- MTI = N_met / N_content",
            "- EVI = P_r - N_r",
            "- EVI_norm = EVI / 10",
            "- IP_i = EVI_norm × (1 + IDI + EMI + MTI)",
            "- IP_final = Σ(S_i × IP_i) / ΣS_i",
            "",
            "## Marker basis and lexicon methodology",
            "- NLP libraries are used only for technical preprocessing (sentence split, tokenization, normalization).",
            "- Scientific marker classification is defined by lexicons and rubric rules.",
            "- Marker traces are exported to marker_traces.csv/json/xlsx for verification.",
            "",
        ]
    )
    if not traces_df.empty:
        report_lines.append("## Formula examples")
        for _, tr in traces_df.head(12).iterrows():
            report_lines.append(f"- [{tr['context_id']}] {tr['formula_name']}: {tr['formula_substitution']}")
    (out_dir / "analysis_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    return {
        "docs": len(docs),
        "contexts": len(scored),
        "flagged": len(flagged),
        "technical_excluded": int((scored["aggregation_weight"] == 0).sum()) if "aggregation_weight" in scored.columns else 0,
        "calibration_types": int(calibration_report["calibration_type"].nunique()) if not calibration_report.empty else 0,
    }


def _split_marker_cell(cell: str) -> List[str]:
    if not isinstance(cell, str) or not cell.strip():
        return []
    return [x.strip() for x in cell.split(";") if x.strip()]


def _assign_keyword_category(ref_country: str, matched_keywords: str) -> str:
    cats = REFERENT_CATEGORY_KEYWORDS.get(ref_country, {})
    kws = [k.casefold() for k in _split_marker_cell(matched_keywords)]
    if not kws:
        return "other"
    matched = []
    for cat, hints in cats.items():
        hh = [h.casefold() for h in hints]
        if any(any(h in kw for h in hh) for kw in kws):
            matched.append(cat)
    return "; ".join(matched) if matched else "other"


def _build_referent_view_df(contexts_df: pd.DataFrame) -> pd.DataFrame:
    df = contexts_df.copy()
    if "matched_keywords" not in df.columns:
        df["matched_keywords"] = ""
    df["keyword_category"] = df.apply(
        lambda r: _assign_keyword_category(str(r.get("ref_country", "")), str(r.get("matched_keywords", ""))),
        axis=1,
    )
    return df


def _safe_read_table(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        if path.suffix.lower() == ".csv":
            return pd.read_csv(path).fillna("")
        if path.suffix.lower() in {".xlsx", ".xls"}:
            return pd.read_excel(path).fillna("")
    except Exception:
        return pd.DataFrame()
    return pd.DataFrame()


def _render_marker_base_panel(dict_dir: Path) -> None:
    st.markdown("### Маркерная база")
    st.caption("NLP-библиотеки используются только для технической обработки текста. Научная классификация маркеров задается словарями, рубрикаторами и контекстными правилами.")
    tabs = st.tabs(
        [
            "1. Что такое маркер?",
            "2. Словари или библиотеки?",
            "3. IDI markers",
            "4. EMI markers",
            "5. MTI markers",
            "6. EVI rubric",
            "7. S_r patterns",
            "8. Candidate terms",
            "9. Verified terms",
            "10. Change log",
        ]
    )
    with tabs[0]:
        st.info("Маркер — это языковая единица/формула, которая в конкретном референтном контексте участвует в формировании имиджа государства.")
    with tabs[1]:
        st.write("Словари = научная модель; NLP-библиотеки = только технический слой (tokenize, sentence split, POS/лемматизация).")
    with tabs[2]:
        st.dataframe(_safe_read_table(dict_dir / "ideological_markers.csv").head(300), use_container_width=True)
    with tabs[3]:
        st.dataframe(_safe_read_table(dict_dir / "emotional_markers.csv").head(300), use_container_width=True)
    with tabs[4]:
        st.dataframe(_safe_read_table(dict_dir / "metaphor_markers.csv").head(300), use_container_width=True)
    with tabs[5]:
        st.dataframe(_safe_read_table(dict_dir / "evi_lexicon.csv").head(300), use_container_width=True)
        st.dataframe(_safe_read_table(dict_dir / "actor_actions.csv").head(200), use_container_width=True)
        st.dataframe(_safe_read_table(dict_dir / "consequence_markers.csv").head(200), use_container_width=True)
        st.dataframe(_safe_read_table(dict_dir / "ideological_frames.csv").head(200), use_container_width=True)
    with tabs[6]:
        st.dataframe(_safe_read_table(dict_dir / "salience_patterns.csv").head(300), use_container_width=True)
        st.dataframe(_safe_read_table(dict_dir / "technical_mention_patterns.csv").head(300), use_container_width=True)
    with tabs[7]:
        st.dataframe(_safe_read_table(dict_dir / "candidate_terms.csv").head(500), use_container_width=True)
    with tabs[8]:
        st.dataframe(_safe_read_table(dict_dir / "verified_terms.csv").head(500), use_container_width=True)
        st.dataframe(_safe_read_table(dict_dir / "rejected_terms.csv").head(500), use_container_width=True)
    with tabs[9]:
        st.dataframe(_safe_read_table(dict_dir / "dictionary_change_log.csv").head(500), use_container_width=True)


def _dominant_discrete_evi(values: pd.Series) -> int:
    allowed = {-2, -1, 0, 1, 2}
    vals = []
    for v in values.dropna().tolist():
        try:
            iv = int(round(float(v)))
        except Exception:
            continue
        if iv in allowed:
            vals.append(iv)
    if not vals:
        return 0
    vc = pd.Series(vals).value_counts()
    top_count = int(vc.max())
    top_vals = [int(x) for x in vc[vc == top_count].index.tolist()]
    if len(top_vals) == 1:
        return top_vals[0]
    mean_v = sum(vals) / len(vals)
    top_vals.sort(key=lambda x: (abs(x - mean_v), -abs(x)))
    return int(top_vals[0])


def _render_proof_contexts(df: pd.DataFrame, marker_col: str, title: str, limit: int = 6) -> None:
    st.markdown(f"**{title}**")
    if marker_col not in df.columns:
        st.caption("Для этой версии данных колонка маркеров отсутствует.")
        return
    tmp = df.copy()
    tmp["_marker_list"] = tmp[marker_col].fillna("").astype(str).map(_split_marker_cell)
    tmp = tmp[tmp["_marker_list"].map(len) > 0]
    if tmp.empty:
        st.caption("Маркеры не найдены в текущей выборке.")
        return
    tmp = tmp.head(limit)
    for _, r in tmp.iterrows():
        terms = r["_marker_list"]
        meta = f"{r.get('context_id','')} | {r.get('outlet_name','')} | {r.get('date','')} | {r.get('keyword_category','')}"
        st.caption(meta)
        st.markdown(
            f"<div style='padding:10px;border:1px solid #334155;border-radius:8px;line-height:1.6'>{_highlight_terms_html(str(r.get('context_text','')), terms)}</div>",
            unsafe_allow_html=True,
        )


def _sign_label(v: float) -> str:
    if v > 0:
        return "положительный"
    if v < 0:
        return "отрицательный"
    return "нейтральный"


def _evi_mode_ru(mode: str) -> str:
    m = (mode or "").strip().lower()
    mapping = {
        "fine": "Точный режим: оценка от -10 до +10.",
        "suggested": "Автоподсказка: система предлагает оценку по правилам.",
        "manual": "Ручная разметка: оценка берется из вашего CSV.",
        "calibration-assisted": "Калибровочный режим: оценка с опорой на калибровочный корпус.",
        "coarse": "Legacy режим (скрыт): укрупненная оценка -2..+2.",
    }
    return mapping.get(m, m)


def _percentile_basis_ru_to_internal(label: str) -> str:
    m = {
        "Весь корпус": "full corpus",
        "По стране медиа": "selected media_country",
        "По референту": "selected ref_country",
        "Страна медиа × референт": "media_country × ref_country",
    }
    return m.get(label, "full corpus")


def _percentile_basis_internal_to_ru(value: str) -> str:
    m = {
        "full corpus": "весь корпус",
        "selected media_country": "по стране медиа",
        "selected ref_country": "по референту",
        "media_country × ref_country": "страна медиа × референт",
    }
    return m.get((value or "").strip(), str(value))


def _collect_terms(series: pd.Series) -> List[str]:
    terms: List[str] = []
    for val in series.fillna("").astype(str).tolist():
        for t in _split_marker_cell(val):
            if t:
                terms.append(t.casefold())
    return terms


def _dominant_frames_and_strategies(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    terms = []
    for col in ["found_ideol_markers", "evi_pos_markers", "evi_neg_markers", "found_metaphor_markers"]:
        if col in df.columns:
            terms.extend(_collect_terms(df[col]))
    bag = pd.Series(terms).value_counts() if terms else pd.Series(dtype=int)

    frame_rules = {
        "Суверенитет и легитимность": ["sovereignty", "суверенитет", "legitimate", "responsible actor", "defender"],
        "Угроза и секьюритизация": ["threat", "aggression", "security", "угроза", "агресс", "конфликт"],
        "Партнерство и развитие": ["cooperation", "development", "partnership", "growth", "cooperat", "развитие"],
        "Геополитическое соперничество": ["hegemony", "authoritarian", "санкц", "sanction", "nato", "military"],
    }
    strategy_rules = {
        "Легитимация": ["legitimate", "responsible", "stability", "protects", "defends", "cooperation"],
        "Делегитимация": ["violates", "aggressor", "threat", "authoritarian", "диктат", "угроза"],
        "Секьюритизация": ["security", "threat", "military", "defense", "sanction", "конфликт"],
        "Эмоционализация": ["fear", "anger", "catastrophe", "heroic", "panic", "outrage"],
        "Метафоризация": ["battle", "frontline", "wave", "chessboard", "storm", "path"],
    }

    frame_rows = []
    for label, keys in frame_rules.items():
        score = 0
        examples = []
        for term, cnt in bag.items():
            if any(k in term for k in keys):
                score += int(cnt)
                if len(examples) < 5:
                    examples.append(term)
        if score > 0:
            frame_rows.append({"frame": label, "score": score, "examples": ", ".join(examples)})
    frame_df = pd.DataFrame(frame_rows).sort_values("score", ascending=False) if frame_rows else pd.DataFrame(columns=["frame", "score", "examples"])

    strategy_rows = []
    for label, keys in strategy_rules.items():
        score = 0
        examples = []
        for term, cnt in bag.items():
            if any(k in term for k in keys):
                score += int(cnt)
                if len(examples) < 5:
                    examples.append(term)
        if score > 0:
            strategy_rows.append({"strategy": label, "score": score, "examples": ", ".join(examples)})
    strategy_df = pd.DataFrame(strategy_rows).sort_values("score", ascending=False) if strategy_rows else pd.DataFrame(columns=["strategy", "score", "examples"])

    return frame_df, strategy_df


def show_referent_dashboard(
    out_dir: Path,
    default_ref: str,
    default_category: str,
    evi_mode: str,
    exclude_technical_mentions: bool,
    show_evi_rubric_details: bool,
    show_salience_diagnostics: bool,
    display_precision: int = 6,
    show_percent_values: bool = True,
    show_empirical_percentiles: bool = True,
    percentile_basis: str = "full corpus",
    use_calibration_anchors: bool = False,
    mini_referents_raw: str = "",
) -> None:
    p_ctx = out_dir / "contexts_full.csv"
    if not p_ctx.exists():
        st.error("Файл contexts_full.csv не найден.")
        return

    df_all = pd.read_csv(p_ctx)
    if df_all.empty:
        st.warning("Нет контекстов для отображения.")
        return
    df_all = _build_referent_view_df(df_all)

    refs = [r for r in ["China", "USA", "Russia"] if r in set(df_all["ref_country"].astype(str))]
    if not refs:
        st.warning("В данных нет референтов China/USA/Russia.")
        return

    if default_ref not in refs:
        default_ref = refs[0]
    ref_country = st.selectbox("Референт анализа", options=refs, index=refs.index(default_ref), key="ref_country_main")

    df_ref = df_all[df_all["ref_country"] == ref_country].copy()
    categories = sorted({c for val in df_ref.get("keyword_category", pd.Series(dtype=str)).dropna().astype(str) for c in [x.strip() for x in val.split(";")] if c})
    categories = ["all"] + categories
    cat_index = categories.index(default_category) if default_category in categories else 0
    category = st.selectbox("Категория ключевых слов", options=categories, index=cat_index, key="ref_cat_main")
    if category != "all":
        df_ref = df_ref[df_ref["keyword_category"].astype(str).str.contains(rf"(^|;\s*){re.escape(category)}($|;)", regex=True)]

    if df_ref.empty:
        st.warning("После фильтрации по референту/категории не осталось контекстов.")
        return

    numeric_defaults = {
        "IDI": 0.0,
        "EMI": 0.0,
        "MTI": 0.0,
        "N_content": 0,
        "N_ideol": 0,
        "N_e_w": 0,
        "N_e_m": 0,
        "N_e_s": 0,
        "N_met": 0,
        "referent_salience": 1.0,
        "EVI": 0.0,
        "EVI_raw": 0.0,
        "EVI_norm": 0.0,
        "IP": 0.0,
    }
    text_defaults = {
        "context_id": "",
        "outlet_name": "Unknown",
        "date": "",
        "matched_keywords": "",
        "context_text": "",
        "evi_explanation": "",
        "positive_evidence_terms": "",
        "negative_evidence_terms": "",
    }
    for c, d in numeric_defaults.items():
        if c not in df_ref.columns:
            df_ref[c] = d
    for c, d in text_defaults.items():
        if c not in df_ref.columns:
            df_ref[c] = d

    if "positive_score" not in df_ref.columns:
        df_ref["positive_score"] = 0.0
    if "negative_score" not in df_ref.columns:
        df_ref["negative_score"] = 0.0

    df_ref["EVI_raw"] = pd.to_numeric(df_ref.get("EVI_raw", df_ref.get("EVI", 0.0)), errors="coerce").fillna(0.0)
    df_ref["EVI"] = pd.to_numeric(df_ref.get("EVI", df_ref["EVI_raw"]), errors="coerce").fillna(0.0)
    df_ref["EVI_norm"] = pd.to_numeric(df_ref.get("EVI_norm", df_ref["EVI_raw"] / 10.0), errors="coerce").fillna(0.0)

    if hasattr(referent_core, "compute_context_ip"):
        df_ref = referent_core.compute_context_ip(df_ref)
    else:
        df_ref["discursive_energy"] = df_ref["IDI"] + df_ref["EMI"] + df_ref["MTI"]
        df_ref["IP_context"] = df_ref["EVI_norm"] * (1.0 + df_ref["discursive_energy"])
        df_ref["IP_context_abs"] = df_ref["IP_context"].abs()
        df_ref["aggregation_weight"] = df_ref["referent_salience"].clip(lower=0.0, upper=1.0)

    for alias_col, src_col in [("IP_i", "IP_context"), ("IP_abs_i", "IP_context_abs")]:
        if alias_col not in df_ref.columns:
            df_ref[alias_col] = pd.to_numeric(df_ref.get(src_col, 0.0), errors="coerce").fillna(0.0)

    if "aggregation_weight" not in df_ref.columns:
        df_ref["aggregation_weight"] = pd.to_numeric(df_ref.get("referent_salience", 1.0), errors="coerce").fillna(1.0).clip(0.0, 1.0)

    if exclude_technical_mentions and "is_technical_mention" in df_ref.columns:
        df_ref.loc[df_ref["is_technical_mention"] == True, "aggregation_weight"] = 0.0

    def _bundle(g: pd.DataFrame) -> Dict[str, float]:
        if g.empty:
            return {
                "contexts": 0,
                "articles": 0,
                "n_content": 0.0,
                "n_ideol": 0.0,
                "n_met": 0.0,
                "n_ew": 0.0,
                "n_em": 0.0,
                "n_es": 0.0,
                "weighted_emotion_sum": 0.0,
                "idi": 0.0,
                "emi": 0.0,
                "mti": 0.0,
                "evi": 0.0,
                "evi_norm": 0.0,
                "ip_final": 0.0,
                "ip_abs": 0.0,
                "w_num": 0.0,
                "w_den": 0.0,
                "idi_pct": 0.0,
                "emi_pct": 0.0,
                "mti_pct": 0.0,
                "ip_pct": 0.0,
                "ip_abs_pct": 0.0,
                "tech_excluded": 0,
                "analyzed": 0,
            }

        valid = g[g["aggregation_weight"] > 0].copy()
        metric_df = valid if not valid.empty else g.copy()

        n_content = max(float(pd.to_numeric(metric_df.get("N_content", 0), errors="coerce").fillna(0).sum()), 1.0)
        n_ideol = float(pd.to_numeric(metric_df.get("N_ideol", 0), errors="coerce").fillna(0).sum())
        n_met = float(pd.to_numeric(metric_df.get("N_met", 0), errors="coerce").fillna(0).sum())
        n_ew = pd.to_numeric(metric_df.get("N_e_w", 0), errors="coerce").fillna(0)
        n_em = pd.to_numeric(metric_df.get("N_e_m", 0), errors="coerce").fillna(0)
        n_es = pd.to_numeric(metric_df.get("N_e_s", 0), errors="coerce").fillna(0)
        w_emotion = float(((n_ew / 3.0) + (2.0 * n_em / 3.0) + n_es).sum())

        idi = float(n_ideol / n_content)
        emi = float(w_emotion / n_content)
        mti = float(n_met / n_content)
        evi = float(pd.to_numeric(metric_df.get("EVI_raw", 0), errors="coerce").fillna(0).mean())
        evi_norm = float(pd.to_numeric(metric_df.get("EVI_norm", 0), errors="coerce").fillna(0).mean())

        if not valid.empty and float(valid["aggregation_weight"].sum()) > 0:
            w = pd.to_numeric(valid["aggregation_weight"], errors="coerce").fillna(0)
            ip = pd.to_numeric(valid.get("IP_i", valid.get("IP_context", 0)), errors="coerce").fillna(0)
            ip_abs = pd.to_numeric(valid.get("IP_abs_i", valid.get("IP_context_abs", 0)), errors="coerce").fillna(0)
            num = float((w * ip).sum())
            den = float(w.sum())
            num_abs = float((w * ip_abs).sum())
            ip_final = float(num / den) if den > 0 else 0.0
            ip_abs_final = float(num_abs / den) if den > 0 else 0.0
            analyzed = int(len(valid))
        else:
            num = den = num_abs = 0.0
            ip_final = 0.0
            ip_abs_final = 0.0
            analyzed = 0

        def _m(col: str) -> float:
            if col not in metric_df.columns:
                return 0.0
            return float(pd.to_numeric(metric_df[col], errors="coerce").fillna(0).mean())

        return {
            "contexts": int(len(g)),
            "articles": int(g["doc_id"].nunique()) if "doc_id" in g.columns else 0,
            "n_content": n_content,
            "n_ideol": n_ideol,
            "n_met": n_met,
            "n_ew": float(n_ew.sum()),
            "n_em": float(n_em.sum()),
            "n_es": float(n_es.sum()),
            "weighted_emotion_sum": w_emotion,
            "idi": idi,
            "emi": emi,
            "mti": mti,
            "evi": evi,
            "evi_norm": evi_norm,
            "ip_final": ip_final,
            "ip_abs": ip_abs_final,
            "w_num": num,
            "w_den": den,
            "w_num_abs": num_abs,
            "idi_pct": _m("IDI_percentile"),
            "emi_pct": _m("EMI_percentile"),
            "mti_pct": _m("MTI_percentile"),
            "ip_pct": _m("IP_percentile"),
            "ip_abs_pct": _m("IP_abs_percentile"),
            "tech_excluded": int((pd.to_numeric(g["aggregation_weight"], errors="coerce").fillna(0) == 0).sum()),
            "analyzed": analyzed,
        }

    total = _bundle(df_ref)

    st.subheader(f"Референтный анализ: {ref_country}")
    st.caption(
        f"Калибровка работает в backend. Режим: `{evi_mode}`; база процентилей: `{_percentile_basis_internal_to_ru(percentile_basis)}`."
    )

    fmt_raw = f".{int(display_precision)}f"

    st.markdown("### 1) Формулы модели")
    st.code(
        "IDI = N_ideol / N_content\n"
        "EMI = (1/3*N_e_w + 2/3*N_e_m + N_e_s) / N_content\n"
        "MTI = N_met / N_content\n"
        "EVI = P_r - N_r; EVI_norm = EVI / 10\n"
        "IP_i = EVI_norm_i * (1 + IDI_i + EMI_i + MTI_i)\n"
        "IP_final = Σ(S_i * IP_i) / ΣS_i",
        language="text",
    )

    context_formula = total["evi_norm"] * (1.0 + total["idi"] + total["emi"] + total["mti"])
    st.code(
        "Подстановка по вашему корпусу:\n"
        f"IDI = N_ideol / N_content = {total['n_ideol']:.0f} / {total['n_content']:.0f} = {total['idi']:{fmt_raw}}\n"
        f"EMI = (1/3*N_e_w + 2/3*N_e_m + N_e_s) / N_content\n"
        f"    = (1/3*{total['n_ew']:.0f} + 2/3*{total['n_em']:.0f} + {total['n_es']:.0f}) / {total['n_content']:.0f}\n"
        f"    = {total['weighted_emotion_sum']:.4f} / {total['n_content']:.0f} = {total['emi']:{fmt_raw}}\n"
        f"MTI = N_met / N_content = {total['n_met']:.0f} / {total['n_content']:.0f} = {total['mti']:{fmt_raw}}\n"
        f"EVI = {total['evi']:.2f}; EVI_norm = EVI/10 = {total['evi_norm']:.4f}\n"
        f"IP_context(mean) = {total['evi_norm']:.4f} * (1 + {total['idi']:{fmt_raw}} + {total['emi']:{fmt_raw}} + {total['mti']:{fmt_raw}}) = {context_formula:.6f}\n"
        f"IP_final = Σ(S_i*IP_i)/ΣS_i = {total['w_num']:.6f} / {total['w_den']:.6f} = {total['ip_final']:.6f}",
        language="text",
    )
    st.caption(
        "Что это значит: IDI/EMI/MTI показывают плотность маркеров в тексте; "
        "EVI задает направление оценки (плюс/минус), а IP_final — итоговый вектор имиджа с учетом веса контекстов."
    )

    st.markdown("### 2) Реальные числа анализа")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Контексты", total["contexts"])
    c2.metric("Статьи", total["articles"])
    c3.metric("Техн. исключено", total["tech_excluded"])
    c4.metric("Знак имиджа", _sign_label(total["ip_final"]))

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("IDI", f"{total['idi']:{fmt_raw}}")
    c6.metric("EMI", f"{total['emi']:{fmt_raw}}")
    c7.metric("MTI", f"{total['mti']:{fmt_raw}}")
    c8.metric("EVI", f"{total['evi']:.2f}")

    c9, c10, c11 = st.columns(3)
    c9.metric("IP_final", f"{total['ip_final']:.6f}")
    c10.metric("IP_abs_final", f"{total['ip_abs']:.6f}")
    c11.metric("Контексты в расчете", total["analyzed"])

    st.info(_interpret_ip(total["ip_final"], total["ip_abs"]))
    st.caption(
        "Коротко: если IP_final > 0, в корпусе доминирует положительный образ референта; "
        "если < 0 — отрицательный. IP_abs_final показывает силу воздействия вне зависимости от знака."
    )

    st.markdown("### 3) Шкалы 0–100 (эмпирические процентили)")
    evi_scale = max(0.0, min(100.0, (total["evi_norm"] + 1.0) * 50.0))
    p_df = pd.DataFrame(
        [
            {"indicator": "IDI", "percentile_0_100": total["idi_pct"]},
            {"indicator": "EMI", "percentile_0_100": total["emi_pct"]},
            {"indicator": "MTI", "percentile_0_100": total["mti_pct"]},
            {"indicator": "IP", "percentile_0_100": total["ip_pct"]},
            {"indicator": "IP_abs", "percentile_0_100": total["ip_abs_pct"]},
            {"indicator": "EVI_norm_scale", "percentile_0_100": evi_scale},
        ]
    )
    p_df["percentile_0_100"] = pd.to_numeric(p_df["percentile_0_100"], errors="coerce").fillna(0.0).clip(0.0, 100.0)
    st.dataframe(p_df, use_container_width=True)
    st.plotly_chart(
        px.bar(
            p_df,
            x="indicator",
            y="percentile_0_100",
            text=p_df["percentile_0_100"].map(lambda v: f"{v:.1f}"),
            range_y=[0, 100],
            template="plotly_dark",
            title="Положение индикаторов на шкале 0–100",
        ),
        use_container_width=True,
    )

    st.markdown("### 4) Мини-референты внутри выбранного референта")
    mini_terms_raw = [x.strip() for x in re.split(r"[,\n;]+", str(mini_referents_raw)) if x.strip()]
    # Deduplicate while preserving order to keep selectbox stable.
    seen_terms = set()
    mini_terms = []
    for t in mini_terms_raw:
        k = t.casefold()
        if k in seen_terms:
            continue
        seen_terms.add(k)
        mini_terms.append(t)
    if not mini_terms:
        st.caption("Добавьте мини-референты в левом меню, например: китайская экономика, си цзиньпин, пекин.")
    else:
        rows = []
        ctx_text = df_ref["context_text"].fillna("").astype(str)
        kw_text = df_ref["matched_keywords"].fillna("").astype(str)
        for term in mini_terms:
            try:
                # regex=False is much more stable for arbitrary user-entered mini-referents.
                mask = ctx_text.str.contains(term, case=False, regex=False) | kw_text.str.contains(term, case=False, regex=False)
            except Exception:
                mask = pd.Series([False] * len(df_ref), index=df_ref.index)
            sub = df_ref[mask].copy()
            b = _bundle(sub)
            rows.append(
                {
                    "mini_referent": term,
                    "contexts": b["contexts"],
                    "articles": b["articles"],
                    "IDI": b["idi"],
                    "EMI": b["emi"],
                    "MTI": b["mti"],
                    "EVI": b["evi"],
                    "IP_final": b["ip_final"],
                    "IP_abs": b["ip_abs"],
                    "IDI_pctl": b["idi_pct"],
                    "EMI_pctl": b["emi_pct"],
                    "MTI_pctl": b["mti_pct"],
                    "IP_pctl": b["ip_pct"],
                }
            )

        mini_df = pd.DataFrame(rows)
        st.dataframe(mini_df, use_container_width=True)

        if not mini_df.empty:
            st.plotly_chart(
                px.bar(
                    mini_df,
                    x="mini_referent",
                    y="IP_final",
                    color="contexts",
                    template="plotly_dark",
                    title="IP_final по мини-референтам",
                ),
                use_container_width=True,
            )
            pcols = ["mini_referent", "IDI_pctl", "EMI_pctl", "MTI_pctl", "IP_pctl"]
            m2 = mini_df[pcols].melt(id_vars=["mini_referent"], var_name="indicator", value_name="percentile")
            st.plotly_chart(
                px.line(
                    m2,
                    x="mini_referent",
                    y="percentile",
                    color="indicator",
                    markers=True,
                    template="plotly_dark",
                    title="Процентили 0–100 по мини-референтам",
                ),
                use_container_width=True,
            )

            term_options = mini_df["mini_referent"].tolist()
            term_pick = st.selectbox(
                "Показать контексты по мини-референту",
                options=term_options,
                index=0,
                key="mini_ref_pick",
            )
            try:
                mask = ctx_text.str.contains(term_pick, case=False, regex=False) | kw_text.str.contains(term_pick, case=False, regex=False)
            except Exception:
                mask = pd.Series([False] * len(df_ref), index=df_ref.index)
            sub_ctx = df_ref[mask].copy()
            sub_ctx["context_preview"] = sub_ctx["context_text"].fillna("").astype(str).str.slice(0, 500)
            cols = [
                c
                for c in [
                    "context_id",
                    "outlet_name",
                    "date",
                    "matched_keywords",
                    "EVI",
                    "EVI_norm",
                    "IP_i",
                    "context_preview",
                ]
                if c in sub_ctx.columns
            ]
            st.caption("Легкий режим показа контекстов (таблица), чтобы не перегружать страницу.")
            show_n = min(200, len(sub_ctx))
            st.dataframe(sub_ctx[cols].head(show_n), use_container_width=True)
            max_export_rows = 5000
            export_df = sub_ctx[cols].head(max_export_rows).copy()
            if len(sub_ctx) > max_export_rows:
                st.warning(
                    f"Для стабильности экспорт ограничен первыми {max_export_rows} строками "
                    f"(всего найдено: {len(sub_ctx)})."
                )
            csv_data = export_df.to_csv(index=False).encode("utf-8")
            safe_term = re.sub(r"[^a-zA-Z0-9_-]+", "_", term_pick).strip("_") or "mini_referent"
            st.download_button(
                label=f"Скачать контексты мини-референта: {term_pick}",
                data=csv_data,
                file_name=f"mini_referent_{safe_term}.csv",
                mime="text/csv",
            )

    st.markdown("### 5) Контексты и маркерные обоснования")
    view_cols = [c for c in ["context_id", "outlet_name", "date", "matched_keywords", "IDI", "EMI", "MTI", "EVI_raw", "referent_salience", "IP_i"] if c in df_ref.columns]
    st.dataframe(df_ref[view_cols].head(200), use_container_width=True)
    context_ids = df_ref["context_id"].astype(str).tolist()
    if context_ids:
        pick_ctx = st.selectbox("Выберите context_id для детального маркерного просмотра", context_ids, index=0, key="ctx_marker_pick")
        r = df_ref[df_ref["context_id"].astype(str) == str(pick_ctx)].head(1)
        if not r.empty:
            rr = r.iloc[0]
            st.caption(str(rr.get("context_text", ""))[:1500])
            mtp = out_dir / "marker_traces.csv"
            ctx_traces = pd.DataFrame()
            if mtp.exists():
                try:
                    ctx_traces = pd.read_csv(mtp).fillna("")
                    ctx_traces = ctx_traces[ctx_traces["context_id"].astype(str) == str(pick_ctx)]
                except Exception:
                    ctx_traces = pd.DataFrame()

            def _clean_text_value(v: object) -> str:
                if v is None:
                    return ""
                sv = str(v).strip()
                if sv == "" or sv.casefold() in {"nan", "none", "null"}:
                    return ""
                return sv

            def _terms_from_traces(indicator: str) -> str:
                if ctx_traces.empty or "indicator" not in ctx_traces.columns:
                    return ""
                sub = ctx_traces[ctx_traces["indicator"].astype(str).str.casefold() == indicator.casefold()]
                if sub.empty:
                    return ""
                terms = []
                if "term_found" in sub.columns:
                    terms = [str(x).strip() for x in sub["term_found"].tolist() if str(x).strip()]
                terms = sorted(set(terms))
                return ", ".join(terms)

            idi_txt = _clean_text_value(rr.get("found_ideol_markers", ""))
            emi_txt = _clean_text_value(rr.get("found_emotional_markers", ""))
            mti_txt = _clean_text_value(rr.get("found_metaphor_markers", ""))
            if not idi_txt:
                idi_txt = _terms_from_traces("IDI")
            if not emi_txt:
                emi_txt = _terms_from_traces("EMI")
            if not mti_txt:
                mti_txt = _terms_from_traces("MTI")

            with st.expander("Найденные IDI-маркеры", expanded=False):
                st.write(idi_txt or "Маркеры не найдены в этом контексте.")
            with st.expander("Найденные EMI-маркеры", expanded=False):
                st.write(emi_txt or "Маркеры не найдены в этом контексте.")
            with st.expander("Найденные MTI-маркеры", expanded=False):
                st.write(mti_txt or "Маркеры не найдены в этом контексте.")
            with st.expander("Обоснование EVI", expanded=False):
                evi_expl = _clean_text_value(rr.get("evi_explanation", ""))
                pos_terms = _clean_text_value(rr.get("positive_evidence_terms", ""))
                neg_terms = _clean_text_value(rr.get("negative_evidence_terms", ""))
                evi_ev = _clean_text_value(rr.get("evi_evidence", "{}")) or "{}"
                st.write(evi_expl or "Явной оценочной аргументации в этом контексте не обнаружено.")
                st.write(f"Positive terms: {pos_terms or '—'}")
                st.write(f"Negative terms: {neg_terms or '—'}")
                st.write(f"EVI evidence JSON: {evi_ev}")
            with st.expander("Обоснование S_r", expanded=False):
                s_label = _clean_text_value(rr.get("salience_label", ""))
                s_exp = _clean_text_value(rr.get("salience_explanation", "")) or _clean_text_value(rr.get("technical_mention_reason", ""))
                st.write(f"S_r = {rr.get('referent_salience', 0)}; label = {s_label or '—'}")
                st.write(s_exp or "Подробное обоснование значимости не указано.")
            with st.expander("Все marker traces (этот context_id)", expanded=False):
                if not ctx_traces.empty:
                    st.dataframe(ctx_traces, use_container_width=True)
                else:
                    st.caption("Файл marker_traces.csv не найден.")

    marker_dict_dir = out_dir / "referent_dicts"
    if not marker_dict_dir.exists():
        marker_dict_dir = ROOT_DIR / "lexicons"
    _render_marker_base_panel(marker_dict_dir)



def zip_dir_bytes(dir_path: Path) -> bytes:
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(dir_path.rglob("*")):
            if fp.is_file():
                zf.write(fp, arcname=fp.relative_to(dir_path).as_posix())
    mem.seek(0)
    return mem.read()


def read_csv_preview(path: Path, limit: int = 20) -> List[List[str]]:
    rows = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for i, row in enumerate(reader):
            rows.append(row)
            if i >= limit:
                break
    return rows


def show_charts(out_dir: Path) -> None:
    st.subheader("Диаграммы")
    p_source = out_dir / "stage1_profile_source.csv"
    p_country = out_dir / "stage1_profile_country.csv"
    p_year = out_dir / "stage1_profile_year.csv"
    p_pp = out_dir / "stage7_persuasion_summary_country_year.csv"

    c1, c2 = st.columns(2)
    if p_source.exists():
        df = pd.read_csv(p_source).sort_values("doc_count", ascending=False).set_index("source")
        with c1:
            st.markdown("**Распределение по источникам**")
            st.bar_chart(df["doc_count"])
    if p_country.exists():
        df = pd.read_csv(p_country).sort_values("doc_count", ascending=False).set_index("country")
        with c2:
            st.markdown("**Распределение по странам**")
            st.bar_chart(df["doc_count"])

    if p_year.exists():
        df = pd.read_csv(p_year).sort_values("year").set_index("year")
        st.markdown("**Динамика по годам**")
        st.line_chart(df["doc_count"])

    if p_pp.exists():
        df = pd.read_csv(p_pp).sort_values(["country", "year"])
        st.markdown("**Воздействующий потенциал (IP) по годам**")
        value_col = "avg_IP" if "avg_IP" in df.columns else "avg_PP_weighted"
        pivot_pp = df.pivot(index="year", columns="country", values=value_col).fillna(0.0)
        st.line_chart(pivot_pp)
        st.markdown("**Индексы IDI / EMI / EVI / MTI (средние по странам)**")
        idx = df.groupby("country")[["avg_IDI", "avg_EMI", "avg_EVI", "avg_MTI"]].mean().reset_index().set_index("country")
        st.bar_chart(idx)


def _get_lexicon(name: str, fallback: dict) -> dict:
    return getattr(core, name, fallback)


def build_five_indicator_df(docs: List[core.Doc]) -> pd.DataFrame:
    ideology_fallback = {
        "ideol": {"sovereignty", "kedaulatan", "pancasila", "unity", "stability", "national", "суверенитет", "единство", "стабильность"},
        "prec": {"washington", "beijing", "moscow", "putin", "biden", "trump", "xi", "сша", "россия", "китай", "кпк"},
        "slog": {"national", "interest", "stability", "security", "unity", "национальный", "интерес", "безопасность"},
        "dich": {"we", "they", "our", "their", "us", "them", "kita", "mereka", "мы", "они", "наш", "их"},
    }
    emotion_fallback = {
        "weak": {"concern", "worry", "uncertain", "khawatir", "cemas", "тревога", "сомнение"},
        "medium": {"fear", "anger", "pride", "hope", "trust", "marah", "bangga", "страх", "гнев", "гордость", "надежда"},
        "strong": {"panic", "threat", "catastrophe", "shock", "outrage", "ancaman", "krisis", "паника", "угроза", "катастрофа"},
    }
    eval_fallback = {
        "rational": {"strategic", "important", "legal", "effective", "necessary", "penting", "стратегический", "важный", "законный"},
        "emotional": {"outrageous", "heroic", "shameful", "brutal", "berbahaya", "ужасный", "героический", "агрессивный"},
        "explicit": {"must", "should", "need", "harus", "wajib", "perlu", "должен", "должны", "нужно"},
        "implicit": {"allegedly", "claimed", "reportedly", "so-called", "seolah", "якобы", "будто"},
    }
    metaphor_fallback = {
        "weak": {"wave", "path", "bridge", "shield", "gelombang", "jembatan", "волна", "путь", "мост"},
        "medium": {"battle", "arena", "storm", "engine", "medan", "badai", "битва", "арена", "шторм"},
        "strong": {"chess", "wounded", "organism", "frontline", "perang", "шахмат", "ранен", "фронт"},
    }

    ideology = _get_lexicon("IDEOLOGY_MARKERS", ideology_fallback)
    emotion = _get_lexicon("EMOTION_MARKERS", emotion_fallback)
    evaluation = _get_lexicon("EVALUATION_MARKERS", eval_fallback)
    metaphor = _get_lexicon("METAPHOR_MARKERS", metaphor_fallback)

    referent_aliases = {
        "usa": {
            "usa", "us", "u.s", "u.s.", "united", "states", "america", "american", "washington",
            "white", "house", "pentagon", "state", "department", "congress", "senate", "biden", "trump",
            "сша", "соединенный", "штат", "америка", "американский", "вашингтон", "белый", "дом", "пентагон",
        },
        "russia": {
            "russia", "russian", "rusia", "moscow", "kremlin", "putin", "lavrov",
            "россия", "российский", "москва", "кремль", "путин", "лавров",
        },
        "china": {
            "china", "chinese", "cina", "tiongkok", "beijing", "xi", "jinping", "ccp", "prc",
            "belt", "road", "yuan", "pla", "xinjiang", "taiwan", "hong", "kong",
            "китай", "китайский", "пекин", "кпк", "юань", "ся", "цзиньпин", "пояс", "путь",
            "тайвань", "гонконг", "синьцзян",
        },
    }
    sentence_splitter = re.compile(r"(?<=[\.\!\?])\s+")

    def content_len(tokens: List[str]) -> int:
        return sum(1 for t in tokens if core.is_content(t))

    rows = []
    for d in docs:
        toks = d.tokens
        if not toks:
            continue
        c = {}
        for t in toks:
            c[t] = c.get(t, 0) + 1
        W = max(content_len(toks), 1)

        # IDI share in [0,1]
        n_ideol = sum(c.get(t, 0) for t in ideology["ideol"]) + sum(c.get(t, 0) for t in ideology["prec"]) + sum(c.get(t, 0) for t in ideology["slog"]) + sum(c.get(t, 0) for t in ideology["dich"])
        IDI_share = min(max(n_ideol / W, 0.0), 1.0)
        IDI = IDI_share

        # EMI share in [0,1]
        e_w = sum(c.get(t, 0) for t in emotion["weak"])
        e_m = sum(c.get(t, 0) for t in emotion["medium"])
        e_s = sum(c.get(t, 0) for t in emotion["strong"])
        EMI_share = min(max(((e_w / 3.0) + (2.0 * e_m / 3.0) + e_s) / W, 0.0), 1.0)
        EMI = EMI_share

        # MTI share in [0,1]
        n_met = sum(c.get(t, 0) for t in metaphor["weak"]) + sum(c.get(t, 0) for t in metaphor["medium"]) + sum(c.get(t, 0) for t in metaphor["strong"])
        MTI_share = min(max(n_met / W, 0.0), 1.0)
        MTI = MTI_share

        # EVI (-2..2) on referent-focused expanded context
        aliases = referent_aliases.get(d.primary_country, set())
        sents = [s.strip() for s in sentence_splitter.split(d.text) if s.strip()]
        selected_tokens = []
        for i, s in enumerate(sents):
            stoks = core.preprocess_tokens(core.tokenize(s), use_lemma=True)
            if any(tok in aliases for tok in stoks):
                lo = max(0, i - 1)
                hi = min(len(sents), i + 2)
                for j in range(lo, hi):
                    selected_tokens.extend(core.preprocess_tokens(core.tokenize(sents[j]), use_lemma=True))
        context_toks = selected_tokens if selected_tokens else toks
        pos_lex = getattr(core, "SENT_POS_BY_LANG", {}).get(d.language, getattr(core, "SENT_POS", set()))
        neg_lex = getattr(core, "SENT_NEG_BY_LANG", {}).get(d.language, getattr(core, "SENT_NEG", set()))
        ref_w = max(content_len(context_toks), 1)
        score = (sum(1 for t in context_toks if t in pos_lex) - sum(1 for t in context_toks if t in neg_lex)) / ref_w
        if score <= -0.02:
            EVI = -2
        elif score < -0.005:
            EVI = -1
        elif score < 0.005:
            EVI = 0
        elif score < 0.02:
            EVI = 1
        else:
            EVI = 2

        # IP in [-6, +6]
        IP = (IDI + EMI + MTI) * EVI
        IP = max(min(IP, 6.0), -6.0)

        rows.append(
            {
                "source": d.source,
                "country": d.primary_country,
                "year": d.year,
                "IDI": IDI,
                "EMI": EMI,
                "EVI": EVI,
                "MTI": MTI,
                "IDI_share": IDI_share,
                "EMI_share": EMI_share,
                "MTI_share": MTI_share,
                "IP": IP,
                "PP": IP,  # backward-compat alias for older UI blocks
            }
        )
    return pd.DataFrame(rows)


def _collect_marker_hits_for_doc(d: core.Doc) -> dict:
    ideology_fallback = {
        "ideol": {"sovereignty", "kedaulatan", "pancasila", "unity", "stability", "national", "суверенитет", "единство", "стабильность"},
        "prec": {"washington", "beijing", "moscow", "putin", "biden", "trump", "xi", "сша", "россия", "китай", "кпк"},
        "slog": {"national", "interest", "stability", "security", "unity", "национальный", "интерес", "безопасность"},
        "dich": {"we", "they", "our", "their", "us", "them", "kita", "mereka", "мы", "они", "наш", "их"},
    }
    emotion_fallback = {
        "weak": {"concern", "worry", "uncertain", "khawatir", "cemas", "тревога", "сомнение"},
        "medium": {"fear", "anger", "pride", "hope", "trust", "marah", "bangga", "страх", "гнев", "гордость", "надежда"},
        "strong": {"panic", "threat", "catastrophe", "shock", "outrage", "ancaman", "krisis", "паника", "угроза", "катастрофа"},
    }
    eval_fallback = {
        "rational": {"strategic", "important", "legal", "effective", "necessary", "penting", "стратегический", "важный", "законный"},
        "emotional": {"outrageous", "heroic", "shameful", "brutal", "berbahaya", "ужасный", "героический", "агрессивный"},
        "explicit": {"must", "should", "need", "harus", "wajib", "perlu", "должен", "должны", "нужно"},
        "implicit": {"allegedly", "claimed", "reportedly", "so-called", "seolah", "якобы", "будто"},
    }
    metaphor_fallback = {
        "weak": {"wave", "path", "bridge", "shield", "gelombang", "jembatan", "волна", "путь", "мост"},
        "medium": {"battle", "arena", "storm", "engine", "medan", "badai", "битва", "арена", "шторм"},
        "strong": {"chess", "wounded", "organism", "frontline", "perang", "шахмат", "ранен", "фронт"},
    }
    ideology = _get_lexicon("IDEOLOGY_MARKERS", ideology_fallback)
    emotion = _get_lexicon("EMOTION_MARKERS", emotion_fallback)
    evaluation = _get_lexicon("EVALUATION_MARKERS", eval_fallback)
    metaphor = _get_lexicon("METAPHOR_MARKERS", metaphor_fallback)

    cnt = {}
    for t in d.tokens:
        cnt[t] = cnt.get(t, 0) + 1

    def hits(words: set[str]) -> dict:
        return {w: cnt[w] for w in words if w in cnt}

    return {
        "IDI": {
            "ideol": hits(set(ideology["ideol"])),
            "prec": hits(set(ideology["prec"])),
            "slog": hits(set(ideology["slog"])),
            "dich": hits(set(ideology["dich"])),
        },
        "EMI": {
            "weak": hits(set(emotion["weak"])),
            "medium": hits(set(emotion["medium"])),
            "strong": hits(set(emotion["strong"])),
        },
        "EVI": {
            "rational": hits(set(evaluation["rational"])),
            "emotional": hits(set(evaluation["emotional"])),
            "explicit": hits(set(evaluation["explicit"])),
            "implicit": hits(set(evaluation["implicit"])),
        },
        "MTI": {
            "weak": hits(set(metaphor["weak"])),
            "medium": hits(set(metaphor["medium"])),
            "strong": hits(set(metaphor["strong"])),
        },
    }


def _highlight_terms_html(text: str, terms: List[str]) -> str:
    safe = html.escape(text)
    for t in sorted(set(terms), key=len, reverse=True):
        if len(t.strip()) < 2:
            continue
        p = re.compile(rf"(?i)\b({re.escape(t)})\b")
        safe = p.sub(r"<mark style='background:#ffd166;color:#111;padding:1px 3px;border-radius:3px;'>\1</mark>", safe)
    return safe.replace("\n", "<br>")


def _extract_context_blocks(text: str, terms: List[str], max_blocks: int = 15) -> List[dict]:
    if not text.strip() or not terms:
        return []
    sentence_splitter = re.compile(r"(?<=[\.\!\?])\s+")
    sents = [s.strip() for s in sentence_splitter.split(text) if s.strip()]
    if not sents:
        return []
    pats = [re.compile(rf"(?i)\b{re.escape(t)}\b") for t in sorted(set(terms), key=len, reverse=True) if t.strip()]
    blocks = []
    seen = set()
    for i, s in enumerate(sents):
        matched = [t for t, p in zip(sorted(set(terms), key=len, reverse=True), pats) if p.search(s)]
        if not matched:
            continue
        key = (i, tuple(sorted(matched)))
        if key in seen:
            continue
        seen.add(key)
        prev_sent = sents[i - 1] if i - 1 >= 0 else ""
        next_sent = sents[i + 1] if i + 1 < len(sents) else ""
        expanded = " ".join([x for x in [prev_sent, s, next_sent] if x]).strip()
        blocks.append({"hit_sentence": s, "expanded_context": expanded, "markers": ", ".join(sorted(set(matched)))})
        if len(blocks) >= max_blocks:
            break
    return blocks


def show_five_indicator_charts(docs: List[core.Doc], selected_indicator: str) -> None:
    df = build_five_indicator_df(docs)
    if df.empty:
        return

    def lvl(v: float, bounds: tuple[float, float, float, float]) -> str:
        b1, b2, b3, b4 = bounds
        if v < b1:
            return "очень низкий"
        if v < b2:
            return "низкий"
        if v < b3:
            return "средний"
        if v < b4:
            return "высокий"
        return "очень высокий"

    def pp_lvl(v: float) -> str:
        a = abs(v)
        if a < 0.5:
            return "очень низкий"
        if a < 1.5:
            return "низкий"
        if a < 3.0:
            return "средний"
        if a < 4.5:
            return "высокий"
        return "очень высокий"

    st.subheader("5 обязательных индикаторов")
    avg = df[["IDI", "EMI", "EVI", "MTI", "IP"]].mean()

    indicator_specs = [
        {
            "code": "IDI",
            "label": "Идеологичность (IDI)",
            "value": float(avg["IDI"]),
            "bounds": (0.03, 0.06, 0.11, 0.16),
            "max_scale": 1.0,
            "about": "Показывает, насколько текст насыщен идеологическими рамками: «свои/чужие», суверенитет, ценностные формулы.",
            "meaning_low": "Низкий IDI: текст больше информирует, чем идеологически направляет.",
            "meaning_high": "Высокий IDI: текст заметно формирует «правильную» интерпретацию через ценностные маркеры.",
            "scale": "Шкала (доля 0..1): 0.00–0.02 низкий, 0.03–0.05 сниженный, 0.06–0.10 средний, 0.11–0.15 высокий, >0.15 очень высокий.",
        },
        {
            "code": "EMI",
            "label": "Эмоциональность (EMI)",
            "value": float(avg["EMI"]),
            "bounds": (0.03, 0.06, 0.11, 0.16),
            "max_scale": 1.0,
            "about": "Показывает силу эмоционального давления (взвешенно: слабые=1/3, средние=2/3, сильные=1.0).",
            "meaning_low": "Низкий EMI: текст подан более нейтрально и рационально.",
            "meaning_high": "Высокий EMI: текст активно воздействует на эмоции аудитории.",
            "scale": "Шкала (доля 0..1): 0.00–0.02 низкий, 0.03–0.05 сниженный, 0.06–0.10 средний, 0.11–0.15 высокий, >0.15 очень высокий.",
        },
        {
            "code": "EVI",
            "label": "Оценка объекта (EVI)",
            "value": float(avg["EVI"]),
            "bounds": (-1.5, -0.5, 0.5, 1.5),
            "max_scale": 2.0,
            "about": "Показывает, насколько явно и интенсивно объект описывается как «хороший/плохой».",
            "meaning_low": "Низкий EVI: мало явных оценок, тон ближе к констатации.",
            "meaning_high": "Высокий EVI: оценки систематичны и задают нужное отношение к объекту.",
            "scale": "Шкала дискретная: -2 (резко негативно), -1 (негативно), 0 (нейтрально), +1 (позитивно), +2 (резко позитивно).",
        },
        {
            "code": "MTI",
            "label": "Метафоричность (MTI)",
            "value": float(avg["MTI"]),
            "bounds": (0.03, 0.06, 0.11, 0.16),
            "max_scale": 1.0,
            "about": "Показывает, насколько активно используются образные модели (метафоры) для объяснения политики.",
            "meaning_low": "Низкий MTI: текст говорит преимущественно буквально, без сильной образности.",
            "meaning_high": "Высокий MTI: метафоры заметно направляют восприятие и упрощают сложные темы.",
            "scale": "Шкала (доля 0..1): 0.00–0.02 низкий, 0.03–0.05 сниженный, 0.06–0.10 средний, 0.11–0.15 высокий, >0.15 очень высокий.",
        },
        {
            "code": "IP",
            "label": "Воздействующий потенциал (IP)",
            "value": float(avg["IP"]),
            "bounds": (-3.0, -0.5, 0.5, 3.0),
            "max_scale": 6.0,
            "about": "Итоговый индекс воздействия: IP = (IDI + EMI + MTI) × EVI.",
            "meaning_low": "Низкий IP: текст слабо влияет на установки читателя.",
            "meaning_high": "Высокий IP: текст вероятно формирует устойчивое отношение к теме/стране.",
            "scale": "Диапазон: от -6 до +6. Знак показывает направление (минус/плюс), модуль — силу воздействия.",
        },
    ]

    selected_spec = next((x for x in indicator_specs if x["code"] == selected_indicator), indicator_specs[0])
    value = selected_spec["value"]
    bounds = selected_spec["bounds"]
    level = pp_lvl(value) if selected_spec["code"] == "IP" else lvl(value, bounds)
    if selected_spec["code"] == "EVI":
        normalized = abs(value) / selected_spec["max_scale"]
    elif selected_spec["code"] == "IP":
        normalized = abs(value) / selected_spec["max_scale"]
    else:
        normalized = value / selected_spec["max_scale"]
    normalized = max(0.0, min(normalized, 1.0))
    st.markdown(f"### {selected_spec['label']}")
    if selected_spec["code"] == "EVI":
        st.metric(selected_spec["code"], f"{int(round(value))}")
    else:
        st.metric(selected_spec["code"], f"{value:.3f}")
    st.progress(normalized)
    st.caption(selected_spec["about"])
    st.markdown(f"- {selected_spec['scale']}\n- {selected_spec['meaning_low']}\n- {selected_spec['meaning_high']}")
    st.info(f"Частный случай (по корпусу): текущее значение `{value:.3f}` — это **{level} уровень** по данному индикатору.")

    st.markdown("### Маркеры в анализируемом тексте")
    doc_labels = [f"{i+1}. {d.source} | {d.year} | {d.primary_country} | {d.title[:55]}" for i, d in enumerate(docs)]
    chosen = st.selectbox("Выберите текст для детального разбора", options=doc_labels, index=0)
    idx = doc_labels.index(chosen)
    dsel = docs[idx]
    df_doc = build_five_indicator_df([dsel])
    if not df_doc.empty:
        v = float(df_doc.iloc[0]["IP" if selected_spec["code"] == "IP" else selected_spec["code"]])
        l = pp_lvl(v) if selected_spec["code"] == "IP" else lvl(v, selected_spec["bounds"])
        shown_v = str(int(round(v))) if selected_spec["code"] == "EVI" else f"{v:.3f}"
        st.success(f"Текущий случай: `{selected_spec['code']}={shown_v}` ({l} уровень).")

    if selected_spec["code"] == "IP":
        st.markdown("**Прозрачная формула интегративного индикатора**")
        st.code("IP = (IDI + EMI + MTI) × EVI", language="text")
        if not df_doc.empty:
            row0 = df_doc.iloc[0]
            st.code(
                f"IP = ({row0['IDI']:.3f} + {row0['EMI']:.3f} + {row0['MTI']:.3f}) × {int(round(row0['EVI']))} = {row0['IP']:.3f}",
                language="text",
            )

    marker_hits = _collect_marker_hits_for_doc(dsel)
    marker_terms = []
    marker_rows = []
    if selected_spec["code"] in marker_hits:
        for cat, m in marker_hits[selected_spec["code"]].items():
            for term, n in sorted(m.items(), key=lambda x: x[1], reverse=True):
                marker_terms.append(term)
                marker_rows.append({"category": cat, "marker": term, "count": n})
    if marker_rows:
        st.dataframe(pd.DataFrame(marker_rows), use_container_width=True)
        st.markdown("**Подсветка маркеров в тексте**")
        st.markdown(
            f"<div style='padding:12px;border:1px solid #3a3a3a;border-radius:8px;max-height:320px;overflow:auto;line-height:1.6'>{_highlight_terms_html(dsel.text, marker_terms)}</div>",
            unsafe_allow_html=True,
        )
        st.markdown("**Контекстные блоки (предложение с маркером ±1 предложение)**")
        blocks = _extract_context_blocks(dsel.text, marker_terms, max_blocks=12)
        if blocks:
            for i, b in enumerate(blocks, start=1):
                st.markdown(f"{i}. Маркеры: `{b['markers']}`")
                st.markdown(
                    f"<div style='padding:10px;border:1px solid #334155;border-radius:8px;line-height:1.6'>{_highlight_terms_html(b['expanded_context'], marker_terms)}</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("Для выбранного индикатора контекстные блоки в этом тексте не найдены.")
    else:
        st.warning("Для этого индикатора в выбранном тексте маркеры не найдены.")

    col_name = "IP" if selected_indicator == "IP" else selected_indicator
    title_name = "IP" if selected_indicator == "IP" else selected_indicator

    st.markdown(f"### Графики индикатора {title_name}")
    c1, c2 = st.columns(2)

    # 1) Распределение выбранного индикатора по документам
    with c1:
        fig_hist = px.histogram(
            df,
            x=col_name,
            nbins=20,
            template="plotly_dark",
            title=f"Распределение {title_name} по документам",
        )
        fig_hist.update_layout(height=360, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_hist, use_container_width=True)

    # 2) Среднее по странам
    with c2:
        by_country = df.groupby("country", as_index=False)[col_name].mean().sort_values(col_name, ascending=False)
        fig_country = px.bar(
            by_country,
            x="country",
            y=col_name,
            template="plotly_dark",
            title=f"Средний {title_name} по странам",
        )
        fig_country.update_layout(height=360, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_country, use_container_width=True)

    # 3) Динамика по годам
    by_year = df.groupby(["year", "country"], as_index=False)[col_name].mean()
    fig_line = px.line(
        by_year,
        x="year",
        y=col_name,
        color="country",
        markers=True,
        template="plotly_dark",
        title=f"Динамика {title_name} по годам",
    )
    fig_line.update_layout(height=360, margin=dict(l=20, r=20, t=40, b=20))
    st.plotly_chart(fig_line, use_container_width=True)

    # 4) Специальный график для дискретной шкалы EVI
    if selected_indicator == "EVI":
        evi_dist = (
            df.groupby("EVI", as_index=False)
            .size()
            .rename(columns={"size": "doc_count"})
            .sort_values("EVI")
        )
        fig_evi = px.bar(
            evi_dist,
            x="EVI",
            y="doc_count",
            template="plotly_dark",
            title="Распределение оценок EVI (-2..2)",
        )
        fig_evi.update_layout(height=320, margin=dict(l=20, r=20, t=40, b=20))
        st.plotly_chart(fig_evi, use_container_width=True)


def run_analysis(docs: List[core.Doc], out_dir: Path, top_n: int, kwic_window: int, kwic_max: int, colloc_window: int, colloc_min: int, top_n_logodds: int, dedup: bool, near_dup_jaccard: float, near_dup_hamming: int):
    dedup_stats = {
        "total_docs_before_dedup": len(docs),
        "exact_duplicates_removed": 0,
        "near_duplicates_removed": 0,
        "total_docs_after_dedup": len(docs),
    }

    if dedup:
        docs, dedup_stats = core.deduplicate_docs(
            docs,
            near_dup_jaccard=near_dup_jaccard,
            simhash_hamming=near_dup_hamming,
        )

    core.write_rows(out_dir / "stage1_dedup_stats.csv", ["metric", "value"], [[k, v] for k, v in dedup_stats.items()])

    if not docs:
        raise RuntimeError("После фильтрации/дедупликации не осталось документов для анализа.")

    core.stage1_corpus_profile(docs, out_dir)
    core.stage2_quantitative(docs, out_dir, top_n=top_n, kwic_window=kwic_window, kwic_max=kwic_max, colloc_window=colloc_window, colloc_min=colloc_min)
    core.stage3_qualitative(docs, out_dir)
    core.stage4_prognostic(docs, out_dir)
    core.stage5_representativeness(docs, out_dir)
    core.stage6_significance(docs, out_dir, top_n_logodds=top_n_logodds)
    # Backward compatibility: some deployed repos may still use an older analyzer core.
    if hasattr(core, "stage7_persuasion_indicator_model"):
        core.stage7_persuasion_indicator_model(docs, out_dir)

    return dedup_stats, len(docs), docs


@st.cache_data(show_spinner=False)
def _cached_read_csv(path_str: str) -> pd.DataFrame:
    return _safe_read_csv(Path(path_str))


def _load_result_tables(out_dir: Path) -> Dict[str, pd.DataFrame]:
    return {
        "contexts": _cached_read_csv(str(out_dir / "contexts_full.csv")),
        "marker_traces": _cached_read_csv(str(out_dir / "marker_traces.csv")),
        "formula_traces": _cached_read_csv(str(out_dir / "formula_traces.csv")),
        "summary_media_ref": _cached_read_csv(str(out_dir / "aggregated_by_media_country_and_ref_country.csv")),
        "flagged": _cached_read_csv(str(out_dir / "flagged_cases.csv")),
    }


def _compute_ref_summary(df_all: pd.DataFrame, ref_country: str, exclude_technical_mentions: bool) -> Dict[str, float]:
    df = df_all.copy()
    if "ref_country" in df.columns:
        df = df[df["ref_country"].astype(str) == str(ref_country)].copy()
    if df.empty:
        return {
            "contexts_with_ref": 0,
            "documents_with_ref": 0,
            "central_contexts": 0,
            "technical_excluded": 0,
            "contexts_analyzed": 0,
            "sum_salience": 0.0,
            "IDI": 0.0,
            "EMI": 0.0,
            "MTI": 0.0,
            "EVI": 0.0,
            "EVI_norm": 0.0,
            "IP_final": 0.0,
            "IP_abs_final": 0.0,
            "n_ideol": 0.0,
            "n_content": 0.0,
            "n_ew": 0.0,
            "n_em": 0.0,
            "n_es": 0.0,
            "n_met": 0.0,
            "weighted_emo_sum": 0.0,
            "ip_num": 0.0,
            "ip_den": 0.0,
        }

    for col in ["IDI", "EMI", "MTI", "EVI_raw", "EVI_norm", "IP_i", "referent_salience", "N_content", "N_ideol", "N_e_w", "N_e_m", "N_e_s", "N_met"]:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    if "IP_i" not in df.columns or (df["IP_i"] == 0).all():
        df["IP_i"] = df["EVI_norm"] * (1.0 + df["IDI"] + df["EMI"] + df["MTI"])
    df["IP_abs_i"] = df["IP_i"].abs()

    df["aggregation_weight"] = df["referent_salience"].clip(lower=0.0, upper=1.0)
    if exclude_technical_mentions and "is_technical_mention" in df.columns:
        tech_mask = df["is_technical_mention"].fillna(False).astype(bool)
        df.loc[tech_mask, "aggregation_weight"] = 0.0

    valid = df[df["aggregation_weight"] > 0].copy()
    metric_df = valid if not valid.empty else df

    n_content = float(metric_df["N_content"].sum())
    safe_n_content = max(n_content, 1.0)
    n_ideol = float(metric_df["N_ideol"].sum())
    n_ew = float(metric_df["N_e_w"].sum())
    n_em = float(metric_df["N_e_m"].sum())
    n_es = float(metric_df["N_e_s"].sum())
    n_met = float(metric_df["N_met"].sum())
    weighted_emo = float((metric_df["N_e_w"] / 3.0 + (2.0 * metric_df["N_e_m"] / 3.0) + metric_df["N_e_s"]).sum())

    idi = float(n_ideol / safe_n_content)
    emi = float(weighted_emo / safe_n_content)
    mti = float(n_met / safe_n_content)
    evi = float(metric_df["EVI_raw"].mean()) if not metric_df.empty else 0.0
    evi_norm = float(metric_df["EVI_norm"].mean()) if not metric_df.empty else 0.0

    w = valid["aggregation_weight"] if not valid.empty else pd.Series(dtype=float)
    ip_num = float((valid["IP_i"] * w).sum()) if not valid.empty else 0.0
    ip_abs_num = float((valid["IP_abs_i"] * w).sum()) if not valid.empty else 0.0
    ip_den = float(w.sum()) if not valid.empty else 0.0
    ip_final = float(ip_num / ip_den) if ip_den > 0 else 0.0
    ip_abs_final = float(ip_abs_num / ip_den) if ip_den > 0 else 0.0

    return {
        "contexts_with_ref": int(len(df)),
        "documents_with_ref": int(df["doc_id"].nunique()) if "doc_id" in df.columns else 0,
        "central_contexts": int((df["referent_salience"] == 1.0).sum()),
        "technical_excluded": int((df["aggregation_weight"] == 0).sum()),
        "contexts_analyzed": int(len(valid)),
        "sum_salience": ip_den,
        "IDI": idi,
        "EMI": emi,
        "MTI": mti,
        "EVI": evi,
        "EVI_norm": evi_norm,
        "IP_final": ip_final,
        "IP_abs_final": ip_abs_final,
        "n_ideol": n_ideol,
        "n_content": n_content,
        "n_ew": n_ew,
        "n_em": n_em,
        "n_es": n_es,
        "n_met": n_met,
        "weighted_emo_sum": weighted_emo,
        "ip_num": ip_num,
        "ip_den": ip_den,
    }


def _select_agency_input_df(
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
    use_clean_text: bool = True,
) -> Tuple[pd.DataFrame, str]:
    # Priority: stratified analytical corpus -> inventory -> contexts fallback.
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        base = stratified_df.copy()
        if use_clean_text and "text_clean" in base.columns:
            base["text"] = base["text_clean"].astype(str)
        elif "text" not in base.columns and "context_text" in base.columns:
            base["text"] = base["context_text"].astype(str)
        return base, "stratified_corpus_df"

    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        base = inventory_df.copy()
        # inventory may not contain full text; agency detection will still run but with low confidence.
        if "text" not in base.columns:
            base["text"] = ""
        return base, "corpus_inventory"

    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        base = contexts_df.copy()
        if use_clean_text and "text_clean" in base.columns:
            base["text"] = base["text_clean"].astype(str)
        elif "context_text" in base.columns:
            base["text"] = base["context_text"].astype(str)
        return base, "contexts_full"

    return pd.DataFrame(), "none"


def _drop_existing_term_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in ["mini_referent", "matched_term", "primary_referent", "referent", "keyword", "matched_keyword"]:
        if c in out.columns:
            out[c] = ""
    return out


def _select_salience_input_df(
    referent_mapping_df: pd.DataFrame,
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(referent_mapping_df, pd.DataFrame) and not referent_mapping_df.empty:
        return referent_mapping_df.copy(), "referent_mapping_df"
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        return stratified_df.copy(), "stratified_corpus_df"
    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        return inventory_df.copy(), "corpus_inventory"
    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        return contexts_df.copy(), "contexts_full"
    return pd.DataFrame(), "none"


def _select_cleaning_input_df(
    salience_df: pd.DataFrame,
    referent_mapping_df: pd.DataFrame,
    agency_df: pd.DataFrame,
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(salience_df, pd.DataFrame) and not salience_df.empty:
        return salience_df.copy(), "salience_df"
    if isinstance(referent_mapping_df, pd.DataFrame) and not referent_mapping_df.empty:
        return referent_mapping_df.copy(), "referent_mapping_df"
    if isinstance(agency_df, pd.DataFrame) and not agency_df.empty:
        return agency_df.copy(), "agency_origin_df"
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        return stratified_df.copy(), "stratified_corpus_df"
    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        return inventory_df.copy(), "corpus_inventory"
    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        return contexts_df.copy(), "contexts_full"
    return pd.DataFrame(), "none"


def _select_percentile_input_df(
    salience_df: pd.DataFrame,
    referent_mapping_df: pd.DataFrame,
    agency_df: pd.DataFrame,
    cleaning_df: pd.DataFrame,
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(salience_df, pd.DataFrame) and not salience_df.empty:
        return salience_df.copy(), "salience_df"
    if isinstance(referent_mapping_df, pd.DataFrame) and not referent_mapping_df.empty:
        return referent_mapping_df.copy(), "referent_mapping_df"
    if isinstance(agency_df, pd.DataFrame) and not agency_df.empty:
        return agency_df.copy(), "agency_origin_df"
    if isinstance(cleaning_df, pd.DataFrame) and not cleaning_df.empty:
        return cleaning_df.copy(), "cleaning_df"
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        return stratified_df.copy(), "stratified_corpus_df"
    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        return inventory_df.copy(), "corpus_inventory"
    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        return contexts_df.copy(), "contexts_full"
    return pd.DataFrame(), "none"


def _select_formula_trace_input_df(
    percentile_enriched_df: pd.DataFrame,
    salience_df: pd.DataFrame,
    referent_mapping_df: pd.DataFrame,
    agency_df: pd.DataFrame,
    cleaning_df: pd.DataFrame,
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(percentile_enriched_df, pd.DataFrame) and not percentile_enriched_df.empty:
        return percentile_enriched_df.copy(), "percentile_enriched_df"
    if isinstance(salience_df, pd.DataFrame) and not salience_df.empty:
        return salience_df.copy(), "salience_df"
    if isinstance(referent_mapping_df, pd.DataFrame) and not referent_mapping_df.empty:
        return referent_mapping_df.copy(), "referent_mapping_df"
    if isinstance(agency_df, pd.DataFrame) and not agency_df.empty:
        return agency_df.copy(), "agency_origin_df"
    if isinstance(cleaning_df, pd.DataFrame) and not cleaning_df.empty:
        return cleaning_df.copy(), "cleaning_df"
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        return stratified_df.copy(), "stratified_corpus_df"
    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        return inventory_df.copy(), "corpus_inventory"
    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        return contexts_df.copy(), "contexts_full"
    return pd.DataFrame(), "none"


def _select_context_detail_input_df(
    formula_trace_df: pd.DataFrame,
    percentile_enriched_df: pd.DataFrame,
    salience_df: pd.DataFrame,
    referent_mapping_df: pd.DataFrame,
    agency_df: pd.DataFrame,
    cleaning_df: pd.DataFrame,
    stratified_df: pd.DataFrame,
    inventory_df: pd.DataFrame,
    contexts_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, str]:
    if isinstance(formula_trace_df, pd.DataFrame) and not formula_trace_df.empty:
        return formula_trace_df.copy(), "formula_trace_df"
    if isinstance(percentile_enriched_df, pd.DataFrame) and not percentile_enriched_df.empty:
        return percentile_enriched_df.copy(), "percentile_enriched_df"
    if isinstance(salience_df, pd.DataFrame) and not salience_df.empty:
        return salience_df.copy(), "salience_df"
    if isinstance(referent_mapping_df, pd.DataFrame) and not referent_mapping_df.empty:
        return referent_mapping_df.copy(), "referent_mapping_df"
    if isinstance(agency_df, pd.DataFrame) and not agency_df.empty:
        return agency_df.copy(), "agency_origin_df"
    if isinstance(cleaning_df, pd.DataFrame) and not cleaning_df.empty:
        return cleaning_df.copy(), "cleaning_df"
    if isinstance(stratified_df, pd.DataFrame) and not stratified_df.empty:
        return stratified_df.copy(), "stratified_corpus_df"
    if isinstance(inventory_df, pd.DataFrame) and not inventory_df.empty:
        return inventory_df.copy(), "corpus_inventory"
    if isinstance(contexts_df, pd.DataFrame) and not contexts_df.empty:
        return contexts_df.copy(), "contexts_full"
    return pd.DataFrame(), "none"


def _diagnostics_lite(df_ref: pd.DataFrame, summary: Dict[str, float], out_dir: Path) -> pd.DataFrame:
    rows = []
    contexts = int(summary.get("contexts_with_ref", 0))
    technical = int(summary.get("technical_excluded", 0))

    rows.append({"check": "contexts_found", "status": "ok" if contexts > 0 else "warn", "details": f"contexts={contexts}"})
    rows.append(
        {
            "check": "technical_mentions_detected",
            "status": "warn" if (contexts > 500 and technical == 0) else "ok",
            "details": f"technical_excluded={technical}, contexts={contexts}",
        }
    )
    cal_present = (out_dir / "calibration" / "calibration_contexts.csv").exists() or DEFAULT_CALIBRATION_CONTEXTS_PATH.exists()
    rows.append({"check": "calibration_present", "status": "ok" if cal_present else "warn", "details": "default/local calibration file"})
    rows.append(
        {
            "check": "formula_traces_present",
            "status": "ok" if (out_dir / "formula_traces.json").exists() else "warn",
            "details": "formula_traces.json",
        }
    )

    if df_ref.empty:
        rows.append({"check": "evi_range", "status": "warn", "details": "no rows"})
        rows.append({"check": "evi_norm_match", "status": "warn", "details": "no rows"})
        rows.append({"check": "ip_formula_match", "status": "warn", "details": "no rows"})
    else:
        evi_bad = int((~pd.to_numeric(df_ref.get("EVI_raw", 0), errors="coerce").fillna(0).between(-10, 10)).sum())
        rows.append({"check": "evi_range", "status": "ok" if evi_bad == 0 else "warn", "details": f"bad_rows={evi_bad}"})
        evi_norm = pd.to_numeric(df_ref.get("EVI_norm", 0), errors="coerce").fillna(0)
        evi_raw = pd.to_numeric(df_ref.get("EVI_raw", 0), errors="coerce").fillna(0)
        norm_mis = int((evi_norm - (evi_raw / 10.0)).abs().gt(1e-6).sum())
        rows.append({"check": "evi_norm_match", "status": "ok" if norm_mis == 0 else "warn", "details": f"mismatch_rows={norm_mis}"})
        idi = pd.to_numeric(df_ref.get("IDI", 0), errors="coerce").fillna(0)
        emi = pd.to_numeric(df_ref.get("EMI", 0), errors="coerce").fillna(0)
        mti = pd.to_numeric(df_ref.get("MTI", 0), errors="coerce").fillna(0)
        ipi = pd.to_numeric(df_ref.get("IP_i", 0), errors="coerce").fillna(0)
        ip_should = evi_norm * (1.0 + idi + emi + mti)
        ip_mis = int((ipi - ip_should).abs().gt(1e-6).sum())
        rows.append({"check": "ip_formula_match", "status": "ok" if ip_mis == 0 else "warn", "details": f"mismatch_rows={ip_mis}"})
    rows.append(
        {
            "check": "sum_salience_nonzero",
            "status": "ok" if float(summary.get("sum_salience", 0.0)) > 0 else "warn",
            "details": f"sum_S={float(summary.get('sum_salience', 0.0)):.6f}",
        }
    )
    return pd.DataFrame(rows)


def main() -> None:
    st.set_page_config(page_title="media analizator 1.1", layout="wide")
    st.title("media analizator 1.1")
    inject_mobile_css()
    st.caption(f"Легкая Streamlit demo/beta-версия референтного анализа (China/USA/Russia). Build: {APP_BUILD}")

    if "analysis_out_dir" not in st.session_state:
        st.session_state["analysis_out_dir"] = ""
    if "analysis_stats" not in st.session_state:
        st.session_state["analysis_stats"] = {}
    if "analysis_zip" not in st.session_state:
        st.session_state["analysis_zip"] = b""
    if "analysis_error" not in st.session_state:
        st.session_state["analysis_error"] = ""
    if "corpus_inventory" not in st.session_state:
        st.session_state["corpus_inventory"] = pd.DataFrame()
    if "corpus_diag" not in st.session_state:
        st.session_state["corpus_diag"] = None
    if "corpus_diag_export_paths" not in st.session_state:
        st.session_state["corpus_diag_export_paths"] = {}
    if "selected_corpus_mode" not in st.session_state:
        st.session_state["selected_corpus_mode"] = "Полный корпус"
    if "stratified_corpus_df" not in st.session_state:
        st.session_state["stratified_corpus_df"] = pd.DataFrame()
    if "expanded_2026_df" not in st.session_state:
        st.session_state["expanded_2026_df"] = pd.DataFrame()
    if "stratification_diag" not in st.session_state:
        st.session_state["stratification_diag"] = None
    if "stratification_export_paths" not in st.session_state:
        st.session_state["stratification_export_paths"] = {}
    if "source_weights_df" not in st.session_state:
        st.session_state["source_weights_df"] = pd.DataFrame()
    if "agency_origin_df" not in st.session_state:
        st.session_state["agency_origin_df"] = pd.DataFrame()
    if "agency_origin_diag" not in st.session_state:
        st.session_state["agency_origin_diag"] = None
    if "agency_origin_export_paths" not in st.session_state:
        st.session_state["agency_origin_export_paths"] = {}
    if "referent_mapping_df" not in st.session_state:
        st.session_state["referent_mapping_df"] = pd.DataFrame()
    if "referent_mapping_diag" not in st.session_state:
        st.session_state["referent_mapping_diag"] = None
    if "referent_mapping_export_paths" not in st.session_state:
        st.session_state["referent_mapping_export_paths"] = {}
    if "salience_df" not in st.session_state:
        st.session_state["salience_df"] = pd.DataFrame()
    if "salience_diag" not in st.session_state:
        st.session_state["salience_diag"] = None
    if "salience_export_paths" not in st.session_state:
        st.session_state["salience_export_paths"] = {}
    if "cleaning_df" not in st.session_state:
        st.session_state["cleaning_df"] = pd.DataFrame()
    if "cleaning_diag" not in st.session_state:
        st.session_state["cleaning_diag"] = None
    if "cleaning_export_paths" not in st.session_state:
        st.session_state["cleaning_export_paths"] = {}
    if "calibration_df" not in st.session_state:
        st.session_state["calibration_df"] = pd.DataFrame()
    if "calibration_diag" not in st.session_state:
        st.session_state["calibration_diag"] = None
    if "calibration_distributions" not in st.session_state:
        st.session_state["calibration_distributions"] = {}
    if "percentile_enriched_df" not in st.session_state:
        st.session_state["percentile_enriched_df"] = pd.DataFrame()
    if "percentile_diag" not in st.session_state:
        st.session_state["percentile_diag"] = None
    if "calibration_export_paths" not in st.session_state:
        st.session_state["calibration_export_paths"] = {}
    if "percentile_mode" not in st.session_state:
        st.session_state["percentile_mode"] = "not_run"
    if "formula_trace_df" not in st.session_state:
        st.session_state["formula_trace_df"] = pd.DataFrame()
    if "formula_traces" not in st.session_state:
        st.session_state["formula_traces"] = []
    if "formula_trace_diag" not in st.session_state:
        st.session_state["formula_trace_diag"] = None
    if "formula_trace_export_paths" not in st.session_state:
        st.session_state["formula_trace_export_paths"] = {}
    if "dictionary_diag" not in st.session_state:
        st.session_state["dictionary_diag"] = None
    if "dictionary_issues_df" not in st.session_state:
        st.session_state["dictionary_issues_df"] = pd.DataFrame()
    if "dictionary_export_paths" not in st.session_state:
        st.session_state["dictionary_export_paths"] = {}
    if "context_detail_df" not in st.session_state:
        st.session_state["context_detail_df"] = pd.DataFrame()
    if "context_detail_diag" not in st.session_state:
        st.session_state["context_detail_diag"] = None
    if "context_detail_export_paths" not in st.session_state:
        st.session_state["context_detail_export_paths"] = {}
    if "final_export_paths" not in st.session_state:
        st.session_state["final_export_paths"] = {}
    if "final_export_diag" not in st.session_state:
        st.session_state["final_export_diag"] = None
    if "final_analysis_df" not in st.session_state:
        st.session_state["final_analysis_df"] = pd.DataFrame()
    if "final_summaries" not in st.session_state:
        st.session_state["final_summaries"] = {}
    if "pipeline_state" not in st.session_state:
        st.session_state["pipeline_state"] = None
    if "quality_gates" not in st.session_state:
        st.session_state["quality_gates"] = None
    if "readiness_assessment" not in st.session_state:
        st.session_state["readiness_assessment"] = None
    if "pipeline_audit_export_paths" not in st.session_state:
        st.session_state["pipeline_audit_export_paths"] = {}
    if "smoke_test_result" not in st.session_state:
        st.session_state["smoke_test_result"] = None
    if "smoke_test_export_paths" not in st.session_state:
        st.session_state["smoke_test_export_paths"] = {}
    if "performance_diag" not in st.session_state:
        st.session_state["performance_diag"] = None
    if "performance_export_paths" not in st.session_state:
        st.session_state["performance_export_paths"] = {}
    if "performance_smoke_result" not in st.session_state:
        st.session_state["performance_smoke_result"] = None
    if "compact_mode" not in st.session_state:
        st.session_state["compact_mode"] = False

    with st.sidebar:
        st.header("Параметры")
        render_compact_mode_toggle()
        min_year = st.number_input("Минимальный год", min_value=2000, max_value=2100, value=2022)
        max_year = st.number_input("Максимальный год", min_value=2000, max_value=2100, value=2026)
        referent_target = st.selectbox("Целевой референт", options=["China", "USA", "Russia"], index=0)
        exclude_technical_mentions = st.toggle("Исключать технические упоминания", value=True)
        mini_referents_raw = st.text_area("Мини-референты (через запятую/новую строку)", value="", height=100)
        with st.expander("Точность и отображение", expanded=False):
            display_precision = st.selectbox("Точность raw-значений", options=[4, 6, 8], index=1)
            show_percent_values = st.toggle("Показывать значения в %", value=True)
            show_empirical_percentiles = st.toggle("Показывать процентили 0–100", value=True)

        if st.button("Очистить кэш / сбросить анализ"):
            st.cache_data.clear()
            st.cache_resource.clear()
            for k in [
                "analysis_out_dir",
                "analysis_stats",
                "analysis_zip",
                "analysis_error",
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
                "final_export_paths",
                "pipeline_audit_export_paths",
                "smoke_test_export_paths",
                "performance_export_paths",
            ]:
                st.session_state[k] = "" if k in {"analysis_out_dir", "analysis_error"} else (b"" if k == "analysis_zip" else {})
            st.session_state["corpus_inventory"] = pd.DataFrame()
            st.session_state["corpus_diag"] = None
            st.session_state["selected_corpus_mode"] = "Полный корпус"
            st.session_state["stratified_corpus_df"] = pd.DataFrame()
            st.session_state["expanded_2026_df"] = pd.DataFrame()
            st.session_state["stratification_diag"] = None
            st.session_state["source_weights_df"] = pd.DataFrame()
            st.session_state["agency_origin_df"] = pd.DataFrame()
            st.session_state["agency_origin_diag"] = None
            st.session_state["referent_mapping_df"] = pd.DataFrame()
            st.session_state["referent_mapping_diag"] = None
            st.session_state["salience_df"] = pd.DataFrame()
            st.session_state["salience_diag"] = None
            st.session_state["cleaning_df"] = pd.DataFrame()
            st.session_state["cleaning_diag"] = None
            st.session_state["calibration_df"] = pd.DataFrame()
            st.session_state["calibration_diag"] = None
            st.session_state["calibration_distributions"] = {}
            st.session_state["percentile_enriched_df"] = pd.DataFrame()
            st.session_state["percentile_diag"] = None
            st.session_state["percentile_mode"] = "not_run"
            st.session_state["formula_trace_df"] = pd.DataFrame()
            st.session_state["formula_traces"] = []
            st.session_state["formula_trace_diag"] = None
            st.session_state["dictionary_diag"] = None
            st.session_state["dictionary_issues_df"] = pd.DataFrame()
            st.session_state["context_detail_df"] = pd.DataFrame()
            st.session_state["context_detail_diag"] = None
            st.session_state["final_export_diag"] = None
            st.session_state["final_analysis_df"] = pd.DataFrame()
            st.session_state["final_summaries"] = {}
            st.session_state["pipeline_state"] = None
            st.session_state["quality_gates"] = None
            st.session_state["readiness_assessment"] = None
            st.session_state["smoke_test_result"] = None
            st.session_state["performance_diag"] = None
            st.session_state["performance_smoke_result"] = None
            st.success("Кэш очищен, состояние анализа сброшено.")

    compact_mode = is_compact_mode_enabled(st.session_state)
    display_limits = get_display_limits(compact_mode)

    tab_analysis, tab_results, tab_contexts, tab_diag, tab_export = st.tabs(
        ["Анализ", "Результаты", "Контексты", "Диагностика", "Экспорт"]
    )

    with tab_analysis:
        with st.form("analysis_form"):
            c1, c2 = st.columns(2)
            with c1:
                zip_upload = st.file_uploader("ZIP с корпусом (.zip)", type=["zip"], accept_multiple_files=False)
            with c2:
                txt_uploads = st.file_uploader(
                    "Или отдельные файлы (.txt/.md/.docx/.pdf/.csv/.xlsx/.json)",
                    type=["txt", "md", "text", "docx", "pdf", "csv", "xlsx", "xls", "json"],
                    accept_multiple_files=True,
                )
            st.markdown("### Или вставьте текст вручную")
            manual_text = st.text_area("Текст для анализа", height=160)
            m1, m2, m3 = st.columns(3)
            with m1:
                manual_title = st.text_input("Заголовок (опционально)", value="Manual input")
            with m2:
                manual_source = st.text_input("Источник (опционально)", value="Manual")
            with m3:
                manual_year = st.number_input("Год ручного текста", min_value=2000, max_value=2100, value=2026)
            run_btn = st.form_submit_button("Запустить анализ", type="primary")

        if run_btn:
            st.session_state["agency_origin_df"] = pd.DataFrame()
            st.session_state["agency_origin_diag"] = None
            st.session_state["agency_origin_export_paths"] = {}
            st.session_state["referent_mapping_df"] = pd.DataFrame()
            st.session_state["referent_mapping_diag"] = None
            st.session_state["referent_mapping_export_paths"] = {}
            st.session_state["salience_df"] = pd.DataFrame()
            st.session_state["salience_diag"] = None
            st.session_state["salience_export_paths"] = {}
            st.session_state["cleaning_df"] = pd.DataFrame()
            st.session_state["cleaning_diag"] = None
            st.session_state["cleaning_export_paths"] = {}
            st.session_state["percentile_enriched_df"] = pd.DataFrame()
            st.session_state["percentile_diag"] = None
            st.session_state["percentile_mode"] = "not_run"
            st.session_state["calibration_export_paths"] = {}
            st.session_state["formula_trace_df"] = pd.DataFrame()
            st.session_state["formula_traces"] = []
            st.session_state["formula_trace_diag"] = None
            st.session_state["formula_trace_export_paths"] = {}
            st.session_state["dictionary_diag"] = None
            st.session_state["dictionary_issues_df"] = pd.DataFrame()
            st.session_state["dictionary_export_paths"] = {}
            st.session_state["context_detail_df"] = pd.DataFrame()
            st.session_state["context_detail_diag"] = None
            st.session_state["context_detail_export_paths"] = {}
            st.session_state["final_export_paths"] = {}
            st.session_state["final_export_diag"] = None
            st.session_state["final_analysis_df"] = pd.DataFrame()
            st.session_state["final_summaries"] = {}
            st.session_state["pipeline_state"] = None
            st.session_state["quality_gates"] = None
            st.session_state["readiness_assessment"] = None
            st.session_state["pipeline_audit_export_paths"] = {}
            st.session_state["smoke_test_result"] = None
            st.session_state["smoke_test_export_paths"] = {}
            st.session_state["performance_diag"] = None
            st.session_state["performance_export_paths"] = {}
            st.session_state["performance_smoke_result"] = None
            if referent_core is None:
                st.error("Референтный backend недоступен (media_analyzer_referent.py).")
            else:
                prog_box = st.empty()
                prog_bar = st.progress(0, text="Инициализация анализа...")
                progress_state = {"docs": 0, "contexts": 0, "technical": 0, "ref": referent_target}

                def set_stage(stage_key: str, **kwargs) -> None:
                    if stage_key not in PROGRESS_STAGES:
                        return
                    progress_state.update(kwargs)
                    pct, text = PROGRESS_STAGES[stage_key]
                    details = (
                        f"Документы: {int(progress_state.get('docs', 0))} | "
                        f"Контексты: {int(progress_state.get('contexts', 0))} | "
                        f"Technical excluded: {int(progress_state.get('technical', 0))} | "
                        f"Ref: {progress_state.get('ref', 'all')}"
                    )
                    prog_bar.progress(int(pct), text=text)
                    prog_box.markdown(f"**Статус анализа корпуса:** {pct}%  \n{text}  \n{details}")

                set_stage("init")
                file_items: List[Tuple[str, str]] = []
                set_stage("load")
                if zip_upload is not None:
                    file_items.extend(read_zip_corpus_files(zip_upload.getvalue()))
                file_items.extend(read_uploaded_corpus_files(txt_uploads))
                if manual_text.strip():
                    manual_blob = f"Title: {manual_title}\nDate: {int(manual_year)}\nSource: {manual_source}\n\n{manual_text.strip()}"
                    file_items.append((f"manual_{int(manual_year)}.txt", manual_blob))

                uniq = {}
                for n, t in file_items:
                    content_md5 = hashlib.md5(t.encode("utf-8", errors="ignore")).hexdigest()
                    uniq[f"{n}|{len(t)}|{content_md5}"] = (n, t)
                file_items = list(uniq.values())

                inventory_df = pd.DataFrame()
                corpus_diag = None
                if load_corpus_inventory is not None and compute_corpus_diagnostics is not None and file_items:
                    try:
                        inventory_df = load_corpus_inventory(file_items)
                        corpus_diag = compute_corpus_diagnostics(inventory_df)
                    except Exception as _diag_exc:
                        st.warning(f"Не удалось построить диагностику корпуса: {_diag_exc}")
                        inventory_df = pd.DataFrame()
                        corpus_diag = None
                st.session_state["corpus_inventory"] = inventory_df
                st.session_state["corpus_diag"] = corpus_diag

                set_stage("clean", docs=len(file_items), ref=referent_target)
                if not file_items:
                    st.warning("Не найдено входных текстов. Загрузите ZIP/файлы или вставьте текст вручную.")
                else:
                    input_df = build_referent_input_df(file_items, int(min_year), int(max_year))
                    if input_df.empty:
                        st.warning("После фильтрации по годам не осталось документов.")
                    else:
                        prefiltered_df = _quick_prefilter_by_referent(input_df, referent_target)
                        if prefiltered_df.empty:
                            set_stage("find_refs", docs=len(input_df), contexts=0, ref=referent_target)
                            st.warning(
                                "Для выбранного референта не найдено ни одного кандидата на уровне быстрых ключевых совпадений. "
                                "Анализ остановлен до этапа IP, чтобы избежать зависания."
                            )
                            st.session_state["analysis_error"] = ""
                            return

                        out_root = Path(tempfile.mkdtemp(prefix="sea_media_analysis_"))
                        out_dir = out_root / "analysis_output"
                        out_dir.mkdir(parents=True, exist_ok=True)
                        if export_corpus_diagnostics is not None and not inventory_df.empty:
                            try:
                                export_paths = export_corpus_diagnostics(inventory_df, out_dir)
                                st.session_state["corpus_diag_export_paths"] = {k: str(v) for k, v in export_paths.items()}
                            except Exception as _diag_export_exc:
                                st.warning(f"Экспорт диагностики корпуса пропущен: {_diag_export_exc}")
                                st.session_state["corpus_diag_export_paths"] = {}
                        calibration_dir = out_dir / "calibration"
                        calibration_dir.mkdir(parents=True, exist_ok=True)
                        _mirror_default_calibration_assets(calibration_dir)
                        calibration_texts_df = _safe_read_csv(DEFAULT_CALIBRATION_TEXTS_PATH) if DEFAULT_CALIBRATION_TEXTS_PATH.exists() else pd.DataFrame()
                        calibration_contexts_df = _safe_read_csv(DEFAULT_CALIBRATION_CONTEXTS_PATH) if DEFAULT_CALIBRATION_CONTEXTS_PATH.exists() else pd.DataFrame()

                        set_stage("segment", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("find_refs", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("extract_ctx", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("salience", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("ling", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("idi", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("emi", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("mti", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("evi", docs=len(prefiltered_df), ref=referent_target)
                        set_stage("ip", docs=len(prefiltered_df), ref=referent_target)

                        try:
                            stats = run_referent_analysis(
                                input_df=prefiltered_df,
                                out_dir=out_dir,
                                evi_mode="suggested",
                                exclude_technical_mentions=exclude_technical_mentions,
                                calibration_path=DEFAULT_CALIBRATION_TEXTS_PATH if DEFAULT_CALIBRATION_TEXTS_PATH.exists() else None,
                                ip_formula_mode="updated: EVI_norm * (1 + IDI + EMI + MTI)",
                                aggregation_mode="weighted by S_r",
                                percentile_basis="full corpus",
                                calibration_texts_df=calibration_texts_df if not calibration_texts_df.empty else None,
                                calibration_contexts_df=calibration_contexts_df if not calibration_contexts_df.empty else None,
                                calibration_filter="full_calibration_corpus",
                                use_empirical_percentile_interpretation=True,
                                lexicon_version=str(st.session_state.get("lexicon_version", "default")),
                                target_ref_country=referent_target,
                            )
                        except Exception as e:
                            st.session_state["analysis_error"] = str(e)
                            st.error(str(e))
                        else:
                            st.session_state["analysis_out_dir"] = str(out_dir)
                            st.session_state["analysis_stats"] = stats
                            st.session_state["analysis_zip"] = zip_dir_bytes(out_dir)
                            st.session_state["analysis_error"] = ""
                            set_stage("calib", docs=stats["docs"], contexts=stats["contexts"], technical=stats.get("technical_excluded", 0), ref=referent_target)
                            set_stage("agg", docs=stats["docs"], contexts=stats["contexts"], technical=stats.get("technical_excluded", 0), ref=referent_target)
                            set_stage("final", docs=stats["docs"], contexts=stats["contexts"], technical=stats.get("technical_excluded", 0), ref=referent_target)
                            st.success(f"Готово. Документов: {stats['docs']}, контекстов: {stats['contexts']}, flagged: {stats['flagged']}")

        if not ENABLE_ADVANCED_CALIBRATION_UI:
            st.caption("Расширенный calibration UI отключён в Streamlit demo 1.1 и развивается в локальной версии.")

    out_dir_str = str(st.session_state.get("analysis_out_dir", "") or "")
    out_dir = Path(out_dir_str) if out_dir_str else None
    tables = _load_result_tables(out_dir) if out_dir and out_dir.exists() else {
        "contexts": pd.DataFrame(), "marker_traces": pd.DataFrame(), "formula_traces": pd.DataFrame(), "summary_media_ref": pd.DataFrame(), "flagged": pd.DataFrame()
    }
    df_all = tables["contexts"].copy()

    with tab_results:
        if df_all.empty:
            st.info("Сначала запустите анализ во вкладке «Анализ».")
        else:
            refs = [r for r in ["China", "USA", "Russia"] if r in set(df_all.get("ref_country", pd.Series(dtype=str)).astype(str))]
            ref_pick = st.selectbox("Референт", options=refs if refs else ["China", "USA", "Russia"], index=0, key="res_ref_pick")
            summary = _compute_ref_summary(df_all, ref_pick, exclude_technical_mentions)
            fmt_raw = f".{int(display_precision)}f"
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Документов с референтом", summary["documents_with_ref"])
            c2.metric("Контекстов с референтом", summary["contexts_with_ref"])
            c3.metric("Центральных контекстов", summary["central_contexts"])
            c4.metric("Technical excluded", summary["technical_excluded"])
            c5.metric("IP_final", f"{summary['IP_final']:.6f}")
            c6, c7, c8, c9, c10 = st.columns(5)
            c6.metric("IDI", f"{summary['IDI']:{fmt_raw}}")
            c7.metric("EMI", f"{summary['EMI']:{fmt_raw}}")
            c8.metric("MTI", f"{summary['MTI']:{fmt_raw}}")
            c9.metric("EVI", f"{summary['EVI']:.2f}")
            c10.metric("EVI_norm", f"{summary['EVI_norm']:.4f}")
            c11, c12 = st.columns(2)
            c11.metric("IP_abs_final", f"{summary['IP_abs_final']:.6f}")
            c12.metric("Контексты в расчете", summary["contexts_analyzed"])
            st.info(_interpret_ip(summary["IP_final"], summary["IP_abs_final"]))

            st.markdown("#### Что означают показатели простыми словами")
            sign_label = "положительный" if summary["IP_final"] > 0 else ("отрицательный" if summary["IP_final"] < 0 else "нейтральный")
            st.markdown(
                "- `IDI`: доля идеологических маркеров в контекстах референта.\n"
                "- `EMI`: доля эмоциональных маркеров (с учетом силы эмоции).\n"
                "- `MTI`: доля метафорических маркеров.\n"
                "- `EVI`: итоговая оценка образа референта по шкале от -10 до +10.\n"
                "- `EVI_norm`: нормировка `EVI` в диапазон от -1 до +1.\n"
                "- `IP_final`: общий вектор воздействия образа (знак = направление).\n"
                "- `IP_abs_final`: сила воздействия без учета знака (насколько образ вообще «сильный»).\n"
                f"- По текущему расчету: образ `{ref_pick}` сейчас **{sign_label}**."
            )

            with st.expander("Пояснение формул для не-специалиста", expanded=False):
                st.markdown(
                    "1. Сначала считаем, сколько в текстах идеологических, эмоциональных и метафорических маркеров.\n"
                    "2. Затем считаем оценку образа (`EVI`): позитивные признаки минус негативные.\n"
                    "3. Нормируем оценку (`EVI_norm = EVI/10`), чтобы получить удобный диапазон от -1 до +1.\n"
                    "4. Для каждого контекста считаем воздействие: `IP_i = EVI_norm × (1 + IDI + EMI + MTI)`.\n"
                    "5. В финале усредняем `IP_i` с весами `S_r` (важность упоминания референта):\n"
                    "`IP_final = Σ(S_i × IP_i) / ΣS_i`."
                )

            st.markdown("#### Формулы и числовая подстановка")
            context_formula = summary["EVI_norm"] * (1.0 + summary["IDI"] + summary["EMI"] + summary["MTI"])
            st.code(
                "IDI = N_ideol / N_content\n"
                f"IDI = {summary['n_ideol']:.0f} / {max(summary['n_content'], 1.0):.0f} = {summary['IDI']:{fmt_raw}}\n\n"
                "EMI = (1/3*N_e_w + 2/3*N_e_m + N_e_s) / N_content\n"
                f"EMI = (1/3*{summary['n_ew']:.0f} + 2/3*{summary['n_em']:.0f} + {summary['n_es']:.0f}) / {max(summary['n_content'], 1.0):.0f} = {summary['EMI']:{fmt_raw}}\n\n"
                "MTI = N_met / N_content\n"
                f"MTI = {summary['n_met']:.0f} / {max(summary['n_content'], 1.0):.0f} = {summary['MTI']:{fmt_raw}}\n\n"
                "EVI = P_r - N_r\n"
                f"EVI = {summary['EVI']:.2f}; EVI_norm = EVI / 10 = {summary['EVI_norm']:.4f}\n\n"
                "IP_i = EVI_norm_i * (1 + IDI_i + EMI_i + MTI_i)\n"
                f"IP_context(mean) = {summary['EVI_norm']:.4f} * (1 + {summary['IDI']:{fmt_raw}} + {summary['EMI']:{fmt_raw}} + {summary['MTI']:{fmt_raw}}) = {context_formula:.6f}\n"
                "IP_final = Σ(S_i * IP_i) / ΣS_i\n"
                f"IP_final = {summary['ip_num']:.6f} / {summary['ip_den']:.6f} = {summary['IP_final']:.6f}\n"
                "IP_abs_final = Σ(S_i * |IP_i|) / ΣS_i",
                language="text",
            )
            if show_percent_values:
                st.caption(
                    f"IDI={summary['IDI']*100:.4f}% | EMI={summary['EMI']*100:.4f}% | MTI={summary['MTI']*100:.4f}%"
                )
            if show_empirical_percentiles and "IP_percentile" in df_all.columns:
                df_ref = df_all[df_all["ref_country"].astype(str) == str(ref_pick)].copy()
                ip_pct = float(pd.to_numeric(df_ref.get("IP_percentile", 0), errors="coerce").fillna(0).mean()) if not df_ref.empty else 0.0
                st.caption(f"Эмпирический процентиль IP (0–100): {ip_pct:.1f}")

    with tab_contexts:
        if df_all.empty:
            st.info("Нет contexts_full.csv. Запустите анализ.")
        else:
            df_view = _build_referent_view_df(df_all.copy())
            if "ref_country" in df_view.columns:
                df_view = df_view[df_view["ref_country"].astype(str) == str(st.session_state.get("res_ref_pick", referent_target))]
            render_dataframe_safely(
                df_view,
                title="Contexts preview",
                compact_mode=compact_mode,
                key="contexts_preview_df",
            )
            if not df_view.empty and "context_id" in df_view.columns:
                ctx_ids = df_view["context_id"].astype(str).tolist()
                ctx_pick = st.selectbox("Выберите context_id", options=ctx_ids, index=0)
                row = df_view[df_view["context_id"].astype(str) == str(ctx_pick)].head(1)
                if not row.empty:
                    r = row.iloc[0]
                    st.markdown(f"**context_id:** `{r.get('context_id','')}`")
                    st.caption(f"source/outlet/date: {r.get('source','')} / {r.get('outlet_name','')} / {r.get('date','')}")
                    st.caption(f"ref_country: {r.get('ref_country','')}")
                    st.write(str(r.get("context_text", "")))
                    st.markdown(
                        f"- IDI={float(pd.to_numeric(r.get('IDI',0), errors='coerce')):.6f}\n"
                        f"- EMI={float(pd.to_numeric(r.get('EMI',0), errors='coerce')):.6f}\n"
                        f"- MTI={float(pd.to_numeric(r.get('MTI',0), errors='coerce')):.6f}\n"
                        f"- EVI={float(pd.to_numeric(r.get('EVI_raw',0), errors='coerce')):.2f}\n"
                        f"- EVI_norm={float(pd.to_numeric(r.get('EVI_norm',0), errors='coerce')):.4f}\n"
                        f"- S_r={float(pd.to_numeric(r.get('referent_salience',0), errors='coerce')):.2f}\n"
                        f"- IP_i={float(pd.to_numeric(r.get('IP_i',0), errors='coerce')):.6f}"
                    )
                    st.caption(f"EVI explanation: {r.get('evi_explanation','')}")
                    st.caption(f"S_r explanation: {r.get('salience_explanation','')}")
                    mt = tables["marker_traces"]
                    if mt.empty:
                        st.caption("marker_traces.csv не найден или пуст.")
                    else:
                        mt_ctx = mt[mt.get("context_id", "").astype(str) == str(ctx_pick)].copy()
                        if mt_ctx.empty:
                            st.caption("Для выбранного context_id marker traces не найдены.")
                        else:
                            render_dataframe_safely(
                                mt_ctx,
                                title="Marker traces (selected context)",
                                compact_mode=compact_mode,
                                key="marker_traces_selected_context_df",
                            )

    with tab_diag:
        st.markdown("### Диагностика корпуса")
        corpus_diag = st.session_state.get("corpus_diag")
        if corpus_diag is None:
            st.info("Корпусная диагностика появится после загрузки корпуса и запуска анализа.")
        else:
            sdict = corpus_diag.summary.set_index("metric")["value"].to_dict() if hasattr(corpus_diag, "summary") and not corpus_diag.summary.empty else {}
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Всего файловых записей", int(sdict.get("total_files", 0)))
            c2.metric("Уникальных статей/URL", int(sdict.get("unique_articles", 0)))
            c3.metric("Дубликатов", int(sdict.get("duplicate_count", 0)))
            c4.metric("Доля дубликатов", f"{float(sdict.get('duplicate_rate_pct', 0.0)):.2f}%")
            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Стран СМИ", int(getattr(corpus_diag, "media_country_distribution", pd.DataFrame()).shape[0]))
            c6.metric("Источников", int(getattr(corpus_diag, "source_distribution", pd.DataFrame()).shape[0]))
            years_df = getattr(corpus_diag, "year_distribution", pd.DataFrame())
            period_txt = "n/a"
            if not years_df.empty:
                y = pd.to_numeric(years_df["year"], errors="coerce").dropna()
                if not y.empty:
                    period_txt = f"{int(y.min())}-{int(y.max())}"
            c7.metric("Период", period_txt)
            c8.metric("Доменов", int(getattr(corpus_diag, "domain_distribution", pd.DataFrame()).shape[0]))

            warns = list(getattr(corpus_diag, "warnings", []))
            if warns:
                render_warnings(warns, compact_mode=compact_mode, title="Предупреждения диагностики корпуса")
            else:
                st.success("Существенных предупреждений source bias не найдено.")

            with st.expander("Распределение по источникам", expanded=True):
                render_dataframe_safely(
                    getattr(corpus_diag, "source_distribution", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_source_distribution_df",
                )
            with st.expander("Распределение по странам СМИ", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "media_country_distribution", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_media_country_distribution_df",
                )
            with st.expander("Распределение по годам", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "year_distribution", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_year_distribution_df",
                )
            with st.expander("Распределение по референтам", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "ref_country_distribution", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_ref_country_distribution_df",
                )
            with st.expander("Распределение по доменам", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "domain_distribution", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_domain_distribution_df",
                )
            with st.expander("Source × year", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "source_year_matrix", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_source_year_matrix_df",
                )
            with st.expander("Source × ref_country", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "source_ref_matrix", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_source_ref_matrix_df",
                )
            with st.expander("Media country × ref_country", expanded=False):
                render_dataframe_safely(
                    getattr(corpus_diag, "media_country_ref_matrix", pd.DataFrame()),
                    compact_mode=compact_mode,
                    key="diag_media_country_ref_matrix_df",
                )

        st.markdown("### Режим аналитического корпуса")
        if create_stratified_sample is None or compute_sample_diagnostics is None:
            st.warning("Stratification module недоступен. Проверьте `core/stratification.py`.")
        else:
            base_corpus_df = st.session_state.get("corpus_inventory", pd.DataFrame()).copy()
            if base_corpus_df.empty and not df_all.empty:
                fallback_cols = [
                    c
                    for c in [
                        "doc_id",
                        "title",
                        "source",
                        "outlet_name",
                        "media_country",
                        "ref_country",
                        "year",
                        "date",
                        "domain",
                        "url",
                        "context_text",
                    ]
                    if c in df_all.columns
                ]
                base_corpus_df = df_all[fallback_cols].copy()
                if "doc_id" in base_corpus_df.columns:
                    base_corpus_df = base_corpus_df.drop_duplicates(subset=["doc_id"], keep="first")
                else:
                    base_corpus_df = base_corpus_df.drop_duplicates(keep="first")

            with st.form("stratification_form"):
                mode_label = st.selectbox(
                    "Режим корпуса",
                    options=[
                        "Полный корпус",
                        "Стратифицированный аналитический корпус",
                        "Расширенный срез 2026 года",
                    ],
                    index=0,
                )
                st.caption(
                    "Полный корпус: карта корпуса и robustness check. "
                    "Стратифицированный: основной сравнительный режим. "
                    "Срез 2026: анализ последнего периода с расширенными источниками."
                )
                cap_per_cell = st.number_input("cap_per_cell", min_value=5, max_value=500, value=50, step=5)
                preserve_small_cells = st.checkbox("Сохранять малые ячейки", value=True)
                source_weight_method = st.selectbox(
                    "Метод source weights",
                    options=["none", "inverse_source_share", "sqrt_inverse_source_share"],
                    index=0,
                )
                use_for_next = st.checkbox(
                    "Использовать выбранный аналитический корпус для дальнейшего анализа (beta)",
                    value=False,
                )
                strat_btn = st.form_submit_button("Сформировать аналитический корпус")

            if strat_btn:
                if base_corpus_df.empty:
                    st.warning("Нет данных корпуса для стратификации. Сначала загрузите корпус и запустите анализ.")
                else:
                    mode_key = "full_corpus"
                    mode_for_diag = "full_corpus"
                    strat_warnings: List[str] = []
                    if mode_label == "Полный корпус":
                        sampled_df = create_full_corpus_view(base_corpus_df)
                        mode_key = "full_corpus"
                    elif mode_label == "Расширенный срез 2026 года":
                        expanded_res = create_2026_expanded_slice(base_corpus_df, year=2026)
                        sampled_df = expanded_res.sampled_df
                        mode_key = "expanded_2026_slice"
                        mode_for_diag = "expanded_2026_slice"
                        strat_warnings.extend(list(expanded_res.warnings))
                    else:
                        strat_res = create_stratified_sample(
                            base_corpus_df,
                            stratify_by=["media_country", "source", "ref_country", "year", "domain"],
                            cap_per_cell=int(cap_per_cell),
                            min_per_cell=1,
                            random_state=42,
                            preserve_small_cells=bool(preserve_small_cells),
                        )
                        sampled_df = strat_res.sampled_df
                        mode_key = "stratified"
                        mode_for_diag = "stratified"
                        strat_warnings.extend(list(strat_res.warnings))
                        if strat_res.missing_columns:
                            strat_warnings.append(f"Недостающие поля стратификации: {', '.join(strat_res.missing_columns)}")
                        if strat_res.actual_stratify_by:
                            strat_warnings.append(f"Фактические поля стратификации: {', '.join(strat_res.actual_stratify_by)}")

                    weighted_df = compute_source_weights(sampled_df, method=source_weight_method)
                    strat_diag = compute_sample_diagnostics(base_corpus_df, weighted_df, mode_for_diag)
                    strat_diag["warnings"] = list(strat_diag.get("warnings", [])) + strat_warnings

                    st.session_state["selected_corpus_mode"] = mode_label
                    st.session_state["stratified_corpus_df"] = weighted_df
                    st.session_state["expanded_2026_df"] = weighted_df if mode_key == "expanded_2026_slice" else pd.DataFrame()
                    st.session_state["stratification_diag"] = strat_diag
                    st.session_state["source_weights_df"] = weighted_df[["source_share", "source_weight", "source_weight_method"]] if {"source_share", "source_weight", "source_weight_method"}.issubset(weighted_df.columns) else pd.DataFrame()

                    if out_dir and out_dir.exists() and export_stratification_outputs is not None:
                        try:
                            strat_paths = export_stratification_outputs(base_corpus_df, weighted_df, strat_diag, out_dir)
                            st.session_state["stratification_export_paths"] = {k: str(v) for k, v in strat_paths.items()}
                        except Exception as strat_export_exc:
                            st.warning(f"Экспорт стратификации пропущен: {strat_export_exc}")
                            st.session_state["stratification_export_paths"] = {}
                    else:
                        st.session_state["stratification_export_paths"] = {}

                    st.success(
                        f"Сформирован режим: {mode_label}. "
                        f"До: {int(strat_diag.get('original_total', 0))}, "
                        f"после: {int(strat_diag.get('sampled_total', 0))}."
                    )
                    if use_for_next:
                        st.info(
                            "В beta-режиме авто-подключение аналитического корпуса к основному пайплайну не включено. "
                            "Рекомендуется использовать экспорт `stratified_corpus.csv` как вход для следующего запуска анализа."
                        )

            strat_diag = st.session_state.get("stratification_diag")
            strat_df = st.session_state.get("stratified_corpus_df", pd.DataFrame())
            if strat_diag is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Документов до", int(strat_diag.get("original_total", 0)))
                c2.metric("Документов после", int(strat_diag.get("sampled_total", 0)))
                c3.metric("Retention rate", f"{float(strat_diag.get('retention_rate', 0.0)):.2f}%")
                render_warnings(strat_diag.get("warnings", []), compact_mode=compact_mode, title="Stratification warnings")
                with st.expander("Preview аналитического корпуса (head 200)", expanded=False):
                    render_dataframe_safely(
                        strat_df,
                        compact_mode=compact_mode,
                        key="strat_preview_df",
                    )
                with st.expander("Source before/after", expanded=False):
                    render_dataframe_safely(
                        strat_diag.get("source_distribution_before", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_source_before_df",
                    )
                    render_dataframe_safely(
                        strat_diag.get("source_distribution_after", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_source_after_df",
                    )
                with st.expander("Media country before/after", expanded=False):
                    render_dataframe_safely(
                        strat_diag.get("media_country_distribution_before", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_media_before_df",
                    )
                    render_dataframe_safely(
                        strat_diag.get("media_country_distribution_after", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_media_after_df",
                    )
                with st.expander("Ref country before/after", expanded=False):
                    render_dataframe_safely(
                        strat_diag.get("ref_country_distribution_before", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_ref_before_df",
                    )
                    render_dataframe_safely(
                        strat_diag.get("ref_country_distribution_after", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="strat_ref_after_df",
                    )

        st.markdown("### Происхождение текста / Agency Origin")
        if (
            add_agency_origin_columns is None
            or compute_agency_origin_diagnostics is None
            or export_agency_origin_outputs is None
        ):
            st.warning("Agency-origin module недоступен. Проверьте `core/agency_origin.py`.")
        else:
            with st.form("agency_origin_form"):
                use_clean_text = st.checkbox("Использовать очищенный текст, если доступен", value=True)
                keep_unknown_as_original = st.checkbox("Сохранять unknown как original_or_unknown", value=True)
                run_agency_btn = st.form_submit_button("Определить агентское происхождение")

            if run_agency_btn:
                strat_df_for_agency = st.session_state.get("stratified_corpus_df", pd.DataFrame())
                inventory_df_for_agency = st.session_state.get("corpus_inventory", pd.DataFrame())
                base_df, base_label = _select_agency_input_df(
                    stratified_df=strat_df_for_agency,
                    inventory_df=inventory_df_for_agency,
                    contexts_df=df_all,
                    use_clean_text=use_clean_text,
                )
                if base_df.empty:
                    st.warning(
                        "Нет доступного корпуса для agency-origin. "
                        "Сначала загрузите корпус и выполните анализ/стратификацию."
                    )
                else:
                    work_df = base_df.copy()
                    if "text" not in work_df.columns:
                        if "context_text" in work_df.columns:
                            work_df["text"] = work_df["context_text"].astype(str)
                        else:
                            work_df["text"] = ""
                    agency_df = add_agency_origin_columns(work_df)
                    if not keep_unknown_as_original and {"agency_origin", "text_origin_type"}.issubset(agency_df.columns):
                        unk_mask = agency_df["agency_origin"].astype(str).str.casefold().eq("unknown")
                        agency_df.loc[unk_mask, "text_origin_type"] = "unknown"
                    agency_diag = compute_agency_origin_diagnostics(agency_df)

                    st.session_state["agency_origin_df"] = agency_df
                    st.session_state["agency_origin_diag"] = agency_diag

                    if out_dir and out_dir.exists():
                        try:
                            agency_paths = export_agency_origin_outputs(agency_df, agency_diag, out_dir)
                            st.session_state["agency_origin_export_paths"] = {k: str(v) for k, v in agency_paths.items()}
                        except Exception as agency_export_exc:
                            st.warning(f"Экспорт agency-origin пропущен: {agency_export_exc}")
                            st.session_state["agency_origin_export_paths"] = {}
                    else:
                        st.session_state["agency_origin_export_paths"] = {}

                    st.success(
                        f"Agency-origin рассчитан для {len(agency_df)} записей (источник корпуса: {base_label})."
                    )

            agency_diag = st.session_state.get("agency_origin_diag")
            agency_df = st.session_state.get("agency_origin_df", pd.DataFrame())
            if agency_diag is not None:
                ag_dist = agency_diag.get("agency_origin_distribution", pd.DataFrame())
                typ_dist = agency_diag.get("text_origin_type_distribution", pd.DataFrame())
                c1, c2, c3 = st.columns(3)
                c1.metric("Записей в agency-анализе", int(len(agency_df)))
                c2.metric("Agency categories", int(ag_dist.shape[0]) if isinstance(ag_dist, pd.DataFrame) else 0)
                c3.metric("Origin type categories", int(typ_dist.shape[0]) if isinstance(typ_dist, pd.DataFrame) else 0)

                render_warnings(agency_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Agency warnings")

                with st.expander("Agency origin distribution", expanded=True):
                    render_dataframe_safely(ag_dist, compact_mode=compact_mode, key="agency_distribution_df")
                with st.expander("Text origin type distribution", expanded=False):
                    render_dataframe_safely(typ_dist, compact_mode=compact_mode, key="agency_origin_type_distribution_df")
                with st.expander("Source × agency matrix", expanded=False):
                    render_dataframe_safely(
                        agency_diag.get("source_agency_matrix", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="agency_source_matrix_df",
                    )
                with st.expander("Source × origin type matrix", expanded=False):
                    render_dataframe_safely(
                        agency_diag.get("source_origin_type_matrix", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="agency_source_origin_type_matrix_df",
                    )
                with st.expander("Agency by ref_country / year", expanded=False):
                    render_dataframe_safely(
                        agency_diag.get("agency_by_ref_country", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="agency_by_ref_df",
                    )
                    render_dataframe_safely(
                        agency_diag.get("agency_by_year", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="agency_by_year_df",
                    )
                with st.expander("Preview таблицы с agency полями (head 200)", expanded=False):
                    render_dataframe_safely(agency_df, compact_mode=compact_mode, key="agency_preview_df")

        st.markdown("### Канонические референты / Canonical Referents")
        if (
            add_canonical_referent_columns is None
            or compute_referent_mapping_diagnostics is None
            or export_referent_mapping_outputs is None
        ):
            st.warning("Referent mapping module недоступен. Проверьте `core/referents.py`.")
        else:
            with st.form("referent_mapping_form"):
                use_existing_terms = st.checkbox(
                    "Использовать existing matched terms, если они есть",
                    value=True,
                )
                search_text_if_missing = st.checkbox(
                    "Искать референты в тексте, если matched terms отсутствуют",
                    value=True,
                )
                show_risky_terms = st.checkbox(
                    "Показывать термины с риском ложных совпадений",
                    value=True,
                )
                run_refmap_btn = st.form_submit_button("Нормализовать референты")

            if run_refmap_btn:
                strat_df_for_ref = st.session_state.get("stratified_corpus_df", pd.DataFrame())
                inventory_df_for_ref = st.session_state.get("corpus_inventory", pd.DataFrame())
                base_df, base_label = _select_agency_input_df(
                    stratified_df=strat_df_for_ref,
                    inventory_df=inventory_df_for_ref,
                    contexts_df=df_all,
                    use_clean_text=True,
                )
                if base_df.empty:
                    st.warning(
                        "Нет доступного корпуса для referent mapping. "
                        "Сначала загрузите корпус и выполните анализ/стратификацию."
                    )
                else:
                    work_df = base_df.copy()
                    if not use_existing_terms:
                        work_df = _drop_existing_term_columns(work_df)
                    mapped_df = add_canonical_referent_columns(
                        work_df,
                        search_in_text_if_missing=bool(search_text_if_missing),
                    )
                    mapping_diag = compute_referent_mapping_diagnostics(mapped_df)

                    st.session_state["referent_mapping_df"] = mapped_df
                    st.session_state["referent_mapping_diag"] = mapping_diag

                    if out_dir and out_dir.exists():
                        try:
                            ref_paths = export_referent_mapping_outputs(mapped_df, mapping_diag, out_dir)
                            st.session_state["referent_mapping_export_paths"] = {k: str(v) for k, v in ref_paths.items()}
                        except Exception as ref_export_exc:
                            st.warning(f"Экспорт referent mapping пропущен: {ref_export_exc}")
                            st.session_state["referent_mapping_export_paths"] = {}
                    else:
                        st.session_state["referent_mapping_export_paths"] = {}

                    st.success(
                        f"Canonical referent mapping рассчитан для {len(mapped_df)} записей "
                        f"(источник корпуса: {base_label})."
                    )

            mapping_diag = st.session_state.get("referent_mapping_diag")
            mapped_df = st.session_state.get("referent_mapping_df", pd.DataFrame())
            if mapping_diag is not None:
                canonical_dist = mapping_diag.get("canonical_ref_distribution", pd.DataFrame())
                mini_dist = mapping_diag.get("mini_referent_distribution", pd.DataFrame())
                type_dist = mapping_diag.get("referent_type_distribution", pd.DataFrame())
                c1, c2, c3 = st.columns(3)
                c1.metric("Rows in mapping", int(len(mapped_df)))
                c2.metric("Canonical refs", int(canonical_dist.shape[0]) if isinstance(canonical_dist, pd.DataFrame) else 0)
                c3.metric("Mini-referents", int(mini_dist.shape[0]) if isinstance(mini_dist, pd.DataFrame) else 0)

                render_warnings(mapping_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Referent warnings")

                with st.expander("Canonical ref distribution", expanded=True):
                    render_dataframe_safely(canonical_dist, compact_mode=compact_mode, key="ref_canonical_distribution_df")
                with st.expander("Mini-referent distribution", expanded=False):
                    render_dataframe_safely(mini_dist, compact_mode=compact_mode, key="ref_mini_distribution_df")
                with st.expander("Referent type distribution", expanded=False):
                    render_dataframe_safely(type_dist, compact_mode=compact_mode, key="ref_type_distribution_df")
                with st.expander("Source × canonical_ref matrix", expanded=False):
                    render_dataframe_safely(
                        mapping_diag.get("source_canonical_ref_matrix", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="ref_source_matrix_df",
                    )
                with st.expander("Media country × canonical_ref matrix", expanded=False):
                    render_dataframe_safely(
                        mapping_diag.get("media_country_canonical_ref_matrix", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="ref_media_matrix_df",
                    )
                agency_matrix = mapping_diag.get("agency_canonical_ref_matrix", pd.DataFrame())
                if isinstance(agency_matrix, pd.DataFrame) and not agency_matrix.empty:
                    with st.expander("Agency origin × canonical_ref matrix", expanded=False):
                        render_dataframe_safely(agency_matrix, compact_mode=compact_mode, key="ref_agency_matrix_df")

                if not show_risky_terms and isinstance(mapped_df, pd.DataFrame) and not mapped_df.empty:
                    preview_df = mapped_df[mapped_df.get("false_positive_risk", "").astype(str).str.casefold().eq("low")].copy()
                else:
                    preview_df = mapped_df
                with st.expander("Preview таблицы canonical mapping (head 200)", expanded=False):
                    render_dataframe_safely(preview_df, compact_mode=compact_mode, key="ref_preview_df")

        st.markdown("### Референтная значимость / Salience / S_r")
        if (
            add_salience_columns is None
            or compute_salience_diagnostics is None
            or export_salience_outputs is None
            or filter_valid_analytical_contexts is None
        ):
            st.warning("Salience module недоступен. Проверьте `core/salience.py`.")
        else:
            with st.form("salience_form"):
                use_canonical_ref = st.checkbox("Использовать canonical_ref_country, если доступен", value=True)
                mark_invalid = st.checkbox("Помечать S_r=0 как invalid_for_aggregation", value=True)
                export_technical = st.checkbox("Экспортировать technical mentions отдельно", value=True)
                run_salience_btn = st.form_submit_button("Рассчитать S_r")

            if run_salience_btn:
                mapped_df_for_sal = st.session_state.get("referent_mapping_df", pd.DataFrame())
                strat_df_for_sal = st.session_state.get("stratified_corpus_df", pd.DataFrame())
                inventory_df_for_sal = st.session_state.get("corpus_inventory", pd.DataFrame())
                base_df, base_label = _select_salience_input_df(
                    referent_mapping_df=mapped_df_for_sal,
                    stratified_df=strat_df_for_sal,
                    inventory_df=inventory_df_for_sal,
                    contexts_df=df_all,
                )
                if base_df.empty:
                    st.warning(
                        "Нет доступного корпуса для salience-классификации. "
                        "Сначала загрузите корпус и выполните анализ/стратификацию."
                    )
                else:
                    work_df = base_df.copy()
                    if not use_canonical_ref and "canonical_ref_country" in work_df.columns and "ref_country" in work_df.columns:
                        work_df["canonical_ref_country"] = work_df["ref_country"]
                    sal_df = add_salience_columns(work_df)
                    if mark_invalid:
                        sal_df["valid_for_aggregation"] = pd.to_numeric(sal_df.get("S_r", 0), errors="coerce").fillna(0).gt(0)
                    sal_diag = compute_salience_diagnostics(sal_df)

                    st.session_state["salience_df"] = sal_df
                    st.session_state["salience_diag"] = sal_diag

                    if out_dir and out_dir.exists():
                        try:
                            sal_paths = export_salience_outputs(sal_df, sal_diag, out_dir)
                            if not export_technical and "technical_mentions_csv" in sal_paths:
                                # keep path map consistent for UI even if user does not need separate technical export
                                sal_paths.pop("technical_mentions_csv", None)
                            st.session_state["salience_export_paths"] = {k: str(v) for k, v in sal_paths.items()}
                        except Exception as sal_export_exc:
                            st.warning(f"Экспорт salience пропущен: {sal_export_exc}")
                            st.session_state["salience_export_paths"] = {}
                    else:
                        st.session_state["salience_export_paths"] = {}

                    st.success(
                        f"S_r рассчитан для {len(sal_df)} записей (источник корпуса: {base_label})."
                    )
                    st.info(
                        "Technical mentions detected and should be excluded from downstream aggregation."
                    )

            sal_diag = st.session_state.get("salience_diag")
            sal_df = st.session_state.get("salience_df", pd.DataFrame())
            if sal_diag is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Rows in salience", int(len(sal_df)))
                c2.metric("Technical mentions", int(sal_diag.get("technical_mentions_count", 0)))
                c3.metric("Technical share", f"{float(sal_diag.get('technical_mentions_share', 0.0)):.2f}%")

                render_warnings(sal_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Salience warnings")

                with st.expander("S_r distribution", expanded=True):
                    render_dataframe_safely(
                        sal_diag.get("S_r_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="sal_sr_distribution_df",
                    )
                with st.expander("Salience label distribution", expanded=False):
                    render_dataframe_safely(
                        sal_diag.get("salience_label_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="sal_label_distribution_df",
                    )
                with st.expander("Salience by canonical ref", expanded=False):
                    render_dataframe_safely(
                        sal_diag.get("salience_by_canonical_ref", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="sal_by_ref_df",
                    )
                with st.expander("Salience by source", expanded=False):
                    render_dataframe_safely(
                        sal_diag.get("salience_by_source", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="sal_by_source_df",
                    )
                with st.expander("Technical patterns distribution", expanded=False):
                    render_dataframe_safely(
                        sal_diag.get("technical_patterns_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="sal_technical_patterns_df",
                    )
                with st.expander("Preview salience table (head 200)", expanded=False):
                    render_dataframe_safely(sal_df, compact_mode=compact_mode, key="sal_preview_df")

        st.markdown("### Очистка текста / Boilerplate Removal")
        if (
            add_clean_text_columns is None
            or compute_cleaning_diagnostics is None
            or export_cleaning_outputs is None
        ):
            st.warning("Cleaning module недоступен. Проверьте `core/cleaning.py`.")
        else:
            with st.form("cleaning_form"):
                overwrite_text_clean = st.checkbox("Перезаписать text_clean", value=False)
                aggressive_cleaning = st.checkbox("Агрессивная очистка", value=False)
                keep_raw_text = st.checkbox("Сохранять raw text", value=True)
                export_problematic = st.checkbox("Экспортировать проблемные случаи", value=True)
                use_cleaned_as_active = st.checkbox(
                    "Использовать cleaned corpus как active corpus для следующих этапов",
                    value=False,
                )
                run_cleaning_btn = st.form_submit_button("Очистить тексты")

            if run_cleaning_btn:
                base_df, base_label = _select_cleaning_input_df(
                    salience_df=st.session_state.get("salience_df", pd.DataFrame()),
                    referent_mapping_df=st.session_state.get("referent_mapping_df", pd.DataFrame()),
                    agency_df=st.session_state.get("agency_origin_df", pd.DataFrame()),
                    stratified_df=st.session_state.get("stratified_corpus_df", pd.DataFrame()),
                    inventory_df=st.session_state.get("corpus_inventory", pd.DataFrame()),
                    contexts_df=df_all,
                )
                if base_df.empty:
                    st.warning(
                        "Нет доступного корпуса для очистки. Сначала загрузите корпус и выполните анализ."
                    )
                else:
                    cleaned_df = add_clean_text_columns(
                        base_df.copy(),
                        overwrite_text_clean=bool(overwrite_text_clean),
                        aggressive=bool(aggressive_cleaning),
                    )
                    if not keep_raw_text and "text_raw" in cleaned_df.columns:
                        cleaned_df = cleaned_df.drop(columns=["text_raw"], errors="ignore")
                    clean_diag = compute_cleaning_diagnostics(cleaned_df)

                    st.session_state["cleaning_df"] = cleaned_df
                    st.session_state["cleaning_diag"] = clean_diag

                    if use_cleaned_as_active:
                        st.session_state["stratified_corpus_df"] = cleaned_df.copy()

                    if out_dir and out_dir.exists():
                        try:
                            cleaning_paths = export_cleaning_outputs(cleaned_df, clean_diag, out_dir)
                            if not export_problematic:
                                for k in ("problem_cases_csv", "removed_examples_csv"):
                                    p = cleaning_paths.get(k)
                                    if p and Path(p).exists():
                                        try:
                                            Path(p).unlink()
                                        except Exception:
                                            pass
                                        cleaning_paths.pop(k, None)
                            st.session_state["cleaning_export_paths"] = {k: str(v) for k, v in cleaning_paths.items()}
                        except Exception as clean_export_exc:
                            st.warning(f"Экспорт cleaning пропущен: {clean_export_exc}")
                            st.session_state["cleaning_export_paths"] = {}
                    else:
                        st.session_state["cleaning_export_paths"] = {}

                    st.success(
                        f"Очистка выполнена для {len(cleaned_df)} записей (источник корпуса: {base_label})."
                    )
                    st.caption(
                        "Для дальнейшего анализа рекомендуется использовать `corpus_cleaned.csv` "
                        "или включать overwrite `text_clean` только после проверки качества очистки."
                    )

            cleaning_diag = st.session_state.get("cleaning_diag")
            cleaning_df = st.session_state.get("cleaning_df", pd.DataFrame())
            if cleaning_diag is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Rows in cleaning", int(len(cleaning_df)))
                c2.metric("Average removed ratio", f"{float(cleaning_diag.get('average_removed_ratio', 0.0)):.4f}")
                c3.metric("Median removed ratio", f"{float(cleaning_diag.get('median_removed_ratio', 0.0)):.4f}")

                render_warnings(cleaning_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Cleaning warnings")

                with st.expander("Cleaning status distribution", expanded=True):
                    render_dataframe_safely(
                        cleaning_diag.get("cleaning_status_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="clean_status_distribution_df",
                    )
                with st.expander("Removed ratio by source", expanded=False):
                    render_dataframe_safely(
                        cleaning_diag.get("removed_ratio_by_source", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="clean_removed_ratio_source_df",
                    )
                with st.expander("Top removed elements", expanded=False):
                    render_dataframe_safely(
                        cleaning_diag.get("top_removed_elements", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="clean_top_removed_elements_df",
                    )
                preview_cols = [
                    c
                    for c in [
                        "source",
                        "title",
                        "raw_length",
                        "cleaned_length",
                        "cleaning_removed_ratio",
                        "cleaning_status",
                        "cleaning_warnings",
                    ]
                    if c in cleaning_df.columns
                ]
                with st.expander("Preview cleaning table (head 200)", expanded=False):
                    if preview_cols:
                        render_dataframe_safely(
                            cleaning_df[preview_cols],
                            compact_mode=compact_mode,
                            key="clean_preview_cols_df",
                        )
                    else:
                        render_dataframe_safely(cleaning_df, compact_mode=compact_mode, key="clean_preview_df")

        st.markdown("### Калибровочный корпус / Percentiles")
        if (
            stage7_load_calibration_corpus is None
            or stage7_validate_calibration_corpus is None
            or stage7_compute_calibration_distributions is None
            or stage7_compare_against_calibration is None
            or stage7_add_internal_percentiles is None
            or stage7_compute_percentile_diagnostics is None
            or stage7_export_calibration_outputs is None
        ):
            st.warning("Calibration module недоступен. Проверьте `core/calibration.py`.")
        else:
            with st.form("calibration_stage7_load_form"):
                cal_upload = st.file_uploader(
                    "Загрузить калибровочный корпус CSV/XLSX",
                    type=["csv", "xlsx", "xls"],
                    accept_multiple_files=False,
                    key="calibration_upload_stage7",
                )
                show_preliminary_warnings = st.checkbox(
                    "Показывать предупреждения о preliminary calibration",
                    value=True,
                )
                run_calibration_validate = st.form_submit_button("Проверить калибровочный корпус")

            if run_calibration_validate:
                if cal_upload is None:
                    st.warning("Файл калибровочного корпуса не выбран.")
                else:
                    cal_df = stage7_load_calibration_corpus(cal_upload)
                    if cal_df.empty:
                        st.warning("Не удалось загрузить калибровочный корпус или файл пуст.")
                    else:
                        cal_diag = stage7_validate_calibration_corpus(cal_df)
                        cal_distributions = stage7_compute_calibration_distributions(cal_df)
                        st.session_state["calibration_df"] = cal_df
                        st.session_state["calibration_diag"] = cal_diag
                        st.session_state["calibration_distributions"] = cal_distributions
                        if show_preliminary_warnings:
                            for wmsg in cal_diag.get("warnings", []) or []:
                                st.warning(wmsg)
                        st.success(
                            f"Калибровочный корпус загружен: {int(cal_diag.get('total_texts', 0))} текстов. "
                            f"Статус: {cal_diag.get('quality_status', 'unknown')}."
                        )

            cal_diag = st.session_state.get("calibration_diag")
            cal_df = st.session_state.get("calibration_df", pd.DataFrame())
            cal_dists = st.session_state.get("calibration_distributions", {})
            if cal_diag is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Calibration texts", int(cal_diag.get("total_texts", 0)))
                c2.metric("Quality status", str(cal_diag.get("quality_status", "unknown")))
                c3.metric("Missing indicator cols", int(len(cal_diag.get("missing_indicator_columns", []) or [])))
                with st.expander("Calibration type distribution", expanded=True):
                    render_dataframe_safely(
                        cal_diag.get("calibration_type_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="cal_type_distribution_df",
                    )
                with st.expander("Language / outlet / referents distribution", expanded=False):
                    render_dataframe_safely(
                        cal_diag.get("language_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="cal_language_distribution_df",
                    )
                    render_dataframe_safely(
                        cal_diag.get("outlet_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="cal_outlet_distribution_df",
                    )
                    render_dataframe_safely(
                        cal_diag.get("referents_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="cal_referents_distribution_df",
                    )
                with st.expander("Calibration distributions summary", expanded=False):
                    if isinstance(cal_dists, dict):
                        render_dataframe_safely(
                            cal_dists.get("summary", pd.DataFrame()),
                            compact_mode=compact_mode,
                            key="cal_summary_df",
                        )
                    else:
                        render_dataframe_safely(pd.DataFrame(), compact_mode=compact_mode, key="cal_summary_empty_df")
                missing_cols = cal_diag.get("missing_columns", []) or []
                missing_inds = cal_diag.get("missing_indicator_columns", []) or []
                if missing_cols:
                    st.warning(f"Missing metadata columns: {', '.join(missing_cols)}")
                if missing_inds:
                    st.warning(f"Missing indicator columns: {', '.join(missing_inds)}")

            with st.form("calibration_stage7_percentiles_form"):
                allow_internal = st.checkbox(
                    "Если калибровочный корпус отсутствует, использовать internal percentiles",
                    value=True,
                )
                run_percentiles = st.form_submit_button("Рассчитать процентили")

            if run_percentiles:
                base_df, base_label = _select_percentile_input_df(
                    salience_df=st.session_state.get("salience_df", pd.DataFrame()),
                    referent_mapping_df=st.session_state.get("referent_mapping_df", pd.DataFrame()),
                    agency_df=st.session_state.get("agency_origin_df", pd.DataFrame()),
                    cleaning_df=st.session_state.get("cleaning_df", pd.DataFrame()),
                    stratified_df=st.session_state.get("stratified_corpus_df", pd.DataFrame()),
                    inventory_df=st.session_state.get("corpus_inventory", pd.DataFrame()),
                    contexts_df=df_all,
                )
                if base_df.empty:
                    st.warning("Нет доступных результатов для percentile-расчёта.")
                else:
                    # If no calibration and internal is disallowed, do not run.
                    calibration_df = st.session_state.get("calibration_df", pd.DataFrame())
                    if (calibration_df is None or calibration_df.empty) and not allow_internal:
                        st.warning(
                            "Калибровочный корпус не загружен. Internal percentiles отключены пользователем."
                        )
                    else:
                        if calibration_df is None or calibration_df.empty:
                            cmp = {
                                "enriched_df": stage7_add_internal_percentiles(base_df.copy()),
                                "mode": "internal_percentiles",
                                "warnings": [
                                    "Калибровочный корпус не загружен. Процентили рассчитаны относительно текущего корпуса и используются только как внутренняя ориентация."
                                ],
                                "calibration_diagnostics": {"total_texts": 0, "quality_status": "missing", "warnings": []},
                                "distributions": {"summary": pd.DataFrame(), "distributions": {}},
                            }
                        else:
                            cmp = stage7_compare_against_calibration(base_df.copy(), calibration_df=calibration_df)

                        enriched_df = cmp.get("enriched_df", pd.DataFrame())
                        pdiag = stage7_compute_percentile_diagnostics(enriched_df)
                        if cmp.get("mode") == "internal_percentiles":
                            pdiag.setdefault("warnings", [])
                            pdiag["warnings"] = list(pdiag.get("warnings", [])) + [
                                "Internal percentiles are auxiliary and should not replace calibration-based interpretation."
                            ]
                        # explicit warning for small calibration
                        cal_diag_now = cmp.get("calibration_diagnostics", {}) or {}
                        if int(cal_diag_now.get("total_texts", 0)) < 50 and int(cal_diag_now.get("total_texts", 0)) > 0:
                            pdiag.setdefault("warnings", [])
                            pdiag["warnings"] = list(pdiag.get("warnings", [])) + [
                                "Калибровочный корпус меньше 50 текстов. Интерпретация предварительная."
                            ]

                        st.session_state["percentile_enriched_df"] = enriched_df
                        st.session_state["percentile_diag"] = pdiag
                        st.session_state["percentile_mode"] = str(cmp.get("mode", "internal_percentiles"))

                        if out_dir and out_dir.exists():
                            try:
                                export_bundle = {
                                    "calibration_diagnostics": cmp.get("calibration_diagnostics", {}),
                                    "distributions": cmp.get("distributions", {}),
                                    "percentile_diagnostics": pdiag,
                                }
                                cal_paths = stage7_export_calibration_outputs(
                                    calibration_df=calibration_df if isinstance(calibration_df, pd.DataFrame) else pd.DataFrame(),
                                    enriched_df=enriched_df,
                                    diagnostics=export_bundle,
                                    output_dir=out_dir,
                                )
                                st.session_state["calibration_export_paths"] = {k: str(v) for k, v in cal_paths.items()}
                            except Exception as cal_export_exc:
                                st.warning(f"Экспорт calibration/percentiles пропущен: {cal_export_exc}")
                                st.session_state["calibration_export_paths"] = {}
                        else:
                            st.session_state["calibration_export_paths"] = {}

                        st.success(
                            f"Процентили рассчитаны (mode={st.session_state.get('percentile_mode')}, input={base_label})."
                        )
                        for wmsg in cmp.get("warnings", []) or []:
                            st.warning(wmsg)

            p_enriched = st.session_state.get("percentile_enriched_df", pd.DataFrame())
            p_diag = st.session_state.get("percentile_diag")
            p_mode = str(st.session_state.get("percentile_mode", "not_run"))
            if p_diag is not None:
                if p_mode == "calibration_percentiles":
                    st.info("База процентилей: калибровочный корпус")
                elif p_mode == "internal_percentiles":
                    st.warning("База процентилей: текущий корпус (внутренняя ориентация)")
                else:
                    st.caption("Percentile mode: not_run")

                with st.expander("Percentile base distribution", expanded=True):
                    render_dataframe_safely(
                        p_diag.get("percentile_base_distribution", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="pct_base_distribution_df",
                    )
                st.caption(
                    "Indicators with percentiles: "
                    + (", ".join(p_diag.get("indicators_with_percentiles", []) or []) or "none")
                )
                missing_inds = p_diag.get("indicators_missing_percentiles", []) or []
                if missing_inds:
                    st.warning("Indicators missing percentiles: " + ", ".join(missing_inds))
                with st.expander("Empirical levels / high values", expanded=False):
                    render_dataframe_safely(
                        p_diag.get("empirical_level_distribution_by_indicator", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="pct_emp_levels_df",
                    )
                    render_dataframe_safely(
                        p_diag.get("high_values_summary", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="pct_high_values_df",
                    )
                render_warnings(p_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Percentile warnings")
                with st.expander("Preview results with percentiles (head 200)", expanded=False):
                    render_dataframe_safely(p_enriched, compact_mode=compact_mode, key="pct_preview_df")

        st.markdown("### Формульная проверка / Formula Trace")
        if (
            stage8_add_formula_trace_columns is None
            or stage8_build_aggregate_formula_traces is None
            or stage8_build_formula_traces_for_row is None
            or stage8_compute_formula_trace_diagnostics is None
            or stage8_export_formula_trace_outputs is None
        ):
            st.warning("Formula-trace module недоступен. Проверьте `core/formula_trace.py`.")
        else:
            with st.form("formula_trace_stage8_form"):
                row_level_traces = st.checkbox("Создавать row-level traces", value=True)
                aggregate_traces = st.checkbox("Создавать aggregate traces", value=True)
                group_cols = st.multiselect(
                    "Группировка aggregate traces",
                    options=["canonical_ref_country", "source", "media_country", "agency_origin", "year"],
                    default=["canonical_ref_country"],
                )
                show_formula_warnings = st.checkbox("Показывать предупреждения формул", value=True)
                run_formula_trace_btn = st.form_submit_button("Создать Formula Trace")

            if run_formula_trace_btn:
                base_df, base_label = _select_formula_trace_input_df(
                    percentile_enriched_df=st.session_state.get("percentile_enriched_df", pd.DataFrame()),
                    salience_df=st.session_state.get("salience_df", pd.DataFrame()),
                    referent_mapping_df=st.session_state.get("referent_mapping_df", pd.DataFrame()),
                    agency_df=st.session_state.get("agency_origin_df", pd.DataFrame()),
                    cleaning_df=st.session_state.get("cleaning_df", pd.DataFrame()),
                    stratified_df=st.session_state.get("stratified_corpus_df", pd.DataFrame()),
                    inventory_df=st.session_state.get("corpus_inventory", pd.DataFrame()),
                    contexts_df=df_all,
                )
                if base_df.empty:
                    st.warning("Нет доступных данных для Formula Trace.")
                else:
                    work_df = base_df.copy()
                    traces: List[dict] = []

                    if row_level_traces:
                        work_df = stage8_add_formula_trace_columns(work_df)
                        for _, row in work_df.head(2000).iterrows():
                            traces.extend(stage8_build_formula_traces_for_row(row, scope="context"))

                    if aggregate_traces:
                        traces.extend(stage8_build_aggregate_formula_traces(work_df, group_cols=group_cols or None))

                    trace_diag = stage8_compute_formula_trace_diagnostics(traces if traces else work_df)
                    st.session_state["formula_trace_df"] = work_df
                    st.session_state["formula_traces"] = traces
                    st.session_state["formula_trace_diag"] = trace_diag

                    if out_dir and out_dir.exists():
                        try:
                            f_paths = stage8_export_formula_trace_outputs(
                                df=work_df,
                                traces=traces,
                                diagnostics=trace_diag,
                                output_dir=out_dir,
                            )
                            st.session_state["formula_trace_export_paths"] = {k: str(v) for k, v in f_paths.items()}
                        except Exception as ft_export_exc:
                            st.warning(f"Экспорт formula trace пропущен: {ft_export_exc}")
                            st.session_state["formula_trace_export_paths"] = {}
                    else:
                        st.session_state["formula_trace_export_paths"] = {}

                    st.success(
                        f"Formula Trace создан (input={base_label}, row_traces={bool(row_level_traces)}, "
                        f"aggregate_traces={bool(aggregate_traces)})."
                    )

            f_diag = st.session_state.get("formula_trace_diag")
            f_traces = st.session_state.get("formula_traces", []) or []
            f_df = st.session_state.get("formula_trace_df", pd.DataFrame())
            if f_diag is not None:
                c1, c2, c3 = st.columns(3)
                c1.metric("Total traces", int(f_diag.get("total_traces", 0)))
                c2.metric("Validation warnings", int(f_diag.get("validation_warnings_count", 0)))
                c3.metric("Rows with formula warnings", int(f_diag.get("rows_with_formula_warnings", 0)))

                if show_formula_warnings:
                    render_warnings(f_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Formula warnings")

                with st.expander("Traces by formula / coverage", expanded=True):
                    render_dataframe_safely(
                        f_diag.get("traces_by_formula", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="formula_traces_by_formula_df",
                    )
                    render_dataframe_safely(
                        f_diag.get("formula_coverage", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="formula_coverage_df",
                    )
                with st.expander("Traces by scope", expanded=False):
                    render_dataframe_safely(
                        f_diag.get("traces_by_scope", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="formula_traces_by_scope_df",
                    )
                with st.expander("Примеры формульных подстановок (первые 5)", expanded=False):
                    tr_df = pd.DataFrame(f_traces)
                    if tr_df.empty and isinstance(f_df, pd.DataFrame) and "formula_trace_json" in f_df.columns:
                        rows = []
                        for raw in f_df["formula_trace_json"].head(5).fillna(""):
                            try:
                                items = json.loads(str(raw))
                            except Exception:
                                items = []
                            if isinstance(items, list):
                                rows.extend([x for x in items if isinstance(x, dict)])
                        tr_df = pd.DataFrame(rows)
                    render_dataframe_safely(
                        tr_df.head(5),
                        compact_mode=compact_mode,
                        key="formula_trace_examples_df",
                    )

        st.markdown("### Маркерная база / Dictionary Diagnostics")
        if stage9_compute_dictionary_diagnostics is None or stage9_export_dictionary_diagnostics is None:
            st.warning("Dictionary diagnostics module недоступен. Проверьте `core/dictionary_diagnostics.py`.")
        else:
            with st.form("dictionary_diag_stage9_form"):
                dictionary_dir_input = st.text_input("Папка словарей", value="data/dictionaries")
                only_critical_high = st.checkbox("Показывать только critical/high issues", value=False)
                export_full_dict_report = st.checkbox("Экспортировать полный отчет", value=True)
                run_dict_diag_btn = st.form_submit_button("Проверить маркерную базу")

            if run_dict_diag_btn:
                diag = stage9_compute_dictionary_diagnostics(dictionary_dir_input)
                issues_df = diag.get("issues_df", pd.DataFrame())
                if only_critical_high and isinstance(issues_df, pd.DataFrame) and not issues_df.empty and "severity" in issues_df.columns:
                    issues_df = issues_df[issues_df["severity"].astype(str).str.casefold().isin({"critical", "high"})].copy()
                st.session_state["dictionary_diag"] = diag
                st.session_state["dictionary_issues_df"] = issues_df

                if export_full_dict_report and out_dir and out_dir.exists():
                    try:
                        dpaths = stage9_export_dictionary_diagnostics(diag, out_dir)
                        st.session_state["dictionary_export_paths"] = {k: str(v) for k, v in dpaths.items()}
                    except Exception as dict_export_exc:
                        st.warning(f"Экспорт dictionary diagnostics пропущен: {dict_export_exc}")
                        st.session_state["dictionary_export_paths"] = {}
                else:
                    st.session_state["dictionary_export_paths"] = {}

                if int(diag.get("total_dictionaries_found", 0)) == 0:
                    st.warning("Dictionary directory not found. Provide data/dictionaries or upload dictionaries.")
                else:
                    st.success(
                        f"Проверка словарей завершена: найдено {int(diag.get('total_dictionaries_found', 0))} словарей."
                    )

            dict_diag = st.session_state.get("dictionary_diag")
            dict_issues = st.session_state.get("dictionary_issues_df", pd.DataFrame())
            if dict_diag is not None:
                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("Dictionaries found", int(dict_diag.get("total_dictionaries_found", 0)))
                c2.metric("Total markers", int(dict_diag.get("total_markers", 0)))
                c3.metric("Verified markers", int(dict_diag.get("total_verified_markers", 0)))
                c4.metric("Unverified markers", int(dict_diag.get("total_unverified_markers", 0)))
                c5.metric("Global quality score", int(dict_diag.get("global_quality_score", 0)))

                render_warnings(dict_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Dictionary warnings")

                with st.expander("Issues by severity / dictionary", expanded=True):
                    render_dataframe_safely(
                        dict_diag.get("issues_by_severity", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="dict_issues_by_severity_df",
                    )
                    render_dataframe_safely(
                        dict_diag.get("issues_by_dictionary", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="dict_issues_by_dictionary_df",
                    )
                with st.expander("Quality scores by dictionary", expanded=False):
                    render_dataframe_safely(
                        dict_diag.get("quality_scores", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="dict_quality_scores_df",
                    )
                with st.expander("Missing dictionary files", expanded=False):
                    miss = pd.DataFrame({"missing_dictionary_file": dict_diag.get("missing_dictionary_files", []) or []})
                    render_dataframe_safely(miss, compact_mode=compact_mode, key="dict_missing_files_df")
                with st.expander("Dictionary summaries", expanded=False):
                    render_dataframe_safely(
                        dict_diag.get("dictionary_summaries", pd.DataFrame()),
                        compact_mode=compact_mode,
                        key="dict_summaries_df",
                    )
                with st.expander("Issues preview (head 300)", expanded=False):
                    if compact_mode:
                        render_dataframe_safely(
                            dict_issues.head(display_limits["table_rows_preview"]),
                            compact_mode=True,
                            key="dict_issues_preview_compact_df",
                        )
                        with st.expander("Показать больше issues", expanded=False):
                            render_dataframe_safely(
                                dict_issues.head(300),
                                compact_mode=False,
                                key="dict_issues_preview_full_df",
                            )
                    else:
                        render_dataframe_safely(
                            dict_issues.head(300),
                            compact_mode=False,
                            key="dict_issues_preview_df",
                        )

        st.markdown("### Детальный просмотр контекста / Context Detail View")
        if (
            stage10_build_context_detail is None
            or stage10_build_context_details_df is None
            or stage10_compute_context_detail_diagnostics is None
            or stage10_export_context_detail_outputs is None
            or stage10_filter_contexts_for_review is None
            or stage10_get_row_identifier is None
        ):
            st.warning("Context-detail module недоступен. Проверьте `core/context_detail.py`.")
        else:
            base_ctx_df, base_ctx_label = _select_context_detail_input_df(
                formula_trace_df=st.session_state.get("formula_trace_df", pd.DataFrame()),
                percentile_enriched_df=st.session_state.get("percentile_enriched_df", pd.DataFrame()),
                salience_df=st.session_state.get("salience_df", pd.DataFrame()),
                referent_mapping_df=st.session_state.get("referent_mapping_df", pd.DataFrame()),
                agency_df=st.session_state.get("agency_origin_df", pd.DataFrame()),
                cleaning_df=st.session_state.get("cleaning_df", pd.DataFrame()),
                stratified_df=st.session_state.get("stratified_corpus_df", pd.DataFrame()),
                inventory_df=st.session_state.get("corpus_inventory", pd.DataFrame()),
                contexts_df=df_all,
            )

            def _opts(df: pd.DataFrame, cols: List[str]) -> List[str]:
                for c in cols:
                    if c in df.columns:
                        vals = sorted([str(v) for v in df[c].dropna().astype(str).unique().tolist() if str(v).strip()])
                        return vals
                return []

            ref_opts = _opts(base_ctx_df, ["canonical_ref_country", "ref_country"])
            source_opts = _opts(base_ctx_df, ["source", "outlet", "source_name", "outlet_name"])
            agency_opts = _opts(base_ctx_df, ["agency_origin"])
            salience_opts = _opts(base_ctx_df, ["salience_label"])
            year_opts = _opts(base_ctx_df, ["year"])
            domain_opts = _opts(base_ctx_df, ["domain", "topic", "thematic_domain"])

            with st.form("context_detail_stage10_form"):
                f_ref = st.multiselect("canonical_ref_country", options=ref_opts, default=[])
                f_source = st.multiselect("source/outlet", options=source_opts, default=[])
                f_agency = st.multiselect("agency_origin", options=agency_opts, default=[])
                f_sal = st.multiselect("salience_label", options=salience_opts, default=[])
                f_year = st.multiselect("year", options=year_opts, default=[])
                f_domain = st.multiselect("domain/topic", options=domain_opts, default=[])
                f_valid = st.checkbox("valid_for_aggregation = True", value=False)
                f_high_prio = st.checkbox("high priority review only", value=False)
                f_text = st.text_input("text search")
                run_context_detail_btn = st.form_submit_button("Построить Context Detail View")

            if run_context_detail_btn:
                if base_ctx_df.empty:
                    st.warning("Нет данных для Context Detail View.")
                else:
                    details_df = stage10_build_context_details_df(base_ctx_df)
                    diag = stage10_compute_context_detail_diagnostics(details_df)

                    st.session_state["context_detail_df"] = details_df
                    st.session_state["context_detail_diag"] = diag

                    if out_dir and out_dir.exists():
                        try:
                            cpaths = stage10_export_context_detail_outputs(details_df, diag, out_dir)
                            st.session_state["context_detail_export_paths"] = {k: str(v) for k, v in cpaths.items()}
                        except Exception as ctx_export_exc:
                            st.warning(f"Экспорт context detail пропущен: {ctx_export_exc}")
                            st.session_state["context_detail_export_paths"] = {}
                    else:
                        st.session_state["context_detail_export_paths"] = {}

                    st.success(f"Context Detail View построен (input={base_ctx_label}, rows={len(details_df)}).")

            ctx_detail_df = st.session_state.get("context_detail_df", pd.DataFrame())
            ctx_diag = st.session_state.get("context_detail_diag")
            if ctx_diag is not None:
                filters = {
                    "canonical_ref_country": f_ref,
                    "source": f_source,
                    "agency_origin": f_agency,
                    "salience_label": f_sal,
                    "valid_for_aggregation": bool(f_valid),
                    "year": f_year,
                    "domain": f_domain,
                    "text_search": f_text,
                    "formula_warnings_only": bool(f_high_prio),
                }
                filtered_df = stage10_filter_contexts_for_review(ctx_detail_df, filters)

                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Rows", int(ctx_diag.get("total_rows", 0)))
                c2.metric("With text", int(ctx_diag.get("rows_with_text", 0)))
                c3.metric("With formula trace", int(ctx_diag.get("rows_with_formula_trace", 0)))
                c4.metric("High priority review", int(ctx_diag.get("high_priority_review_count", 0)))

                for wmsg in ctx_diag.get("warnings", []) or []:
                    st.warning(wmsg)

                with st.expander("Preview contexts (filtered, head 100)", expanded=False):
                    render_dataframe_safely(
                        filtered_df.head(100),
                        compact_mode=compact_mode,
                        key="context_detail_filtered_preview_df",
                    )

                if filtered_df.empty:
                    st.info("Нет контекстов по выбранным фильтрам.")
                else:
                    labels = []
                    for idx, rr in filtered_df.head(1000).iterrows():
                        ids = stage10_get_row_identifier(rr)
                        title = str(rr.get("title", "") or "")[:60]
                        labels.append((idx, f"{ids.get('context_id','')} | {ids.get('doc_id','')} | {title}".strip()))

                    label_map = {lab: idx for idx, lab in labels}
                    chosen = st.selectbox("Выберите контекст", options=list(label_map.keys()), index=0)
                    chosen_idx = label_map.get(chosen)
                    row = filtered_df.loc[chosen_idx]

                    raw_json = str(row.get("context_detail_json", "") or "")
                    detail = None
                    if raw_json:
                        try:
                            detail = json.loads(raw_json)
                        except Exception:
                            detail = None
                    if not isinstance(detail, dict):
                        detail = stage10_build_context_detail(row)

                    meta = detail.get("metadata", {})
                    ref = detail.get("referent", {})
                    agency = detail.get("agency", {})
                    sal = detail.get("salience", {})
                    ind = detail.get("indicators", {})
                    pct = detail.get("percentiles", {})
                    marks = detail.get("markers", {})
                    traces = detail.get("formula_traces", [])
                    txt = detail.get("text", {})

                    st.markdown("#### Metadata")
                    render_json_expander(meta, title="Metadata JSON", compact_mode=compact_mode)
                    st.markdown("#### Referent")
                    render_json_expander(ref, title="Referent JSON", compact_mode=compact_mode)
                    st.markdown("#### Agency Origin")
                    render_json_expander(agency, title="Agency JSON", compact_mode=compact_mode)
                    st.markdown("#### Salience / S_r")
                    render_json_expander(sal, title="Salience JSON", compact_mode=compact_mode)
                    st.markdown("#### Indicators")
                    render_json_expander(ind, title="Indicators JSON", compact_mode=compact_mode)
                    st.markdown("#### Percentiles")
                    render_json_expander(pct, title="Percentiles JSON", compact_mode=compact_mode)

                    with st.expander("Показать расчет", expanded=False):
                        render_dataframe_safely(
                            pd.DataFrame(traces).head(5 if compact_mode else 20),
                            compact_mode=compact_mode,
                            key="context_detail_traces_df",
                        )
                    with st.expander("Показать маркеры", expanded=False):
                        render_json_expander(marks, title="Markers JSON", compact_mode=compact_mode)
                    with st.expander("Показать context_detail_json", expanded=False):
                        render_json_expander(detail, title="context_detail_json", compact_mode=compact_mode)

                    st.markdown("#### Text with highlights")
                    st.caption(f"text_field_used: {txt.get('text_field_used', 'none')}")
                    if compact_mode:
                        render_text_preview(
                            txt.get("plain_text", ""),
                            title="Text preview (compact)",
                            compact_mode=True,
                        )
                        with st.expander("Показать подсветку", expanded=False):
                            st.markdown(
                                f"<div style='border:1px solid #334155;border-radius:8px;padding:12px;line-height:1.6'>{txt.get('highlighted_html','')}</div>",
                                unsafe_allow_html=True,
                            )
                    else:
                        st.markdown(
                            f"<div style='border:1px solid #334155;border-radius:8px;padding:12px;line-height:1.6'>{txt.get('highlighted_html','')}</div>",
                            unsafe_allow_html=True,
                        )

                    if detail.get("warnings"):
                        st.markdown("#### Row-level warnings")
                        for wmsg in detail.get("warnings", []):
                            st.warning(str(wmsg))

        st.markdown("### Pipeline Audit / End-to-End Readiness")
        if (
            stage13_build_pipeline_checklist is None
            or stage13_compute_overall_readiness is None
            or stage13_compute_quality_gates is None
            or stage13_export_pipeline_audit_outputs is None
            or stage13_export_smoke_test_report is None
            or stage13_generate_pipeline_audit_report is None
            or stage13_inspect_pipeline_state is None
            or stage13_run_small_sample_smoke_test is None
        ):
            st.warning("Pipeline orchestrator module недоступен. Проверьте `core/pipeline_orchestrator.py`.")
        else:
            with st.form("pipeline_audit_stage13_form"):
                show_failed_warn_only = st.checkbox("Показывать только failed/warn gates", value=False)
                show_recommended_actions = st.checkbox("Показывать recommended actions", value=True)
                run_pipeline_check_btn = st.form_submit_button("Проверить состояние pipeline")

            if run_pipeline_check_btn:
                p_state = stage13_inspect_pipeline_state(st.session_state)
                qg = stage13_compute_quality_gates(st.session_state)
                ready = stage13_compute_overall_readiness(qg, p_state)
                st.session_state["pipeline_state"] = p_state
                st.session_state["quality_gates"] = qg
                st.session_state["readiness_assessment"] = ready
                st.success("Pipeline audit выполнен.")

            c1, c2 = st.columns(2)
            run_export_pipeline_audit_btn = c1.button("Экспортировать pipeline audit", key="stage13_export_pipeline_audit_btn")
            run_smoke_test_btn = c2.button("Запустить smoke test на малой выборке", key="stage13_run_smoke_test_btn")

            p_state = st.session_state.get("pipeline_state")
            qg = st.session_state.get("quality_gates")
            ready = st.session_state.get("readiness_assessment")

            if run_export_pipeline_audit_btn:
                if out_dir and out_dir.exists() and p_state is not None and qg is not None and ready is not None:
                    try:
                        audit_paths = stage13_export_pipeline_audit_outputs(p_state, qg, ready, out_dir)
                        st.session_state["pipeline_audit_export_paths"] = audit_paths
                        st.success("Pipeline audit exports сохранены.")
                    except Exception as audit_export_exc:
                        st.warning(f"Экспорт pipeline audit пропущен: {audit_export_exc}")
                        st.session_state["pipeline_audit_export_paths"] = {}
                else:
                    st.warning("Для экспорта audit нужны output dir и результат проверки pipeline.")

            if run_smoke_test_btn:
                # best-available dataframe priority
                best_name = "none"
                best_df = pd.DataFrame()
                for nm in [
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
                    dfx = st.session_state.get(nm, pd.DataFrame())
                    if isinstance(dfx, pd.DataFrame) and not dfx.empty:
                        best_name = nm
                        best_df = dfx
                        break
                if best_df.empty:
                    st.warning("Нет данных для smoke test.")
                else:
                    smoke_res = stage13_run_small_sample_smoke_test(best_df, max_rows=25)
                    smoke_res["input_df_name"] = best_name
                    st.session_state["smoke_test_result"] = smoke_res
                    if out_dir and out_dir.exists():
                        try:
                            smoke_paths = stage13_export_smoke_test_report(smoke_res, out_dir)
                            st.session_state["smoke_test_export_paths"] = smoke_paths
                        except Exception as smoke_export_exc:
                            st.warning(f"Экспорт smoke test пропущен: {smoke_export_exc}")
                            st.session_state["smoke_test_export_paths"] = {}
                    st.success(f"Smoke test завершен: {smoke_res.get('smoke_test_status', 'unknown')}")

            if p_state is not None and qg is not None and ready is not None:
                st.info(
                    f"Readiness: {ready.get('readiness_level', 'unknown')} "
                    f"({ready.get('readiness_label_ru', 'n/a')})"
                )
                st.caption(f"Best available dataframe: {p_state.get('best_available_df_name', 'none')}")
                st.caption(
                    f"Completed stages: {len(p_state.get('completed_stages', []) or [])} | "
                    f"Blocked stages: {len(p_state.get('blocked_stages', []) or [])}"
                )

                gates_df = qg.get("quality_gates", pd.DataFrame()) if isinstance(qg, dict) else pd.DataFrame()
                if isinstance(gates_df, pd.DataFrame) and not gates_df.empty:
                    gates_show = gates_df.copy()
                    if show_failed_warn_only:
                        gates_show = gates_show[gates_show["status"].astype(str).isin(["fail", "warn"])].copy()
                    render_dataframe_safely(
                        gates_show,
                        title="Quality gates",
                        compact_mode=compact_mode,
                        key="stage13_quality_gates_df",
                    )

                blockers = ready.get("blockers", []) or []
                if blockers:
                    render_warnings(blockers, compact_mode=compact_mode, title="Critical blockers")
                render_warnings(p_state.get("warnings", []) or [], compact_mode=compact_mode, title="Pipeline warnings")

                if show_recommended_actions:
                    rec = ready.get("recommended_next_steps", []) or []
                    if rec:
                        with st.expander("Recommended actions", expanded=False):
                            for i, step in enumerate(rec, start=1):
                                st.markdown(f"{i}. {step}")

                checklist_df = stage13_build_pipeline_checklist(p_state, qg)
                with st.expander("Pipeline checklist", expanded=False):
                    render_dataframe_safely(
                        checklist_df,
                        compact_mode=compact_mode,
                        key="stage13_checklist_df",
                    )

                audit_md = stage13_generate_pipeline_audit_report(p_state, qg, ready)
                with st.expander("Pipeline audit report preview", expanded=False):
                    render_text_preview(audit_md, title="pipeline_audit_report.md", compact_mode=compact_mode)

            smoke_res = st.session_state.get("smoke_test_result")
            if isinstance(smoke_res, dict) and smoke_res:
                st.caption(
                    f"Smoke test: {smoke_res.get('smoke_test_status', 'unknown')} | "
                    f"sample_size={smoke_res.get('sample_size', 0)} | "
                    f"input={smoke_res.get('input_df_name', 'n/a')}"
                )
                if smoke_res.get("errors"):
                    render_warnings(smoke_res.get("errors", []), compact_mode=compact_mode, title="Smoke test errors")
                if smoke_res.get("warnings"):
                    render_warnings(smoke_res.get("warnings", []), compact_mode=compact_mode, title="Smoke test warnings")

        st.markdown("### Performance / Large Corpus Stability")
        if (
            stage14_compute_performance_diagnostics is None
            or stage14_export_performance_diagnostics is None
            or stage14_performance_smoke_test is None
        ):
            st.warning("Performance module недоступен. Проверьте `core/performance.py`.")
        else:
            with st.form("performance_stage14_form"):
                show_heavy_columns = st.checkbox("Показывать heavy columns", value=True)
                show_optimizations = st.checkbox("Показывать optimization suggestions", value=True)
                run_perf_check_btn = st.form_submit_button("Проверить производительность")

            p1, p2, p3 = st.columns(3)
            run_perf_smoke_btn = p1.button("Запустить performance smoke test", key="stage14_run_smoke_btn")
            run_perf_export_btn = p2.button("Экспортировать performance diagnostics", key="stage14_export_btn")
            run_perf_cache_clear_btn = p3.button("Очистить кэш", key="stage14_clear_cache_btn")

            if run_perf_cache_clear_btn:
                try:
                    st.cache_data.clear()
                    st.cache_resource.clear()
                except Exception:
                    pass
                for k in [
                    "corpus_inventory",
                    "corpus_diag",
                    "stratified_corpus_df",
                    "agency_origin_df",
                    "referent_mapping_df",
                    "salience_df",
                    "cleaning_df",
                    "percentile_enriched_df",
                    "formula_trace_df",
                    "dictionary_diag",
                    "context_detail_df",
                    "final_analysis_df",
                    "pipeline_state",
                    "performance_diag",
                ]:
                    if k in st.session_state:
                        if k in {"corpus_diag", "dictionary_diag", "pipeline_state", "performance_diag"}:
                            st.session_state[k] = None
                        else:
                            st.session_state[k] = pd.DataFrame()
                st.session_state["performance_export_paths"] = {}
                st.session_state["performance_smoke_result"] = None
                st.success("Кэш и временные результаты очищены.")

            if run_perf_check_btn:
                perf_diag = stage14_compute_performance_diagnostics(st.session_state)
                st.session_state["performance_diag"] = perf_diag
                if out_dir and out_dir.exists():
                    try:
                        perf_paths = stage14_export_performance_diagnostics(perf_diag, out_dir)
                        st.session_state["performance_export_paths"] = perf_paths
                    except Exception as perf_export_exc:
                        st.warning(f"Экспорт performance diagnostics пропущен: {perf_export_exc}")
                        st.session_state["performance_export_paths"] = {}
                st.success("Performance diagnostics выполнен.")

            if run_perf_export_btn:
                perf_diag = st.session_state.get("performance_diag")
                if out_dir and out_dir.exists() and isinstance(perf_diag, dict) and perf_diag:
                    try:
                        perf_paths = stage14_export_performance_diagnostics(perf_diag, out_dir)
                        st.session_state["performance_export_paths"] = perf_paths
                        st.success("Performance diagnostics export сохранен.")
                    except Exception as perf_export_exc:
                        st.warning(f"Экспорт performance diagnostics пропущен: {perf_export_exc}")
                else:
                    st.warning("Для экспорта сначала выполните проверку производительности.")

            if run_perf_smoke_btn:
                best_df = pd.DataFrame()
                best_name = "none"
                for nm in [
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
                    dfx = st.session_state.get(nm, pd.DataFrame())
                    if isinstance(dfx, pd.DataFrame) and not dfx.empty:
                        best_df = dfx
                        best_name = nm
                        break
                if best_df.empty:
                    st.warning("Нет данных для performance smoke test.")
                else:
                    perf_smoke = stage14_performance_smoke_test(best_df, max_rows=1000)
                    perf_smoke["input_df_name"] = best_name
                    st.session_state["performance_smoke_result"] = perf_smoke
                    st.success(f"Performance smoke test: {perf_smoke.get('status', 'unknown')}")

            perf_diag = st.session_state.get("performance_diag")
            if isinstance(perf_diag, dict) and perf_diag:
                est_total_mb = float(perf_diag.get("estimated_total_memory_mb", 0.0) or 0.0)
                largest_df = str(perf_diag.get("largest_dataframe", "none"))
                largest_mb = float(perf_diag.get("largest_dataframe_memory_mb", 0.0) or 0.0)

                st.caption(
                    f"Estimated total session memory: {est_total_mb:.2f} MB | "
                    f"Largest dataframe: {largest_df} ({largest_mb:.2f} MB)"
                )

                mem_df = perf_diag.get("memory_by_dataframe", pd.DataFrame())
                if isinstance(mem_df, pd.DataFrame) and not mem_df.empty:
                    max_rows_df = int(pd.to_numeric(mem_df["rows"], errors="coerce").fillna(0).max())
                    if max_rows_df > 30000:
                        st.warning("Large corpus detected. Use compact mode, stratified corpus mode, and avoid rendering full JSON/text columns.")
                if est_total_mb > 500:
                    st.warning("High memory usage. Consider exporting heavy columns and using stratified sample for interactive analysis.")
                heavy_df = perf_diag.get("heavy_columns", pd.DataFrame())
                if isinstance(heavy_df, pd.DataFrame) and not heavy_df.empty:
                    heavy_json_mask = heavy_df["column"].astype(str).isin(["formula_trace_json", "context_detail_json"])
                    if bool(heavy_json_mask.any()):
                        st.warning("Formula/context JSON columns are heavy. Use exports instead of interactive display.")
                if not compact_mode:
                    st.info("Compact mode is recommended for large corpus.")

                render_warnings(perf_diag.get("warnings", []) or [], compact_mode=compact_mode, title="Performance warnings")

                render_dataframe_safely(
                    perf_diag.get("memory_by_dataframe", pd.DataFrame()),
                    title="memory_by_dataframe",
                    compact_mode=compact_mode,
                    key="stage14_memory_by_df",
                )

                if show_heavy_columns:
                    render_dataframe_safely(
                        perf_diag.get("heavy_columns", pd.DataFrame()),
                        title="heavy_columns",
                        compact_mode=compact_mode,
                        key="stage14_heavy_columns",
                    )

                if show_optimizations:
                    render_dataframe_safely(
                        perf_diag.get("optimization_recommendations", pd.DataFrame()),
                        title="optimization_recommendations",
                        compact_mode=compact_mode,
                        key="stage14_optimizations",
                    )

            perf_smoke = st.session_state.get("performance_smoke_result")
            if isinstance(perf_smoke, dict) and perf_smoke:
                st.caption(
                    f"Performance smoke: {perf_smoke.get('status', 'unknown')} | "
                    f"sample_size={perf_smoke.get('sample_size', 0)} | "
                    f"input={perf_smoke.get('input_df_name', 'n/a')} | "
                    f"memory={float(perf_smoke.get('memory_mb', 0.0) or 0.0):.2f} MB"
                )
                if perf_smoke.get("errors"):
                    render_warnings(perf_smoke.get("errors", []), compact_mode=compact_mode, title="Performance smoke errors")
                if perf_smoke.get("warnings"):
                    render_warnings(perf_smoke.get("warnings", []), compact_mode=compact_mode, title="Performance smoke warnings")

        st.markdown("### Diagnostics-lite модели")
        if df_all.empty:
            st.info("Диагностика модели будет доступна после анализа контекстов.")
        else:
            ref_pick = str(st.session_state.get("res_ref_pick", referent_target))
            summary = _compute_ref_summary(df_all, ref_pick, exclude_technical_mentions)
            df_ref = df_all[df_all["ref_country"].astype(str) == ref_pick].copy() if "ref_country" in df_all.columns else pd.DataFrame()
            diag = _diagnostics_lite(df_ref, summary, out_dir) if out_dir else pd.DataFrame(columns=["check", "status", "details"])
            render_dataframe_safely(diag, compact_mode=compact_mode, key="diagnostics_lite_df")
            if (diag["status"] == "warn").any():
                st.warning("Есть предупреждения диагностики. Это не падение, но требует проверки корпуса/словарей.")

    with tab_export:
        if not out_dir or not out_dir.exists():
            st.info("Сначала выполните анализ.")
        else:
            if st.session_state.get("analysis_zip", b""):
                st.download_button(
                    label="Скачать результаты анализа (ZIP)",
                    data=st.session_state["analysis_zip"],
                    file_name="media_analizator_1_1_output.zip",
                    mime="application/zip",
                )
            else:
                st.caption("ZIP ещё не сформирован.")

            st.markdown("### Финальный пакет анализа / Final Analysis Package")
            if stage12_build_full_export_package is None:
                st.warning("Final exports module недоступен. Проверьте `core/final_exports.py`.")
            else:
                with st.form("final_exports_stage12_form"):
                    include_corpus_xlsx = st.checkbox("Включить полный final_analysis_corpus.xlsx", value=True)
                    include_dissertation_summary = st.checkbox("Включить dissertation_ready_summary.md", value=True)
                    include_combined_xlsx = st.checkbox("Включить final_analysis_package.xlsx", value=True)
                    show_readiness = st.checkbox("Показывать readiness assessment", value=True)
                    run_final_exports_btn = st.form_submit_button("Собрать финальный пакет анализа")

                if run_final_exports_btn:
                    try:
                        final_bundle = stage12_build_full_export_package(
                            st.session_state,
                            out_dir,
                            include_corpus_xlsx=bool(include_corpus_xlsx),
                            include_dissertation_summary=bool(include_dissertation_summary),
                            include_combined_xlsx=bool(include_combined_xlsx),
                        )
                        st.session_state["final_export_diag"] = final_bundle
                        st.session_state["final_export_paths"] = final_bundle.get("export_paths", {}) or {}
                        st.session_state["final_analysis_df"] = final_bundle.get("final_df", pd.DataFrame())
                        st.session_state["final_summaries"] = final_bundle.get("summaries", {}) or {}
                        st.success("Финальный пакет анализа собран.")
                    except Exception as final_exc:
                        st.warning(f"Сбор финального пакета не выполнен: {final_exc}")

                final_diag = st.session_state.get("final_export_diag")
                if isinstance(final_diag, dict) and final_diag:
                    st.caption(f"Selected dataframe: {final_diag.get('selected_df_name', 'none')}")
                    avail_layers = final_diag.get("available_layers", []) or []
                    miss_layers = final_diag.get("missing_layers", []) or []
                    if avail_layers:
                        st.caption("Available layers: " + ", ".join([str(x) for x in avail_layers]))
                    if miss_layers:
                        with st.expander("Missing layers", expanded=False):
                            st.write(", ".join([str(x) for x in miss_layers]))

                    diagnostics_obj = final_diag.get("diagnostics", {}) or {}
                    if show_readiness:
                        st.info(f"Readiness assessment: {diagnostics_obj.get('readiness_assessment', 'unknown')}")

                    critical_df = diagnostics_obj.get("critical_warnings", pd.DataFrame())
                    if isinstance(critical_df, pd.DataFrame) and not critical_df.empty:
                        render_dataframe_safely(
                            critical_df,
                            title="Critical warnings",
                            compact_mode=compact_mode,
                            key="final_exports_critical_warnings_df",
                        )
                    render_warnings(
                        diagnostics_obj.get("warnings", []) or [],
                        compact_mode=compact_mode,
                        title="Final package warnings",
                    )

                    summaries = final_diag.get("summaries", {}) or {}
                    with st.expander("Preview summary_by_media_country_ref", expanded=False):
                        render_dataframe_safely(
                            summaries.get("summary_by_media_country_ref", pd.DataFrame()),
                            compact_mode=compact_mode,
                            key="final_exports_summary_media_ref_df",
                        )
                    with st.expander("Preview summary_by_canonical_ref", expanded=False):
                        render_dataframe_safely(
                            summaries.get("summary_by_canonical_ref", pd.DataFrame()),
                            compact_mode=compact_mode,
                            key="final_exports_summary_canonical_df",
                        )

            def _render_export_group(title: str, paths_map: dict, exp_key: str) -> None:
                if not paths_map:
                    return
                rows = []
                for label, p in paths_map.items():
                    pth = Path(str(p))
                    if pth.exists() and pth.is_file():
                        rows.append(
                            {
                                "label": str(label),
                                "file_name": pth.name,
                                "full_path": str(pth),
                            }
                        )
                if not rows:
                    return
                with st.expander(title, expanded=not compact_mode):
                    render_dataframe_safely(
                        pd.DataFrame(rows),
                        compact_mode=compact_mode,
                        key=f"export_group_{exp_key}",
                    )

            _render_export_group("Файлы диагностики корпуса", st.session_state.get("corpus_diag_export_paths", {}) or {}, "corpus_diag")
            _render_export_group("Файлы стратификации", st.session_state.get("stratification_export_paths", {}) or {}, "strat")
            _render_export_group("Файлы Agency Origin", st.session_state.get("agency_origin_export_paths", {}) or {}, "agency")
            _render_export_group("Файлы Canonical Referent Mapping", st.session_state.get("referent_mapping_export_paths", {}) or {}, "referents")
            _render_export_group("Файлы Salience / S_r", st.session_state.get("salience_export_paths", {}) or {}, "salience")
            _render_export_group("Файлы Cleaning / Boilerplate Removal", st.session_state.get("cleaning_export_paths", {}) or {}, "cleaning")
            _render_export_group("Файлы Calibration / Percentiles", st.session_state.get("calibration_export_paths", {}) or {}, "calibration")
            _render_export_group("Файлы Formula Trace", st.session_state.get("formula_trace_export_paths", {}) or {}, "formula")
            _render_export_group("Файлы Dictionary Diagnostics", st.session_state.get("dictionary_export_paths", {}) or {}, "dict")
            _render_export_group("Файлы Context Detail View", st.session_state.get("context_detail_export_paths", {}) or {}, "context_detail")
            _render_export_group("Файлы Final Analysis Package", st.session_state.get("final_export_paths", {}) or {}, "final_package")
            _render_export_group("Файлы Pipeline Audit", st.session_state.get("pipeline_audit_export_paths", {}) or {}, "pipeline_audit")
            _render_export_group("Файлы Smoke Test", st.session_state.get("smoke_test_export_paths", {}) or {}, "smoke_test")
            _render_export_group("Файлы Performance Diagnostics", st.session_state.get("performance_export_paths", {}) or {}, "performance")
            if not ENABLE_HEAVY_EXPORTS_IN_UI:
                st.caption("Тяжёлые Excel/расширенные экспортные блоки отключены в Streamlit demo 1.1 для стабильности.")


if __name__ == "__main__":
    main()
