from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd


AGENCY_PATTERNS: Dict[str, List[str]] = {
    "Xinhua": [
        r"\(xinhua\)",
        r"\bxinhua\s*--",
        r"\bxinhua news agency\b",
        r"\baccording to xinhua\b",
        r"\breported by xinhua\b",
    ],
    "Reuters": [
        r"\(reuters\)",
        r"\breuters\s*-",
        r"\breuters\)\s*[-:]\s*",
        r"\breported reuters\b",
        r"\baccording to reuters\b",
    ],
    "AFP": [
        r"\(afp\)",
        r"\bafp\s*-",
        r"\bagence france[-\s]?presse\b",
    ],
    "AP": [
        r"\(ap\)",
    ],
    "Associated Press": [
        r"\bassociated press\b",
    ],
    "Bloomberg": [
        r"\bbloomberg\b",
    ],
    "Bernama": [
        r"\(bernama\)",
        r"\bbernama\s*-",
        r"\bmalaysian national news agency\b",
    ],
    "ANTARA": [
        r"\(antara\)",
        r"\bantara news\b",
    ],
    "Anadolu": [
        r"\banadolu agency\b",
    ],
    "TASS": [
        r"\(tass\)",
        r"\btass news agency\b",
    ],
    "Sputnik": [
        r"\bsputnik\b",
    ],
    "Kyodo": [
        r"\bkyodo\b",
    ],
    "CNA": [
        r"\bchannel news asia\b",
        r"\bcna\b",
    ],
    "dpa": [
        r"\bdpa\b",
    ],
    "Yonhap": [
        r"\byonhap\b",
    ],
}

KNOWN_AGENCIES = list(AGENCY_PATTERNS.keys())

DATELINE_RE = re.compile(
    r"^\s*([A-Z][A-Z\s\.\-']{2,40}),\s*[^()\n]{0,80}\(([^)]+)\)\s*[-–—]?\s*",
    flags=re.MULTILINE,
)

BYLINE_RE = re.compile(
    r"\bby\s+[^,\n]{0,80}?\b(reuters|xinhua|afp|ap|associated press|bernama|antara|tass|sputnik|bloomberg|anadolu|kyodo|yonhap|dpa)\b",
    flags=re.IGNORECASE,
)

SYNDICATED_HINTS = [
    r"\bsyndicated\b",
    r"\brepublished\b",
    r"\bwith additional reporting\b",
    r"\bediting by\b",
]

PRESS_RELEASE_HINTS = [
    r"\bpress release\b",
    r"\bofficial statement\b",
    r"\bministry said in a statement\b",
]


def _pick_col(df: pd.DataFrame, names: List[str]) -> Optional[str]:
    lower = {str(c).casefold(): c for c in df.columns}
    for n in names:
        got = lower.get(str(n).casefold())
        if got is not None:
            return got
    return None


def _normalize_outlet(value: str) -> str:
    x = str(value or "").strip()
    if not x:
        return "Unknown"
    xf = x.casefold()
    if "bernama" in xf:
        return "Bernama"
    if "antara" in xf:
        return "ANTARA"
    if "star" in xf:
        return "The Star"
    if "astro" in xf or "awani" in xf:
        return "Astro Awani"
    if "tempo" in xf:
        return "Tempo"
    if "kompas" in xf:
        return "Kompas Indonesia"
    if "jakarta" in xf:
        return "The Jakarta Post"
    if "edge" in xf:
        return "The Edge Malaysia"
    return x


def _normalize_agency_name(raw_agency: str) -> str:
    x = str(raw_agency or "").strip().casefold()
    if not x:
        return ""
    if "associated press" in x:
        return "Associated Press"
    if "ap" == x:
        return "AP"
    for agency in KNOWN_AGENCIES:
        if agency.casefold() in x:
            return agency
    return ""


def extract_dateline(text: str) -> dict:
    body = str(text or "")
    m = DATELINE_RE.search(body)
    if not m:
        return {
            "dateline_location": "",
            "dateline_agency": "",
            "dateline_raw": "",
            "confidence": 0.0,
        }

    location = m.group(1).strip().upper()
    agency_raw = m.group(2).strip()
    agency = _normalize_agency_name(agency_raw)
    confidence = 0.92 if agency else 0.45
    return {
        "dateline_location": location,
        "dateline_agency": agency,
        "dateline_raw": m.group(0).strip(),
        "confidence": confidence,
    }


