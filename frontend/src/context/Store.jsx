import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useRef,
} from "react";
import { api } from "../api/client";
import { useLive } from "../hooks/useLive";
const Store = createContext(null);
export const useStore = () => useContext(Store);
export function Provider({ user, logout, children }) {
  const admin = user.role === "ADMIN",
    root = admin ? "admin/" : "";
  const [data, set] = useState(null),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [message, tell] = useState("");
  const lock = useRef(false),
    pending = useRef(),
    seen = useRef();
  const refresh = useCallback(async () => {
    pending.current?.abort();
    const c = new AbortController();
    pending.current = c;
    try {
      const [cfg, menu, orders, notices, rules, summary] = await Promise.all(
        [
          "canteen",
          root + "menu",
          root + "orders?view=active",
          "notifications",
          "reward-settings",
          ...(admin ? ["admin/summary"] : []),
        ].map((p) => api(p, undefined, "GET", c.signal)),
      );
      if (c.signal.aborted) return;
      if (
        seen.current !== undefined &&
        notices[0]?.id > seen.current &&
        !notices[0].read
      ) {
        const notice = notices[0];
        tell(notice.message);
        if (
          document.hidden &&
          window.Notification?.permission === "granted" &&
          localStorage.getItem("trayline.notify." + user.id) === "yes"
        ) {
          try {
            const notification = new Notification(cfg.name, {
              body: notice.message,
              tag: "trayline-" + notice.id,
            });
            notification.onclick = () => {
              window.focus();
              location.hash = notice.route
                ? "/" + notice.route
                : admin
                  ? "/incoming"
                  : "/orders/" + notice.order_id;
            };
          } catch {
            localStorage.removeItem("trayline.notify." + user.id);
          }
        }
      }
      seen.current = notices[0]?.id || 0;
      set({ cfg, menu, orders, notices, rules, summary, revision: Date.now() });
    } catch (e) {
      if (!c.signal.aborted) fail(e.message);
    }
  }, [admin, root, user.id]);
  useEffect(() => {
    refresh();
    return () => pending.current?.abort();
  }, [refresh]);
  useEffect(() => {
    const id = setTimeout(() => tell(""), 6000);
    return () => clearTimeout(id);
  }, [message]);
  const live = useLive(refresh);
  async function run(fn, update = true) {
    if (update && lock.current) return;
    if (update) {
      lock.current = true;
      wait(true);
      fail("");
    }
    try {
      await fn();
      if (update) await refresh();
    } catch (e) {
      if (e.name !== "AbortError") fail(e.message);
      if (update) await refresh();
    } finally {
      if (update) {
        lock.current = false;
        wait(false);
      }
    }
  }
  return (
    <Store.Provider
      value={{
        ...data,
        user,
        admin,
        logout,
        run,
        refresh,
        busy,
        live,
        tell,
        error,
      }}
    >
      {data ? children : <div className="skeleton" aria-label="Loading" />}
      {(error || message) && (
        <button
          role="status"
          className={"toast " + (error ? "error" : "")}
          onClick={() => {
            fail("");
            tell("");
            if (!data) refresh();
          }}
        >
          {error || message} {data ? " ×" : " · Retry"}
        </button>
      )}
    </Store.Provider>
  );
}
