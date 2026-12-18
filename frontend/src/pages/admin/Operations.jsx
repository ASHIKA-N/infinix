import { useEffect, useState } from "react";
import { api, money, label } from "../../api/client";
import { useStore } from "../../context/Store";
export function Settings() {
  const { cfg, run, busy, tell } = useStore();
  return (
    <article className="narrow">
      <h2>Ordering · {cfg.zone}</h2>
      <p>
        Identical opening and closing times allow all-day service. Pausing stops
        new orders only.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.target));
          for (const key of ["paused", "counter", "upi"])
            data[key] = !!data[key];
          run(async () => {
            await api("admin/settings", data, "PATCH");
            tell("Settings saved");
          });
        }}
      >
        {["name", "opens", "closes", "capacity"].map((k) => (
          <label key={k}>
            {k === "capacity" ? "Parallel kitchen stations" : label(k)}
            <input
              name={k}
              type={
                k === "name" ? "text" : k === "capacity" ? "number" : "time"
              }
              min={k === "capacity" ? 1 : undefined}
              max={k === "capacity" ? 50 : undefined}
              required
              defaultValue={cfg[k]}
            />
          </label>
        ))}
        {Object.entries({
          paused: "Pause new orders",
          counter: "Pay at counter",
          upi: "UPI QR",
        }).map(([k, t]) => (
          <label key={k}>
            <input type="checkbox" name={k} defaultChecked={cfg[k]} />
            {t}
          </label>
        ))}
        <button disabled={busy}>Save settings</button>
      </form>
    </article>
  );
}
export function Reports() {
  const { cfg, run, revision } = useStore();
  const [start, from] = useState(cfg.date),
    [end, to] = useState(cfg.date),
    [data, set] = useState();
  useEffect(() => {
    const c = new AbortController();
    if (start && end)
      run(
        async () =>
          set(
            await api(
              "admin/reports?start=" + start + "&end=" + end,
              undefined,
              "GET",
              c.signal,
            ),
          ),
        false,
      );
    return () => c.abort();
  }, [start, end, revision]);
  const groups = data
    ? {
        "Order outcomes": data.statuses,
        "Payments received (INR)": data.payments,
        "Average minutes": data.minutes,
        "Popular dishes · collected units": data.popular,
        "Order times": data.hours,
        "Order value (INR) and counts": data.amounts,
        "Reward activity (INR)": data.rewards,
        Applications: data.applications,
        Feedback: data.feedback,
        "Scheduled pickup": data.scheduled,
        "Popular slots": data.slots,
      }
    : {};
  const csv = [
    ["Metric", "Name", "Value"],
    ["Orders", "Total", data?.total],
    ...Object.entries(groups).flatMap(([title, obj]) =>
      Object.entries(obj).map(([k, v]) => [title, k, v]),
    ),
  ]
    .map((row) =>
      row
        .map(
          (v) =>
            '"' +
            String(v ?? "")
              .replace(/^[=+@\-\s]/, "'$&")
              .replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
  return (
    <>
      <div className="tools">
        <label>
          From
          <input
            type="date"
            value={start}
            onChange={(e) => {
              set(null);
              from(e.target.value);
            }}
          />
        </label>
        <label>
          Through
          <input
            type="date"
            value={end}
            onChange={(e) => {
              set(null);
              to(e.target.value);
            }}
          />
        </label>
        {data && (
          <a
            download={"trayline-" + start + "-" + end + ".csv"}
            href={"data:text/csv;charset=utf-8," + encodeURIComponent(csv)}
          >
            Export CSV
          </a>
        )}
      </div>
      {data && (
        <>
          <h2>{data.total} orders submitted</h2>
          <div className="grid">
            {Object.entries(groups).map(([title, obj]) => (
              <article key={title}>
                <h2>{title}</h2>
                {!Object.keys(obj).length && (
                  <small>No records in this range</small>
                )}
                {Object.entries(obj).map(([k, v]) => (
                  <div key={k}>
                    <div className="row">
                      <span>{k}</span>
                      <b>
                        {v == null
                          ? "—"
                          : title.startsWith("Payments")
                            ? money(v)
                            : v}
                      </b>
                    </div>
                    {v != null && (
                      <meter
                        aria-label={k}
                        value={v}
                        max={Math.max(1, ...Object.values(obj))}
                      />
                    )}
                  </div>
                ))}
              </article>
            ))}
          </div>
        </>
      )}
    </>
  );
}
