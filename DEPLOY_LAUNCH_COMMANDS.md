# Deploy Launch Commands

## Local clean install
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Git initialization
```bash
git init
git add .
git commit -m "Initial clean deploy release"
git branch -M main
git remote add origin <NEW_REPO_URL>
git push -u origin main
```

## Streamlit Cloud settings
- repository: new clean repo
- branch: main
- main file path: app.py
- python version: default or supported
- secrets: do not upload secrets.toml to repo
