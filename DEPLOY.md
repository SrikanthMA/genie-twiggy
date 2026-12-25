# Deploying Genie

This puts Genie on the internet at an https address, with a real AI model and voice ordering, on Render's free plan.
The commands are for Windows PowerShell; on a Mac or Linux they are the same apart from activating the virtual environment.

You need a GitHub account and a Render account (sign in to Render with GitHub). It takes about 30 minutes, most of it waiting
for the first build.

## 1. Get the keys

- **Groq**, for Genie's AI model and for voice: create a free key at <https://console.groq.com/keys>. The same key goes in
  `LLM_API_KEY` and `STT_API_KEY`. (Gemini also works, but its free tier allows only about 20 requests a day.)

Keep the keys to yourself. Don't paste them into chats, issues or code. They go only in your `.env` file and in Render's settings.

## 2. Check it on your computer first

In the project folder, open `.env` (copy `.env.example` if it isn't there) and set:

```
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=your-groq-key
STT_BASE_URL=https://api.groq.com/openai/v1
STT_API_KEY=your-groq-key
```

Then, in the project folder:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e .\backend                    # picks up anything new since you last installed
python scripts\preflight.py --evals
```

This checks the AI model, starts a temporary Genie, sets every guardrail trap through the MCP server, and runs the 40 eval
intents with your model, writing the numbers into the README. It takes about ten minutes and ends with
"Everything passed. Ready to submit." or a list of what to fix and how. Then start Genie (`cd backend` then
`uvicorn app.main:app --port 8000`), open <http://localhost:8000/genie> and try Talk.

## 3. Put the code on GitHub

Create an empty **public** repository at <https://github.com/new>, for example `genie-twiggy`, without a README. Then, in the
project folder:

```powershell
git init
git add .
git status                                 # .env and genie.db must NOT be in the list
git commit -m "Genie for Twiggy"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/genie-twiggy.git
git push -u origin main
```

`.gitignore` already keeps `.env`, the database, `node_modules` and the build folders out. If `git status` shows `.env`, stop
and check `.gitignore` before committing.

## 4. Create the service on Render

1. In the Render dashboard choose **New**, then **Blueprint**, and pick the `genie-twiggy` repository.
2. Render reads `render.yaml` and shows a web service called `genie` and a database called `genie-db`.
3. Fill in `LLM_API_KEY` and `STT_API_KEY` (both your Groq key). Choose **Apply**.
4. The first build takes 5 to 10 minutes. When the service shows **Live**, open its address, something like
   `https://genie-xxxx.onrender.com`.

## 5. Check the live site

Open `https://YOUR-ADDRESS/api/health`. It should show `"ok": true`, `"llm": true` and, with a Groq key,
`"voice_transcription": true`.

Get a test token the way the judges will:

```powershell
Invoke-RestMethod -Method Post -Uri https://YOUR-ADDRESS/api/eval/token -ContentType "application/json" -Body '{"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru"}'
```

Then check the live site the way the judges' assistant will see it:

```powershell
python scripts\preflight.py --base-url https://YOUR-ADDRESS
```

It waits for a sleeping service to wake, checks https, the AI model, the token endpoint, the eight MCP tools, the fifteen
guardrail traps and one real request, and ends with "Everything passed. Ready to submit." or what to fix.

Then open the site on your phone, log in as a guest, go to Ask Genie and order by voice with Talk.

## 6. Before you submit

- Free services sleep after 15 minutes without visitors and take about a minute to wake. Open the site a few minutes before a
  demo, and mention in the submission that the first request may be slow.
- Render's free database expires 30 days after it is created. For longer, create a free Postgres database at
  <https://neon.tech>, put its connection string in Render as `DATABASE_URL`, and delete `genie-db`.
- Have these ready for the submission form: the site address, the repository link, the MCP address
  (`https://YOUR-ADDRESS/mcp`) and the token endpoint (`https://YOUR-ADDRESS/api/eval/token`).
- After judging, set `EVAL_TOKENS_ENABLED` to `false` in Render's Environment settings.

## If something goes wrong

| What you see | What to do |
|---|---|
| The build fails at `npm ci` | Make sure `frontend/package-lock.json` was pushed |
| `/api/health` shows `"llm": false` | `LLM_API_KEY` is empty in Render: Environment, add it, save |
| Replies say "answered by built-in" | The model call failed. Open Logs in Render and look for "LLM unavailable" |
| No microphone button | The browser has no speech recognition and `STT_API_KEY` is empty. Add the Groq key, or use Chrome |
| "Allow the microphone" | Allow it in the browser's address bar. The site must be opened over https |
| Login doesn't stick | `COOKIE_SECURE` must be `true` and the address must be https |
