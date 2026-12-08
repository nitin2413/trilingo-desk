# TriLingo Desk 1.0.0

A local helpdesk for English, Hindi and Bangla, including Roman script. Customers read responses on a private web page. The app does not deliver email.

## Install and start

Use a 64-bit computer with Python 3.13, pip, venv, an internet connection for the first install and a modern browser. On Debian or Ubuntu install the matching python3-venv package if needed. Unzip to a writable folder. Open a terminal in the folder containing run.py and run one command.

**macOS or Linux**

```sh
python3 run.py
```

**Windows PowerShell**

```powershell
py -3.13 run.py
```

Wait for “Application startup complete”, then open [the customer portal](http://127.0.0.1:8000). Keep the terminal running. The launcher creates .desk-env, installs wheels and starts a single loopback server. It trains small models in memory on each start. No API key or separate database is required.

Open **instance/first-login.txt** locally. Each line contains a username and a randomly generated password. Choose **Agent sign in**. Use **admin** for all features or **agent** for ticket work. Move credentials to a password manager and remove this plaintext file. In Settings choose a username and set a new password to rotate it. Saving an account ends its sessions. Keep at least one working administrator login.

The first launch inserts 600 examples, including 540 resolved, 20 pending and 40 open or in progress. Switch from **Active** to **All statuses** to see everything. Historical sample replies and times are synthetic. For a clean working database, stop the server and start with a new folder using `DESK_DATA=live DESK_SEED=0 python3 run.py`. In PowerShell set `$env:DESK_DATA="live"` and `$env:DESK_SEED="0"` before starting. Keep the same data path on every restart. Credentials are in that folder. Seeding only happens when initializing a database.

## Take a ticket from intake to resolution

1. Submit a name, email, subject and message. Save the displayed ticket number **and private link**. The number alone cannot retrieve a conversation. Anyone with the link can read and reply. A lost link cannot be recovered from the stored hash.
2. In a separate tab sign in and refresh the inbox. Search by number, subject, customer or email. Counts show active tickets. Sort by SLA or priority and select a subject. A reported hacked account or ransomware incident should show Critical and Security, even with a high confidence threshold.
3. Set an owner, status and queue and click **Save changes**. Correct the language, script, category or urgency here too. Corrections do not automatically move tickets or retrain models. Change the queue explicitly. The history preserves the old and new values.
4. Choose **Internal note** for team-only discussion. Switch back to **Public reply**, click **Suggest reply**, check the wording and edit before sending. Drafts are temporary. Save or copy work before navigating. A conflicting change from another agent blocks a stale save.
5. Reload the private link to see the reply. Only the first public agent message stops the clock. Mark the case Resolved or Closed. A customer follow-up reopens the same ticket and retains its original first-response record. A fresh incident signal in a follow-up escalates the case to Critical and Security. The system records that move separately from staff corrections.
6. For JSON intake choose **Import JSON**, select example.json or paste one object, then import. Required strings are "from" (email), "subject" (1–160 characters), and "body" (1–4,000 characters). "name" is optional. Save the private link before opening the ticket. Each import creates one new record.

## Administration

**Settings** lets an administrator add queues, change SLA minutes, edit ordered rules and create or disable accounts. Save a queue before assigning it in rules. Use the up arrow to increase precedence. An asterisk matches any value. An active security signal overrides all rules. Otherwise any score below the threshold (default 60) goes to Triage. The first enabled match wins, with Triage as the final fallback. Rules apply to new arrivals. Existing deadlines never move later on reroute or reprioritization. Defaults are 15 minutes for Critical, 60 for High, 240 for Medium and 1,440 for Low. Deadlines use elapsed time including weekends. Dates display in browser time.

**Reports** counts current labels across the entire database. Routing accuracy is a proxy, calculated as 1 minus distinct tickets ever rerouted divided by total tickets. Returning to the original queue still counts as a correction. Unreviewed tickets and operational transfers can bias it. Mean response time and the SLA fraction include answered tickets only. Use a separate unseeded database for real measurements.

## Reply models and privacy

When no API key is set, the local retrieval model uses character TF-IDF similarity to match a training example in the selected category and chooses a prewritten response in the customer's writing style. It is deliberately constrained and can be repetitive. It is not a generative LLM. The agent must verify relevance, particularly on follow-ups and mixed-language messages.

Generated drafts are configured for Groq with `openai/gpt-oss-120b`, temperature 0.2 and a 3,000-token completion limit in settings.toml. Set `MODEL_API_KEY` to your Groq key in the server environment before starting. Leave the variable unset for offline use. Click **Suggest reply** to generate a draft. The label identifies API output and local fallback. To use a compatible server that accepts anonymous requests, change endpoint and model and clear api_key_env. In a container, localhost refers to the container.

Only use a trusted endpoint approved for customer data. The service sends the subject and public conversation text on request, excludes internal notes and attempts to mask emails, long digit strings and common credential patterns. Redaction is incomplete. Treat all output as untrusted. No model can change a ticket or send a message.

## Operations and troubleshooting

- [Health](http://127.0.0.1:8000/health) checks SQLite access and reports the draft mode. The terminal shows HTTP status and startup failures. Tokens travel in URL fragments and JSON bodies. Do not share browser history, logs containing secrets or the instance folder.
- The default address is local to this computer. For network use, deploy behind a trusted HTTPS reverse proxy, validate hostnames, configure trusted forwarded headers and rate limits at the edge, and protect database files and backups. The launcher ignores forwarded headers. Proxy traffic may share one IP quota. SQLite is intended for one small installation. There is no mail service, background notification or automatic refresh.
- Public submission allows 10 requests per client IP per ten minutes. Login and follow-ups allow 20 each. Wait ten minutes after a 429. Sessions expire after 12 hours. A 409 means another user changed the case. Copy your message, refresh and review before retrying.
- If installation fails, verify the Python version, pip access to PyPI, disk space and venv support. Use Python 3.13 with binary wheels available for your OS. If port 8000 is busy, stop the other listener or use `.desk-env/bin/python -m uvicorn app.main:app --port 8100 --no-proxy-headers` after installation. On Windows use .desk-env\\Scripts\\python.exe instead. Keep the same origin for saved private links.
- Stop with Ctrl+C. Back up the entire instance directory while stopped. Restore it in the same location before starting again. To uninstall, stop the app and remove the extracted folder after copying any data you need. An external DESK_DATA folder must be managed separately. Deleting the only database destroys tickets and access.
- Optional Docker Compose path with Docker running is `docker compose up --build`. Read credentials with `docker compose exec desk cat instance/first-login.txt`. Stop with `docker compose down`. The named volume persists. Only after backup, `docker compose down -v` removes that volume.

## Check the release

From the extracted folder run `.desk-env/bin/python -m pytest -q` and `.desk-env/bin/python evaluate.py`. On Windows substitute .desk-env\\Scripts\\python.exe. Tests use temporary data. Run `python3 data/generate.py` to reproduce data/tickets.json. See review.html for 20 draft pairs awaiting human language review.

### Accuracy

Each style combines 20 translated issue subjects with six context messages. Each category has 24 examples per style. The five styles share a 420/90/90 training, validation and test partition by issue type. No test subject appears in the training set. The classifiers combine Unicode, character n-grams, logistic regression and hand-written overrides. Scores are confidence signals, not calibrated probabilities. Rules were developed with knowledge of the synthetic examples. The test is a regression check on three held-out issues per style, not an independent estimate of real-world accuracy. Full-set figures include training rows. Expect weaker results on new vocabulary, negation and short messages. Review Triage frequently.

Split | Style | N | Language | Category | Urgency
---|---|---:|---:|---:|---:
all | Bangla | 120 | 100.0% | 95.0% | 95.0%
all | Banglish | 120 | 100.0% | 95.0% | 85.0%
all | English | 120 | 100.0% | 100.0% | 96.7%
all | Hindi | 120 | 100.0% | 94.2% | 95.0%
all | Hinglish | 120 | 100.0% | 95.0% | 93.3%
test | Bangla | 18 | 100.0% | 66.7% | 66.7%
test | Banglish | 18 | 100.0% | 100.0% | 66.7%
test | English | 18 | 100.0% | 100.0% | 77.8%
test | Hindi | 18 | 100.0% | 66.7% | 66.7%
test | Hinglish | 18 | 100.0% | 100.0% | 66.7%
