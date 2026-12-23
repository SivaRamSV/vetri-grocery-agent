import type { ScreenProps } from "../App";
import { Card, Empty, OrderRow, byUrgency } from "../ui";

export function Delivery({ floor, act }: ScreenProps) {
  const person = (id: string) => floor.customers.find((c) => c.id === id)!;
  const out = floor.orders.filter((o) => o.status === "out");
  const ready = floor.orders.filter((o) => o.status === "ready").sort(byUrgency);
  const done = floor.orders.filter((o) => o.status === "delivered");
  return (
    <main className="screen two">
      <Card title="Deliveries">
        {out.map((o) => {
          const p = person(o.customer_id);
          return (
            <article className="drop" key={o.id}>
              <header><div><small>Deliver to</small><p className="big">{p.name}</p></div>
                <div className="right"><small>Collect</small><p className="big">{o.total}</p></div></header>
              <p>📍 {p.address}<br /><span className="muted">{p.landmark}</span></p>
              <p className="muted">{o.lines.filter((l) => l.state !== "missing").map((l) => `${l.name} · ${l.amount}`).join(", ")}</p>
              <footer>
                <a className="button plain" target="_blank" rel="noreferrer"
                  href={`https://www.google.com/maps/search/${encodeURIComponent(`${p.address}, Nagercoil`)}`}>Open in Maps</a>
                <span>📞 {p.phone}</span>
                <button className="button mint" onClick={() => act(`/orders/${o.id}/delivered`)}>Delivered ✓</button>
              </footer>
            </article>
          );
        })}
        {ready.length > 0 && <h3>Packed, waiting to go</h3>}
        {ready.map((o) => (
          <OrderRow key={o.id} order={o} name={person(o.customer_id).name} note={`📍 ${person(o.customer_id).address}`}>
            <button className="button mint" onClick={() => act(`/orders/${o.id}/send`)}>I'll take it</button>
          </OrderRow>
        ))}
        {!out.length && !ready.length && <div className="pack"><p className="big">No deliveries right now</p><p className="muted">Packed orders show up here.</p></div>}
      </Card>
      <Card title="Delivered today" count={done.length}>
        {done.map((o) => <OrderRow key={o.id} order={o} name={person(o.customer_id).name} note={person(o.customer_id).area} />)}
        {done.length ? <h3>Cash to hand over: {floor.today.cash}</h3> : <Empty>Nothing delivered yet.</Empty>}
      </Card>
    </main>
  );
}
