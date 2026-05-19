from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd


GENERAL_BOILERPLATE_PATTERNS: List[Tuple[str, str, float]] = [
    ("subscribe", r"\bsubscribe\b", 0.95),
    ("advertisement", r"\badvertisements?\b|\biklan\b", 0.95),
    ("read_more", r"\bread more\b|\bbaca juga\b|\bread also\b", 0.85),
    ("related_articles", r"\brelated articles?\b|\bartikel berkaitan\b", 0.85),
    ("follow_us", r"\bfollow us\b|\bikuti kami\b", 0.85),
    ("share_article", r"\bshare this article\b|\bkongsi artikel ini\b", 0.85),
    ("copyright", r"\bcopyright\b|©", 0.9),
    ("all_rights_reserved", r"\ball rights reserved\b", 0.9),
    ("login", r"\blog ?in\b|\blogin\b", 0.85),
    ("signup", r"\bsign up\b", 0.85),
    ("newsletter", r"\bnewsletter\b", 0.85),
    ("terms_of_use", r"\bterms of use\b", 0.85),
    ("privacy_policy", r"\bprivacy policy\b", 0.85),
    ("cookie", r"\bcookie\b|\baccept cookies\b", 0.8),
    ("recommended", r"\brecommended\b|\byou may also like\b|\bmost read\b", 0.8),
    ("subscribers_only", r"\bfor subscribers only\b", 0.9),
]

SOURCE_PATTERNS: Dict[str, List[Tuple[str, str, float]]] = {
    "the star": [
        ("thestar_subscriber", r"\balready a subscriber\?\b", 0.98),
        ("thestar_offer", r"\bget\s*20%\s*off\b", 0.98),
        ("thestar_digital_access", r"\bthe star digital access\b", 0.98),
        ("thestar_plan", r"\bmonthly plan\b|\bannual plan\b", 0.95),
        ("thestar_unlimited", r"\bunlimited access\b|\bad-free\b|\bpremium\b", 0.95),
        ("thestar_manage_subscription", r"\bmanage your subscription\b", 0.98),
    ],
    "antara": [
        ("antara_editor", r"^\s*editor\s*:\s*", 0.8),
        ("antara_copyright", r"copyright\s*©\s*antara", 0.98),
        ("antara_pewarta", r"^\s*pewarta\s*:\s*", 0.8),
        ("antara_translator", r"^\s*translator\s*:\s*", 0.8),
        ("antara_reporter", r"^\s*reporter\s*:\s*", 0.8),
    ],
    "tempo": [
        ("tempo_pilihan_editor", r"\bpilihan editor\b", 0.95),
        ("tempo_baca_juga", r"\bbaca juga\b", 0.9),
        ("tempo_newsletter", r"\bnewsletter\b", 0.85),
    ],
    "kompas indonesia": [
        ("kompas_baca_juga", r"\bbaca juga\b", 0.9),
        ("kompas_simak", r"\bsimak berita lainnya\b", 0.95),
        ("kompas_editor", r"^\s*editor\s*:\s*", 0.8),
        ("kompas_penulis", r"^\s*penulis\s*:\s*", 0.8),
        ("kompas_tayang", r"\bartikel ini telah tayang\b", 0.98),
    ],
    "astro awani": [
        ("awani_ikuti", r"\bikuti kami\b", 0.95),
        ("awani_berita_terkini", r"\bdapatkan berita terkini\b", 0.95),
        ("awani_brand", r"\bastro awani\b", 0.7),
        ("awani_layari", r"\blayari\b", 0.85),
        ("awani_kongsi", r"\bkongsi artikel ini\b", 0.95),
        ("awani_berkaitan", r"\bartikel berkaitan\b", 0.95),
    ],
    "the edge malaysia": [
        ("edge_subscribe_unlock", r"\bsubscribe to unlock\b", 0.98),
        ("edge_more_info", r"\bfor more information\b", 0.85),
        ("edge_telegram", r"\bjoin our telegram channel\b", 0.98),
        ("edge_brand", r"\bthe edge malaysia\b|\bedgeprop\b", 0.75),
    ],
}

DATELINE_RE = re.compile(
    r"^\s*(?:WASHINGTON|BEIJING|MOSCOW|JAKARTA|KUALA LUMPUR|NEW YORK|LONDON)\s*,\s*[A-Za-z]{3,12}\.?\s+\d{1,2}\b",
    flags=re.IGNORECASE,
)