def detect_agency_origin(text: str, title: str = "", source: str = "") -> dict:
    body = str(text or "")
    ttl = str(title or "")
    outlet = _normalize_outlet(source)
    blob = f"{ttl}\n{body}"
    blob_l = blob.casefold()

    dateline = extract_dateline(body)
    hits: List[dict] = []

    for agency, patterns in AGENCY_PATTERNS.items():
        for p in patterns:
            if re.search(p, blob_l, flags=re.IGNORECASE):
                hits.append({"agency": agency, "evidence": p, "method": "explicit_agency_marker"})

    byline_m = BYLINE_RE.search(blob)
    if byline_m:
        byline_agency = _normalize_agency_name(byline_m.group(1))
        if byline_agency:
            hits.append({"agency": byline_agency, "evidence": byline_m.group(0), "method": "byline_pattern"})

    if dateline.get("dateline_agency"):
        hits.append(
            {
                "agency": str(dateline["dateline_agency"]),
                "evidence": str(dateline.get("dateline_raw", "")),
                "method": "dateline_pattern",
            }
        )

    agencies = sorted({h["agency"] for h in hits if h.get("agency")})
    evidence = "; ".join(str(h.get("evidence", "")) for h in hits[:4]).strip()

    if len(agencies) > 1:
        agency_origin = " + ".join(agencies)
        text_origin_type = "mixed"
        detection_method = "explicit_agency_marker"
        confidence = 0.76
    elif len(agencies) == 1:
        agency_origin = agencies[0]
        chosen = next((h for h in hits if h["agency"] == agency_origin), hits[0])
        detection_method = str(chosen.get("method", "explicit_agency_marker"))

        if any(re.search(p, blob_l, flags=re.IGNORECASE) for p in PRESS_RELEASE_HINTS):
            text_origin_type = "press_release"
            confidence = 0.72
        elif re.search(r"\bofficial statement\b", blob_l):
            text_origin_type = "official_statement"
            confidence = 0.72
        elif any(re.search(p, blob_l, flags=re.IGNORECASE) for p in SYNDICATED_HINTS):
            text_origin_type = "syndicated"
            confidence = 0.72
        else:
            text_origin_type = "agency_reprint"
            confidence = 0.9 if detection_method == "dateline_pattern" else 0.82

        # For agency outlets (Bernama/ANTARA), retain agency but mark as outlet-self source.
        if outlet in {"Bernama", "ANTARA"} and agency_origin == outlet:
            text_origin_type = "original_or_unknown"
            detection_method = "source_self"
            confidence = 0.95
    else:
        agency_origin = "unknown"
        text_origin_type = "original_or_unknown"
        detection_method = "unknown"
        confidence = 0.2
        evidence = ""

    return {
        "agency_origin": agency_origin,
        "agency_confidence": float(confidence),
        "agency_evidence": evidence,
        "text_origin_type": text_origin_type,
        "dateline_location": str(dateline.get("dateline_location", "")),
        "detection_method": detection_method,
    }


def classify_text_origin(row) -> dict:
    values = row if isinstance(row, dict) else row.to_dict()
    text = str(values.get("text") or values.get("text_clean") or values.get("context_text") or "")
    title = str(values.get("title") or "")
    outlet = str(
        values.get("source")
        or values.get("outlet")
        or values.get("source_name")
        or values.get("outlet_name")
        or "Unknown"
    )
    out = detect_agency_origin(text=text, title=title, source=outlet)
    out["outlet"] = _normalize_outlet(outlet)
    return out


def add_agency_origin_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(
            columns=[
                "agency_origin",
                "agency_confidence",
                "agency_evidence",
                "text_origin_type",
                "dateline_location",
                "detection_method",
            ]
        )
    if df.empty:
        out = df.copy()
        for c in [
            "agency_origin",
            "agency_confidence",
            "agency_evidence",
            "text_origin_type",
            "dateline_location",
            "detection_method",
        ]:
            if c not in out.columns:
                out[c] = pd.Series(dtype="object")
        return out

    rows: List[dict] = [classify_text_origin(r) for _, r in df.iterrows()]
    detected = pd.DataFrame(rows)
    out = df.copy()
    for c in [
        "agency_origin",
        "agency_confidence",
        "agency_evidence",
        "text_origin_type",
        "dateline_location",
        "detection_method",
    ]:
        out[c] = detected[c].values if c in detected.columns else ""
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


def _pick_source_col(df: pd.DataFrame) -> str:
    source_col = _pick_col(df, ["source", "outlet", "source_name", "outlet_name"])
    if source_col is None:
        df["source"] = "Unknown"
        return "source"
    return source_col


def _pick_ref_col(df: pd.DataFrame) -> str:
    ref_col = _pick_col(df, ["ref_country", "canonical_ref_country", "primary_referent", "referent"])
    if ref_col is None:
        df["ref_country"] = "Unknown"
        return "ref_country"
    return ref_col


