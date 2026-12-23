import type { Floor, Job } from "../types";
import { Avatar, Card, Empty, OrderRow, byUrgency, clock } from "../ui";
import type { ScreenProps } from "../App";

const CHIP = {
  queued: ["wait", "In the queue"], working: ["work", "AI working…"],
  needs_owner: ["need", "Needs Annachi"], done: ["ok", "Handled ✓"],
} as const;

function JobCard({ job, floor, act }: { job: Job; floor: Floor; act: ScreenProps["act"] }) {
  const person = floor.customers.find((c) => c.id === job.customer_id)!;
  const status = job.alerts.length ? "needs_owner" : job.status;
  const [tone, label] = CHIP[status];
  const trace = job.steps.filter((s) => s.tool);
  return (
    <article className={`job ${tone}`}>
      <header>
        <Avatar person={person} />
        <div><b>{person.name}</b><small>{person.area} · {clock(job.at)}</small></div>
        <span className={`chip ${tone}`}>{label}</span>
      </header>
      <div className="indent">
        <p className="said">"{job.message}"</p>
        {job.understood && <p className="understood"><b>Vetri understood:</b> {job.understood}</p>}
        {job.steps.map((s) => <div className="step" key={s.id}>{s.text}</div>)}
        {trace.length > 0 && job.status !== "working" && (
          <details>
            <summary>How Vetri decided ({trace.length} {trace.length === 1 ? "step" : "steps"})</summary>
            {trace.map((s) => (
              <pre key={s.id}>{`${s.tool}(${JSON.stringify(s.args)})\n→ ${JSON.stringify(s.result)}\n${s.ms} ms`}</pre>
            ))}
          </details>
        )}
        {job.alerts.map((a) => (
          <button key={a.id} className="button" onClick={() => act(`/alerts/${a.id}/done`)}>Okay, I'll handle it</button>
        ))}
      </div>
    </article>
  );
}

export function Counter({ floor, act }: ScreenProps) {
  const name = (id: string) => floor.customers.find((c) => c.id === id)?.name ?? id;
  const orders = (status: string) => floor.orders.filter((o) => o.status === status).sort(byUrgency);
  const packing = orders("packing"), confirm = orders("confirm"), later = orders("scheduled");
  const ready = orders("ready"), out = orders("out");
  return (
    <main className="screen counter">
      <Card title="Incoming requests" count={floor.jobs.length}>
        {floor.jobs.map((j) => <JobCard key={j.id} job={j} floor={floor} act={act} />)}
        {!floor.jobs.length && <Empty>No messages yet. WhatsApp orders will show up here.</Empty>}
      </Card>
      <Card title="Packing queue" count={packing.length}>
        {packing.map((o) => (
          <OrderRow key={o.id} order={o} name={name(o.customer_id)} note={o.being_packed
            ? `Being packed · ${o.lines.filter((l) => l.state !== "todo").length}/${o.lines.length} done`
            : `${o.lines.length} items · ${o.when}`} />
        ))}
        {!packing.length && <Empty>Nothing to pack. Vetri adds bills here as orders come in.</Empty>}
        {confirm.length > 0 && <h3>Waiting for the customer's answer</h3>}
        {confirm.map((o) => <OrderRow key={o.id} order={o} name={name(o.customer_id)} note="Something was missing" />)}
        {later.length > 0 && <h3>Pack tomorrow morning</h3>}
        {later.map((o) => <OrderRow key={o.id} order={o} name={name(o.customer_id)} note={o.when} />)}
      </Card>
      <Card title="Delivery queue" count={ready.length}>
        {ready.map((o) => <OrderRow key={o.id} order={o} name={name(o.customer_id)} note="Packed, waiting to go" />)}
        {!ready.length && <Empty>Packed orders wait here.</Empty>}
        {out.length > 0 && <h3>On the way</h3>}
        {out.map((o) => <OrderRow key={o.id} order={o} name={name(o.customer_id)} note={`🛵 Left ${clock(o.out_at)}`} />)}
      </Card>
      <Card title="Current stock">
        <div className="today">
          <div>Today's bills<b>{floor.today.bills}</b></div>
          <div>Orders<b>{floor.today.orders}</b></div>
          <div>Delivered<b>{floor.today.delivered}</b></div>
        </div>
        <table>
          <thead><tr><th>Item</th><th>Shelf</th><th className="number">In stock</th></tr></thead>
          <tbody>
            {floor.products.map((p) => (
              <tr key={p.id}><td>{p.name}</td><td>{p.shelf}</td>
                <td key={p.stock} className={`number changed ${p.low ? "low" : ""}`}>{p.stock}</td></tr>
            ))}
          </tbody>
        </table>
      </Card>
    </main>
  );
}