def normalize_whitespace(text: str) -> str:
    t = str(text or "")
    t = t.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    t = re.sub(r"[ \f\v]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = re.sub(r" +\n", "\n", t)
    t = re.sub(r"\n +", "\n", t)
    return t.strip()


def remove_html_artifacts(text: str) -> str:
    t = str(text or "")
    t = html.unescape(t)
    t = re.sub(r"<script[^>]*>.*?</script>", " ", t, flags=re.IGNORECASE | re.DOTALL)
    t = re.sub(r"<style[^>]*>.*?</style>", " ", t, flags=re.IGNORECASE | re.DOTALL)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"&#\d+;", " ", t)
    t = re.sub(r"&[a-zA-Z]{2,10};", " ", t)
    t = re.sub(r"utm_[a-z_]+=([^\s&]+)", " ", t, flags=re.IGNORECASE)
    return normalize_whitespace(t)


def remove_duplicate_paragraphs(text: str) -> dict:
    raw = normalize_whitespace(text)
    if not raw:
        return {
            "text": "",
            "removed_duplicate_paragraphs_count": 0,
            "removed_duplicate_paragraphs_examples": [],
        }
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", raw) if p.strip()]
    seen = set()
    kept: List[str] = []
    removed_examples: List[str] = []
    removed = 0
    for p in paragraphs:
        key = p
        if key in seen:
            removed += 1
            if len(removed_examples) < 5:
                removed_examples.append(p[:180])
            continue
        seen.add(key)
        kept.append(p)
    return {
        "text": "\n\n".join(kept),
        "removed_duplicate_paragraphs_count": removed,
        "removed_duplicate_paragraphs_examples": removed_examples,
    }


def _norm_source(source: Optional[str]) -> str:
    s = str(source or "").strip().casefold()
    if not s:
        return ""
    if "star" in s:
        return "the star"
    if "antara" in s:
        return "antara"
    if "tempo" in s:
        return "tempo"
    if "kompas" in s:
        return "kompas indonesia"
    if "astro" in s or "awani" in s:
        return "astro awani"
    if "edge" in s:
        return "the edge malaysia"
    return s


def detect_boilerplate_fragments(text: str, source: str = None) -> List[dict]:
    body = str(text or "")
    if not body:
        return []
    src = _norm_source(source)
    patterns = list(GENERAL_BOILERPLATE_PATTERNS)
    patterns.extend(SOURCE_PATTERNS.get(src, []))

    out: List[dict] = []
    for name, pattern, conf in patterns:
        rx = re.compile(pattern, flags=re.IGNORECASE | re.MULTILINE)
        for m in rx.finditer(body):
            out.append(
                {
                    "pattern_name": name,
                    "matched_text": m.group(0)[:220],
                    "start": int(m.start()),
                    "end": int(m.end()),
                    "source_specific": bool(name.startswith(src.split(" ")[0]) if src else False),
                    "confidence": float(conf),
                }
            )
    out.sort(key=lambda x: (x["start"], x["end"]))
    return out


