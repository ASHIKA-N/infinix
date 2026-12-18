import { useEffect, useState } from "react";
import { base, api, date, go, money } from "../../api/client";
import { useStore } from "../../context/Store";
import { Status, Lines, Timeline, Empty } from "../../components/Shared";
import { Review } from "../../components/Review";
import { Reschedule } from "../../components/Schedule";
function Track({ o }) {
  const { busy, run, tell } = useStore();
  const pending = o.status === "PENDING_APPROVAL",
    due =
      Number(o.total_amount) > 0 &&
      o.method === "UPI" &&
      o.payment_status !== "SUCCESS",
    ready = o.status === "READY";
  const [utr, set] = useState("");
  const [broken, failed] = useState(false);
  const waiting =
    o.payment_status === "PENDING" &&
    /^[0-9]{12}$/.test(o.transaction_reference || "");
  const path = "orders/" + o.id;
  return (
    <article className="tracking">
      <div className="row">
        <small>
          ORDER #{o.id} · {date(o.created_at)}
        </small>
        <Status o={o} />
        <a href={"#/orders/" + o.id}>Track order</a>
      </div>
      <h2>
        {waiting
          ? "Awaiting payment verification"
          : pending
            ? "Waiting for canteen approval"
            : ready
              ? "Ready for collection"
              : o.status === "PREPARING"
                ? "Preparing your food"
                : due
                  ? "Approved · Payment required"
                  : !o.released_at && o.scheduled_pickup_at
                    ? "Scheduled and confirmed"
                    : "Approved and queued"}
      </h2>
      {pending && (
        <p>
          Preparation hasn’t started. We’ll show the canteen’s decision here.
        </p>
      )}
      {o.token_code && (
        <section className="ticket">
          <small>Pickup token · {o.service_date}</small>
          <strong>{o.token_code}</strong>
          <p>
            {ready
              ? "Show this token at the pickup counter."
              : "Wait for the ready notification before visiting."}
          </p>
        </section>
      )}
      {o.queue && (
        <div className="metrics">
          <div>
            Position<b>#{o.queue.position}</b>
          </div>
          <div>
            Orders ahead<b>{o.queue.ahead}</b>
          </div>
          <div>
            Approx. wait<b>{o.queue.minutes} min</b>
          </div>
        </div>
      )}
      <Lines o={o} />
      <Reschedule o={o} />
      <div className="row">
        <strong>{money(o.total_amount)}</strong>
        <small>
          {Number(o.total_amount) === 0
            ? "Rewards"
            : o.method === "COUNTER"
              ? "Counter"
              : "UPI"}{" "}
          · {o.payment_status}
        </small>
      </div>
      {waiting ? (
        <section className="ticket" role="status">
          <b>Reference {o.transaction_reference}</b>
          <p>
            Staff will check the bank credit. Please do not pay again. Your
            pickup token will appear here after confirmation.
          </p>
        </section>
      ) : (
        !pending &&
        due && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                await api(path + "/payment", { utr });
                set("");
                tell("Reference submitted for staff review");
              });
            }}
          >
            {o.payment_status === "FAILED" && (
              <p role="alert">
                Staff could not match your payment. Check the reference or speak
                to the counter before sending any more money.
              </p>
            )}
            <section className="upi-panel">
              <h2>Pay {money(o.total_amount)} by UPI</h2>
              <p>
                Scan or save this order’s QR. Check the recipient and the
                prefilled amount of {money(o.total_amount)} in your UPI app
                before paying. If either differs, stop and contact the counter.
              </p>
              {broken ? (
                <p role="alert">QR unavailable. Please contact the counter.</p>
              ) : (
                <a
                  href={base + "/api/" + path + "/qr"}
                  download={"order-" + o.id + ".png"}
                >
                  <img
                    src={base + "/api/" + path + "/qr"}
                    alt="Canteen UPI QR code"
                    onError={() => failed(true)}
                  />
                  Save QR image
                </a>
              )}
            </section>
            <label>
              UPI bank reference (UTR)
              <input
                inputMode="numeric"
                autoComplete="off"
                pattern="[0-9]{12}"
                maxLength={12}
                required
                placeholder="12 digits from payment receipt"
                value={utr}
                onChange={(e) => set(e.target.value.trim())}
              />
            </label>
            <small>
              Only enter the reference after paying. Never share your UPI PIN or
              OTP.
            </small>
            <button disabled={busy || utr.length !== 12}>
              Submit payment reference
            </button>
          </form>
        )
      )}
      <Timeline o={o} />
      {(pending ||
        (!waiting &&
          o.status === "APPROVED" &&
          o.payment_status !== "SUCCESS")) && (
        <button
          className="link"
          disabled={busy}
          onClick={() =>
            confirm("Cancel this order?") &&
            run(() => api(path + "/cancel", {}))
          }
        >
          Cancel order
        </button>
      )}
    </article>
  );
}

export default function Tracking({ id }) {
  const { orders, run, revision } = useStore();
  const [past, set] = useState(null);
  const current = orders.find((o) => o.id === id);
  useEffect(() => {
    if (!id || current) return;
    const c = new AbortController();
    run(
      async () => set(await api("orders/" + id, undefined, "GET", c.signal)),
      false,
    );
    return () => c.abort();
  }, [id, current, revision]);
  if (current)
    return (
      <div className="narrow">
        <Track key={current.id} o={current} />
      </div>
    );
  if (id)
    return (
      <article className="narrow">
        {past?.id === id && (
          <>
            <Status o={past} />
            <h2>Order #{id}</h2>
            <p>
              {past.rejection_reason ||
                (past.status === "COLLECTED"
                  ? "Collected at the counter."
                  : "This order is no longer in the queue.")}
            </p>
            <Lines o={past} />
            <strong>{money(past.total_amount)}</strong>
            <Timeline o={past} />
            <Review o={past} />
          </>
        )}
        <button className="soft" onClick={() => go("orders/history")}>
          Order #{id} - View outcome in history
        </button>
        <button onClick={() => go("menu")}>Back to menu</button>
      </article>
    );
  const sorted = [...orders].sort(
    (a, b) => Number(b.status === "READY") - Number(a.status === "READY"),
  );
  return !orders.length ? (
    <Empty>
      No active orders.<button onClick={() => go("menu")}>Browse dishes</button>
    </Empty>
  ) : (
    <div className="grid">
      {sorted.map((o) => (
        <Track key={o.id} o={o} />
      ))}
    </div>
  );
}
