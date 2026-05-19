from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd


def build_default_referent_map() -> dict:
    return {
        "USA": {
            "country_name": [
                "USA",
                "US",
                "U.S.",
                "United States",
                "United States of America",
                "America",
                "Amerika Serikat",
                "Amerika Syarikat",
                "AS",
                "A.S.",
            ],
            "demonym": ["American", "Americans"],
            "capital": ["Washington", "Washington DC", "Washington D.C."],
            "government_institution": [
                "White House",
                "US Congress",
                "Congress",
                "Senate",
                "House of Representatives",
            ],
            "military_institution": ["Pentagon", "US military"],
            "ministry": ["State Department", "US State Department", "Department of State"],
            "leader": ["Biden", "Joe Biden", "Trump", "Donald Trump"],
            "policy_domain": ["US economy", "US sanctions", "American sanctions"],
        },
        "China": {
            "country_name": [
                "China",
                "PRC",
                "People's Republic of China",
                "People’s Republic of China",
                "Cina",
                "Tiongkok",
                "Republik Rakyat China",
                "Republik Rakyat Tiongkok",
            ],
            "demonym": ["Chinese"],
            "capital": ["Beijing"],
            "party": ["CCP", "CPC", "Communist Party of China", "Chinese Communist Party"],
            "leader": ["Xi", "Xi Jinping", "President Xi"],
            "ministry": ["Chinese Foreign Ministry", "Foreign Ministry of China"],
            "policy_project": ["Belt and Road", "Belt and Road Initiative", "BRI"],
            "geopolitical_domain": ["Taiwan Strait", "South China Sea"],
            "policy_domain": ["Chinese economy", "Chinese military"],
        },
        "Russia": {
            "country_name": ["Russia", "Russian Federation", "Rusia", "Federasi Rusia"],
            "demonym": ["Russian", "Russians"],
            "capital": ["Moscow", "Moskow"],
            "government_institution": ["Kremlin", "Russian government"],
            "leader": ["Putin", "Vladimir Putin", "President Putin"],
            "ministry": ["Russian Foreign Ministry"],
            "military_institution": ["Russian military", "Russian army"],
            "policy_domain": ["Russian economy", "Moscow sanctions", "Russian sanctions"],
        },
    }


_CTX_FILTER_TERMS = {
    "Washington",
    "Washington DC",
    "Washington D.C.",
    "Congress",
    "Senate",
    "House of Representatives",
    "Moscow",
    "Moskow",
    "Beijing",
    "AS",
    "A.S.",
}
_HIGH_RISK_TERMS = {"AS", "A.S."}
_CASE_SENSITIVE_TERMS = {"US", "U.S.", "AS", "A.S.", "PRC", "CCP", "CPC", "BRI"}
_LOWERCASE_AMBIGUOUS = {"us", "as"}


def _norm_term(x: str) -> str:
    t = str(x or "").strip()
    t = t.replace("’", "'").replace("`", "'")
    t = re.sub(r"\s+", " ", t)
    return t


def _build_catalog() -> List[dict]:
    m = build_default_referent_map()
    out: List[dict] = []
    for canonical, type_map in m.items():
        for ref_type, terms in type_map.items():
            for term in terms:
                term_norm = _norm_term(term)
                risk = "low"
                if term_norm in _HIGH_RISK_TERMS:
                    risk = "high"
                elif term_norm in _CTX_FILTER_TERMS:
                    risk = "medium"
                needs_ctx = term_norm in _CTX_FILTER_TERMS
                base_conf = {
                    "country_name": 0.98,
                    "demonym": 0.90,
                    "capital": 0.80,
                    "government_institution": 0.86,
                    "military_institution": 0.86,
                    "ministry": 0.86,
                    "leader": 0.88,
                    "party": 0.85,
                    "policy_project": 0.85,
                    "geopolitical_domain": 0.84,
                    "policy_domain": 0.84,
                }.get(ref_type, 0.8)
                if risk == "high":
                    base_conf = min(base_conf, 0.55)
                elif risk == "medium":
                    base_conf = min(base_conf, 0.78)
                out.append(
                    {
                        "term": term_norm,
                        "canonical_ref_country": canonical,
                        "referent_type": ref_type,
                        "case_sensitive": term_norm in _CASE_SENSITIVE_TERMS,
                        "needs_context_filter": needs_ctx,
                        "false_positive_risk": risk,
                        "confidence": float(base_conf),
                    }
                )
    return out


