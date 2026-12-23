export type Session = { signed_in: boolean; password_needed: boolean; live: boolean; model: string };

export type Customer = {
  id: string; name: string; area: string; address: string; landmark: string; phone: string; color: string;
  last_message: string | null;
};
export type Step = { id: number; text: string; tool: string | null; args: unknown; result: unknown; ms: number | null };
export type Job = {
  id: number; customer_id: string; status: "queued" | "working" | "done" | "needs_owner";
  understood: string; message: string; at: string; steps: Step[]; alerts: { id: number; note: string }[];
};
export type Line = {
  position: number; name: string; unit: string; shelf: string; amount: string; state: "todo" | "packed" | "missing";
};
export type Order = {
  id: number; number: string; customer_id: string; when: string;
  deliver_when: "urgent" | "today_before_6pm" | "today" | "tomorrow_morning";
  status: "scheduled" | "packing" | "confirm" | "ready" | "out" | "delivered" | "cancelled";
  being_packed: boolean; total: string; out_at: string | null; lines: Line[];
};
export type Product = { id: string; name: string; unit: string; shelf: string; stock: string; low: boolean };
export type Floor = {
  jobs: Job[]; orders: Order[]; products: Product[]; customers: Customer[];
  today: { bills: string; orders: number; delivered: number; cash: string };
};
export type Chat = { messages: { id: number; sender: "customer" | "shop"; text: string; at: string }[]; typing: boolean };
export type Report = {
  months: { month: string; paise: number; sales: string }[];
  year: string; customer_count: number; last_30_days: string; growth: number;
  top: { name: string; sold: string; paise: number; sales: string }[];
  customers: { name: string; area: string; orders: number; spent: string; last_order: string }[];
  low_stock: { name: string; left: string }[];
  agent: { messages: number; finished: number; asked_owner: number; seconds: number | null; tokens: number };
};
