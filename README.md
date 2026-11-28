# AI Course Outcome Generator

A local Streamlit application that extracts syllabus metadata, segments three units, creates a temporary session-specific retrieval index, generates five syllabus-grounded Course Outcomes using Google Gemini, validates them, and exports DOCX/XLSX/PDF reports.

## 1. Requirements

- Windows 10/11
- Python 3.10 or newer (Python 3.11 recommended)
- Google AI Studio API key: https://aistudio.google.com/apikey

## 2. Setup

1. Extract the ZIP file.
2. Open the project folder.
3. Copy `.env.example` and rename the copy to `.env`.
4. Add your Gemini API key to `.env`:
   `GEMINI_API_KEY=your_actual_key`
5. Double-click `run_windows.bat`, or run these commands in PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

The app normally opens at http://localhost:8501.

## 3. User workflow

1. Upload one PDF or DOCX syllabus.
2. The app extracts text and asks Gemini to identify metadata.
3. Verify/edit programme, subject, course code, semester and other available fields.
4. Verify/edit the three unit titles and content.
5. Confirm and generate five COs.
6. Review BT levels, CO–Unit mapping and automated validation.
7. Download Word, Excel and PDF reports.

Programme dropdown:
- MBA SHR
- MBA DSAI
- MBA BA
- MBA LSCM
- MBA AI for Business
- MBA Healthcare
- MBA Fintech
- MBA
- BFSI
- Other / enter manually

## 4. Privacy and session isolation

- The app does not maintain a shared vector database.
- Each generation uses an in-memory index created from the current verified syllabus.
- The index is discarded after generation.
- "Start a new session" clears application session state and generates a new session ID.
- The app does not intentionally save uploaded documents or embeddings to disk.

Important: this is a development prototype, not yet a production security certification. Streamlit session state and server memory are not a substitute for a formally tested multi-tenant isolation and retention design. For cloud deployment, add authentication, request limits, server-side session TTL cleanup, encrypted transport, secrets management, logging controls, and security testing. Avoid uploading confidential or personally identifiable data until the deployment has been reviewed.

## 5. Limitations to test

- Scanned/image-only PDFs need OCR before upload; this prototype extracts selectable PDF text.
- Unit heading detection is heuristic. If it cannot confidently detect three units, the app presents blank unit sections for manual correction rather than guessing.
- The academic validation layer uses deterministic checks and text similarity. Semantic duplication and syllabus relevance still require human review.
- A repeated BT level is flagged for review rather than automatically rejected, because academic suitability takes precedence over artificial variety.
- Each unit must have at least one CO mapped to BT3 or BT4. If the generated output fails this, revise the COs or syllabus mapping and regenerate.

## 6. Before production deployment

- Add robust OCR for scanned PDFs.
- Add a user-controlled regenerate/edit workflow.
- Add independent semantic similarity validation.
- Add adversarial tests proving that one session cannot retrieve another session's content.
- Add automatic server-side cleanup on expiry and disconnect.
- Add authentication and rate limiting.
- Pin and audit dependency versions.
- Review Gemini API data handling and institutional privacy requirements.
- Run load, functional and security tests.


## 7. Deploy as a web app (Streamlit Community Cloud)

This project is a browser-based web app. To publish it:

1. Create a GitHub repository and upload the project files. Do not upload `.env` or a real `.streamlit/secrets.toml`.
2. Sign in at https://share.streamlit.io using GitHub.
3. Choose **Create app**, select your repository and branch, and set `app.py` as the entrypoint.
4. In Advanced settings / App settings, add these secrets:

```toml
GEMINI_API_KEY = "your_new_rotated_key"
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
```

5. Deploy. Streamlit will provide a public `*.streamlit.app` URL.

Official deployment guide: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app

The app now reads Gemini credentials from environment variables for local development and from Streamlit secrets when hosted.

## 8. Security note

A Gemini API key was previously pasted into a chat. Treat that key as compromised: revoke it in Google AI Studio and create a replacement. Add the replacement only to local `.env` or the private Streamlit app secrets panel. Never place it in source code, a GitHub repository, browser JavaScript, or a public issue.

## 9. Deployment boundary

This package is deployment-ready, but it is not itself hosted yet. A live URL requires a GitHub repository connected to Streamlit Community Cloud and a valid rotated Gemini key configured in the hosting secrets panel.