def remove_boilerplate(text: str, source: str = None, aggressive: bool = False) -> dict:
    raw = str(text or "")
    if not raw.strip():
        return {
            "text_clean": "",
            "removed_fragments": [],
            "removed_chars": 0,
            "removed_ratio": 0.0,
            "warnings": ["empty_text"],
        }

    lines = raw.splitlines()
    removed_fragments: List[dict] = []
    kept_lines: List[str] = []
    src = _norm_source(source)
    patterns = list(GENERAL_BOILERPLATE_PATTERNS)
    patterns.extend(SOURCE_PATTERNS.get(src, []))
    compiled = [(name, re.compile(pattern, flags=re.IGNORECASE), conf) for name, pattern, conf in patterns]
    strict_shortline_remove = {
        "subscribe",
        "advertisement",
        "read_more",
        "related_articles",
        "follow_us",
        "share_article",
        "login",
        "signup",
        "newsletter",
        "terms_of_use",
        "privacy_policy",
        "cookie",
        "recommended",
        "subscribers_only",
    }

    for i, ln in enumerate(lines):
        line = ln.strip()
        if not line:
            kept_lines.append("")
            continue
        # Preserve dateline explicitly.
        if DATELINE_RE.search(line):
            kept_lines.append(ln)
            continue

        matched = None
        for name, rx, conf in compiled:
            if rx.search(line):
                matched = (name, conf)
                break

        if matched:
            # In safe mode keep short lines that might contain meaningful lead text.
            if (
                not aggressive
                and len(line) < 35
                and matched[1] < 0.9
                and matched[0] not in strict_shortline_remove
            ):
                kept_lines.append(ln)
                continue
            removed_fragments.append(
                {
                    "line_index": i,
                    "pattern_name": matched[0],
                    "matched_text": line[:220],
                    "confidence": float(matched[1]),
                }
            )
            continue

        kept_lines.append(ln)

    cleaned = normalize_whitespace("\n".join(kept_lines))
    removed_chars = max(len(raw) - len(cleaned), 0)
    removed_ratio = (removed_chars / max(len(raw), 1)) if raw else 0.0
    warnings: List[str] = []
    if removed_ratio > 0.30:
        warnings.append("large_boilerplate_removal_ratio")
    if removed_ratio > 0.50:
        warnings.append("severe_boilerplate_removal_ratio")
    if len(cleaned) < 150 and len(raw) >= 400:
        warnings.append("too_short_after_boilerplate_removal")
    return {
        "text_clean": cleaned,
        "removed_fragments": removed_fragments,
        "removed_chars": int(removed_chars),
        "removed_ratio": float(round(removed_ratio, 6)),
        "warnings": warnings,
    }


def clean_text_for_analysis(text: str, source: str = None, title: str = None, aggressive: bool = False) -> dict:
    raw_text = str(text or "")
    if not raw_text.strip():
        return {
            "text_raw": raw_text,
            "text_clean": "",
            "raw_length": 0,
            "cleaned_length": 0,
            "removed_chars": 0,
            "removed_ratio": 0.0,
            "removed_duplicate_paragraphs_count": 0,
            "removed_elements": "",
            "cleaning_warnings": "empty_text",
            "cleaning_status": "empty_text",
        }

    step1 = remove_html_artifacts(raw_text)
    step2 = normalize_whitespace(step1)
    dup = remove_duplicate_paragraphs(step2)
    step3 = dup["text"]
    boiler = remove_boilerplate(step3, source=source, aggressive=aggressive)
    step4 = normalize_whitespace(boiler["text_clean"])

    raw_len = len(raw_text)
    clean_len = len(step4)
    removed_chars_total = max(raw_len - clean_len, 0)
    removed_ratio_total = removed_chars_total / max(raw_len, 1)

    removed_elements = sorted({f.get("pattern_name", "") for f in boiler["removed_fragments"] if f.get("pattern_name")})
    warnings: List[str] = []
    warnings.extend(list(boiler["warnings"]))
    if dup["removed_duplicate_paragraphs_count"] > 0:
        warnings.append(f"removed_duplicate_paragraphs={dup['removed_duplicate_paragraphs_count']}")
    if clean_len < 80:
        warnings.append("text_too_short_after_cleaning")
    if removed_ratio_total > 0.5:
        warnings.append("excessive_removal")

    if clean_len == 0:
        status = "empty_text"
    elif removed_ratio_total > 0.5:
        status = "excessive_removal"
    elif clean_len < 80:
        status = "too_short_after_cleaning"
    elif warnings:
        status = "clean_with_warnings"
    else:
        status = "clean_ok"

    return {
        "text_raw": raw_text,
        "text_clean": step4,
        "raw_length": int(raw_len),
        "cleaned_length": int(clean_len),
        "removed_chars": int(removed_chars_total),
        "removed_ratio": float(round(removed_ratio_total, 6)),
        "removed_duplicate_paragraphs_count": int(dup["removed_duplicate_paragraphs_count"]),
        "removed_elements": ",".join(removed_elements),
        "cleaning_warnings": "; ".join(warnings),
        "cleaning_status": status,
        "removed_duplicate_paragraphs_examples": dup["removed_duplicate_paragraphs_examples"],
        "removed_fragments_json": json.dumps(boiler["removed_fragments"], ensure_ascii=False),
    }


