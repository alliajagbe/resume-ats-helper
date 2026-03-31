# Resume ATS Rewrite UI

A local Streamlit app that accepts a baseline `DOCX` or `PDF` resume, estimates ATS readiness, and recommends section-by-section rewrites without changing the file directly.

## Features

- `Generic ATS` mode for broad resume optimization
- `Job-specific ATS` mode using a pasted job description
- Section parsing for `Summary`, `Education`, `Skills Profile`, `Experience`, `Projects`, and `Notable Mentions`
- Estimated section score deltas and rewrite explanations
- Hosted open-source model support with a grounded local fallback when no API key is configured

## Run

```bash
streamlit run app.py
```

## Optional Hosted Model Setup

Create a local `.env` file in the project root:

```env
ATS_MODEL_API_KEY="your-provider-key"
ATS_MODEL_API_URL="https://openrouter.ai/api/v1/chat/completions"
ATS_MODEL_NAME="openai/gpt-oss-120b:free"
```

Then start the app normally:

```bash
streamlit run app.py
```

The app automatically loads variables from `.env` on startup. Shell environment variables still work too and take precedence.

If `ATS_MODEL_API_KEY` is not set, the app still works and generates grounded heuristic rewrite suggestions locally.

## Tests

```bash
pytest
```
