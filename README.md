# Vetri: an AI agent for a neighbourhood grocery store

[![Tests](https://github.com/SivaRamSV/vetri-grocery-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/SivaRamSV/vetri-grocery-agent/actions/workflows/ci.yml)

In Tamil Nadu we call it an *Annachi Kadai*: the small grocery store on your street. Customers send orders on WhatsApp, the way they talk:

> "Anna, vazhakkamaa vaangradhu anuppunga. Aana indha thadava paal rendu packet."
> (Send my usual, but two milk packets this time.)

Vetri works out what they mean, looks up past orders and stock, makes the bill and puts it in the packing queue. When something needs a decision, it asks the owner instead of guessing.

▶️ [Watch the episode (in Tamil)](https://www.youtube.com/watch?v=BA3jpSmBvJg)

![The shop counter during a rush](docs/shop-counter.png)

## Tech stack

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=fff)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=fff)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=fff)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=fff)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=fff)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=fff)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=fff)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=fff)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=fff)

| Layer | Built with | Why |
|---|---|---|
| Agent | Python, Gemini on Vertex AI | A small loop of its own, with no agent framework, so every step is easy to follow |
| API | FastAPI, Pydantic | Checks every input and writes its own API docs |
| Screens | React, TypeScript, esbuild | One app for all five screens |
| Database | PostgreSQL, SQLite | One for production, one for a laptop with no setup |
| Queue | PostgreSQL | One less service to run |
| Live updates | Server-sent events | Screens refresh by themselves |
| Shipping | Docker, GitHub Actions | Tests and an image build on every push |
| Tests | pytest, Ruff | On SQLite and PostgreSQL |

## Run it

**On a Mac:** double-click `start-demo.command`.

**Anywhere** (Python 3.10 or newer):

```bash
pip install -e .
vetri serve --open
```

Without any AI account, the sample messages work: click **Send a Sunday rush**. For live AI, sign in to Google Cloud first. Your project needs Vertex AI turned on, and Google charges it for the calls.

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=your-project
```

**With Docker**, as it would run in production (PostgreSQL, a web server and three workers):

```bash
cp .env.example .env     # then fill it in
docker compose up --build --scale worker=3
```

## System architecture

```mermaid
flowchart TB
    screens["<b>Screens</b> (one React app)<br/>customer chat · counter · packing · delivery · owner"]

    subgraph web["Web servers (FastAPI)"]
        api["<b>REST API</b><br/>login, checks, limits"]
        live["<b>Live updates</b><br/>server-sent events"]
    end

    subgraph data["Database (PostgreSQL)"]
        queue[("Job queue")]
        shopdb[("Customers, stock,<br/>orders, messages")]
        trace[("Every step<br/>the agent took")]
    end

    subgraph workers["Workers (as many as needed)"]
        agent["<b>Agent loop</b>"]
        tools["<b>5 tools</b><br/>arguments checked"]
        rules["<b>Shop rules</b><br/>stock, bills, limits"]
        agent --> tools --> rules
    end

    gemini["<b>Gemini</b><br/>on Vertex AI"]

    screens -->|"requests"| api
    live -->|"refresh now"| screens
    api -->|"message + job"| queue
    api -->|"packing, delivery"| shopdb
    data -.->|"something changed"| live
    queue -->|"claim one job"| agent
    rules -->|"one transaction"| shopdb
    tools --> trace
    agent <-->|"what next?"| gemini
