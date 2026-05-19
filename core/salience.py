from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from core.referents import extract_referent_mentions_from_text


TECHNICAL_PATTERNS: List[Tuple[str, str]] = [
    ("dateline", r"\b(?:WASHINGTON|BEIJING|MOSCOW|JAKARTA|KUALA LUMPUR|NEW YORK|LONDON),\s*[A-Za-z]{3,9}\.?\s+\d{1,2}\b"),
    ("reporting_line", r"\bReporting by .{1,120} in [A-Z][A-Za-z\.\s]{2,40}\b"),
    ("reporting_from", r"\bReporting from [A-Z][A-Za-z\.\s]{2,40}\b"),
    ("additional_reporting", r"\bAdditional reporting by .{1,120}\b"),
    ("editing_by", r"\bEditing by .{1,120}\b"),
    ("written_by", r"\bWritten by .{1,120}\b"),
    ("photo_by", r"\b(?:Photo|Picture) by .{1,120}\b"),
    ("copyright_reuters", r"©\s*Reuters"),
    ("copyright_xinhua", r"©\s*Xinhua"),
    ("all_rights_reserved", r"\bAll rights reserved\b"),
    ("automated_feed", r"\bautomated news agency feed\b"),
    ("not_edited_notice", r"\bhas not been edited by\b"),
    ("bernama_boilerplate", r"\bBernama provides\b"),
    ("antara_boilerplate", r"\bANTARA News Agency\b"),
    ("photo_caption", r"\b(?:photo caption|file photo|archival photo|image shows|pictured)\b"),
]

_TECH_RE = [(name, re.compile(pattern, flags=re.IGNORECASE)) for name, pattern in TECHNICAL_PATTERNS]

_SUBSTANTIVE_ACTION_RE = re.compile(
    r"\b(imposed|announce[ds]?|accuse[ds]?|criticiz(?:e|ed|es|ing)|prais(?:e|ed|es|ing)|"
    r"support(?:s|ed|ing)?|oppos(?:e|ed|es|ing)|sign(?:ed|s|ing)|warn(?:ed|s|ing)|"
    r"host(?:ed|s|ing)|meet(?:ing|s|ing)?|talks?|negotiat(?:e|ed|es|ing)|sanctions?)\b",
    flags=re.IGNORECASE,
)
_EVALUATIVE_RE = re.compile(
    r"\b(threat|stability|instability|cooperation|aggression|pressure|concern|crisis|partnership|security)\b",
    flags=re.IGNORECASE,
)


def _get_text_and_meta(row_or_text, referent=None, canonical_ref_country=None, mini_referent=None) -> dict:
    if isinstance(row_or_text, dict):
        row = row_or_text
    elif hasattr(row_or_text, "to_dict"):
        row = row_or_text.to_dict()
    else:
        row = {}

    if row:
        text = str(row.get("text_clean") or row.get("text") or row.get("context_text") or "")
        title = str(row.get("title") or "")
        canon = str(
            canonical_ref_country
            or row.get("canonical_ref_country")
            or row.get("ref_country")
            or row.get("primary_referent")
            or row.get("referent")
            or "unknown"
        )
        mini = str(mini_referent or row.get("mini_referent") or row.get("matched_term") or referent or "")
    else:
        text = str(row_or_text or "")
        title = ""
        canon = str(canonical_ref_country or referent or "unknown")
        mini = str(mini_referent or referent or "")

    return {"text": text, "title": title, "canonical_ref_country": canon, "mini_referent": mini}


def detect_technical_mention(text, referent=None, mini_referent=None) -> dict:
    body = str(text or "")
    if not body.strip():
        return {
            "is_technical_mention": True,
            "technical_pattern_matched": "empty_text",
            "salience_evidence": "empty text",
            "technical_pattern_all": "empty_text",
            "salience_confidence": 1.0,
        }

    matches: List[Tuple[str, str]] = []
    for name, rx in _TECH_RE:
        m = rx.search(body)
        if m:
            matches.append((name, m.group(0)))

    mentions_all = extract_referent_mentions_from_text(body)
    if referent and str(referent) in {"USA", "China", "Russia"}:
        mentions = [x for x in mentions_all if str(x.get("canonical_ref_country")) == str(referent)]
    else:
        mentions = mentions_all
    mention_count = len(mentions)
    substantive = bool(_SUBSTANTIVE_ACTION_RE.search(body) or _EVALUATIVE_RE.search(body))

    if not matches:
        return {
            "is_technical_mention": False,
            "technical_pattern_matched": "",
            "salience_evidence": "",
            "technical_pattern_all": "",
            "salience_confidence": 0.0,
        }

    names = [m[0] for m in matches]
    direct_tech = any(
        n in {"reporting_line", "reporting_from", "additional_reporting", "editing_by", "written_by", "photo_by", "photo_caption"}
        for n in names
    )
    likely_tech = direct_tech or (mention_count <= 1 and not substantive)

    return {
        "is_technical_mention": bool(likely_tech),
        "technical_pattern_matched": names[0],
        "salience_evidence": "; ".join([m[1] for m in matches[:3]]),
        "technical_pattern_all": ",".join(names),
        "salience_confidence": 0.95 if likely_tech else 0.55,
    }


