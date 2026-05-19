from __future__ import annotations

import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

SOURCE_NORMALIZATION = {
    "the_star": "The Star",
    "thestar": "The Star",
    "antara": "ANTARA",
    "tempo": "Tempo",
    "kompas_indonesia": "Kompas Indonesia",
    "kompas_indonesia__kompas_indonesia": "Kompas Indonesia",
    "kompas indonesia": "Kompas Indonesia",
    "kompas": "Kompas Indonesia",
    "the_edge_malaysia": "The Edge Malaysia",
    "the edge malaysia": "The Edge Malaysia",
    "astro_awani": "Astro Awani",
    "astro awani": "Astro Awani",
    "jakarta_post": "The Jakarta Post",
    "the_jakarta_post": "The Jakarta Post",
    "the jakarta post": "The Jakarta Post",
    "bernama": "Bernama",
    "malay mail": "Malay Mail",
}

MEDIA_COUNTRY_MAP = {
    "The Star": "Malaysia",
    "The Edge Malaysia": "Malaysia",
    "Astro Awani": "Malaysia",
    "Bernama": "Malaysia",
    "Malay Mail": "Malaysia",
    "ANTARA": "Indonesia",
    "Tempo": "Indonesia",
    "Kompas Indonesia": "Indonesia",
    "The Jakarta Post": "Indonesia",
}

REF_TERMS = {
    "USA": [
        "usa", "us", "u.s.", "u.s", "united states", "america", "american", "americans",
        "washington", "white house", "pentagon", "congress", "state department",
        "amerika serikat", "amerika syarikat", "as", "a.s.",
    ],
    "China": [
        "china", "prc", "people's republic of china", "people’s republic of china", "chinese",
        "beijing", "ccp", "cpc", "communist party of china", "xi jinping",
        "cina", "tiongkok", "republik rakyat china", "republik rakyat tiongkok",
    ],
    "Russia": [
        "russia", "russian federation", "russian", "moscow", "kremlin", "putin",
        "russian foreign ministry", "rusia", "federasi rusia", "moskow",
    ],
}

DOMAIN_HINTS = {
    "security": ["war", "military", "defense", "security", "sanction", "nato", "missile", "threat"],
    "economy": ["economy", "trade", "market", "gdp", "investment", "inflation", "currency", "yuan", "dollar"],
    "politics": ["election", "parliament", "government", "minister", "president", "diplomacy"],
    "culture": ["culture", "education", "movie", "music", "sport", "festival"],
}

AGENCY_NAMES = [
    "xinhua",
    "reuters",
    "afp",
    "associated press",
    " ap ",
    "bloomberg",
    "bernama",
    "antara",
    "anadolu",
    "tass",
    "sputnik",
    "kyodo",
    "cna",
    "dpa",
    "yonhap",
]

BOILERPLATE_PATTERNS = [
    r"subscribe",
    r"read more",
    r"all rights reserved",
    r"privacy policy",
    r"terms of use",
    r"log in",
    r"already a subscriber",
    r"follow us",
    r"share this article",
]


@dataclass
class CorpusDiagnostics:
    summary: pd.DataFrame
    source_distribution: pd.DataFrame
    media_country_distribution: pd.DataFrame
    ref_country_distribution: pd.DataFrame
    year_distribution: pd.DataFrame
    domain_distribution: pd.DataFrame
    source_year_matrix: pd.DataFrame
    source_ref_matrix: pd.DataFrame
    media_country_ref_matrix: pd.DataFrame
    source_domain_matrix: pd.DataFrame
    year_ref_matrix: pd.DataFrame
    warnings: List[str]
    inventory: pd.DataFrame


def normalize_source_label(source: str) -> str:
    s = str(source or "").strip()
    if not s:
        return "Unknown"
    key = re.sub(r"[\s\-]+", "_", s.casefold())
    return SOURCE_NORMALIZATION.get(key, s.strip())


def _safe_int(v: object) -> Optional[int]:
    if v is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(v))
    if not m:
        return None
    try:
        return int(m.group(0))
    except Exception:
        return None


def _extract_url(raw: str) -> str:
    m = re.search(r"^\s*URL:\s*(.+?)\s*$", raw, flags=re.IGNORECASE | re.MULTILINE)
    if m and m.group(1).strip():
        return m.group(1).strip()
    m2 = re.search(r"https?://[^\s)>\"]+", raw)
    return m2.group(0).strip() if m2 else ""