_CATALOG = _build_catalog()


def normalize_referent_term(term: str) -> dict:
    raw = _norm_term(term)
    if not raw:
        return {
            "matched_term": "",
            "canonical_ref_country": "unknown",
            "referent_type": "unknown",
            "normalized_term": "",
            "confidence": 0.0,
            "needs_context_filter": False,
            "false_positive_risk": "unknown",
        }

    if raw == raw.lower() and raw.casefold() in _LOWERCASE_AMBIGUOUS:
        return {
            "matched_term": raw,
            "canonical_ref_country": "unknown",
            "referent_type": "unknown",
            "normalized_term": raw,
            "confidence": 0.0,
            "needs_context_filter": True,
            "false_positive_risk": "high",
        }

    for row in _CATALOG:
        candidate = row["term"]
        if row["case_sensitive"]:
            ok = raw == candidate
        else:
            ok = raw.casefold() == candidate.casefold()
        if ok:
            return {
                "matched_term": raw,
                "canonical_ref_country": row["canonical_ref_country"],
                "referent_type": row["referent_type"],
                "normalized_term": candidate,
                "confidence": row["confidence"],
                "needs_context_filter": bool(row["needs_context_filter"]),
                "false_positive_risk": row["false_positive_risk"],
            }

    return {
        "matched_term": raw,
        "canonical_ref_country": "unknown",
        "referent_type": "unknown",
        "normalized_term": raw,
        "confidence": 0.0,
        "needs_context_filter": False,
        "false_positive_risk": "unknown",
    }


def get_canonical_ref(term: str) -> str:
    return str(normalize_referent_term(term).get("canonical_ref_country", "unknown"))


def get_referent_type(term: str) -> str:
    return str(normalize_referent_term(term).get("referent_type", "unknown"))


def _find_term_column(df: pd.DataFrame) -> Optional[str]:
    for c in [
        "mini_referent",
        "matched_term",
        "ref_country",
        "primary_referent",
        "referent",
        "keyword",
        "matched_keyword",
    ]:
        if c in df.columns:
            return c
    return None


def _find_text_column(df: pd.DataFrame) -> Optional[str]:
    for c in ["context_text", "text_clean", "text"]:
        if c in df.columns:
            return c
    return None


def _existing_ref_country(row: pd.Series) -> str:
    for c in ["canonical_ref_country", "ref_country", "primary_referent", "referent"]:
        if c in row.index:
            v = str(row.get(c, "") or "").strip()
            if v in {"USA", "China", "Russia"}:
                return v
    return "unknown"


def _pattern_for_term(term: str, case_sensitive: bool) -> re.Pattern:
    escaped = re.escape(term)
    escaped = escaped.replace(r"\ ", r"\s+")
    pattern = rf"(?<!\w){escaped}(?!\w)"
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags=flags)


_PATTERNS: List[Tuple[dict, re.Pattern]] = [
    (entry, _pattern_for_term(entry["term"], bool(entry["case_sensitive"]))) for entry in _CATALOG
]


def extract_referent_mentions_from_text(text: str) -> List[dict]:
    body = str(text or "")
    if not body.strip():
        return []
    hits: List[dict] = []
    seen = set()
    for entry, rx in _PATTERNS:
        for m in rx.finditer(body):
            matched = m.group(0)
            # Explicitly avoid lowercase ambiguous us/as.
            if matched in {"us", "as"}:
                continue
            key = (m.start(), m.end(), entry["canonical_ref_country"], entry["referent_type"], matched)
            if key in seen:
                continue
            seen.add(key)
            hits.append(
                {
                    "matched_term": matched,
                    "canonical_ref_country": entry["canonical_ref_country"],
                    "referent_type": entry["referent_type"],
                    "start": int(m.start()),
                    "end": int(m.end()),
                    "confidence": float(entry["confidence"]),
                    "needs_context_filter": bool(entry["needs_context_filter"]),
                    "false_positive_risk": entry["false_positive_risk"],
                }
            )
    hits.sort(key=lambda x: (int(x["start"]), int(x["end"])))
    return hits


