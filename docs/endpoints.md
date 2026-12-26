# The endpoints

Every address starts with `/api/v1`. The interactive version, with every field, is at `/docs`.

## How to call them

**1. Get a token.** Send form fields:

```bash
curl -X POST http://127.0.0.1:5000/api/v1/oauth/token \
  -d grant_type=password -d username=lina@example.com -d password=YOUR_DEMO_PASSWORD
```

**2. Send it with each private request.** Requests with a body use JSON:

```bash
curl -X POST http://127.0.0.1:5000/api/v1/beneficiaries \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"kind": "school", "public_label": "A primary school"}'
```

**3. After 15 minutes**, get a new access token with `grant_type=refresh_token` and
`refresh_token=...`.

A receipt is sent as a file: `curl -H "Authorization: Bearer ..." -F file=@receipt.pdf
http://127.0.0.1:5000/api/v1/expenses/1/receipts`.

Amounts are whole numbers of millimes (250 TND is `250000`) and dates look like `2026-12-25`.

## Answers

| Code | Meaning |
|---|---|
| 200, 201, 204 | Done; created; done with nothing to show |
| 400 | The login was refused, or the request is not valid JSON |
| 401 | No token, or it has expired |
| 403 | You are logged in, but may not do this |
| 404 | It does not exist, or it is somebody's private draft |
| 409 | The request is correct but conflicts with the present state, such as spending more than was collected |
| 413, 415 | The file is too large, or is not a PDF, PNG or JPEG |
| 422 | A field is missing or wrong; `errors` names it |

Errors look like `{"code": 409, "status": "Conflict", "message": "Publish the campaign first."}`.
Only `/oauth/token` differs: OAuth 2.0 defines its own format, with `error` and `error_description`.

## Accounts

Create an account and get a token.

| Request | Who | What it does |
|---|---|---|
| `POST /users` | everyone | Create an influencer or association account. The account can prepare drafts at once. A verifier must approve it before it can publish a campaign or confirm money |
| `GET /users` | verifier | List accounts |
| `POST /oauth/token` | everyone | Get an access token. Send form fields, not JSON. `password`: a person logs in with `username` (the email) and `password`. `refresh_token`: get a new access token without typing the password again. `client_credentials`: a program, such as the checking agent, logs in as itself |
| `GET /users/me` | influencer, association, verifier | Show my account |
| `PUT /users/{user_id}/approval` | verifier | Approve an account after checking who is behind it |
| `DELETE /users/{user_id}/approval` | verifier | Withdraw an approval |
| `GET /associations` | everyone | List approved associations |

## Beneficiaries

Who the money is for (private to the organiser).

| Request | Who | What it does |
|---|---|---|
| `POST /beneficiaries` | influencer | Create a beneficiary |
| `GET /beneficiaries` | influencer | List my beneficiaries |
| `GET /beneficiaries/{beneficiary_id}` | influencer | Show one of my beneficiaries |
| `PUT /beneficiaries/{beneficiary_id}` | influencer | Replace a beneficiary, while no published campaign names it |
| `DELETE /beneficiaries/{beneficiary_id}` | influencer | Delete a beneficiary that no campaign uses |

## Campaigns

Register an appeal and follow it.

| Request | Who | What it does |
|---|---|---|
| `POST /campaigns` | influencer | Create a campaign, as a private draft |
| `GET /campaigns` | everyone | Search the public register |
| `GET /campaigns/{code}` | everyone | Show a campaign with its totals and status |
| `PUT /campaigns/{code}` | influencer | Replace a campaign. A draft can change freely. After publication the goal, beneficiary, partner, dates and donation channel are locked, and other changes appear in the history |
| `DELETE /campaigns/{code}` | influencer | Delete a draft |
| `PUT /campaigns/{code}/publication` | influencer | Publish a draft. It cannot be hidden again |
| `PUT /campaigns/{code}/cancellation` | influencer | Cancel a published campaign. Money already collected still has to be accounted for: spent, refunded or passed to another cause |
| `GET /campaigns/{code}/history` | everyone | Show every public event of a campaign, and whether the log is intact |
| `GET /campaigns/{code}/qr` | everyone | Get the QR code to put in a story or bio |
| `GET /stats` | everyone | Totals over the whole public register |

## Money

Declare money collected and money spent.

| Request | Who | What it does |
|---|---|---|
| `GET /campaigns/{code}/collections` | everyone | List the money declared as collected, cancelled lines included |
| `POST /campaigns/{code}/collections` | influencer | Declare money collected (zero is allowed: nothing came in) |
| `PUT /collections/{collection_id}/confirmation` | association | Confirm that the association received this money |
| `DELETE /collections/{collection_id}` | influencer | Cancel a wrong line. It stays visible, crossed out |
| `GET /campaigns/{code}/expenses` | everyone | List the money declared as spent, with the state of each receipt |
| `POST /campaigns/{code}/expenses` | influencer, association | Declare an expense |
| `GET /expenses/{expense_id}` | everyone | Show one expense |
| `PUT /expenses/{expense_id}` | influencer, association | Correct an expense whose receipt is not pending or accepted. The history keeps the old values |
| `DELETE /expenses/{expense_id}` | influencer, association | Cancel a wrong expense. It stays visible, crossed out |

## Receipts

Prove an expense.

| Request | Who | What it does |
|---|---|---|
| `POST /expenses/{expense_id}/receipts` | influencer, association | Attach a receipt to an expense. The original stays private. The agent's check is queued at the same time |
| `GET /receipts` | verifier | List receipts to review, oldest first |
| `GET /receipts/{receipt_id}` | members, verifier, agent | Show a receipt with its check |
| `GET /receipts/{receipt_id}/file` | members, verifier, agent | Download the original receipt |
| `GET /receipts/{receipt_id}/public-file` | everyone | Download the public copy. It becomes public once a verifier has accepted the receipt |
| `PUT /receipts/{receipt_id}/review` | verifier | Accept or reject a receipt. The agent can never do this. An accepted receipt can still be rejected later, for example when it turns out to be false. The history shows both decisions |
| `PUT /receipts/{receipt_id}/reply` | influencer, association | Answer a flag or a rejection. The answer is public |

## Checks

Used by the checking agent, through the MCP server.

| Request | Who | What it does |
|---|---|---|
| `GET /checks` | agent, verifier | List receipts waiting for the agent, oldest first |
| `PUT /checks/{check_id}/reading` | agent | Send what was read on the receipt. The API compares the reading with the declared expense and stores the flags. The agent does not choose the flags and cannot accept a receipt |