def compute_agency_origin_diagnostics(df: pd.DataFrame) -> dict:
    w = df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()
    if w.empty:
        return {
            "agency_origin_distribution": pd.DataFrame(),
            "text_origin_type_distribution": pd.DataFrame(),
            "source_agency_matrix": pd.DataFrame(),
            "source_origin_type_matrix": pd.DataFrame(),
            "agency_by_ref_country": pd.DataFrame(),
            "agency_by_year": pd.DataFrame(),
            "share_agency_reprints_by_source": pd.DataFrame(),
            "warnings": ["empty dataframe"],
        }

    source_col = _pick_source_col(w)
    ref_col = _pick_ref_col(w)

    if "year" not in w.columns:
        date_col = _pick_col(w, ["publication_date", "date", "published_at"])
        if date_col is not None:
            w["year"] = pd.to_datetime(w[date_col], errors="coerce").dt.year
        else:
            w["year"] = pd.Series([None] * len(w))

    w[source_col] = w[source_col].map(_normalize_outlet)
    if "agency_origin" not in w.columns:
        w = add_agency_origin_columns(w)
    if "text_origin_type" not in w.columns:
        w["text_origin_type"] = "original_or_unknown"

    agency_dist = _dist(w, "agency_origin", "agency_origin")
    origin_type_dist = _dist(w, "text_origin_type", "text_origin_type")
    source_agency = pd.crosstab(w[source_col].fillna("Unknown"), w["agency_origin"].fillna("unknown")).reset_index()
    source_origin = pd.crosstab(w[source_col].fillna("Unknown"), w["text_origin_type"].fillna("original_or_unknown")).reset_index()
    ref_agency = pd.crosstab(w[ref_col].fillna("Unknown"), w["agency_origin"].fillna("unknown")).reset_index()
    year_agency = pd.crosstab(w["year"].fillna("Unknown"), w["agency_origin"].fillna("unknown")).reset_index()

    reprint_mask = w["text_origin_type"].isin(["agency_reprint", "syndicated", "mixed"])
    reprint_by_source = (
        w.assign(_reprint=reprint_mask.astype(int))
        .groupby(source_col, dropna=False)["_reprint"]
        .mean()
        .mul(100)
        .round(2)
        .rename("agency_reprint_share_pct")
        .reset_index()
        .sort_values("agency_reprint_share_pct", ascending=False)
    )

    warnings: List[str] = []
    unknown_share = float((w["agency_origin"].astype(str).str.casefold() == "unknown").mean() * 100.0)
    if unknown_share > 70:
        warnings.append(f"agency_origin unknown слишком часто ({unknown_share:.1f}%).")

    for src in ["The Star", "Astro Awani"]:
        src_df = w[w[source_col].astype(str).str.casefold() == src.casefold()]
        if src_df.empty:
            continue

        if src == "The Star":
            mark = src_df["agency_origin"].isin(["Xinhua", "Reuters", "AFP"]).mean() * 100.0
            if mark > 20:
                warnings.append(f"{src} имеет высокую долю Xinhua/Reuters/AFP ({mark:.1f}%).")
        if src == "Astro Awani":
            mark = src_df["agency_origin"].isin(["Bernama", "Reuters", "AFP"]).mean() * 100.0
            if mark > 20:
                warnings.append(f"{src} имеет высокую долю Bernama/Reuters/AFP ({mark:.1f}%).")

        known = src_df[src_df["agency_origin"].astype(str).str.casefold() != "unknown"]
        if not known.empty:
            mismatch = known["agency_origin"].astype(str).str.casefold() != src.casefold()
            mismatch_share = mismatch.mean() * 100.0
            if mismatch_share > 50:
                warnings.append(f"{src}: высокая доля source != agency_origin ({mismatch_share:.1f}%).")
            top_name = str(known["agency_origin"].value_counts().index[0])
            top_share = float(known["agency_origin"].value_counts(normalize=True).iloc[0] * 100.0)
            if top_share > 60:
                warnings.append(f"{src}: агентство {top_name} доминирует ({top_share:.1f}%).")

    china_df = w[w[ref_col].astype(str).str.casefold() == "china"]
    if not china_df.empty:
        xh_share = china_df["agency_origin"].astype(str).str.casefold().eq("xinhua").mean() * 100.0
        if xh_share > 50:
            warnings.append(f"Xinhua dominates China-related texts ({xh_share:.1f}%).")
    usa_df = w[w[ref_col].astype(str).str.casefold() == "usa"]
    if not usa_df.empty:
        west_share = usa_df["agency_origin"].isin(["Reuters", "AP", "AFP", "Associated Press"]).mean() * 100.0
        if west_share > 60:
            warnings.append(f"Reuters/AP/AFP dominate USA-related texts ({west_share:.1f}%).")

    return {
        "agency_origin_distribution": agency_dist,
        "text_origin_type_distribution": origin_type_dist,
        "source_agency_matrix": source_agency,
        "source_origin_type_matrix": source_origin,
        "agency_by_ref_country": ref_agency,
        "agency_by_year": year_agency,
        "share_agency_reprints_by_source": reprint_by_source,
        "warnings": warnings,
    }