def add_canonical_referent_columns(df: pd.DataFrame, search_in_text_if_missing: bool = True) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(
            columns=[
                "canonical_ref_country",
                "mini_referent",
                "referent_type",
                "matched_term",
                "referent_confidence",
                "needs_context_filter",
                "false_positive_risk",
            ]
        )
    if df.empty:
        out = df.copy()
        for c in [
            "canonical_ref_country",
            "mini_referent",
            "referent_type",
            "matched_term",
            "referent_confidence",
            "needs_context_filter",
            "false_positive_risk",
        ]:
            if c not in out.columns:
                out[c] = pd.Series(dtype="object")
        return out

    out = df.copy()
    term_col = _find_term_column(out)
    text_col = _find_text_column(out)

    canonical_vals = []
    mini_vals = []
    type_vals = []
    match_vals = []
    conf_vals = []
    ctx_vals = []
    risk_vals = []

    for _, row in out.iterrows():
        raw_term = str(row.get(term_col, "") if term_col else "").strip()
        norm = normalize_referent_term(raw_term) if raw_term else {
            "matched_term": "",
            "canonical_ref_country": "unknown",
            "referent_type": "unknown",
            "normalized_term": "",
            "confidence": 0.0,
            "needs_context_filter": False,
            "false_positive_risk": "unknown",
        }

        if search_in_text_if_missing and norm["canonical_ref_country"] == "unknown" and text_col:
            mentions = extract_referent_mentions_from_text(str(row.get(text_col, "")))
            if mentions:
                first = mentions[0]
                norm = {
                    "matched_term": first["matched_term"],
                    "canonical_ref_country": first["canonical_ref_country"],
                    "referent_type": first["referent_type"],
                    "normalized_term": first["matched_term"],
                    "confidence": first["confidence"],
                    "needs_context_filter": first["needs_context_filter"],
                    "false_positive_risk": first["false_positive_risk"],
                }

        existing_ref = _existing_ref_country(row)
        canonical = norm["canonical_ref_country"]
        if canonical == "unknown" and existing_ref != "unknown":
            canonical = existing_ref
            if norm["referent_type"] == "unknown":
                norm["referent_type"] = "country_name"
            if not norm["matched_term"]:
                norm["matched_term"] = existing_ref
            if not norm["normalized_term"]:
                norm["normalized_term"] = existing_ref
            norm["confidence"] = max(float(norm["confidence"]), 0.7)

        canonical_vals.append(canonical)
        mini_vals.append(norm["normalized_term"] if norm["normalized_term"] else raw_term)
        type_vals.append(norm["referent_type"])
        match_vals.append(norm["matched_term"] if norm["matched_term"] else raw_term)
        conf_vals.append(float(norm["confidence"]))
        ctx_vals.append(bool(norm["needs_context_filter"]))
        risk_vals.append(norm["false_positive_risk"])

    out["canonical_ref_country"] = canonical_vals
    out["mini_referent"] = mini_vals
    out["referent_type"] = type_vals
    out["matched_term"] = match_vals
    out["referent_confidence"] = conf_vals
    out["needs_context_filter"] = ctx_vals
    out["false_positive_risk"] = risk_vals
    return out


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


