import { useEffect, useRef, useState } from "react";
import { Review } from "./Review";
import { local } from "./Schedule";
import { Bell, Utensils, Clock, X } from "lucide-react";
import { go, api, brand, date, label, money } from "../api/client";
import { useStore } from "../context/Store";

export function Logo() {
  return (
    <strong className="logo">
      <span>
        <Utensils size={21} />
      </span>
      {brand}
    </strong>
  );
}
export function Dialog({ title, close, children }) {
  const { error } = useStore();
  const ref = useRef();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog aria-label={title} onCancel={close} ref={ref}>
      <div className="row">
        <h2>{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      {children}
      {error && <p role="alert">{error}</p>}
    </dialog>
  );
}
export function Empty({ children }) {
  return (
    <section className="empty">
      <Clock />
      {children}
    </section>
  );
}
export function Notifications() {
  const { notices, run, admin } = useStore();
  const [show, set] = useState(false);
  const count = notices.filter((n) => !n.read).length;
  return (
    <>
      <button
        className="icon bell"
        onClick={() => set(true)}
        aria-label={"Notifications " + count}
      >
        <Bell />
        {!!count && <b>{count}</b>}
      </button>
      {show && (
        <Dialog title="Notifications" close={() => set(false)}>
          {count > 0 && (
            <button
              className="soft"
              onClick={() => run(() => api("notifications/read-all", {}))}
            >
              Mark all read
            </button>
          )}
          {notices.length === 0 && <Empty>No notifications yet.</Empty>}
          {notices.map((n) => (
            <button
              key={n.id}
              className={"notice " + (n.read ? "read" : "")}
              onClick={() =>
                run(async () => {
                  await api("notifications/" + n.id + "/read", {}, "PATCH");
                  set(false);
                  go(
                    n.route
                      ? n.route
                      : admin
                        ? "incoming"
                        : "orders/" + n.order_id,
                  );
                })
              }
            >
              {n.message}
              <small>{date(n.at)}</small>
            </button>
          ))}
        </Dialog>
      )}
    </>
  );
}
export function Lines({ o }) {
  const { cfg } = useStore();
  return (
    <div className="lines">
      {o.items.map((i) => (
        <div key={i.id} className="row">
          <span>
            <b>{i.quantity} × </b>
            {i.item_name}
            {o.status === "PENDING_APPROVAL" && !i.available && (
              <em> · Unavailable</em>
            )}
          </span>
          <span>{money(i.subtotal)}</span>
        </div>
      ))}
      {Number(o.reward_discount_amount) > 0 && (
        <>
          <div className="row">
            Subtotal <b>{money(o.subtotal_amount)}</b>
          </div>
          {o.rewards.map((a) => (
            <small key={a.code}>
              {label(a.source)} {label(a.state)} · -{money(a.amount)}
            </small>
          ))}
        </>
      )}
      {o.scheduled_pickup_at && (
        <section className="plan">
          <b>Pickup {local(o.scheduled_pickup_at, cfg.zone)}</b>
          <small>
            {o.released_at ? "Released" : "Planned release"}{" "}
            {local(o.released_at || o.kitchen_release_at, cfg.zone)} ·{" "}
            {cfg.zone}
          </small>
          {o.schedule_risk && <em>Pickup at risk. Check with staff.</em>}
        </section>
      )}
      {o.hold_until && (
        <small>Checkout reserved until {local(o.hold_until, cfg.zone)}</small>
      )}
    </div>
  );
}
export function Timeline({ o }) {
  return (
    <details className="timeline">
      <summary>Order timeline</summary>
      {o.history.map((h, i) => (
        <p
          key={i}
          aria-current={i === o.history.length - 1 ? "step" : undefined}
        >
          <strong>{label(h.status)}</strong> · {date(h.at)} {h.reason}{" "}
          {h.actor_id && " / User #" + h.actor_id}
        </p>
      ))}
    </details>
  );
}
export function Status({ o }) {
  return (
    <span className={"status " + o.status}>
      {o.status === "APPROVED"
        ? o.queue
          ? "Queued"
          : o.token_code
            ? "Scheduled"
            : o.payment_status === "PENDING" &&
                /^[0-9]{12}$/.test(o.transaction_reference || "")
              ? "Under review"
              : "Awaiting payment"
        : label(o.status)}
    </span>
  );
}
export function History({ reorder }) {
  const { admin, run, revision } = useStore();
  const [rows, set] = useState([]),
    [page, turn] = useState(0),
    [query, filter] = useState({ status: "", day: "", search: "" });
  useEffect(() => {
    const c = new AbortController();
    const params = new URLSearchParams({
      view: "history",
      offset: page * 50,
      ...Object.fromEntries(Object.entries(query).filter(([, v]) => v)),
    });
    const id = setTimeout(
      () =>
        run(
          async () =>
            set(
              await api(
                (admin ? "admin/" : "") + "orders?" + params,
                undefined,
                "GET",
                c.signal,
              ),
            ),
          false,
        ),
      200,
    );
    return () => {
      clearTimeout(id);
      c.abort();
    };
  }, [query, page, revision, admin]);
  const bind = (k) => ({
    value: query[k],
    onChange: (e) => {
      turn(0);
      filter({ ...query, [k]: e.target.value });
    },
  });
  return (
    <>
      <div className="tools">
        <input
          aria-label="Search history"
          placeholder="Order # or token"
          {...bind("search")}
        />
        <input aria-label="Order date" type="date" {...bind("day")} />
        <select aria-label="Status" {...bind("status")}>
          <option value="">All outcomes</option>
          {["COLLECTED", "REJECTED", "CANCELLED"].map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </select>
      </div>
      {!rows.length && <Empty>No past orders on this page.</Empty>}
      <div className="grid">
        {rows.map((o) => (
          <article key={o.id}>
            <div className="row">
              <b>
                #{o.id} {admin && o.customer_name}
              </b>
              <Status o={o} />
            </div>
            <small>
              {date(o.created_at)} · {money(o.total_amount)} ·{" "}
              {label(o.payment_status)} {o.token_code}
            </small>
            <Lines o={o} />
            {o.rejection_reason && <p>{o.rejection_reason}</p>}
            <Timeline o={o} />
            {!admin && <Review o={o} />}
            {!admin && <button onClick={() => reorder(o)}>Reorder</button>}
          </article>
        ))}
      </div>
      <div className="tools">
        <button disabled={!page} onClick={() => turn(page - 1)}>
          Previous
        </button>
        Page {page + 1}
        <button disabled={rows.length < 50} onClick={() => turn(page + 1)}>
          Next
        </button>
      </div>
    </>
  );
}
