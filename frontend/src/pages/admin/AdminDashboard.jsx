import { useState } from "react";
import { useStore } from "../../context/Store";
import { api, date, money, go } from "../../api/client";
import {
  Empty,
  Lines,
  Status,
  Timeline,
  History,
  Dialog,
} from "../../components/Shared";
import Menu from "./MenuManagement";
import { Reports, Settings } from "./Operations";

function Overview() {
  const { summary: s, cfg } = useStore();
  return (
    <>
      <div className="row">
        <h1>Service overview</h1>
        <small>
          {cfg.name} · {cfg.open ? "Open" : "Closed"} · {s.today}
        </small>
      </div>
      <div className="metrics dashboard">
        {[
          ["Awaiting approval", s.placed_orders, "incoming"],
          ["Awaiting payment", s.awaiting_payment, "incoming"],
          ["Queued", s.queued, "kitchen"],
          ["Preparing", s.preparing_orders, "kitchen"],
          ["Ready", s.ready_orders, "pickup"],
          ["Collected today", s.completed_today, "history"],
          ["Rejected · all time", s.rejected, "history"],
          ["Cancelled · all time", s.cancelled_orders, "history"],
          [
            "Available / unavailable",
            s.available_menu_items + " / " + s.unavailable_menu_items,
            "menu",
          ],
          ["Verified UPI today", money(s.revenue.UPI || 0), "reports"],
          ["Counter today", money(s.revenue.COUNTER || 0), "reports"],
        ].map(([title, n, path]) => (
          <button key={title} onClick={() => go(path)}>
            {title}
            <b>{n}</b>
          </button>
        ))}
      </div>
      <h2>Incoming requests</h2>
      <Incoming preview />
    </>
  );
}

