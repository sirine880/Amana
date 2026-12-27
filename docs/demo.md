# What to show in the recording

Before recording: delete `instance/amana.db`, run `flask amana prepare` and `flask run`, and
keep a second terminal ready for the agent. Open two browser windows, one of them private, to
stay logged in as two people.

| Time | Show | Say |
|---|---|---|
| 0:00 | Home page, first screen | The problem: we see the appeal, rarely the result. |
| 0:20 | "Follow 100 dinars", press through the four steps, then "What if the proof never comes?" | Promise, collected, spent, proven. Gold is proven, striped is spent without proof, empty is unexplained. |
| 0:55 | "Would you accept this receipt?", play one round | This is the comparison the agent makes. |
| 1:15 | "Furniture after a house fire", press "Spent, not proven yet" | The status gives a date and judges nobody. |
| 1:45 | Log in as Lina, open "Equipment for a children's ward" | What an organiser declares, and the next step the page proposes. |
| 2:10 | Terminal: `python -m agent.worker --once` | The agent uses MCP tools. The lines show each API call. |
| 2:40 | Log in as Mourad (the verifier) | The agent found 3700 TND on the paper against 4200 declared. A person decides. |
| 3:10 | Do not accept, with a reason, then open the public page | The decision and its reason are now in the history. |
| 3:35 | "For developers", press two questions | The same data for other programs. |
| 3:55 | `/docs`: authorize, then `PUT /receipts/{id}/review` as `lina@example.com` | 403: logged in, but not allowed. |
| 4:25 | Postman: run the collection | Every request has a check. |
| 4:50 | `docs/database.md`, then `pytest` in the terminal | Eight tables, and why. The tests pass. |
