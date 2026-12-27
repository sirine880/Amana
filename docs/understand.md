# Understand the code

## From the class example to Amana

| In class | In Amana | Why |
|---|---|---|
| `app = Flask(__name__)` | `create_app()` in `backend/__init__.py` | Tests can create a separate app |
| `@app.get("/report/<id>")` | `@blp.get("/campaigns/<code>")` | A Blueprint groups routes and writes the documentation |
| `students = {}` | tables in `backend/models.py` | A dictionary is lost when the server stops |
| `if "title" not in data: abort(400)` | classes in `backend/schemas.py` | The rules are declared once and also appear in `/docs` |
| `abort(404, message=...)` | the same function | |
| `uuid.uuid4().hex` | a number, plus a short public `code` for campaigns | A short code fits a story or a QR code |

## What happens when an expense is declared

`POST /api/v1/campaigns/{code}/expenses` runs `declare_expense()` in `backend/routes/money.py`:

1. `@login_required` reads the token. No token: **401**. Wrong role: **403**.
2. `@blp.arguments(ExpenseSchema)` checks the JSON. Bad data: **422** with the field names.
3. `get_member_campaign` finds the campaign and locks its row. Not a member: **403**.
4. `refuse_overspending` compares with the money collected. Too much: **409**.
5. The expense and its history line are saved together by one `commit()`. If one fails,
   neither is saved.
6. `@blp.response(201, ExpenseSchema)` chooses the fields to show.

## Where to find things

- `backend/routes/beneficiaries.py`: the simplest complete CRUD. **Start here.**
- `backend/services.py`: the rules (login, totals, status, history, comparison).
- `frontend/js/api.js`: every call from the pages to the API.
- `frontend/js/home.js`: the four steps, the receipt game and the register on the home page.
- `frontend/js/campaign.js`: the coins (each one is 1/50 of the money), the calendar file and the story picture.

## Questions to prepare

**Why REST and not SOAP?** The web pages and the agent exchange small JSON messages. SOAP adds
an XML envelope and a formal contract that we do not need.

**Where is each REST principle?** *Addressable resources*: `/campaigns/SCHAAL24`. *Uniform
interface*: GET, POST, PUT, DELETE. *Representations*: JSON, SVG for the QR code, PDF for a
receipt. *Stateless*: the server keeps no session, the token comes with each request.
Hypermedia is the principle we do not apply: the client must know the addresses.

**Why is publishing a PUT?** It creates one thing, the publication of this campaign. Sending it
twice gives the same result, so it is idempotent. Declaring an expense twice creates two
expenses, so that is a POST.

**Authentication or authorisation?** 401 means "I do not know who you are". 403 means "I know
who you are, and you may not do this".

**What is in the token?** A JWT with the user's number, the role and an end date, signed with
HMAC SHA-256. Anyone can read it, but nobody can change it without the secret key. The access
token lives 15 minutes, the refresh token 7 days.

**Why the OAuth 2.0 password grant?** The page and the API belong to the same application, and it
is easy to show. The newer OAuth recommendations avoid it. For other companies' applications
we would use the authorization code grant.

**Is this OpenID Connect?** No. We send no ID token; `GET /users/me` tells who is logged in. "Log
in with Google" would be the way to add it.

**What if the organiser lies?** Amana proves that a document was sent, matches the declaration
and was accepted by a person. It cannot prove that a receipt is authentic. If one is found
to be false later, the verifier can reject it and the history shows both decisions.

**What if the organiser declares less than was collected?** The partner association can confirm
only what it received. Without a partner the page says "Organiser's statement only".

**What if someone never registers?** Then Amana knows nothing. It is voluntary, and the search page
says that a missing appeal proves nothing.

## Known limits

- Nothing slows down repeated password guesses. A public launch would need that.
- There is no "forgotten password", because the app sends no email.
- A stolen refresh token works for up to 7 days: logging out only erases it from the browser.
- The table structure has no migration tool. Changing a table means creating the database again.
- One verifier decides alone. A real service would need two for large amounts.