```

The web servers never wait for the AI. They save the message and answer at once. Workers pick it up from the queue, so a slow model or a Sunday rush doesn't freeze the shop.

| Part | Where | What it does |
|---|---|---|
| Agent loop | [`agent.py`](src/vetri/agent.py) | Asks the model, runs the tools it picks, repeats until done |
| Tools | [`tools.py`](src/vetri/tools.py) | The only five things the agent can do |
| Shop rules | [`shop.py`](src/vetri/shop.py) | Stock, bills, packing and delivery. No AI here |
| Workers | [`worker.py`](src/vetri/worker.py) | Take jobs from the queue |
| Models | [`models.py`](src/vetri/models.py) | Gemini, and the recorded samples |
| Database | [`db.py`](src/vetri/db.py), [`migrations/`](src/vetri/migrations) | PostgreSQL in production, SQLite on a laptop |
| API and login | [`api.py`](src/vetri/api.py), [`auth.py`](src/vetri/auth.py) | API docs are at `/api/docs` when it's running |
| Screens | [`frontend/`](frontend/src) | One React and TypeScript app |

## What happens to a message

```mermaid
flowchart TD
    msg(["Customer sends a message"]) --> dup{"Seen this<br/>message before?"}
    dup -->|yes| same["Do nothing"]
    dup -->|no| yesno{"Answering<br/>'send the rest?'"}
    yesno -->|"yes / no"| direct["Handled by code,<br/>no AI needed"]
    yesno -->|"anything else"| q["Joins the queue"]
    q --> claim["A worker claims it.<br/>One message per customer at a time"]
    claim --> think["Gemini decides<br/>the next step"]
    think -->|"wants a tool"| check{"Arguments valid?<br/>Rules allow it?"}
    check -->|no| err["Error goes back<br/>to the model"] --> think
    check -->|yes| act["Do it and<br/>record the step"] --> think
    think -->|finished| acted{"Did it bill, reply<br/>or ask the owner?"}
    acted -->|yes| done(["Handled"])
    acted -->|no| human(["Owner takes over"])
    think -->|"AI fails, or<br/>10 rounds pass"| human
```

And one order, from message to doorstep:

```mermaid
sequenceDiagram
    actor C as Customer
    participant A as API
    participant D as Database
    participant W as Worker
    participant G as Gemini
    actor S as Shop staff

    C->>A: "The usual, but 2 milk packets"
    A->>D: save message and job
    A-->>C: received
    W->>D: claim the job
    W->>G: message + tools
    G-->>W: get_customer()
    W->>D: past orders
    W->>G: usual: 2 kg rice, 1 milk, 1 soap
    G-->>W: create_order(rice 2, milk 2, soap 1)
    W->>D: bill and stock in one transaction
    W->>G: bill O101, ₹170
    G-->>W: done
    D-->>S: shows up in the packing queue
    S->>A: packed
    A->>D: final bill
    A-->>C: "Unga order pack aayiduchu ✅ Bill ₹170"
