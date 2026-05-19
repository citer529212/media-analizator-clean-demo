# Deployment Notes

Generated at: 2026-05-20 01:45:01

## Entrypoint
- `app.py` (thin launcher runs `corpus_analyzer_webapp.app` via `runpy.run_module(..., run_name="__main__")`) 
- `main()` in `corpus_analyzer_webapp.app` is not required.

## Included
- corpus_analyzer_webapp/*.py
- core/*.py
- ui/*.py
- root runtime allowlist: corpus_analysis_strict_method.py, media_analyzer_referent.py
- requirements.txt
- referent_dicts

## Excluded
- .venv/
- __pycache__/
- .git/
- runs/
- qa_logs/
- archive*/
- old_versions/
- *.zip
- secrets.toml
- .DS_Store

## Run locally
```bash
streamlit run app.py
```

## Streamlit Cloud configuration
- Main file path: `app.py`
- Python version: project default
- Ensure `requirements.txt` is present
- Add secrets only in Streamlit Cloud secrets manager (do not commit `secrets.toml`)
