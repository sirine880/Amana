# Amana

**What happened to the money?** When a public figure shares a donation appeal, people
see the appeal but rarely see the result. Amana is a public register of such appeals:
the organiser promises a date, declares what was collected and spent, and sends
receipts. If proof has not arrived by that date, the page says so.

Amana never receives or holds donations. A status describes documents and dates, not
people. IT325 Web Services project. Online demo: https://amana-7e94.onrender.com

| Part | Folder | Built with |
|---|---|---|
| REST API | `backend/` | Python, Flask, flask-smorest, SQLAlchemy, JWT |
| Database | `backend/models.py` | PostgreSQL when hosted, SQLite on a laptop |
| Web pages | `frontend/` | HTML, CSS and JavaScript, no framework |
| Pictures | `frontend/img/` | Open Peeps characters (CC0) and drawings made for Amana, see [credits](frontend/img/CREDITS.md) |
| MCP server | `mcp_server/` | 5 tools that call the API |
| Background agent | `agent/` | An MCP client that reads new receipts |
| Tests | `tests/`, `tests_ux/`, `postman/` | pytest, Playwright, Postman |

## Run it on your computer

You need Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Open `.env` and fill in `JWT_SECRET_KEY`, `AGENT_CLIENT_SECRET` and `DEMO_PASSWORD`. Then:

```bash
flask amana prepare                # creates the tables and the fictional demo data
flask run                          # http://127.0.0.1:5000
```

In a second terminal (activate `.venv` there too), start the agent:

```bash
python -m agent.worker             # Ctrl+C stops it
```

Demo accounts, all with your `DEMO_PASSWORD`: `lina@example.com` and
`karim@example.com` (influencers), `association@example.com`, `verifier@example.com`,
`newcomer@example.com` (an influencer who is not approved yet).

To start again from nothing, stop the server and delete `instance/amana.db`.

## Read next

- [docs/database.md](docs/database.md): the tables and the reason for each choice
- [docs/endpoints.md](docs/endpoints.md): what each endpoint does and how to call it
- [docs/agent.md](docs/agent.md): the MCP server, the agent and their limits
- [docs/hosting.md](docs/hosting.md): putting it online for free
- [docs/understand.md](docs/understand.md): the code explained, and questions to prepare
- [docs/demo.md](docs/demo.md): what to show in the recording
- [docs/results/](docs/results/): real test results and screenshots

On a running server, `/developers` explains the API in plain words with questions to try, and
`/docs` is the full interactive reference.

## Test it

```bash
pytest                             # API, database rules, MCP server and agent
playwright install chromium        # once, downloads a browser
pytest tests_ux                    # the whole story in a real browser
```

`TEST_DATABASE_URL=postgresql://... pytest` runs the first set on PostgreSQL. **It empties
that database**, so give it one made for tests.

This project was built with the help of Claude (Anthropic). The prompt log lists the
prompts that were used.