def compute_referent_mapping_diagnostics(df: pd.DataFrame) -> dict:
    w = df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()
    if w.empty:
        return {
            "canonical_ref_distribution": pd.DataFrame(),
            "mini_referent_distribution": pd.DataFrame(),
            "referent_type_distribution": pd.DataFrame(),
            "unknown_referents": pd.DataFrame(),
            "needs_context_filter_count": 0,
            "false_positive_risk_distribution": pd.DataFrame(),
            "source_canonical_ref_matrix": pd.DataFrame(),
            "media_country_canonical_ref_matrix": pd.DataFrame(),
            "agency_canonical_ref_matrix": pd.DataFrame(),
            "year_canonical_ref_matrix": pd.DataFrame(),
            "warnings": ["empty dataframe"],
        }

    if "canonical_ref_country" not in w.columns:
        w = add_canonical_referent_columns(w)

    source_col = _pick_col(w, ["source", "outlet", "source_name", "outlet_name"])
    media_col = _pick_col(w, ["media_country", "country_media_system", "source_country", "country_context"])
    year_col = _pick_col(w, ["year"])
    if year_col is None:
        date_col = _pick_col(w, ["publication_date", "date", "published_at"])
        if date_col:
            w["year"] = pd.to_datetime(w[date_col], errors="coerce").dt.year
            year_col = "year"
    agency_col = _pick_col(w, ["agency_origin"])

    canonical_dist = _dist(w, "canonical_ref_country", "canonical_ref_country")
    mini_dist = _dist(w, "mini_referent", "mini_referent")
    type_dist = _dist(w, "referent_type", "referent_type")
    risk_dist = _dist(w, "false_positive_risk", "false_positive_risk")
    unknown_refs = w[w["canonical_ref_country"].astype(str).str.casefold() == "unknown"].copy()
    needs_ctx_count = int(w.get("needs_context_filter", False).fillna(False).astype(bool).sum())

    source_matrix = (
        pd.crosstab(
            w[source_col].fillna("Unknown") if source_col else pd.Series(["Unknown"] * len(w)),
            w["canonical_ref_country"].fillna("unknown"),
        ).reset_index()
    )
    media_matrix = (
        pd.crosstab(
            w[media_col].fillna("Unknown") if media_col else pd.Series(["Unknown"] * len(w)),
            w["canonical_ref_country"].fillna("unknown"),
        ).reset_index()
    )
    year_matrix = (
        pd.crosstab(
            w[year_col].fillna("Unknown") if year_col else pd.Series(["Unknown"] * len(w)),
            w["canonical_ref_country"].fillna("unknown"),
        ).reset_index()
    )
    agency_matrix = (
        pd.crosstab(
            w[agency_col].fillna("unknown") if agency_col else pd.Series(["unknown"] * len(w)),
            w["canonical_ref_country"].fillna("unknown"),
        ).reset_index()
        if agency_col
        else pd.DataFrame()
    )

    warnings: List[str] = []
    if not unknown_refs.empty:
        warnings.append(f"mini_referents without canonical mapping: {len(unknown_refs)}")
    unk_share = float((w["canonical_ref_country"].astype(str).str.casefold() == "unknown").mean() * 100.0)
    if unk_share > 25:
        warnings.append(f"too many unknown referents: {unk_share:.1f}%")

    # Ambiguous lowercase checks in existing matched terms.
    raw_term_col = _find_term_column(w)
    if raw_term_col:
        lowered = w[raw_term_col].astype(str)
        if lowered.str.fullmatch(r"\s*us\s*", case=False).any():
            # only warn for lowercase/ambiguous appearances
            if lowered.str.fullmatch(r"\s*us\s*").any():
                warnings.append("US detected in lowercase or ambiguous contexts.")
        if lowered.str.fullmatch(r"\s*as\s*").any():
            warnings.append("AS detected and may be false positive.")

    for x in ["Washington", "Congress", "Moscow", "Beijing"]:
        if "mini_referent" in w.columns and w["mini_referent"].astype(str).str.casefold().eq(x.casefold()).any():
            warnings.append(f"{x} requires context validation.")

    # Dominance / underrepresentation
    if not canonical_dist.empty and "share_pct" in canonical_dist.columns:
        top_row = canonical_dist.sort_values("share_pct", ascending=False).iloc[0]
        if float(top_row["share_pct"]) > 70:
            warnings.append(f"one canonical_ref_country dominates corpus: {top_row['canonical_ref_country']} ({top_row['share_pct']:.1f}%).")
        counts = {str(r["canonical_ref_country"]): int(r["count"]) for _, r in canonical_dist.iterrows()}
        ru = counts.get("Russia", 0)
        cn = counts.get("China", 0)
        us = counts.get("USA", 0)
        mx = max(cn, us, 1)
        if ru > 0 and ru < mx * 0.3:
            warnings.append("Russia underrepresented compared to USA/China.")

    local_terms = {"Amerika Serikat", "Amerika Syarikat", "Cina", "Tiongkok", "Rusia"}
    if "mini_referent" in w.columns:
        present = set(w["mini_referent"].dropna().astype(str))
        if not (local_terms & present):
            warnings.append("local Malay/Indonesian terms are missing from detected data.")

    return {
        "canonical_ref_distribution": canonical_dist,
        "mini_referent_distribution": mini_dist,
        "referent_type_distribution": type_dist,
        "unknown_referents": unknown_refs,
        "needs_context_filter_count": needs_ctx_count,
        "false_positive_risk_distribution": risk_dist,
        "source_canonical_ref_matrix": source_matrix,
        "media_country_canonical_ref_matrix": media_matrix,
        "agency_canonical_ref_matrix": agency_matrix,
        "year_canonical_ref_matrix": year_matrix,
        "warnings": warnings,
    }