def _extract_tag(raw: str, tag: str) -> str:
    m = re.search(rf"^\s*{re.escape(tag)}:\s*(.+?)\s*$", raw, flags=re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip() if m and m.group(1).strip() else ""


def _guess_ref_country(text: str) -> str:
    t = str(text or "").casefold()
    best = ("Unknown", 0)
    for ref, terms in REF_TERMS.items():
        score = sum(1 for w in terms if f" {w} " in f" {t} " or w in t)
        if score > best[1]:
            best = (ref, score)
    return best[0] if best[1] > 0 else "Unknown"


def _guess_domain(text: str) -> str:
    t = str(text or "").casefold()
    best = ("other", 0)
    for domain, terms in DOMAIN_HINTS.items():
        score = sum(1 for w in terms if w in t)
        if score > best[1]:
            best = (domain, score)
    return best[0]


def _agency_origin(text: str, source: str) -> str:
    t = f" {str(text or '').casefold()} "
    src = str(source or "").casefold()
    for ag in AGENCY_NAMES:
        if ag in t and ag not in src:
            return ag.upper().replace(" AP ", "AP")
    return ""


def _boilerplate_ratio(text: str) -> float:
    if not text:
        return 0.0
    low = text.casefold()
    hits = sum(len(re.findall(p, low)) for p in BOILERPLATE_PATTERNS)
    return min(1.0, (hits * 40.0) / max(len(text), 1))


def extract_metadata_from_path_or_filename(path_or_name: str, raw_text: str = "") -> dict:
    p = str(path_or_name or "")
    stem = Path(p).stem
    source_guess = normalize_source_label(stem)
    if source_guess == "Unknown":
        source_guess = normalize_source_label(_extract_tag(raw_text, "Source"))
    year = _safe_int(_extract_tag(raw_text, "Date")) or _safe_int(stem)
    title = _extract_tag(raw_text, "Title") or stem
    url = _extract_url(raw_text)
    source = source_guess if source_guess != "Unknown" else normalize_source_label(_extract_tag(raw_text, "Source"))
    media_country = MEDIA_COUNTRY_MAP.get(source, "Unknown")
    ref_country = _extract_tag(raw_text, "Country") or _extract_tag(raw_text, "RefCountry") or _guess_ref_country(raw_text)
    domain = _guess_domain(raw_text)
    agency = _agency_origin(raw_text, source)
    return {
        "filename": p,
        "title": title,
        "source": source,
        "media_country": media_country,
        "year": year,
        "url": url,
        "ref_country": ref_country,
        "domain": domain,
        "agency_origin": agency,
    }


def _iter_zip_files(zip_bytes: bytes) -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if not name.casefold().endswith((".txt", ".md", ".text")):
                continue
            try:
                raw = zf.read(info).decode("utf-8", errors="ignore")
            except Exception:
                raw = ""
            rows.append((name, raw))
    return rows


def load_corpus_inventory(input_files_or_zip) -> pd.DataFrame:
    rows: List[dict] = []
    items: List[Tuple[str, str]] = []

    if isinstance(input_files_or_zip, (bytes, bytearray)):
        items.extend(_iter_zip_files(bytes(input_files_or_zip)))
    elif isinstance(input_files_or_zip, list):
        for it in input_files_or_zip:
            if isinstance(it, tuple) and len(it) == 2:
                items.append((str(it[0]), str(it[1] or "")))

    for name, raw in items:
        md = extract_metadata_from_path_or_filename(name, raw)
        txt = str(raw or "")
        md["text_len"] = len(txt.strip())
        md["is_empty_text"] = int(len(txt.strip()) == 0)
        md["is_very_short"] = int(0 < len(txt.strip()) < 300)
        md["boilerplate_ratio"] = _boilerplate_ratio(txt)
        md["possible_boilerplate_heavy"] = int(md["boilerplate_ratio"] > 0.30)
        md["content_hash"] = hashlib.md5(txt.encode("utf-8", errors="ignore")).hexdigest()
        rows.append(md)

    return pd.DataFrame(rows)


def detect_unique_article_id(row) -> str:
    url = str(row.get("url", "") or "").strip()
    if url:
        return f"url::{url.casefold()}"
    source = str(row.get("source", "Unknown"))
    title = str(row.get("title", "")).strip().casefold()
    year = str(row.get("year", "")).strip()
    digest = str(row.get("content_hash", ""))[:16]
    return f"meta::{source}::{year}::{title}::{digest}"


def _count_distribution(df: pd.DataFrame, col: str, label: str) -> pd.DataFrame:
    if col not in df.columns or df.empty:
        return pd.DataFrame(columns=[label, "count", "share_pct"])
    d = df[col].fillna("Unknown").astype(str).value_counts(dropna=False).rename_axis(label).reset_index(name="count")
    d["share_pct"] = (d["count"] / max(len(df), 1) * 100.0).round(2)
    return d


def _matrix(df: pd.DataFrame, a: str, b: str) -> pd.DataFrame:
    if df.empty or a not in df.columns or b not in df.columns:
        return pd.DataFrame()
    m = pd.crosstab(df[a].fillna("Unknown").astype(str), df[b].fillna("Unknown").astype(str))
    return m.reset_index()


def compute_corpus_diagnostics(df: pd.DataFrame) -> CorpusDiagnostics:
    if df.empty:
        empty = pd.DataFrame()
        summary = pd.DataFrame(
            [
                {"metric": "total_files", "value": 0},
                {"metric": "unique_articles", "value": 0},
                {"metric": "duplicate_count", "value": 0},
                {"metric": "duplicate_rate_pct", "value": 0.0},
            ]
        )
        return CorpusDiagnostics(summary, empty, empty, empty, empty, empty, empty, empty, empty, empty, empty, [], df)

    w = df.copy()
    w["source"] = w["source"].map(normalize_source_label)
    w["media_country"] = w["source"].map(lambda s: MEDIA_COUNTRY_MAP.get(s, w.get("media_country", "Unknown")))
    w["article_id"] = w.apply(detect_unique_article_id, axis=1)
    w["is_duplicate"] = w["article_id"].duplicated(keep="first").astype(int)

    total_files = int(len(w))
    unique_articles = int(w["article_id"].nunique())
    duplicate_count = int(total_files - unique_articles)
    duplicate_rate = float((duplicate_count / max(total_files, 1)) * 100.0)

    summary = pd.DataFrame(
        [
            {"metric": "total_files", "value": total_files},
            {"metric": "unique_articles", "value": unique_articles},
            {"metric": "duplicate_count", "value": duplicate_count},
            {"metric": "duplicate_rate_pct", "value": round(duplicate_rate, 2)},
            {"metric": "missing_metadata_rows", "value": int(w[["source", "year", "title"]].isna().any(axis=1).sum())},
            {"metric": "empty_text_rows", "value": int(w["is_empty_text"].sum())},
            {"metric": "very_short_text_rows", "value": int(w["is_very_short"].sum())},
            {"metric": "possible_boilerplate_heavy_rows", "value": int(w["possible_boilerplate_heavy"].sum())},
        ]
    )

    source_dist = _count_distribution(w, "source", "source")
    media_dist = _count_distribution(w, "media_country", "media_country")
    ref_dist = _count_distribution(w, "ref_country", "ref_country")
    year_dist = _count_distribution(w, "year", "year")
    domain_dist = _count_distribution(w, "domain", "domain")

    source_year = _matrix(w, "source", "year")
    source_ref = _matrix(w, "source", "ref_country")
    media_ref = _matrix(w, "media_country", "ref_country")
    source_domain = _matrix(w, "source", "domain")
    year_ref = _matrix(w, "year", "ref_country")

    warnings: List[str] = []
    for _, row in source_dist.iterrows():
        src = str(row["source"])
        share = float(row["share_pct"])
        if share > 40.0:
            warnings.append(f"Источник {src} составляет {share:.1f}% корпуса. Возможен source bias.")
        if share < 1.0:
            warnings.append(f"Источник {src} составляет менее 1% корпуса. Количественные выводы по нему делать осторожно.")
        if "source" in w.columns and "year" in w.columns:
            years = w[w["source"] == src]["year"].dropna().astype(str).unique()
            if len(years) <= 1 and len(years) > 0:
                warnings.append(
                    f"Источник {src} представлен преимущественно одним годом ({years[0]}). Сравнение 2022–2026 требует нормализации."
                )

    if not ref_dist.empty:
        top = float(ref_dist["share_pct"].max())
        low = float(ref_dist["share_pct"].min())
        if top - low > 25.0:
            top_ref = str(ref_dist.iloc[0]["ref_country"])
            warnings.append(f"Референты распределены неравномерно; {top_ref} существенно доминирует.")

    sec_share = float(domain_dist[domain_dist["domain"] == "security"]["share_pct"].sum()) if not domain_dist.empty else 0.0
    eco_share = float(domain_dist[domain_dist["domain"] == "economy"]["share_pct"].sum()) if not domain_dist.empty else 0.0
    cul_share = float(domain_dist[domain_dist["domain"] == "culture"]["share_pct"].sum()) if not domain_dist.empty else 0.0
    if (sec_share + eco_share) > 70.0 and cul_share < 10.0:
        warnings.append("Корпус смещен в сторону security/economy; культурный образ представлен слабее.")

    agency_rows = int((w["agency_origin"].astype(str).str.len() > 0).sum())
    if agency_rows / max(len(w), 1) > 0.25:
        warnings.append("Значимая доля текстов имеет agency-origin. Учитывайте различие outlet и agency_origin.")

    return CorpusDiagnostics(
        summary=summary,
        source_distribution=source_dist,
        media_country_distribution=media_dist,
        ref_country_distribution=ref_dist,
        year_distribution=year_dist,
        domain_distribution=domain_dist,
        source_year_matrix=source_year,
        source_ref_matrix=source_ref,
        media_country_ref_matrix=media_ref,
        source_domain_matrix=source_domain,
        year_ref_matrix=year_ref,
        warnings=warnings,
        inventory=w,
    )


def generate_corpus_diagnostics_report(df: pd.DataFrame) -> str:
    diag = compute_corpus_diagnostics(df)
    s = diag.summary.set_index("metric")["value"].to_dict()
    lines = [
        "# Corpus Diagnostics 2.0",
        "",
        f"- Total files: {int(s.get('total_files', 0))}",
        f"- Unique articles/URLs: {int(s.get('unique_articles', 0))}",
        f"- Duplicates: {int(s.get('duplicate_count', 0))} ({float(s.get('duplicate_rate_pct', 0)):.2f}%)",
        f"- Empty text rows: {int(s.get('empty_text_rows', 0))}",
        f"- Very short text rows: {int(s.get('very_short_text_rows', 0))}",
        "",
        "## Warnings",
    ]
    if not diag.warnings:
        lines.append("- No major corpus warnings detected.")
    else:
        lines.extend([f"- {w}" for w in diag.warnings])
    return "\n".join(lines)


def export_corpus_diagnostics(df: pd.DataFrame, out_dir: Path) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    diag = compute_corpus_diagnostics(df)

    paths = {
        "source_distribution_csv": out_dir / "source_distribution.csv",
        "source_year_matrix_csv": out_dir / "source_year_matrix.csv",
        "source_ref_matrix_csv": out_dir / "source_ref_matrix.csv",
        "media_country_ref_matrix_csv": out_dir / "media_country_ref_matrix.csv",
        "report_md": out_dir / "corpus_diagnostics_report.md",
        "xlsx": out_dir / "corpus_diagnostics.xlsx",
    }

    diag.source_distribution.to_csv(paths["source_distribution_csv"], index=False, encoding="utf-8")
    diag.source_year_matrix.to_csv(paths["source_year_matrix_csv"], index=False, encoding="utf-8")
    diag.source_ref_matrix.to_csv(paths["source_ref_matrix_csv"], index=False, encoding="utf-8")
    diag.media_country_ref_matrix.to_csv(paths["media_country_ref_matrix_csv"], index=False, encoding="utf-8")
    paths["report_md"].write_text(generate_corpus_diagnostics_report(df), encoding="utf-8")

    with pd.ExcelWriter(paths["xlsx"], engine="openpyxl") as wr:
        diag.summary.to_excel(wr, sheet_name="summary", index=False)
        diag.source_distribution.to_excel(wr, sheet_name="source_distribution", index=False)
        diag.media_country_distribution.to_excel(wr, sheet_name="media_country_distribution", index=False)
        diag.ref_country_distribution.to_excel(wr, sheet_name="ref_country_distribution", index=False)
        diag.year_distribution.to_excel(wr, sheet_name="year_distribution", index=False)
        diag.domain_distribution.to_excel(wr, sheet_name="domain_distribution", index=False)
        diag.source_year_matrix.to_excel(wr, sheet_name="source_year_matrix", index=False)
        diag.source_ref_matrix.to_excel(wr, sheet_name="source_ref_matrix", index=False)
        diag.media_country_ref_matrix.to_excel(wr, sheet_name="media_country_ref_matrix", index=False)
        diag.source_domain_matrix.to_excel(wr, sheet_name="source_domain_matrix", index=False)
        diag.year_ref_matrix.to_excel(wr, sheet_name="year_ref_matrix", index=False)
        pd.DataFrame({"warning": diag.warnings}).to_excel(wr, sheet_name="warnings", index=False)
        diag.inventory.to_excel(wr, sheet_name="inventory", index=False)

    return paths

