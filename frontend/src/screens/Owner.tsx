import { useState } from "react";
import type { FormEvent } from "react";
import { post, useData } from "../api";
import type { ScreenProps } from "../App";
import type { Report } from "../types";
import { Card, Empty } from "../ui";

const Number = ({ label, value, note }: { label: string; value: string | number; note?: string }) => (
  <div className="kpi"><small>{label}</small><b>{value}</b>{note && <i>{note}</i>}</div>
);

export function Owner({ change, live }: ScreenProps) {
  const { data: r, error } = useData<Report>("/report", change);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  if (!r) return <main className="screen"><Empty>{error || "Loading…"}</Empty></main>;
  const most = Math.max(...r.months.map((m) => m.paise), 1);
  const best = Math.max(...r.top.map((t) => t.paise), 1);

  async function ask(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setAnswer("Vetri is looking through your shop data…");
    try {
      setAnswer((await post<{ answer: string }>("/ask", { question })).answer);
    } catch (problem) {
      setAnswer((problem as Error).message);
    }
  }

  return (
    <main className="screen owner">
      <Card title="Shop performance">
        <div className="kpis">
          <Number label="Sales, 12 months" value={r.year} />
          <Number label="Last 30 days" value={r.last_30_days} note={`${r.growth >= 0 ? "▲" : "▼"} ${Math.abs(r.growth)}% vs the 30 days before`} />
          <Number label="Customers" value={r.customer_count} />
        </div>
        <h3>Monthly sales</h3>
        <div className="bars">
          {r.months.map((m) => (
            <div key={m.month} title={`${m.month}: ${m.sales}`}>
              <i style={{ height: `${(m.paise / most) * 100}%` }} />
              <small>{new Date(`${m.month}-02`).toLocaleString("en-IN", { month: "short" })}</small>
            </div>
          ))}
        </div>
        <h3>Top sellers, last 30 days</h3>
        {r.top.map((t) => (
          <div className="bar" key={t.name}><span>{t.name}</span><div><i style={{ width: `${(t.paise / best) * 100}%` }} /></div><b>{t.sales}</b></div>
        ))}
      </Card>
      <Card title="Best customers this year">
        <table>
          <thead><tr><th>Customer</th><th className="number">Orders</th><th className="number">Spent</th></tr></thead>
          <tbody>{r.customers.map((c) => (
            <tr key={c.name + c.area}><td><b>{c.name}</b><br /><span className="muted">{c.area}</span></td>
              <td className="number">{c.orders}</td><td className="number">{c.spent}</td></tr>
          ))}</tbody>
        </table>
      </Card>
      <Card title="Vetri today">
        <div className="kpis">
          <Number label="Messages" value={r.agent.messages} />
          <Number label="Asked you" value={r.agent.asked_owner} />
          <Number label="Average time" value={r.agent.seconds === null ? "–" : `${r.agent.seconds} s`} />
          {live && <Number label="AI tokens used" value={r.agent.tokens.toLocaleString("en-IN")} />}
        </div>
        <h3>Running low</h3>
        {r.low_stock.map((p) => <div className="between line" key={p.name}><span>{p.name}</span><b className="low">{p.left}</b></div>)}
        {!r.low_stock.length && <Empty>Nothing is running low.</Empty>}
        <h3>Ask Vetri about your shop</h3>
        <form className="ask" onSubmit={ask}>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} aria-label="Question" maxLength={500}
            placeholder="What sold the most last month?" />
          <button className="button">Ask</button>
        </form>
        {answer && <p className="answer">{answer}</p>}
      </Card>
    </main>
  );
}
