@echo off
rem The Latent Risk Auditor web app on this computer. It opens http://127.0.0.1:8050 in the browser.
rem To have plain-English what-ifs read by a language model, set GROQ_API_KEY before running this.
rem Add --public to leave out data whose licence forbids passing it on (inD), for a hosted copy.
cd /d "%~dp0"
python -E -P -X utf8 webapp\server.py %*
pause