def generate_referent_mapping_report(diagnostics: dict) -> str:
    dist = diagnostics.get("canonical_ref_distribution", pd.DataFrame())
    total = int(dist["count"].sum()) if not dist.empty and "count" in dist.columns else 0
    needs_ctx = int(diagnostics.get("needs_context_filter_count", 0))
    lines = [
        "# Referent Mapping Report",
        "",
        f"- Total rows in mapping layer: {total}",
        f"- Terms requiring context filter: {needs_ctx}",
        "",
        "## Methodological note",
        "В настоящем корпусе объектом анализа выступает не отдельная словоформа, а образ государства-референта. "
        "Поэтому различные номинации одного и того же государства — например USA, US, U.S., United States, Washington, White House, Pentagon — "
        "не рассматриваются как самостоятельные референты. Они объединяются в canonical_ref_country = USA и используются как mini_referents, "
        "позволяющие описать, через какие институты, акторов и политические домены формируется образ США. Аналогичная нормализация применяется к China и Russia. "
        "Такой подход предотвращает искусственное дробление объекта анализа и обеспечивает сопоставимость результатов.",
        "",
        "## Warnings",
    ]
    warns = diagnostics.get("warnings", []) or []
    if warns:
        lines.extend([f"- {w}" for w in warns])
    else:
        lines.append("- no major warnings")
    return "\n".join(lines)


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


def export_referent_mapping_outputs(df: pd.DataFrame, diagnostics: dict, output_dir: Path) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {
        "corpus_with_canonical_csv": output_dir / "corpus_with_canonical_referents.csv",
        "diag_xlsx": output_dir / "referent_mapping_diagnostics.xlsx",
        "canonical_dist_csv": output_dir / "canonical_ref_distribution.csv",
        "mini_dist_csv": output_dir / "mini_referent_distribution.csv",
        "type_dist_csv": output_dir / "referent_type_distribution.csv",
        "source_matrix_csv": output_dir / "source_canonical_ref_matrix.csv",
        "media_matrix_csv": output_dir / "media_country_canonical_ref_matrix.csv",
        "agency_matrix_csv": output_dir / "agency_canonical_ref_matrix.csv",
        "report_md": output_dir / "referent_mapping_report.md",
    }

    _sanitize_for_excel(df).to_csv(paths["corpus_with_canonical_csv"], index=False, encoding="utf-8")
    diagnostics.get("canonical_ref_distribution", pd.DataFrame()).to_csv(paths["canonical_dist_csv"], index=False, encoding="utf-8")
    diagnostics.get("mini_referent_distribution", pd.DataFrame()).to_csv(paths["mini_dist_csv"], index=False, encoding="utf-8")
    diagnostics.get("referent_type_distribution", pd.DataFrame()).to_csv(paths["type_dist_csv"], index=False, encoding="utf-8")
    diagnostics.get("source_canonical_ref_matrix", pd.DataFrame()).to_csv(paths["source_matrix_csv"], index=False, encoding="utf-8")
    diagnostics.get("media_country_canonical_ref_matrix", pd.DataFrame()).to_csv(paths["media_matrix_csv"], index=False, encoding="utf-8")
    agency_df = diagnostics.get("agency_canonical_ref_matrix", pd.DataFrame())
    if isinstance(agency_df, pd.DataFrame) and not agency_df.empty:
        agency_df.to_csv(paths["agency_matrix_csv"], index=False, encoding="utf-8")
    paths["report_md"].write_text(generate_referent_mapping_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["diag_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("canonical_ref_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="canonical_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("mini_referent_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="mini_referent_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("referent_type_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="referent_type_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("false_positive_risk_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="risk_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("source_canonical_ref_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="source_canonical_ref", index=False
        )
        _sanitize_for_excel(diagnostics.get("media_country_canonical_ref_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="media_country_canonical_ref", index=False
        )
        _sanitize_for_excel(diagnostics.get("year_canonical_ref_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="year_canonical_ref", index=False
        )
        _sanitize_for_excel(diagnostics.get("agency_canonical_ref_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="agency_canonical_ref", index=False
        )
        _sanitize_for_excel(pd.DataFrame({"warning": diagnostics.get("warnings", [])})).to_excel(
            wr, sheet_name="warnings", index=False
        )

    return paths
