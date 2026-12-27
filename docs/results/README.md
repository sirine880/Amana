# Test results, 25 and 27 December 2026

These files are the unedited output of the tools, apart from shortened folder names.

| What | Result | File |
|---|---|---|
| API, database rules, MCP server and agent, on SQLite (27 December) | 67 of 67 passed | `pytest-sqlite.txt` |
| The same tests on PostgreSQL 16 (25 December) | 67 of 67 passed | `pytest-postgresql.txt` |
| The new website in Chromium, desktop and phone width (27 December) | 10 of 10 passed | `ux-tests.txt` |
| Postman collection on PostgreSQL (25 December) | 47 requests, 61 checks, 0 failed | `postman-run.txt` |

One more check was made by hand on PostgreSQL. With 740 TND left, 12 requests to spend
500 TND were sent at the same moment: 1 was accepted and 11 were refused with 409.

The new design of 27 December changed no endpoint and no table. The backend gained one page route
(`/developers`).

Not tested: a real language model reading receipts, other browsers,
many users at once, and the site with real people. The UX tests check that the pages
work; they are not opinions from users.
