# The database

## Diagram

```mermaid
erDiagram
    users ||--o{ beneficiaries : registers
    users ||--o{ campaigns : organises
    users |o--o{ campaigns : "is partner association of"
    beneficiaries ||--o{ campaigns : "is helped by"
    campaigns ||--o{ collections : "money in"
    campaigns ||--o{ expenses : "money out"
    campaigns ||--o{ history : "public log"
    expenses ||--o{ receipts : "is proven by"
    receipts ||--o| checks : "is read in"
```

| Table | One row is | Question it answers |
|---|---|---|
| `users` | a person or association with an account | Who is acting, and with which role? |
| `beneficiaries` | who the money is for | For whom? |
| `campaigns` | one public promise | What was promised, and by when? |
| `collections` | one amount declared as collected | How much came in? Did the association confirm it? |
| `expenses` | one amount declared as spent | Where did it go? |
| `receipts` | one receipt file and the verifier's decision | Is it proven? |
| `checks` | one job for the agent and what it read | Does the paper match the declaration? |
| `history` | one public event | What happened, and in which order? |

## Why these choices

**Why a relational database?** The data is made of links: a receipt proves an expense,
an expense belongs to a campaign, a campaign has a beneficiary. Foreign keys make the
database refuse a receipt without an expense. A document database would leave that
control to the Python code. We also add up money across rows, which is what SQL does well.

**Why PostgreSQL and SQLite?** PostgreSQL is used online: it handles several writers at
once and keeps the data when the host restarts the app. A free host erases local files,
so a SQLite file would be lost there. SQLite is used on a laptop because there is nothing
to install. SQLAlchemy lets the same code use both, and the tests were run on both.

**Why are amounts whole numbers?** One dinar is 1000 millimes, so 12.500 TND is stored as
`12500`. Decimal numbers in a computer are approximate (`0.1 + 0.2` gives
`0.30000000000000004`), and money must be exact.

**Why are totals and status not stored?** They can be computed from the rows. A stored
total could disagree with the rows after a bug. A stored status would need a program that
runs every night to turn it into "overdue". `campaign_query()` computes both each time.

**Why are `collections` and `expenses` two tables?** They look alike but follow different
rules. A collection is confirmed by the association. An expense has a vendor, a category
and receipts. One table would have many empty columns.

**Why are `receipts` and `checks` two tables?** Two different actors write them. The agent
writes only in `checks`, and the verifier's decision is only in `receipts`. That makes
"the agent never decides" visible in the design.

**Why can one expense have several receipts?** A rejected receipt stays, and a new one is
added. The API allows only one waiting or accepted receipt at a time.

**Why is nothing really deleted after publication?** A wrong line gets a `voided_at` date.
It no longer counts, but it stays visible, crossed out. Otherwise an organiser could
quietly remove a mistake, or a fraud.

**Why store the receipt files in the database?** Free hosting has no permanent disk. Files
are limited to 2 MB, and the file column is "deferred": it is loaded only when somebody
opens the file. With many real users, a file storage service would be better.

## How the history is protected

1. The API has no endpoint that changes the history.
2. A **trigger** in the database refuses `UPDATE` and `DELETE` on this table.
3. Each row contains the **hash** of the row before it. Changing an old row breaks the
   chain, and the campaign page then says so.

The limit: the owner of the database could remove the trigger and compute every hash
again. Protection against that needs a copy of the last hash kept by somebody else.

## Rules checked by the database itself

- `UNIQUE`: email, campaign code, one check per receipt, one sequence number per campaign.
- `CHECK`: goal above 0, collected 0 or more, spent above 0, dates in the right order,
  and every list of allowed values (role, state, channel...).
- `FOREIGN KEY`: every link in the diagram.
- Indexes on the columns used to search: foreign keys, state with deadline, receipt state,
  file hash and receipt number.

The API checks the same things first, to give a clear message. The database is the last
line of defence.

**Two requests at the same time.** With 1000 TND left, two expenses of 800 TND sent together
could each see enough money. The API locks the campaign row (`SELECT ... FOR UPDATE`), so
the second one waits, sees 200 TND left and is refused.

## Personal data

- `beneficiaries.public_label` is a neutral description. A person needs a
  `consent_reference`, and there is no field for an illness or a child's name.
- `consent_reference`, emails and original receipts never appear in a public answer.
- Passwords are stored as salted hashes, never as text.
- The hosted version must contain only fictional data.
