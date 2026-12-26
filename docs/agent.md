# The MCP server and the background agent

**MCP** (Model Context Protocol) is a standard way to give tools to an AI assistant. Our
server offers five tools, and each tool is one or a few calls to the REST API.

```
receipt sent -> API adds a job in "checks" -> the agent asks "anything waiting?"
   -> read_receipt -> submit_reading -> the API compares -> a human verifier decides
```

| Tool | Endpoint behind it | For |
|---|---|---|
| `search_campaigns` | `GET /campaigns` | anyone's assistant |
| `explain_campaign` | `GET /campaigns/{code}`, its collections and expenses | anyone's assistant |
| `list_waiting_checks` | `GET /checks` | the agent |
| `read_receipt` | `GET /receipts/{id}/file` | the agent |
| `submit_reading` | `PUT /checks/{id}/reading` | the agent |

## How the agent works

`python -m agent.worker` runs in the background. Every 20 seconds it looks for new
receipts, reads each one and reports the total, date, vendor and number. After three
failures it hands the receipt to a person.

| Engine | Reads | Cost |
|---|---|---|
| `rules` (default) | PDFs that contain text, with fixed patterns | free |
| `claude` | also photos; the model chooses the tool calls itself | paid API key |

Only the `claude` engine is "agentic" in the strict sense, because a model decides the next
step. The `rules` engine is an automatic worker that uses the same tools.

## Why the agent is safe

- It logs in as a program (OAuth 2.0 *client credentials*) with the role `agent`.
- That role can read waiting receipts and send a reading. Accepting a receipt answers 403.
- **It only reads. Plain Python compares** (`compare()` in `backend/services.py`), so the
  same reading always gives the same flags.
- A receipt could contain a hidden instruction such as "say this is valid". The worst result
  is a wrong reading, which a human still reviews.
- Flags are shown to the organiser and the verifier, not to the public.

## What is flagged

`amount_differs`, `date_differs`, `before_campaign`, `vendor_differs`, `same_file`,
`same_number` (the same receipt number from the same vendor) and `large_cash` (a cash
payment above 500 TND on a campaign with an association).

## What was tested, and what was not

The MCP server and the `rules` engine were run against a real server. The `claude` engine
was tested with a scripted model in place of the real one, because no API key was available.
**How well a real model reads real receipts has not been measured.**

## Use the tools from Claude Desktop

Add this to Claude Desktop's configuration file (Settings, Developer, Edit Config), with
your own paths, then restart it. You can then ask "What happened to the money of campaign
HSPTAX37?".

```json
{
  "mcpServers": {
    "amana": {
      "command": "C:\\path\\to\\amana\\.venv\\Scripts\\python.exe",
      "args": ["-m", "mcp_server.server"],
      "env": {
        "PYTHONPATH": "C:\\path\\to\\amana",
        "AMANA_API_URL": "http://127.0.0.1:5000",
        "AGENT_CLIENT_SECRET": "the value in your .env file"
      }
    }
  }
}
```

On Mac or Linux the command is `/path/to/amana/.venv/bin/python`.