function needsReview(o) {
  return (
    o.payment_status === "PENDING" &&
    /^[0-9]{12}$/.test(o.transaction_reference || "")
  );
}
function Order({ o }) {
  const { run, busy } = useStore();
  const [reject, set] = useState(false);
  const change = (status, reason) =>
    run(() =>
      api("admin/orders/" + o.id + "/status", { status, reason }, "PATCH"),
    );
  const review = (received) => {
    if (
      !confirm(
        received
          ? "I verified a matching credit of " +
              money(o.total_amount) +
              " with reference " +
              o.transaction_reference +
              " in the receiving bank account. Release this order?"
          : "Unable to find this credit? Ask the student to check the reference.",
      )
    )
      return;
    run(() =>
      api("admin/orders/" + o.id + "/payment/review", {
        received,
        payment_id: o.payment_id,
      }),
    );
  };
  const pending = o.status === "PENDING_APPROVAL";
  return (
    <article>
      <div className="row">
        <b>Order #{o.id}</b>
        <Status o={o} />
      </div>
      <h2>{o.customer_name}</h2>
      <small>
        {date(o.created_at)} ·{" "}
        {Math.max(
          0,
          Math.floor((Date.now() - Date.parse(o.created_at)) / 60000),
        )}{" "}
        min since submission
      </small>
      {o.token_code && (
        <div className="row">
          <strong>{o.token_code}</strong>
          {o.queue && (
            <small>
              #{o.queue.position} · ~{o.queue.minutes} min
            </small>
          )}
        </div>
      )}
      <Lines o={o} />
      <div className="row">
        <b>{money(o.total_amount)}</b>
        <small>
          {+o.total_amount ? o.method : "REWARDS"} · {o.payment_status}
        </small>
      </div>
      {needsReview(o) && (
        <section className="ticket">
          <small>Verify the credit in the receiving account</small>
          <h2>UTR {o.transaction_reference}</h2>
          <p>
            Match the date, payer and exact amount of {money(o.total_amount)}. A
            reference alone does not prove payment.
          </p>
          <div className="actions">
            <button disabled={busy} onClick={() => review(true)}>
              Confirm bank credit
            </button>
            <button
              disabled={busy}
              className="soft"
              onClick={() => review(false)}
            >
              Credit not found
            </button>
          </div>
        </section>
      )}
      <Timeline o={o} />
      <div className="actions">
        {pending && (
          <>
            <button
              disabled={busy || o.items.some((i) => !i.available)}
              onClick={() => change("APPROVED")}
            >
              Approve
            </button>
            <button className="soft" disabled={busy} onClick={() => set(true)}>
              Reject
            </button>
          </>
        )}
        {o.status === "APPROVED" && (
          <>
            {o.queue && (
              <button disabled={busy} onClick={() => change("PREPARING")}>
                Start preparing
              </button>
            )}
            {o.payment_status !== "SUCCESS" && !needsReview(o) && (
              <button
                className="link"
                disabled={busy}
                onClick={() =>
                  confirm("Cancel this order and release reserved stock?") &&
                  change("CANCELLED")
                }
              >
                Cancel order
              </button>
            )}
          </>
        )}
        {o.status === "PREPARING" && (
          <button disabled={busy} onClick={() => change("READY")}>
            Mark ready
          </button>
        )}
        {o.status === "READY" && (
          <button onClick={() => go("pickup")}>Pickup counter</button>
        )}
      </div>
      {reject && (
        <Dialog title={"Reject #" + o.id} close={() => set(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              change("REJECTED", e.target.elements.reason.value);
            }}
          >
            <label>
              Reason shown to student
              <input name="reason" required pattern=".*\S.*" maxLength="300" />
            </label>
            <button disabled={busy}>Confirm rejection</button>
          </form>
        </Dialog>
      )}
    </article>
  );
}
function Group({ rows }) {
  return rows.length ? (
    <div className="grid">
      {rows.map((o) => (
        <Order key={o.id} o={o} />
      ))}
    </div>
  ) : (
    <Empty>No orders here.</Empty>
  );
}
function Incoming({ preview }) {
  const { orders } = useStore();
  return (
    <>
      <Group
        rows={orders.filter((o) => o.status === "PENDING_APPROVAL").reverse()}
      />
      {!preview && (
        <>
          <h2>Verify UPI payments</h2>
          <Group rows={orders.filter(needsReview)} />
          <h2>Waiting for payment</h2>
          <Group
            rows={orders.filter(
              (o) =>
                o.status === "APPROVED" && !o.token_code && !needsReview(o),
            )}
          />
        </>
      )}
    </>
  );
}
function Kitchen() {
  const { orders } = useStore();
  const [query, set] = useState("");
  const rows = orders
    .filter(
      (o) =>
        (o.queue || o.status === "READY") &&
        ("#" + o.id + " " + o.customer_name + " " + o.token_code)
          .toLowerCase()
          .includes(query.toLowerCase()),
    )
    .sort((a, b) => (a.queue?.position || 0) - (b.queue?.position || 0));
  return (
    <>
      <input
        aria-label="Find kitchen order"
        placeholder="Order, student or token"
        value={query}
        onChange={(e) => set(e.target.value)}
      />
      <div className="board">
        {[
          ["APPROVED", "Queued"],
          ["PREPARING", "Preparing"],
          ["READY", "Ready for pickup"],
        ].map(([status, name]) => {
          const group = rows.filter((o) => o.status === status);
          return (
            <section key={status}>
              <h2>
                {name} · {group.length}
              </h2>
              <Group rows={group} />
            </section>
          );
        })}
      </div>
    </>
  );
}
function Pickup() {
  const [filter, search] = useState("");
  const { cfg, busy, run, tell, orders } = useStore();
  const [token, set] = useState(""),
    [day, choose] = useState(cfg.date),
    [match, show] = useState(null);
  const path = encodeURIComponent(token.trim()) + "?day=" + day;
  const found = orders.find((o) => o.id === match?.order_id);
  function verify() {
    return run(async () => {
      show(null);
      show(await api("admin/tokens/" + path));
    });
  }
  return (
    <div className="split">
      <article>
        <h2>Verify a pickup</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            verify();
          }}
        >
          <label>
            Service date
            <input
              type="date"
              required
              value={day}
              onChange={(e) => {
                choose(e.target.value);
                show(null);
              }}
            />
          </label>
          <label>
            Pickup token
            <input
              placeholder="C001"
              value={token}
              required
              onChange={(e) => {
                set(e.target.value.toUpperCase());
                show(null);
              }}
            />
          </label>
          <button disabled={busy}>Verify token</button>
        </form>
        {match && (
          <>
            <h2>
              #{match.order_id} /{" "}
              {found?.status === "READY" ? "Active" : match.status} ·{" "}
              {match.token_code}
            </h2>
            {found ? (
              <>
                <b>{found.customer_name}</b>
                <Lines o={found} />
                <p>
                  {money(found.total_amount)} · {found.payment_status}
                </p>
              </>
            ) : (
              <p>
                {match.status} · {match.order_status}
              </p>
            )}
            {found?.status !== "READY" ? (
              <em>Not eligible for pickup</em>
            ) : !["SUCCESS", "REWARDS"].includes(found.payment_status) ? (
              found.method === "COUNTER" ? (
                <button
                  disabled={busy}
                  onClick={() =>
                    confirm("Confirm counter payment received?") &&
                    run(() => api("admin/orders/" + found.id + "/counter", {}))
                  }
                >
                  Confirm counter payment
                </button>
              ) : (
                <em>Waiting for payment</em>
              )
            ) : (
              <button
                disabled={busy}
                onClick={() =>
                  confirm(
                    "Hand over order #" + found.id + " and redeem the token?",
                  ) &&
                  run(async () => {
                    await api(
                      "tokens/" +
                        encodeURIComponent(token.trim()) +
                        "/redeem?day=" +
                        day,
                      {},
                    );
                    show(null);
                    set("");
                    tell("Collection confirmed");
                  })
                }
              >
                Confirm collection
              </button>
            )}
          </>
        )}
      </article>
      <section>
        <h2>Ready for pickup</h2>
        <input
          aria-label="Find ready order"
          placeholder="Search # or token"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
        {!orders.some((o) => o.status === "READY") && (
          <Empty>No orders ready.</Empty>
        )}
        {orders
          .filter(
            (o) =>
              o.status === "READY" &&
              ("#" + o.id + " " + o.token_code).includes(
                filter.trim().toUpperCase(),
              ),
          )
          .map((o) => (
            <article key={o.id}>
              <div className="row">
                <b>
                  #{o.id} · {o.customer_name}
                </b>
                <span>{o.token_code}</span>
              </div>
              <small>
                {o.service_date} · {o.payment_status}
              </small>
            </article>
          ))}
      </section>
    </div>
  );
}
import { Scheduled, Analytics, Policy } from "./Benefits";
import { Claims, Wallet } from "../Rewards";
export default function Admin({ page, route }) {
  if (page === "settings")
    return (
      <>
        <h1>Canteen settings</h1>
        <Settings />
        <Policy />
      </>
    );
  if (page === "requests")
    return (
      <>
        <h1>Reward requests</h1>
        <Claims id={route.split("/")[2]} />
      </>
    );
  if (page === "credits")
    return (
      <>
        <h1>Rewards management</h1>
        <Wallet />
      </>
    );
  if (page === "feedback")
    return (
      <>
        <h1>Feedback</h1>
        <Analytics />
      </>
    );
  if (page === "scheduled")
    return (
      <>
        <h1>Scheduled orders</h1>
        <Scheduled />
      </>
    );
  if (page === "overview") return <Overview />;
  const [title, Body] = {
    incoming: ["Incoming orders", Incoming],
    kitchen: ["Kitchen queue", Kitchen],
    pickup: ["Pickup counter", Pickup],
    history: ["Order history", History],
    menu: ["Menu management", Menu],
    reports: ["Reports", Reports],
    settings: ["Canteen settings", Settings],
  }[page];
  return (
    <>
      <h1>{title}</h1>
      <Body />
    </>
  );
}