def _pick_col(df: pd.DataFrame, names: List[str]) -> Optional[str]:
    lower = {str(c).casefold(): c for c in df.columns}
    for n in names:
        got = lower.get(str(n).casefold())
        if got is not None:
            return got
    return None


def add_clean_text_columns(df: pd.DataFrame, overwrite_text_clean: bool = False, aggressive: bool = False) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame()
    if df.empty:
        out = df.copy()
        for c in [
            "text_raw",
            "text_clean",
            "text_clean_stage6",
            "raw_length",
            "cleaned_length",
            "cleaning_removed_chars",
            "cleaning_removed_ratio",
            "removed_duplicate_paragraphs_count",
            "removed_elements",
            "cleaning_warnings",
            "cleaning_status",
            "cleaning_log",
        ]:
            if c not in out.columns:
                out[c] = pd.Series(dtype="object")
        return out

    out = df.copy()
    text_col = _pick_col(out, ["text_raw", "raw_text", "text", "article_text", "content", "body", "context_text"])
    source_col = _pick_col(out, ["source", "outlet", "source_name", "outlet_name"])
    title_col = _pick_col(out, ["title"])
    if text_col is None:
        out["text"] = ""
        text_col = "text"

    rows = []
    for _, r in out.iterrows():
        rows.append(
            clean_text_for_analysis(
                text=str(r.get(text_col, "")),
                source=str(r.get(source_col, "")) if source_col else "",
                title=str(r.get(title_col, "")) if title_col else "",
                aggressive=aggressive,
            )
        )
    cdf = pd.DataFrame(rows)

    out["text_raw"] = cdf["text_raw"].values
    out["text_clean_stage6"] = cdf["text_clean"].values
    out["raw_length"] = cdf["raw_length"].values
    out["cleaned_length"] = cdf["cleaned_length"].values
    out["cleaning_removed_chars"] = cdf["removed_chars"].values
    out["cleaning_removed_ratio"] = cdf["removed_ratio"].values
    out["removed_duplicate_paragraphs_count"] = cdf["removed_duplicate_paragraphs_count"].values
    out["removed_elements"] = cdf["removed_elements"].values
    out["cleaning_warnings"] = cdf["cleaning_warnings"].values
    out["cleaning_status"] = cdf["cleaning_status"].values
    out["cleaning_log"] = cdf["removed_fragments_json"].values

    if overwrite_text_clean:
        out["text_clean"] = out["text_clean_stage6"]
    elif "text_clean" not in out.columns:
        out["text_clean"] = out["text_clean_stage6"]
    return out


