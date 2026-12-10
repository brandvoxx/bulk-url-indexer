# Bulk URL Indexer

Streamlit app for submitting and checking URLs via the Google Indexing API in bulk.

## Features

- Paste URLs or upload a CSV
- Submit URLs for indexing or check their status
- Live results table
- Download results as CSV
- Quota-aware (200 requests/day default)

## Setup

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Google Setup (one-time)

1. Create a project in [Google Cloud Console](https://console.cloud.google.com)
2. Enable the Indexing API
3. Create a service account and download the JSON key
4. Add the service account email as an **Owner** in Google Search Console

## Keep your key safe

- The app reads the service account JSON from the upload box only. It does not save the file.
- Never commit the key file. The `.gitignore` in this repo blocks common key file names, `.env` and Streamlit secrets.
- If a key is ever pushed to a public repo, delete it in Google Cloud Console and create a new one.

## Troubleshooting

- `FORBIDDEN -- check GSC ownership`: the service account is not an Owner of that property in Google Search Console. Add its `client_email` as an Owner and run again.
- `QUOTA_EXCEEDED`: you used up the daily Indexing API quota. Wait until the next day or request a higher quota from the link in the sidebar.
- `Auth failed`: the uploaded file is not a valid service account key, or the Indexing API is not enabled in that Google Cloud project.
- No URLs detected from a CSV: use a single column with the header `url` and one URL per row.

## Deploy on Streamlit Community Cloud

1. Fork this repo
2. Go to [share.streamlit.io](https://share.streamlit.io)
3. Connect the repo, set `app.py` as entry point
