# Test results, 25 December 2026

These files are the unedited output of the tools, apart from shortened folder names.

| What | Result | File |
|---|---|---|
| API, database rules, MCP server and agent, on SQLite | 67 of 67 passed | `pytest-sqlite.txt` |
| The same tests on PostgreSQL 16 | 67 of 67 passed | `pytest-postgresql.txt` |
| The website in Chromium, desktop and phone width | 4 of 4 passed | `ux-tests.txt` |
| Postman collection on PostgreSQL | 47 requests, 61 checks, 0 failed | `postman-run.txt` |

One more check was made by hand on PostgreSQL. With 740 TND left, 12 requests to spend
500 TND were sent at the same moment: 1 was accepted and 11 were refused with 409.

Not tested: a deployment on Render, a real language model reading receipts, other browsers,
many users at once, and the site with real people. The UX tests check that the pages
work; they are not opinions from users.
