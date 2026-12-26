# What to show in the recording

Before recording: delete `instance/amana.db`, run `flask amana prepare` and `flask run`, and
keep a second terminal ready for the agent. Open two browser windows, one of them private, to
stay logged in as two people.

| Time | Show | Say |
|---|---|---|
| 0:00 | Home page | The problem: we see the appeal, rarely the result. |
| 0:30 | "Furniture after a house fire" | Solid is proven, striped is spent without proof, empty is unexplained. The status gives a date and judges nobody. |
| 1:15 | Log in as `lina@example.com`, open "Equipment for a children's ward" | What an organiser declares, and the receipts. |
| 1:45 | Terminal: `python -m agent.worker --once` | The agent uses MCP tools. The lines show each API call. |
| 2:15 | Log in as `verifier@example.com` | The agent found 3700 TND on the paper against 4200 declared. A person decides. |
| 2:45 | Reject with a reason, then open the public page | The decision and its reason are now in the history. |
| 3:15 | `/docs`: authorize, then `PUT /receipts/{id}/review` as `lina@example.com` | 403: logged in, but not allowed. |
| 4:00 | Postman: run the collection | Every request has a check. |
| 4:30 | `docs/database.md`, then `pytest` in the terminal | Eight tables, and why. The tests pass. |