def estimate_salience_from_context(text: str, canonical_ref_country: str, mini_referent=None) -> dict:
    body = str(text or "")
    canon = str(canonical_ref_country or "unknown")
    mentions = [m for m in extract_referent_mentions_from_text(body) if str(m.get("canonical_ref_country")) == canon]
    mention_count = len(mentions)

    if mention_count == 0:
        return {
            "S_r": 0.25,
            "salience_label": "unknown",
            "salience_explanation": "Не найдено явных совпадений референта в тексте контекста.",
            "salience_evidence": "",
            "salience_confidence": 0.25,
        }

    action_hits = len(_SUBSTANTIVE_ACTION_RE.findall(body))
    eval_hits = len(_EVALUATIVE_RE.findall(body))
    lead = body[:280]
    lead_has_ref = any(m["start"] < 280 for m in mentions)

    # Secondary/background pattern cues.
    lower = body.casefold()
    mini = str(mini_referent or "").strip()
    with_pattern = bool(re.search(r"\b(with|between|alongside|including)\b", lower))
    historical_pattern = bool(re.search(r"\b(earlier tensions|echoed earlier|historical tensions)\b", lower))
    has_ref_obj_pattern = bool(mini and re.search(rf"\b(with|between|alongside)\b[^\.]{{0,80}}\b{re.escape(mini.casefold())}\b", lower))

    if mention_count >= 1 and historical_pattern:
        return {
            "S_r": 0.25,
            "salience_label": "background_mention",
            "salience_explanation": "Референт упомянут в историко-фоновом контексте без центральной роли.",
            "salience_evidence": f"mentions={mention_count}; historical_pattern={historical_pattern}",
            "salience_confidence": 0.72,
        }

    if (mention_count >= 2 and (action_hits >= 1 or eval_hits >= 1)) or (
        mention_count >= 1
        and lead_has_ref
        and action_hits >= 1
        and eval_hits >= 1
        and not with_pattern
        and not has_ref_obj_pattern
    ):
        return {
            "S_r": 1.0,
            "salience_label": "central_actor",
            "salience_explanation": "Референт является центральным участником действия/оценки в контексте.",
            "salience_evidence": f"mentions={mention_count}; action_hits={action_hits}; eval_hits={eval_hits}",
            "salience_confidence": 0.86,
        }

    if mention_count >= 1 and (action_hits >= 1 or with_pattern or has_ref_obj_pattern):
        return {
            "S_r": 0.5,
            "salience_label": "secondary_actor",
            "salience_explanation": "Референт участвует в событии, но не является главным объектом оценки.",
            "salience_evidence": f"mentions={mention_count}; action_hits={action_hits}; with_pattern={with_pattern}",
            "salience_confidence": 0.72,
        }

    if mention_count >= 1 and eval_hits == 0:
        return {
            "S_r": 0.25,
            "salience_label": "background_mention",
            "salience_explanation": "Референт упомянут как фон без явной центральной роли.",
            "salience_evidence": f"mentions={mention_count}; historical_pattern={historical_pattern}",
            "salience_confidence": 0.68,
        }

    return {
        "S_r": 0.25,
        "salience_label": "background_mention",
        "salience_explanation": "Референт присутствует, но его роль ограничена фоновым упоминанием.",
        "salience_evidence": f"mentions={mention_count}",
        "salience_confidence": 0.6,
    }