def compute_cleaning_diagnostics(df: pd.DataFrame) -> dict:
    w = df.copy() if isinstance(df, pd.DataFrame) else pd.DataFrame()
    if w.empty:
        return {
            "total_docs": 0,
            "clean_ok_count": 0,
            "clean_with_warnings_count": 0,
            "empty_text_count": 0,
            "too_short_after_cleaning_count": 0,
            "excessive_removal_count": 0,
            "average_removed_ratio": 0.0,
            "median_removed_ratio": 0.0,
            "removed_ratio_by_source": pd.DataFrame(),
            "cleaning_status_distribution": pd.DataFrame(),
            "top_removed_elements": pd.DataFrame(),
            "warnings": ["empty dataframe"],
        }

    status_col = "cleaning_status" if "cleaning_status" in w.columns else None
    ratio_col = "cleaning_removed_ratio" if "cleaning_removed_ratio" in w.columns else None
    source_col = _pick_col(w, ["source", "outlet", "source_name", "outlet_name"])
    if ratio_col is None:
        w["cleaning_removed_ratio"] = 0.0
        ratio_col = "cleaning_removed_ratio"
    if status_col is None:
        w["cleaning_status"] = "unknown"
        status_col = "cleaning_status"

    status_dist = (
        w[status_col].fillna("unknown").astype(str).value_counts().rename_axis("cleaning_status").reset_index(name="count")
    )
    status_dist["share_pct"] = (status_dist["count"] / max(len(w), 1) * 100.0).round(2)

    ratio_num = pd.to_numeric(w[ratio_col], errors="coerce").fillna(0.0)
    if source_col:
        ratio_by_source = (
            w.assign(_rr=ratio_num)
            .groupby(source_col, dropna=False)["_rr"]
            .mean()
            .mul(100)
            .round(2)
            .rename("avg_removed_ratio_pct")
            .reset_index()
            .sort_values("avg_removed_ratio_pct", ascending=False)
        )
    else:
        ratio_by_source = pd.DataFrame(columns=["source", "avg_removed_ratio_pct"])

    removed_counts = {}
    if "removed_elements" in w.columns:
        for val in w["removed_elements"].fillna("").astype(str):
            for tok in [x.strip() for x in val.split(",") if x.strip()]:
                removed_counts[tok] = removed_counts.get(tok, 0) + 1
    top_removed = (
        pd.DataFrame([{"removed_element": k, "count": v} for k, v in sorted(removed_counts.items(), key=lambda kv: kv[1], reverse=True)])
        if removed_counts
        else pd.DataFrame(columns=["removed_element", "count"])
    )

    warnings: List[str] = []
    total = len(w)
    empty_count = int((w[status_col] == "empty_text").sum())
    short_count = int((w[status_col] == "too_short_after_cleaning").sum())
    excessive_count = int((w[status_col] == "excessive_removal").sum())
    if empty_count > 0 and (empty_count / max(total, 1)) > 0.1:
        warnings.append("many empty texts after cleaning")
    if short_count > 0 and (short_count / max(total, 1)) > 0.15:
        warnings.append("many too-short texts after cleaning")
    if float(ratio_num.mean()) > 0.3:
        warnings.append("high average removal ratio")
    if source_col and not ratio_by_source.empty:
        for _, rr in ratio_by_source.iterrows():
            if float(rr["avg_removed_ratio_pct"]) > 35:
                warnings.append(f"high average removal ratio for source {rr[source_col]}")
    if source_col:
        src_list = set(w[source_col].fillna("").astype(str).str.casefold().tolist())
        if "the star" in src_list:
            warnings.append("The Star may include subscription boilerplate.")
        if any("astro" in s or "awani" in s for s in src_list):
            warnings.append("Astro Awani may include sharing/navigation boilerplate.")
        if "antara" in src_list or "tempo" in src_list or any("kompas" in s for s in src_list):
            warnings.append("ANTARA/Tempo/Kompas may include repeated read-also/editor blocks.")
    if "text_clean_stage6" not in w.columns and "text_clean" not in w.columns:
        warnings.append("text_clean missing for many rows")

    return {
        "total_docs": int(total),
        "clean_ok_count": int((w[status_col] == "clean_ok").sum()),
        "clean_with_warnings_count": int((w[status_col] == "clean_with_warnings").sum()),
        "empty_text_count": empty_count,
        "too_short_after_cleaning_count": short_count,
        "excessive_removal_count": excessive_count,
        "average_removed_ratio": float(round(float(ratio_num.mean()), 6)),
        "median_removed_ratio": float(round(float(ratio_num.median()), 6)),
        "removed_ratio_by_source": ratio_by_source,
        "cleaning_status_distribution": status_dist,
        "top_removed_elements": top_removed,
        "warnings": warnings,
    }


