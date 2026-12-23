import { useCallback, useEffect, useState } from "react";
import type { FormEvent, MouseEvent } from "react";
import { post, useChanges, useData } from "./api";
import { Counter } from "./screens/Counter";
import { Delivery } from "./screens/Delivery";
import { Owner } from "./screens/Owner";
import { Packing } from "./screens/Packing";
import { WhatsApp } from "./screens/WhatsApp";
import type { Floor, Session } from "./types";
import { Empty } from "./ui";

export type ScreenProps = {
  floor: Floor; change: number; live: boolean;
  act: (path: string, body?: unknown) => Promise<void>;
  showError: (message: string) => void;
};

const SCREENS = [
  { path: "/", title: "Shop counter", icon: "🏪", Screen: Counter },
  { path: "/whatsapp", title: "WhatsApp", icon: "💬", Screen: WhatsApp },
  { path: "/packing", title: "Packing", icon: "🧺", Screen: Packing },
  { path: "/delivery", title: "Delivery", icon: "🛵", Screen: Delivery },
  { path: "/owner", title: "Owner", icon: "📊", Screen: Owner },
];

function usePath() {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const back = () => setPath(location.pathname);
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const go = (e: MouseEvent, to: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey) return; // let the browser open a new tab
    e.preventDefault();
    history.pushState(null, "", to);
    setPath(to);
  };
  return { path, go };
}

function SignIn({ done }: { done: () => void }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await post("/session", { password });
      done();
    } catch (problem) {
      setError((problem as Error).message);
    }
  }
  return (
    <form className="signin" onSubmit={submit}>
      <span className="sign">Annachi Kadai</span>
      <label>Staff password
        <input type="password" autoFocus autoComplete="current-password" value={password}
          onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && <p className="low">{error}</p>}
      <button className="button wide">Sign in</button>
    </form>
  );
}

export function App() {
  const { data: session, error: sessionError, reload } = useData<Session>("/session", 0);
  const signedIn = session?.signed_in ?? false;
  const { change, connected } = useChanges(signedIn);
  const { data: floor, reload: reloadFloor } = useData<Floor>(signedIn ? "/floor" : null, change);
  const { path, go } = usePath();
  const [problem, setProblem] = useState("");
  const current = SCREENS.find((s) => s.path === path) ?? SCREENS[0];

  useEffect(() => {
    addEventListener("signed-out", reload);
    return () => removeEventListener("signed-out", reload);
  }, [reload]);
  useEffect(() => {
    document.title = `${current.title} · Annachi Kadai`;
  }, [current]);
  useEffect(() => {
    if (!problem) return;
    const timer = setTimeout(() => setProblem(""), 5000);
    return () => clearTimeout(timer);
  }, [problem]);

  const act = useCallback(async (to: string, body?: unknown) => {
    try {
      await post(to, body);
    } catch (e) {
      setProblem((e as Error).message);
    }
    await reloadFloor();
  }, [reloadFloor]);

  if (!session) return <Empty>{sessionError || "Loading…"}</Empty>;
  if (!signedIn) return <SignIn done={reload} />;
  return (
    <div className="app">
      <aside>
        <span className="sign">Annachi Kadai</span>
        <nav>
          {SCREENS.map((s) => (
            <a key={s.path} href={s.path} className={s === current ? "on" : ""} onClick={(e) => go(e, s.path)}
              aria-current={s === current ? "page" : undefined}><span aria-hidden="true">{s.icon}</span>{s.title}</a>
          ))}
        </nav>
        <div className="demo">
          <button onClick={() => act("/demo/rush")}>Send a Sunday rush</button>
          <button onClick={() => confirm("Clear all orders and start again?") && act("/demo/reset")}>Reset the shop</button>
        </div>
        <p className={`status ${session.live ? "live" : ""}`}>
          {!connected ? "Reconnecting…" : session.live ? `Live AI · ${session.model}` : "Sample mode"}
        </p>
      </aside>
      {floor
        ? <current.Screen floor={floor} change={change} live={session.live} act={act} showError={setProblem} />
        : <main className="screen"><Empty>Loading…</Empty></main>}
      {problem && <p className="toast" role="alert">{problem}</p>}
    </div>
  );
}