def generate_agency_origin_report(diagnostics: dict) -> str:
    agency_dist = diagnostics.get("agency_origin_distribution", pd.DataFrame())
    typ_dist = diagnostics.get("text_origin_type_distribution", pd.DataFrame())

    total = int(agency_dist["count"].sum()) if not agency_dist.empty and "count" in agency_dist.columns else 0
    unknown_count = 0
    if not agency_dist.empty and {"agency_origin", "count"}.issubset(agency_dist.columns):
        unknown_count = int(
            agency_dist[agency_dist["agency_origin"].astype(str).str.casefold() == "unknown"]["count"].sum()
        )

    reprint_count = 0
    if not typ_dist.empty and {"text_origin_type", "count"}.issubset(typ_dist.columns):
        reprint_count = int(
            typ_dist[typ_dist["text_origin_type"].isin(["agency_reprint", "syndicated", "mixed"])]["count"].sum()
        )

    lines = [
        "# Agency Origin Report",
        "",
        f"- Total texts analyzed: {total}",
        f"- agency_origin detected: {max(total - unknown_count, 0)}",
        f"- original_or_unknown: {unknown_count}",
        f"- agency_reprint/syndicated/mixed: {reprint_count}",
        "",
        "## Methodological note",
        "В корпусном анализе необходимо различать outlet как площадку публикации и agency_origin как возможный источник первичного текста. "
        "Если материал опубликован в национальном СМИ, но имеет явную агентскую маркировку, его дискурсивные характеристики не могут безоговорочно "
        "интерпретироваться как собственная позиция данного outlet. Поэтому agency_origin используется как дополнительный метаданный слой, позволяющий "
        "контролировать влияние агентских перепечаток на формирование образа государства-референта.",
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


def export_agency_origin_outputs(df: pd.DataFrame, diagnostics: dict, output_dir: Path) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {
        "agency_diag_xlsx": output_dir / "agency_origin_diagnostics.xlsx",
        "source_agency_csv": output_dir / "source_agency_matrix.csv",
        "source_origin_type_csv": output_dir / "source_origin_type_matrix.csv",
        "agency_ref_csv": output_dir / "agency_by_ref_country.csv",
        "agency_year_csv": output_dir / "agency_by_year.csv",
        "report_md": output_dir / "agency_origin_report.md",
        "corpus_with_agency_csv": output_dir / "corpus_with_agency_origin.csv",
    }

    diagnostics.get("source_agency_matrix", pd.DataFrame()).to_csv(paths["source_agency_csv"], index=False, encoding="utf-8")
    diagnostics.get("source_origin_type_matrix", pd.DataFrame()).to_csv(paths["source_origin_type_csv"], index=False, encoding="utf-8")
    diagnostics.get("agency_by_ref_country", pd.DataFrame()).to_csv(paths["agency_ref_csv"], index=False, encoding="utf-8")
    diagnostics.get("agency_by_year", pd.DataFrame()).to_csv(paths["agency_year_csv"], index=False, encoding="utf-8")
    _sanitize_for_excel(df).to_csv(paths["corpus_with_agency_csv"], index=False, encoding="utf-8")
    paths["report_md"].write_text(generate_agency_origin_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["agency_diag_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("agency_origin_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="agency_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("text_origin_type_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="origin_type_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("source_agency_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="source_agency_matrix", index=False
        )
        _sanitize_for_excel(diagnostics.get("source_origin_type_matrix", pd.DataFrame())).to_excel(
            wr, sheet_name="source_origin_type_matrix", index=False
        )
        _sanitize_for_excel(diagnostics.get("agency_by_ref_country", pd.DataFrame())).to_excel(
            wr, sheet_name="agency_by_ref_country", index=False
        )
        _sanitize_for_excel(diagnostics.get("agency_by_year", pd.DataFrame())).to_excel(
            wr, sheet_name="agency_by_year", index=False
        )
        _sanitize_for_excel(diagnostics.get("share_agency_reprints_by_source", pd.DataFrame())).to_excel(
            wr, sheet_name="reprint_share_by_source", index=False
        )
        _sanitize_for_excel(pd.DataFrame({"warning": diagnostics.get("warnings", [])})).to_excel(
            wr, sheet_name="warnings", index=False
        )

    return paths
