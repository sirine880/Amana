# Put Amana online for free

These steps use [Render](https://render.com/docs/free). Checked on 25 December 2026.

1. **Put the code on GitHub.** Create a repository and push this folder. `.env` is ignored by
   git: never upload it.
2. **Create the site.** In Render choose *New*, then *Blueprint*, and select the repository.
   Render reads `render.yaml` and creates the web service and the PostgreSQL database.
3. **Choose a demo password** when Render asks for `DEMO_PASSWORD`. Give it only to your
   professor: it also opens the demo verifier account.
4. Open the address Render gives you. `/docs` shows the API documentation.
5. **Connect the agent.** Copy `AGENT_CLIENT_SECRET` from the service's *Environment* page into
   your own `.env`, set `AMANA_API_URL` to the site's address, and run
   `python -m agent.worker` on your computer.

## Limits of the free plan

- The site sleeps after 15 minutes without visitors and takes about one minute to wake up.
  **Open it a few minutes before the presentation.**
- The free database is deleted some time after 30 days. Create it close to the deadline.
- Render's page lists no free background worker, so the agent runs on your computer.

## A real domain name

The [GitHub Student Pack](https://education.github.com/pack) includes a free first year of
a `.me` domain (Namecheap) or a `.tech` domain. In Render, open the service, then *Settings*
and *Custom Domains*, and follow the DNS instructions. Then add the environment variable
`PUBLIC_URL` (for example `https://your-domain.me`) so the QR codes use that address.

The demo is online at https://amana-7e94.onrender.com, created with these steps. Each change to the
repository starts a new deployment.
