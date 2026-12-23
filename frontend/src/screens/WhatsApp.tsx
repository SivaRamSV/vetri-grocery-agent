import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { post, useData } from "../api";
import type { ScreenProps } from "../App";
import type { Chat } from "../types";
import { Avatar, Card, clock } from "../ui";

export function WhatsApp({ floor, change, showError }: ScreenProps) {
  const [who, setWho] = useState(floor.customers[0].id);
  const [draft, setDraft] = useState("");
  const { data: chat } = useData<Chat>(`/customers/${who}/messages`, change);
  const { data: demo } = useData<{ samples: Record<string, string> }>("/demo", 0);
  const end = useRef<HTMLDivElement>(null);
  const person = floor.customers.find((c) => c.id === who) ?? floor.customers[0];
  const sample = demo?.samples[who];

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" }); // keep the braces: Chrome returns a promise here
  }, [chat]);

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setDraft("");
    try {
      await post("/messages", { customer_id: who, text, external_id: `web-${Date.now()}-${Math.random()}` });
    } catch (problem) {
      setDraft(text);
      showError((problem as Error).message);
    }
  }

  return (
    <main className="screen whatsapp">
      <Card title="Customers">
        {floor.customers.map((c) => (
          <button key={c.id} className={`person ${c.id === who ? "on" : ""}`} onClick={() => setWho(c.id)}>
            <Avatar person={c} />
            <span><b>{c.name}</b><small>{c.last_message ?? c.area}</small></span>
          </button>
        ))}
      </Card>
      <div className="phone">
        <div className="glass">
          <div className="phone-top">
            <span className="avatar shop">A</span>
            <div><b>Annachi Kadai</b><small>{chat?.typing ? "typing…" : "online"}</small></div>
          </div>
          <div className="bubbles">
            <p className="who">You are chatting as <b>{person.name}</b></p>
            {chat?.messages.map((m) => (
              <div key={m.id} className={`bubble ${m.sender}`}>{m.text}<small>{clock(m.at)}</small></div>
            ))}
            {!chat?.messages.length && sample && (
              <button className="sample" onClick={() => setDraft(sample)}>Try: "{sample}"</button>
            )}
            <div ref={end} />
          </div>
          <form onSubmit={send}>
            <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Type an order in any style…"
              aria-label="Message" maxLength={2000} />
            <button aria-label="Send">➤</button>
          </form>
        </div>
      </div>
    </main>
  );
}