def classify_salience(row_or_text, referent=None, canonical_ref_country=None, mini_referent=None) -> dict:
    meta = _get_text_and_meta(
        row_or_text,
        referent=referent,
        canonical_ref_country=canonical_ref_country,
        mini_referent=mini_referent,
    )
    text = str(meta["text"] or "")
    title = str(meta["title"] or "")
    canon = str(meta["canonical_ref_country"] or "unknown")
    mini = str(meta["mini_referent"] or "")

    tech = detect_technical_mention(text, referent=canon if canon != "unknown" else None, mini_referent=mini)
    title_mentions = extract_referent_mentions_from_text(title) if title else []
    title_ref = [m for m in title_mentions if str(m.get("canonical_ref_country")) == canon] if canon != "unknown" else title_mentions

    if tech["is_technical_mention"]:
        return {
            "S_r": 0.0,
            "salience_label": "technical_mention",
            "salience_explanation": "Упоминание референта техническое (dateline/byline/caption/footer) без содержательной роли.",
            "salience_evidence": tech.get("salience_evidence", ""),
            "technical_pattern_matched": tech.get("technical_pattern_matched", ""),
            "salience_confidence": float(tech.get("salience_confidence", 0.9)),
        }

    est = estimate_salience_from_context(text=text, canonical_ref_country=canon, mini_referent=mini)
    if title_ref and est["S_r"] < 1.0 and est["salience_label"] != "technical_mention":
        est["S_r"] = max(float(est["S_r"]), 0.5)
        est["salience_label"] = "secondary_actor" if est["S_r"] < 1.0 else "central_actor"
        est["salience_explanation"] = f"{est['salience_explanation']} Упоминание также присутствует в заголовке."
        est["salience_confidence"] = max(float(est.get("salience_confidence", 0.6)), 0.74)

    return {
        "S_r": float(est["S_r"]),
        "salience_label": str(est["salience_label"]),
        "salience_explanation": str(est.get("salience_explanation", "")),
        "salience_evidence": str(est.get("salience_evidence", "")),
        "technical_pattern_matched": "",
        "salience_confidence": float(est.get("salience_confidence", 0.6)),
    }


def add_salience_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(
            columns=[
                "S_r",
                "salience_label",
                "salience_explanation",
                "salience_evidence",
                "technical_pattern_matched",
                "salience_confidence",
                "valid_for_aggregation",
            ]
        )
    if df.empty:
        out = df.copy()
        for c in [
            "S_r",
            "salience_label",
            "salience_explanation",
            "salience_evidence",
            "technical_pattern_matched",
            "salience_confidence",
            "valid_for_aggregation",
        ]:
            if c not in out.columns:
                out[c] = pd.Series(dtype="object")
        return out

    out = df.copy()
    rows = [classify_salience(r) for _, r in out.iterrows()]
    sal = pd.DataFrame(rows)
    for c in [
        "S_r",
        "salience_label",
        "salience_explanation",
        "salience_evidence",
        "technical_pattern_matched",
        "salience_confidence",
    ]:
        out[c] = sal[c].values if c in sal.columns else ""
    out["valid_for_aggregation"] = pd.to_numeric(out["S_r"], errors="coerce").fillna(0).gt(0)

    # keep compatibility with existing pipeline column names when absent
    if "referent_salience" not in out.columns:
        out["referent_salience"] = out["S_r"]
    if "is_technical_mention" not in out.columns:
        out["is_technical_mention"] = out["S_r"].eq(0.0)
    return out