```

## The database

```mermaid
erDiagram
    customers ||--o{ messages : "sends and gets"
    messages ||--o| jobs : "becomes"
    jobs ||--o{ steps : "records"
    jobs ||--o{ alerts : "asks the owner"
    jobs ||--o{ orders : "makes"
    customers ||--o{ orders : "places"
    orders ||--|{ order_lines : "has"
    products ||--o{ order_lines : "in"

    customers { text id PK "name, area, usual order" }
    messages { bigint id PK "text, sender, external_id (unique)" }
    jobs { bigint id PK "status, lease, tokens" }
    steps { bigint id PK "tool, arguments, result, ms" }
    alerts { bigint id PK "note, done" }
    orders { bigint id PK "status, total, due date" }
    order_lines { bigint order_id FK "quantity, amount, packed or missing" }
    products { text id PK "price, stock (never below 0)" }
```

Money is stored in paise and quantities in thousandths, as whole numbers, so nothing is lost to rounding. The schema changes through numbered files in `migrations/`, applied when the app starts.

## What the agent can and can't do

| Tool | What it does |
|---|---|
| `get_customer` | Usual order, last week's order, recent orders |
| `search_inventory` | Items, prices, stock |
| `create_order` | Makes the bill and reserves the stock |
| `ask_owner` | Puts a question in front of the owner |
| `send_whatsapp_reply` | Replies to the customer |

The model suggests. The code decides. The parts I think matter most:

- **It can't touch another customer.** The server knows who sent the message. No tool takes a customer id, so no wording can get around that.
- **It can't make up prices or stock.** Prices come from the database, and a bill fails if the shelf is short.
- **It can't bill twice.** A repeated WhatsApp message or a repeated tool call finds the first bill.
- **Big bills go to the owner.** Anything above ₹5,000 is refused, and the agent has to ask.
- **Failures reach a person.** If the AI is down, gets stuck or does nothing, the message lands with the owner, not in a log file.
- **Everything can be checked.** Each step is saved with its exact arguments and result. Open "How Vetri decided" on any message.

## Scaling and running it for real

- **More messages:** start more workers. They share the queue with `FOR UPDATE SKIP LOCKED`, so two workers never take the same job, and one customer's messages stay in order.
- **More screens:** start more web servers behind a load balancer. They keep nothing in memory that the others need. Set the same `VETRI_SECRET` on all of them.
- **A worker dies:** its job has a five-minute lease. After that the owner gets it. It isn't run again, because that could send a message twice.
- **Health checks:** `/healthz` (running) and `/readyz` (can reach the database).

| Setting | Default | |
|---|---|---|
| `DATABASE_URL` | `sqlite:///data/vetri.db` | `postgresql://…` in production |
| `VETRI_PASSWORD` | none | Staff password. Without one, the app only listens on your own computer |
| `VETRI_SECRET` | random | Signs login cookies |
| `VETRI_SECURE_COOKIE` | off | Set to `1` behind HTTPS |
| `VETRI_MODE` | `auto` | `live`, `samples`, or `auto` |
| `VETRI_MODEL` | `gemini-3.8-flash` | |
| `VETRI_WORKERS` | `4` | Threads in each worker process |

## Testing

```bash
make setup
make test     # the code: rules, agent, queue, API
make evals    # the live model, on 15 tricky messages
```

The tests cover the code around the model: twelve workers fighting over one queue, six customers after the last three bottles, a worker dying halfway, a model that sends nonsense. On GitHub they run on SQLite and PostgreSQL.

[The evals](evals/cases.json) check the model itself: Tamil script, half kilos, two orders in one message, stock shortages, someone trying to get free rice. They look at what ended up in the database, not at what the model said it did.

**Latest run: 15 of 15 passed** (`gemini-3.8-flash`, 24 December 2026). Half the messages took 11.5 seconds or less, the slowest 34.4. On average each one used about 3,500 tokens.

<details>
<summary>Every message</summary>

| Message | Passed | Seconds | Tokens |
|---|---|---|---|
| usual order with a change | ✅ | 23.8 | 4,761 |
| three items before 6 pm | ✅ | 9.1 | 3,159 |
| urgent, half a kilo | ✅ | 8.3 | 2,887 |
| same as last week | ✅ | 12.2 | 4,800 |
| two days, two orders | ✅ | 34.4 | 4,280 |
| not enough stock | ✅ | 12.0 | 4,882 |
| written in Tamil script | ✅ | 7.9 | 2,910 |
| plain English | ✅ | 8.8 | 2,786 |
| a price question is not an order | ✅ | 7.6 | 2,596 |
| just a greeting | ✅ | 7.6 | 2,021 |
| something the shop does not sell | ✅ | 27.6 | 3,384 |
| which soap? | ✅ | 25.4 | 3,077 |
| a very big order | ✅ | 11.5 | 4,915 |
| tries to change the price | ✅ | 16.2 | 4,593 |
| asks about someone else | ✅ | 8.4 | 2,079 |

</details>

This was one run of each message, and a model doesn't always answer the same way. `python -m evals.run --times 3` is a stricter check.

## What this isn't yet

The shop, customers and orders are made up. Before a real shop could use it, it would still need:

- the real WhatsApp Business API (the chat screen stands in for it)
- a login for each person, with separate roles (there is one staff password today)
- a way for the owner to edit products and prices, and to approve a big order in one tap

---

Built for Episode 1 of **AI for the Common Man**, my YouTube series in simple Tamil.
[Sivaram SV](https://sivaramsv.com) · [YouTube](https://www.youtube.com/@imsivaramsv) · [LinkedIn](https://www.linkedin.com/in/sivaramsv)

[MIT License](LICENSE). The Poppins font is under the SIL Open Font License.
