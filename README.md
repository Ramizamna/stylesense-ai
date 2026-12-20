# ✦ StyleSense AI

A personal AI fashion stylist built with **Streamlit** and the **Groq API**: skin-tone/undertone estimate, color palettes, outfit generator, style quiz, color explorer and a chat stylist.

## Project structure
```
stylesense-ai/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── .streamlit/config.toml
├── assets/styles.css
└── modules/
    ├── groq_client.py        # Groq client, JSON parsing, error handling
    ├── image_analysis.py     # upload validation + vision analysis
    ├── color_recommendations.py
    ├── outfit_generator.py
    └── fashion_chatbot.py
```

## 1. Get a free Groq API key
1. Go to https://console.groq.com and sign up (free).
2. Open **API Keys** → **Create API Key**, copy it (it is shown once).

## 2. Configure the key
**Locally:** copy `.env.example` to `.env` and set `GROQ_API_KEY=...`.
**Alternative:** create `.streamlit/secrets.toml` containing `GROQ_API_KEY = "your_key"`.
Both files are git-ignored. Never commit your key.

**Models:** defaults are `qwen/qwen3.8-27b` (vision) and `openai/gpt-oss-20b` (text). Free-tier model availability changes, so check https://console.groq.com/docs/models and override with `GROQ_VISION_MODEL` / `GROQ_TEXT_MODEL` in `.env` if needed. The chosen vision model must support images.

## 3. Install and run (Windows + VS Code)
```powershell
cd stylesense-ai
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then edit .env
streamlit run app.py
```
If PowerShell blocks activation: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`. In VS Code choose the `.venv` interpreter (Ctrl+Shift+P → *Python: Select Interpreter*). The app opens at http://localhost:8501.

## 4. Troubleshooting
| Problem | Fix |
|---|---|
| "No Groq API key found" | Create `.env` next to `app.py` (not `.env.example`), restart Streamlit. |
| "Groq rejected the API key" | Regenerate the key, remove stray spaces/quotes. |
| "Model is not available" / bad request on photos | Set `GROQ_VISION_MODEL` to a current vision-capable model from the Groq docs. |
| Rate limit message | Free tier limits apply; wait a minute. |
| `streamlit` not recognized | Activate the venv, or run `python -m streamlit run app.py`. |
| `width="stretch"` errors | Upgrade: `pip install -U streamlit` (needs 1.50+). |
| Styling missing | Run from the project folder so `assets/styles.css` is found. |
Without a key the app still works in offline sample mode (clearly labeled).

## 5. Deploy on Streamlit Community Cloud
1. Push the project to a GitHub repo (confirm `.env` and `secrets.toml` are NOT included).
2. Go to https://share.streamlit.io → **New app**, pick the repo, branch and `app.py`.
3. Open **Advanced settings → Secrets** and add `GROQ_API_KEY = "your_key"` (plus optional model overrides).
4. Deploy.

## Privacy
Photos are validated, processed in memory, sent to Groq for analysis and never written to disk. API keys are never logged. Results are estimates; no ethnicity or other sensitive attribute is inferred.