def filter_valid_analytical_contexts(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()
    out = df.copy()
    if "S_r" not in out.columns:
        out = add_salience_columns(out)
    out["valid_for_aggregation"] = pd.to_numeric(out["S_r"], errors="coerce").fillna(0).gt(0)
    return out[out["valid_for_aggregation"] == True].copy()


def _dist(df: pd.DataFrame, col: str, label: str) -> pd.DataFrame:
    if col not in df.columns or df.empty:
        return pd.DataFrame(columns=[label, "count", "share_pct"])
    d = (
        df[col]
        .fillna("unknown")
        .astype(str)
        .value_counts(dropna=False)
        .rename_axis(label)
        .reset_index(name="count")
    )
    d["share_pct"] = (d["count"] / max(len(df), 1) * 100.0).round(2)
    return d


def _pick_col(df: pd.DataFrame, names: List[str]) -> Optional[str]:
    lower = {str(c).casefold(): c for c in df.columns}
    for n in names:
        got = lower.get(str(n).casefold())
        if got is not None:
            return got
    return None


def compute_salience_diagnostics(df: pd.DataFrame) -> dict:
    w = df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()
    if w.empty:
        return {
            "S_r_distribution": pd.DataFrame(),
            "salience_label_distribution": pd.DataFrame(),
            "technical_mentions_count": 0,
            "technical_mentions_share": 0.0,
            "salience_by_canonical_ref": pd.DataFrame(),
            "salience_by_source": pd.DataFrame(),
            "salience_by_agency_origin": pd.DataFrame(),
            "salience_by_referent_type": pd.DataFrame(),
            "technical_patterns_distribution": pd.DataFrame(),
            "warnings": ["empty dataframe"],
        }

    if "S_r" not in w.columns:
        w = add_salience_columns(w)

    source_col = _pick_col(w, ["source", "outlet", "source_name", "outlet_name"])
    ref_col = _pick_col(w, ["canonical_ref_country", "ref_country", "primary_referent", "referent"])
    agency_col = _pick_col(w, ["agency_origin"])
    rtype_col = _pick_col(w, ["referent_type"])

    s_dist = _dist(w, "S_r", "S_r")
    lbl_dist = _dist(w, "salience_label", "salience_label")
    patt_dist = _dist(w, "technical_pattern_matched", "technical_pattern_matched")
    technical_count = int(pd.to_numeric(w["S_r"], errors="coerce").fillna(0).eq(0).sum())
    technical_share = float((technical_count / max(len(w), 1)) * 100.0)

    sal_by_ref = (
        pd.crosstab(
            w[ref_col].fillna("Unknown") if ref_col else pd.Series(["Unknown"] * len(w)),
            w["salience_label"].fillna("unknown"),
        ).reset_index()
    )
    sal_by_source = (
        pd.crosstab(
            w[source_col].fillna("Unknown") if source_col else pd.Series(["Unknown"] * len(w)),
            w["salience_label"].fillna("unknown"),
        ).reset_index()
    )
    sal_by_rtype = (
        pd.crosstab(
            w[rtype_col].fillna("unknown") if rtype_col else pd.Series(["unknown"] * len(w)),
            w["salience_label"].fillna("unknown"),
        ).reset_index()
    )
    sal_by_agency = (
        pd.crosstab(
            w[agency_col].fillna("unknown") if agency_col else pd.Series(["unknown"] * len(w)),
            w["salience_label"].fillna("unknown"),
        ).reset_index()
        if agency_col
        else pd.DataFrame()
    )

    warnings: List[str] = []
    if len(w) > 500 and technical_count == 0:
        warnings.append("No technical mentions detected on large corpus. Check technical mention patterns.")
    if technical_share > 60:
        warnings.append(f"Too many technical mentions ({technical_share:.1f}%).")
    if "salience_label" in w.columns:
        unknown_share = float(w["salience_label"].astype(str).str.casefold().eq("unknown").mean() * 100.0)
        if unknown_share > 20:
            warnings.append(f"Many unknown salience labels ({unknown_share:.1f}%).")
    if pd.to_numeric(w["S_r"], errors="coerce").isna().any():
        warnings.append("S_r missing for part of rows.")

    capitals = {"Washington", "Moscow", "Beijing"}
    if "mini_referent" in w.columns:
        cap_rows = w[w["mini_referent"].astype(str).isin(capitals)]
        if not cap_rows.empty:
            cap_central = float(cap_rows["salience_label"].astype(str).eq("central_actor").mean() * 100.0)
            if cap_central > 50:
                warnings.append("Many Washington/Moscow/Beijing mentions classified as central_actor. Validate context.")

    if "S_r" in w.columns:
        # group-wise zero sum check by source x canonical ref when available
        gcols = []
        if source_col:
            gcols.append(source_col)
        if ref_col:
            gcols.append(ref_col)
        if gcols:
            sum_df = (
                w.assign(_Sr_num=pd.to_numeric(w["S_r"], errors="coerce").fillna(0))
                .groupby(gcols, dropna=False)["_Sr_num"]
                .sum()
                .reset_index(name="sum_S")
            )
            if int((sum_df["sum_S"] == 0).sum()) > 0:
                warnings.append("ΣS_i = 0 for some groups.")

    bg_share = float(w["salience_label"].astype(str).eq("background_mention").mean() * 100.0) if "salience_label" in w.columns else 0.0
    if bg_share > 50:
        warnings.append(f"High share of background mentions ({bg_share:.1f}%).")

    return {
        "S_r_distribution": s_dist,
        "salience_label_distribution": lbl_dist,
        "technical_mentions_count": technical_count,
        "technical_mentions_share": technical_share,
        "salience_by_canonical_ref": sal_by_ref,
        "salience_by_source": sal_by_source,
        "salience_by_agency_origin": sal_by_agency,
        "salience_by_referent_type": sal_by_rtype,
        "technical_patterns_distribution": patt_dist,
        "warnings": warnings,
    }


def _strip_illegal_excel_chars(value):
    if not isinstance(value, str):
        return value
    return re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", value)


def _sanitize_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_object_dtype(out[c]):
            out[c] = out[c].map(_strip_illegal_excel_chars)
    return out


def generate_salience_report(diagnostics: dict) -> str:
    tech_count = int(diagnostics.get("technical_mentions_count", 0))
    tech_share = float(diagnostics.get("technical_mentions_share", 0.0))
    lines = [
        "# Salience Report",
        "",
        f"- technical mentions count: {tech_count}",
        f"- technical mentions share: {tech_share:.2f}%",
        "",
        "## Methodological note",
        "Коэффициент S_r используется для разграничения содержательных и технических упоминаний государства-референта. "
        "Значение S_r = 0 присваивается случаям, когда референт присутствует только в dateline, byline, caption, footer "
        "или ином служебном сегменте текста. Такие упоминания сохраняются в корпусе для аудита, но не должны участвовать "
        "в расчетах агрегированных показателей образа государства, поскольку они не формируют дискурсивную репрезентацию референта. "
        "Значения S_r = 0.25, 0.5 и 1 отражают соответственно фоновую, вторичную и центральную роль референта в контексте.",
        "",
        "## Warnings",
    ]
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")
    lines.append("")
    lines.append("Technical mentions detected and should be excluded from downstream aggregation.")
    return "\n".join(lines)


def export_salience_outputs(df: pd.DataFrame, diagnostics: dict, output_dir: Path) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {
        "corpus_with_salience_csv": output_dir / "corpus_with_salience.csv",
        "salience_diag_xlsx": output_dir / "salience_diagnostics.xlsx",
        "salience_report_md": output_dir / "salience_report.md",
        "technical_mentions_csv": output_dir / "technical_mentions.csv",
        "valid_contexts_csv": output_dir / "valid_analytical_contexts.csv",
        "salience_by_canonical_ref_csv": output_dir / "salience_by_canonical_ref.csv",
        "salience_by_source_csv": output_dir / "salience_by_source.csv",
    }

    w = df.copy()
    if "valid_for_aggregation" not in w.columns:
        w["valid_for_aggregation"] = pd.to_numeric(w.get("S_r", 0), errors="coerce").fillna(0).gt(0)
    technical = w[pd.to_numeric(w.get("S_r", 0), errors="coerce").fillna(0).eq(0)].copy()
    valid = w[w["valid_for_aggregation"] == True].copy()

    _sanitize_for_excel(w).to_csv(paths["corpus_with_salience_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(technical).to_csv(paths["technical_mentions_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(valid).to_csv(paths["valid_contexts_csv"], index=False, encoding="utf-8")
    diagnostics.get("salience_by_canonical_ref", pd.DataFrame()).to_csv(paths["salience_by_canonical_ref_csv"], index=False, encoding="utf-8")
    diagnostics.get("salience_by_source", pd.DataFrame()).to_csv(paths["salience_by_source_csv"], index=False, encoding="utf-8")
    paths["salience_report_md"].write_text(generate_salience_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["salience_diag_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("S_r_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="S_r_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("salience_label_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="salience_labels", index=False
        )
        _sanitize_for_excel(diagnostics.get("technical_patterns_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="technical_patterns", index=False
        )
        _sanitize_for_excel(diagnostics.get("salience_by_canonical_ref", pd.DataFrame())).to_excel(
            wr, sheet_name="by_canonical_ref", index=False
        )
        _sanitize_for_excel(diagnostics.get("salience_by_source", pd.DataFrame())).to_excel(
            wr, sheet_name="by_source", index=False
        )
        _sanitize_for_excel(diagnostics.get("salience_by_agency_origin", pd.DataFrame())).to_excel(
            wr, sheet_name="by_agency_origin", index=False
        )
        _sanitize_for_excel(diagnostics.get("salience_by_referent_type", pd.DataFrame())).to_excel(
            wr, sheet_name="by_referent_type", index=False
        )
        pd.DataFrame({"warning": diagnostics.get("warnings", [])}).to_excel(wr, sheet_name="warnings", index=False)

    return paths