def generate_cleaning_report(diagnostics: dict) -> str:
    lines = [
        "# Cleaning Report",
        "",
        f"- total_docs: {int(diagnostics.get('total_docs', 0))}",
        f"- clean_ok: {int(diagnostics.get('clean_ok_count', 0))}",
        f"- clean_with_warnings: {int(diagnostics.get('clean_with_warnings_count', 0))}",
        f"- empty_text: {int(diagnostics.get('empty_text_count', 0))}",
        f"- too_short_after_cleaning: {int(diagnostics.get('too_short_after_cleaning_count', 0))}",
        f"- excessive_removal: {int(diagnostics.get('excessive_removal_count', 0))}",
        f"- average_removed_ratio: {float(diagnostics.get('average_removed_ratio', 0.0)):.4f}",
        "",
        "## Methodological note",
        "Очистка текста направлена на удаление служебных, навигационных, подписных и рекламных блоков, "
        "которые не являются частью дискурсивного содержания медиатекста. Это необходимо для корректного расчета "
        "плотностных индексов IDI, EMI и MTI, поскольку данные показатели нормируются на количество содержательных слов N_content. "
        "При этом очистка не должна удалять заголовок, lead, основной текст, значимые цитаты, dateline и агентские подписи, "
        "если они используются для диагностики agency_origin или technical mentions.",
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


def export_cleaning_outputs(df: pd.DataFrame, diagnostics: dict, output_dir: Path) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "corpus_cleaned_csv": output_dir / "corpus_cleaned.csv",
        "corpus_cleaned_xlsx": output_dir / "corpus_cleaned.xlsx",
        "cleaning_diag_xlsx": output_dir / "cleaning_diagnostics.xlsx",
        "cleaning_report_md": output_dir / "cleaning_report.md",
        "cleaning_log_csv": output_dir / "cleaning_log.csv",
        "removed_examples_csv": output_dir / "removed_boilerplate_examples.csv",
        "problem_cases_csv": output_dir / "problematic_cleaning_cases.csv",
    }

    w = _sanitize_for_excel(df.copy())
    w.to_csv(paths["corpus_cleaned_csv"], index=False, encoding="utf-8")
    w.to_excel(paths["corpus_cleaned_xlsx"], index=False)

    log_cols = [c for c in ["title", "source", "raw_length", "cleaned_length", "cleaning_removed_ratio", "cleaning_status", "cleaning_warnings", "cleaning_log"] if c in w.columns]
    w[log_cols].to_csv(paths["cleaning_log_csv"], index=False, encoding="utf-8") if log_cols else pd.DataFrame().to_csv(paths["cleaning_log_csv"], index=False, encoding="utf-8")

    # Flatten removed examples from JSON log.
    rem_rows: List[dict] = []
    if "cleaning_log" in w.columns:
        for i, r in w.iterrows():
            src = str(r.get("source", ""))
            title = str(r.get("title", ""))
            raw_log = str(r.get("cleaning_log", "") or "")
            if not raw_log:
                continue
            try:
                items = json.loads(raw_log)
            except Exception:
                items = []
            if isinstance(items, list):
                for it in items[:20]:
                    if isinstance(it, dict):
                        rem_rows.append(
                            {
                                "row_index": i,
                                "source": src,
                                "title": title[:200],
                                "pattern_name": str(it.get("pattern_name", "")),
                                "matched_text": str(it.get("matched_text", ""))[:300],
                                "confidence": it.get("confidence", ""),
                            }
                        )
    pd.DataFrame(rem_rows).to_csv(paths["removed_examples_csv"], index=False, encoding="utf-8")

    problem = w[w.get("cleaning_status", "").isin(["empty_text", "too_short_after_cleaning", "excessive_removal", "clean_with_warnings"])].copy()
    problem.to_csv(paths["problem_cases_csv"], index=False, encoding="utf-8")

    paths["cleaning_report_md"].write_text(generate_cleaning_report(diagnostics), encoding="utf-8")

    with pd.ExcelWriter(paths["cleaning_diag_xlsx"], engine="openpyxl") as wr:
        _sanitize_for_excel(diagnostics.get("cleaning_status_distribution", pd.DataFrame())).to_excel(
            wr, sheet_name="status_distribution", index=False
        )
        _sanitize_for_excel(diagnostics.get("removed_ratio_by_source", pd.DataFrame())).to_excel(
            wr, sheet_name="removed_ratio_by_source", index=False
        )
        _sanitize_for_excel(diagnostics.get("top_removed_elements", pd.DataFrame())).to_excel(
            wr, sheet_name="top_removed_elements", index=False
        )
        pd.DataFrame(
            [
                ["total_docs", diagnostics.get("total_docs", 0)],
                ["clean_ok_count", diagnostics.get("clean_ok_count", 0)],
                ["clean_with_warnings_count", diagnostics.get("clean_with_warnings_count", 0)],
                ["empty_text_count", diagnostics.get("empty_text_count", 0)],
                ["too_short_after_cleaning_count", diagnostics.get("too_short_after_cleaning_count", 0)],
                ["excessive_removal_count", diagnostics.get("excessive_removal_count", 0)],
                ["average_removed_ratio", diagnostics.get("average_removed_ratio", 0.0)],
                ["median_removed_ratio", diagnostics.get("median_removed_ratio", 0.0)],
            ],
            columns=["metric", "value"],
        ).to_excel(wr, sheet_name="summary", index=False)
        pd.DataFrame({"warning": diagnostics.get("warnings", [])}).to_excel(wr, sheet_name="warnings", index=False)

    return paths
