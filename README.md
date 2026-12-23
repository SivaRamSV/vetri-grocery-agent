# Vetri: an AI agent for a neighbourhood grocery store

In Tamil Nadu we call it an *Annachi Kadai*: the small grocery store on your street. It takes orders on WhatsApp, and customers write the way they talk:

> "Anna, vazhakkamaa vaangradhu anuppunga. Aana indha thadava paal rendu packet."
> (Send my usual, but two milk packets this time.)

Vetri reads the message, looks up the customer's past orders and the stock, makes the bill and puts it in the packing queue. When stock is short, it does not guess. It asks the shop owner.

▶️ [Watch the episode (Tamil)](https://www.youtube.com/watch?v=BA3jpSmBvJg)

![The shop counter during a rush of WhatsApp orders](docs/shop-counter.png)

## Try it without any AI account

```bash
python3 -m http.server 8000
```

Open http://localhost:8000. In this mode the sample messages play back recorded steps. No AI is called.

## Run it with live AI

You need Python 3, the [gcloud CLI](https://cloud.google.com/sdk/docs/install) and a Google Cloud project with Vertex AI turned on. Google charges your project for the model calls.

```bash
pip install -r requirements.txt
gcloud auth application-default login
python3 serve.py --project YOUR_GCP_PROJECT
```

On a Mac you can double-click `start-demo.command` instead. There is no API key in the code: `serve.py` uses your own gcloud login and only listens on your computer.

## The screens

| Who | Page |
|---|---|
| Shop counter and owner | http://localhost:8000 |
| Customer's phone | http://localhost:8000/whatsapp.html |
| Packing | http://localhost:8000/packing.html |
| Delivery | http://localhost:8000/rider.html |
| Demo remote: send messages, start a rush, reset | http://localhost:8000/control.html |

Keep the shop counter open. That is the screen the agent runs in. Open the others in the same browser.

## How the agent works

The model never touches the shop's data directly. It can only ask for these tools, and the code checks each request:

| Tool | What it does |
|---|---|
| `get_customer` | Finds the usual order and last week's order |
| `search_inventory` | Finds items, prices and stock |
| `create_order` | Makes the bill and reserves stock. Refuses if there isn't enough |
| `flag_for_annachi` | Asks the owner to decide |
| `send_whatsapp_reply` | Replies to the customer |

The loop is short: send the message to the model, run the tools it asks for, send the results back, and stop when it has nothing more to do (10 rounds at most). A second, similar agent records new stock from a worker's message. Both are in `app.html` under `AGENT RUNNER`.

## What this is not

It is a demo. The WhatsApp screen is a simulation, not the real WhatsApp API. Data lives in your browser's local storage, and there are no logins or payments.

---

Built for Episode 1 of **AI for the Common Man**, my YouTube series in simple Tamil. By [Sivaram SV](https://sivaramsv.com) · [YouTube](https://www.youtube.com/@imsivaramsv) · [LinkedIn](https://www.linkedin.com/in/sivaramsv)

Code is free to use under the [MIT License](LICENSE).
