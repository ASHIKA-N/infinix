import { local } from "../../components/Schedule";
import { api, label, money, go } from "../../api/client";
import { useStore } from "../../context/Store";
import { useList } from "../../hooks/useResource";
import { Lines, Status, Empty } from "../../components/Shared";
import { Reschedule } from "../../components/Schedule";
import { Comments, Dates, Pager } from "../Rewards";
export function Scheduled() {
  const { busy, run, cfg } = useStore(),
    list = useList("admin/scheduled-orders", 50, { archive: "false" });

  const rows = list.data;
  const minutes = (o) =>
    Math.ceil((new Date(o.kitchen_release_at) - Date.now()) / 60000);
  return (
    <>
      <div className="tools">
        <select aria-label="Scheduled order filter" {...list.bind("view")}>
          {Object.entries({
            "": "All active",
            today: "Today",
            upcoming: "Upcoming",
            awaiting: "Awaiting payment",
            confirmed: "Confirmed",
            released: "Released",
            risk: "Overdue or at risk",
            cancelled: "Cancelled",
          }).map(([v, k]) => (
            <option key={v} value={v}>
              {k}
            </option>
          ))}
        </select>
        <small>
          {rows?.filter((o) => !o.released_at && o.status !== "CANCELLED")
            .length || 0}{" "}
          awaiting release on this page
        </small>
      </div>
      {!rows?.length && <Empty>No matching scheduled orders.</Empty>}
      <div className="grid">
        {rows?.map((o) => (
          <article key={o.id}>
            <div className="row">
              <b>
                #{o.id} · {o.customer_name}
              </b>
              <Status o={o} />
            </div>
            <small>Placed {local(o.created_at, cfg.zone)}</small>
            {!o.released_at && o.status !== "CANCELLED" && (
              <b className={minutes(o) <= 10 ? "status" : ""}>
                {minutes(o) <= 0
                  ? "Release due"
                  : minutes(o) + " min until release"}
              </b>
            )}
            <Lines o={o} />
            <b>
              {money(o.total_amount)} · {label(o.payment_status)} {o.token_code}
            </b>
            <Reschedule o={o} />
            {o.status !== "CANCELLED" &&
              (!o.token_code ? (
                <button onClick={() => go("incoming")}>Review incoming</button>
              ) : !o.released_at ? (
                <button
                  disabled={busy}
                  onClick={() =>
                    confirm("Release to the kitchen immediately?") &&
                    run(() => api("admin/orders/" + o.id + "/release", {}))
                  }
                >
                  Release early
                </button>
              ) : (
                <a href="#/kitchen">View kitchen</a>
              ))}
          </article>
        ))}
      </div>
      <Pager list={list} count={list.data?.length || 0} />
    </>
  );
}
export function Analytics() {
  const { cfg } = useStore(),
    list = useList("admin/feedback", 20, { start: cfg.date, end: cfg.date }),
    d = list.data;
  return (
    <>
      <div className="tools">
        <Dates bind={list.bind} />
        <input
          placeholder="Search comments"
          aria-label="Search comments"
          {...list.bind("search")}
        />
        <input
          placeholder="Dish name"
          aria-label="Dish"
          {...list.bind("food")}
        />
        <select aria-label="Overall stars" {...list.bind("stars")}>
          <option value="">All ratings</option>
          {[1, 2, 3, 4, 5].map((n) => (
            <option key={n} value={n}>
              {n} ★
            </option>
          ))}
        </select>
      </div>
      {d && (
        <>
          <div className="metrics dashboard">
            {Object.entries(d.averages).map(([k, v]) => (
              <div key={k}>
                {label(k)} ({d.counts[k]})
                <b>{v ? Number(v).toFixed(2) + " ★" : "—"}</b>
              </div>
            ))}
            <div>
              Rewards issued<b>{money(d.rewards)}</b>
            </div>
          </div>
          <article>
            <h2>Overall ratings</h2>
            {[5, 4, 3, 2, 1].map((n) => (
              <div className="row" key={n}>
                {n} ★{" "}
                <progress
                  value={d.distribution[n] || 0}
                  max={Math.max(1, ...Object.values(d.distribution))}
                />
                {d.distribution[n] || 0}
              </div>
            ))}
          </article>
          <h2>Dish ratings · highest to lowest</h2>
          {d.items.map((i) => (
            <p key={i.id}>
              {i.name} · {Number(i.stars).toFixed(2)} ★ ({i.count})
            </p>
          ))}
          <h2>Recent feedback</h2>
          {!d.recent.length && <Empty>No feedback in this range.</Empty>}
          <Comments rows={d.recent} />
          <Pager list={list} count={d.recent.length} />
        </>
      )}
    </>
  );
}
export function Policy() {
  const { rules, run, tell, busy, cfg } = useStore();
  const fields = Object.entries(rules).filter(
    ([k]) => !["max_files", "max_pages", "max_mb"].includes(k),
  );
  return (
    <article className="narrow">
      <h2>Rewards and pickup</h2>
      <p>
        Changes apply to new awards and bookings. Use one entry per line for
        lists. Block times in {cfg.zone} using YYYY-MM-DDTHH:mm. A horizon of
        zero allows today only.
      </p>
      <form
        key={JSON.stringify(rules)}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.target),
            data = {};
          for (const [key, v] of fields) {
            const raw = f.get(key);
            data[key] =
              typeof v === "boolean"
                ? !!raw
                : Array.isArray(v)
                  ? raw
                      .split("\n")
                      .map((x) => x.trim())
                      .filter(Boolean)
                  : raw;
          }
          run(async () => {
            await api("admin/reward-settings", data, "PATCH");
            tell("Rewards and pickup saved");
          });
        }}
      >
        {fields.map(([k, v]) => (
          <label key={k}>
            {label(k)}{" "}
            {typeof v === "boolean" ? (
              <input type="checkbox" name={k} defaultChecked={v} />
            ) : Array.isArray(v) ? (
              <textarea name={k} defaultValue={v.join("\n")} />
            ) : (
              <input
                name={k}
                required
                type="number"
                step={
                  ["maximum_reward", "feedback_amount"].includes(k)
                    ? ".01"
                    : "1"
                }
                defaultValue={v}
              />
            )}
          </label>
        ))}
        <button disabled={busy}>Save rewards and pickup</button>
      </form>
    </article>
  );
}
