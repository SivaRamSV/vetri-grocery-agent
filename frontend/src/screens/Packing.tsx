import type { ScreenProps } from "../App";
import type { Line } from "../types";
import { Card, Empty, OrderRow, byUrgency } from "../ui";

const NEXT: Record<Line["state"], Line["state"]> = { todo: "packed", packed: "missing", missing: "todo" };
const MARK = { todo: "", packed: "✓", missing: "✗" };

export function Packing({ floor, act }: ScreenProps) {
  const name = (id: string) => floor.customers.find((c) => c.id === id)?.name ?? id;
  const orders = floor.orders.filter((o) => o.status === "packing").sort(byUrgency);
  const mine = orders.filter((o) => o.being_packed);
  const waiting = orders.filter((o) => !o.being_packed);
  return (
    <main className="screen two">
      <Card title="Packing">
        {mine.map((o) => (
          <div className="pack" key={o.id}>
            <p className="big">{name(o.customer_id)} {o.deliver_when === "urgent" && <span className="chip hot">Urgent</span>}</p>
            <p className="muted">{o.number} · {o.when} · tap once: packed ✓, tap again: not on the shelf ✗</p>
            {o.lines.map((l) => (
              <button key={l.position} className={`pick ${l.state}`}
                onClick={() => act(`/orders/${o.id}/lines/${l.position}`, { state: NEXT[l.state] })}>
                <span className="box">{MARK[l.state]}</span>{l.name}
                <span className="shelf">{l.shelf}</span><b>{l.amount}</b>
              </button>
            ))}
            <button className="button wide" disabled={o.lines.some((l) => l.state === "todo")}
              onClick={() => act(`/orders/${o.id}/packed`)}>Done packing</button>
          </div>
        ))}
        {!mine.length && waiting[0] && (
          <div className="pack">
            <p className="big">Next: {name(waiting[0].customer_id)} {waiting[0].deliver_when === "urgent" && <span className="chip hot">Urgent</span>}</p>
            <p className="muted">{waiting[0].number} · {waiting[0].lines.length} items · {waiting[0].when}</p>
            <button className="button wide" onClick={() => act(`/orders/${waiting[0].id}/take`)}>I'll pack this</button>
          </div>
        )}
        {!orders.length && <div className="pack"><p className="big">Nothing to pack</p><p className="muted">New bills from Vetri show up here.</p></div>}
      </Card>
      <Card title="Waiting to be packed" count={waiting.length}>
        {waiting.map((o) => <OrderRow key={o.id} order={o} name={name(o.customer_id)} note={`${o.lines.length} items · ${o.when}`} />)}
        {!waiting.length && <Empty>Nothing else is waiting.</Empty>}
      </Card>
    </main>
  );
}
