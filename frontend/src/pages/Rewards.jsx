import { useState } from "react";
import { useStore } from "../context/Store";
import { api, base, money, date, go, label } from "../api/client";
import { useList, useResource } from "../hooks/useResource";
import { Empty } from "../components/Shared";

export function Pager({ list, count }) {
  const { offset, size, move } = list;
  if (!offset && count < size) return null;
  return (
    <div className="tools">
      <button disabled={!offset} onClick={() => move(-1)}>
        Previous
      </button>
      Page {offset / size + 1}
      <button disabled={count < size} onClick={() => move(1)}>
        Next
      </button>
    </div>
  );
}
export function Dates({ bind }) {
  return (
    <>
      <label>
        From
        <input type="date" {...bind("start")} />
      </label>
      <label>
        Through
        <input type="date" {...bind("end")} />
      </label>
    </>
  );
}
function Filters({ list, values }) {
  const { admin } = useStore();
  return (
    <>
      {admin && (
        <input
          placeholder="Student name or email"
          aria-label="Search students"
          {...list.bind("search")}
        />
      )}
      <select aria-label="Filter status" {...list.bind("status")}>
        <option value="">All statuses</option>
        {values.map((v) => (
          <option key={v} value={v}>
            {label(v)}
          </option>
        ))}
      </select>
    </>
  );
}
function expiry(t, zone) {
  return (
    new Date(t).toLocaleString("en-IN", {
      timeZone: zone,
      dateStyle: "medium",
      timeStyle: "short",
    }) +
    " " +
    zone
  );
}
export function Wallet() {
  const { admin, run, busy, cfg } = useStore();
  const list = useList(admin ? "admin/rewards" : "rewards/wallet", 30),
    w = list.data;
  return (
    <>
      <div className="tools">
        <Filters
          list={list}
          values={["ACTIVE", "RESERVED", "USED", "EXPIRED", "REVOKED"]}
        />
        {admin && (
          <>
            <select aria-label="Source" {...list.bind("source")}>
              <option value="">All sources</option>
              <option>ACHIEVEMENT</option>
              <option>FEEDBACK</option>
            </select>
            <Dates bind={list.bind} />
          </>
        )}
      </div>
      {w && (
        <>
          <div className="metrics dashboard">
            {[
              "available",
              "reserved",
              "earned",
              "redeemed",
              "expired",
              "revoked",
            ].map((k) => (
              <div key={k}>
                {label(k)}
                <b>{money(w[k])}</b>
              </div>
            ))}
          </div>
          <p>
            {admin && (
              <>
                Issued for achievements {money(w.issued.ACHIEVEMENT || 0)} and
                feedback {money(w.issued.FEEDBACK || 0)}
                <br />
              </>
            )}{" "}
            Available from achievements {money(w.balances.ACHIEVEMENT || 0)} ·
            Feedback {money(w.balances.FEEDBACK || 0)}
          </p>
          {!w.coupons.length && <Empty>No rewards here yet.</Empty>}
          <div className="grid">
            {w.coupons.map((c) => (
              <article key={c.id}>
                <div className="row">
                  <strong>{money(c.available)} available</strong>
                  <span className="status">{label(c.status)}</span>
                </div>
                {admin && <b>{c.email}</b>}
                <h3>
                  {label(c.source)} #{c.reference}
                </h3>
                <small>
                  Coupon {c.code.slice(0, 10)} · {money(c.amount)} issued{" "}
                  {date(c.issued)}
                </small>
                <b>Expiry · {expiry(c.expires, cfg.zone)}</b>
                {c.available > 0 &&
                  new Date(c.expires) - Date.now() < 604800000 && (
                    <em>
                      Expires in{" "}
                      {Math.ceil((new Date(c.expires) - Date.now()) / 86400000)}{" "}
                      day(s)
                    </em>
                  )}
                {!!c.reserved && <p>{money(c.reserved)} held for orders</p>}
                {c.reason && <p>{c.reason}</p>}
                <details>
                  <summary>Transaction history</summary>
                  {c.ledger.map((e) => (
                    <p key={e.id}>
                      {label(e.kind)} · {money(e.amount)}{" "}
                      {e.order_id && " · Order #" + e.order_id}
                      <small>
                        {date(e.at)} · {e.reason}
                      </small>
                    </p>
                  ))}
                </details>
                {admin && c.status === "ACTIVE" && (
                  <button
                    disabled={busy}
                    className="link"
                    onClick={() => {
                      const reason = prompt(
                        "Why revoke the unused balance? Enter at least 5 characters.",
                      );
                      if (reason)
                        run(() =>
                          api("admin/rewards/" + c.id + "/revoke", { reason }),
                        );
                    }}
                  >
                    Revoke remaining credit
                  </button>
                )}
              </article>
            ))}
          </div>
          <Pager list={list} count={w.coupons.length} />
        </>
      )}
    </>
  );
}
function Submit({ claim: c }) {
  const { rules, cfg, run, busy, tell } = useStore();
  if (!rules.achievements) return <Empty>Applications are paused.</Empty>;
  return (
    <article className="narrow">
      <h2>{c ? "Update application" : "Submit an achievement"}</h2>
      <p>
        Staff verify your proof and decide the award. Upload only documents
        needed for this activity. Leave out medical records and unrelated
        personal information.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.target);
          run(async () => {
            const files = form.getAll("files");
            if (files.length > rules.max_files)
              throw Error("Choose up to " + rules.max_files + " files.");
            for (const file of files) {
              if (!file.size) throw Error(file.name + " is empty.");
              if (file.size > rules.max_mb * 1024 ** 2)
                throw Error(file.name + " exceeds " + rules.max_mb + " MB.");
            }
            const result = await api(
              "achievements" + (c ? "/" + c.id + "/resubmit" : ""),
              form,
            );
            go("rewards/claims/" + result.id);
            tell("Submitted for verification");
          });
        }}
      >
        <label>
          Activity title
          <input
            required
            minLength={4}
            maxLength={120}
            name="title"
            defaultValue={c?.title}
          />
        </label>
        <label>
          Category
          <select name="category" defaultValue={c?.category}>
            {rules.categories.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <label>
          Activity date
          <input
            type="date"
            required
            max={cfg.date}
            name="activity_date"
            defaultValue={c?.activity_date}
          />
        </label>
        <label>
          Description
          <textarea
            required
            minLength={10}
            maxLength={2000}
            name="description"
            defaultValue={c?.description}
          />
        </label>
        <label>
          Additional information
          <input name="extra" maxLength={500} defaultValue={c?.extra} />
        </label>
        <label>
          Upload proof
          <input type="file" required multiple name="files" />
        </label>
        <small>
          One file is enough. Upload photos, single-page or longer PDFs, or
          other supporting files. Up to {rules.max_files} files, {rules.max_mb}{" "}
          MB each. No executable files or scripts.
        </small>
        <button disabled={busy}>Submit for verification</button>
      </form>
    </article>
  );
}
function Decision({ c }) {
  const { rules, run, busy } = useStore(),
    [status, set] = useState("APPROVED");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const data = Object.fromEntries(new FormData(e.target));
        if (
          confirm(
            label(status) +
              " for " +
              c.email +
              (data.amount ? " · " + money(data.amount) : "") +
              "?",
          )
        )
          run(() => api("admin/achievements/" + c.id + "/review", data));
      }}
    >
      <label>
        Decision
        <select
          name="status"
          value={status}
          onChange={(e) => set(e.target.value)}
        >
          <option value="APPROVED">Approve</option>
          <option value="RESUBMISSION_REQUIRED">Request resubmission</option>
          <option value="REJECTED">Reject</option>
        </select>
      </label>
      {status === "APPROVED" && (
        <>
          <label>
            Reward amount (₹)
            <input
              name="amount"
              type="number"
              step=".01"
              min=".01"
              max={rules.maximum_reward}
              required
            />
          </label>
          <label>
            Validity in days
            <input
              name="days"
              type="number"
              min="1"
              max="3650"
              required
              defaultValue={rules.achievement_days}
            />
          </label>
        </>
      )}
      <label>
        Notes for student
        <textarea
          name="notes"
          required={status !== "APPROVED"}
          minLength={status === "APPROVED" ? 0 : 5}
          maxLength={500}
        />
      </label>
      <button disabled={busy}>Save decision</button>
    </form>
  );
}
export function Claims({ id }) {
  const { admin, run, busy, cfg } = useStore(),
    list = useList(admin ? "admin/achievements" : "achievements"),
    detail = useResource(id ? "achievements/" + id : null);
  const rows = id ? (detail ? [detail] : []) : list.data;
  return (
    <>
      {id ? (
        <a href={admin ? "#/requests" : "#/rewards/claims"}>All applications</a>
      ) : (
        <div className="tools">
          <Filters
            list={list}
            values={[
              "PENDING_VERIFICATION",
              "RESUBMISSION_REQUIRED",
              "APPROVED",
              "REJECTED",
              "WITHDRAWN",
            ]}
          />
        </div>
      )}
      {rows && !rows.length && <Empty>No matching applications.</Empty>}
      <div className="grid">
        {rows?.map((c) => (
          <article key={c.id}>
            <div className="row">
              <small>
                #{c.id} · {date(c.submitted)}
              </small>
              <span className="status">{label(c.status)}</span>
            </div>
            <h2>{c.title}</h2>
            {admin && (
              <b>
                {c.student} · {c.email}
              </b>
            )}
            <small>
              {c.category} · {c.activity_date}
            </small>
            <p>
              {c.description} {c.extra}
            </p>
            {c.documents.map((d) => (
              <div key={d.id}>
                <a
                  href={
                    base + "/api/achievements/" + c.id + "/documents/" + d.id
                  }
                >
                  {d.name} · {Math.ceil(d.size / 1024)} KB
                </a>
                {admin && d.mime.startsWith("image/") && (
                  <details>
                    <summary>Preview image</summary>
                    <img
                      loading="lazy"
                      style={{ width: "100%" }}
                      src={
                        base +
                        "/api/admin/achievements/" +
                        c.id +
                        "/documents/" +
                        d.id +
                        "/preview"
                      }
                      alt="Submitted proof"
                    />
                  </details>
                )}
                {d.duplicate && <em>Also submitted on another application</em>}
              </div>
            ))}
            {c.notes && <p>Reviewer · {c.notes}</p>}
            {c.amount && (
              <b>
                {money(c.amount)} credited · Expires{" "}
                {expiry(c.expires, cfg.zone)}
              </b>
            )}
            <details>
              <summary>Application history</summary>
              {c.audit.map((v, i) => (
                <p key={i}>
                  {date(v.at)} · {label(v.status)} {v.notes}{" "}
                  {admin && " · User #" + v.actor}
                </p>
              ))}
              {c.related?.map((v) => (
                <p key={v.id}>
                  <a href={"#/requests/" + v.id}>
                    #{v.id} {v.title}
                  </a>{" "}
                  · {label(v.status)}
                </p>
              ))}
            </details>
            {admin && c.status === "PENDING_VERIFICATION" && <Decision c={c} />}
            {!admin && c.status === "RESUBMISSION_REQUIRED" && (
              <Submit claim={c} />
            )}
            {!admin &&
              ["PENDING_VERIFICATION", "RESUBMISSION_REQUIRED"].includes(
                c.status,
              ) && (
                <button
                  className="link"
                  disabled={busy}
                  onClick={() =>
                    confirm("Withdraw this application?") &&
                    run(() => api("achievements/" + c.id + "/withdraw", {}))
                  }
                >
                  Withdraw
                </button>
              )}
          </article>
        ))}
      </div>
      {!id && <Pager list={list} count={rows?.length || 0} />}
    </>
  );
}
export function Comments({ rows }) {
  const { admin } = useStore();
  return (
    <div className="grid">
      {rows.map((f) => (
        <article key={f.id}>
          <small>
            Order #{f.order_id} · {date(f.created)}
          </small>
          <b>Overall {f.overall} ★</b>
          <p>{f.comment}</p>
          {f.reviews.map((r) => (
            <p key={r.line_id}>
              {r.name} · {r.stars} ★ {r.comment}
            </p>
          ))}
          {f.reward && <small>{money(f.reward)} earned</small>}
          {!admin && <a href={"#/orders/" + f.order_id}>View or edit</a>}
        </article>
      ))}
    </div>
  );
}
function Reviews() {
  const list = useList("feedback");
  return (
    <>
      {list.data?.length === 0 && (
        <Empty>Rate a collected order from Order history.</Empty>
      )}
      <Comments rows={list.data || []} />
      <Pager list={list} count={list.data?.length || 0} />
    </>
  );
}
export default function Rewards({ route }) {
  const [, , page = "", id] = route.split("/");
  return (
    <>
      <h1>Rewards</h1>
      <div className="tabs">
        {Object.entries({
          "": "Wallet",
          earn: "Earn rewards",
          claims: "Applications",
          reviews: "My reviews",
        }).map(([k, v]) => (
          <button
            key={k}
            aria-pressed={k === page}
            onClick={() => go("rewards" + (k ? "/" + k : ""))}
          >
            {v}
          </button>
        ))}
      </div>
      {page === "earn" ? (
        <Submit />
      ) : page === "claims" ? (
        <Claims id={id} />
      ) : page === "reviews" ? (
        <Reviews />
      ) : (
        <Wallet />
      )}
    </>
  );
}
