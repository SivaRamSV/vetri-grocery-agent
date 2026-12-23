import type { ReactNode } from "react";
import type { Customer, Order } from "./types";

const RANK = { urgent: 0, today_before_6pm: 1, today: 2, tomorrow_morning: 3 };
export const byUrgency = (a: Order, b: Order) => RANK[a.deliver_when] - RANK[b.deliver_when] || a.id - b.id;

export const clock = (at: string | null) =>
  at ? new Date(at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "";

export function Card({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  return (
    <section className="card">
      <h2>{title}{count !== undefined && <span className="count">{count}</span>}</h2>
      <div className="scroll">{children}</div>
    </section>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>;

export const Avatar = ({ person }: { person: Customer }) => (
  <span className="avatar" style={{ background: person.color }} aria-hidden="true">{person.name[0]}</span>
);

export function OrderRow({ order, name, note, children }: {
  order: Order; name: string; note: ReactNode; children?: ReactNode;
}) {
  return (
    <div className={`row ${order.deliver_when === "urgent" ? "urgent" : ""}`}>
      <div className="grow">
        <b>{name}</b> · {order.number}
        <div className="between muted"><span>{note}</span><span>{order.total}</span></div>
      </div>
      {children}
    </div>
  );
}
