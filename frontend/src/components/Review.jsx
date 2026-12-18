import { useState } from "react";
import { useStore } from "../context/Store";
import { api, money } from "../api/client";
import { Dialog } from "./Shared";
function Stars({ title, name, value, required = false }) {
  return (
    <fieldset className="stars">
      <legend>{title}</legend>
      {[1, 2, 3, 4, 5].map((n) => (
        <label key={n}>
          <input
            type="radio"
            name={name}
            value={n}
            defaultChecked={value === n}
            required={required}
            aria-label={title + " " + n + " stars"}
          />
          <span>★</span>
        </label>
      ))}
    </fieldset>
  );
}
export function Review({ o }) {
  const { run, busy, tell, rules } = useStore(),
    [old, set] = useState(null);
  if (o.status !== "COLLECTED") return null;
  const close = () => set(null);
  return (
    <>
      {o.feedback_id && <small>Feedback submitted</small>}
      <button
        className="soft"
        onClick={() =>
          run(
            async () => set((await api("feedback?order_id=" + o.id))[0] || {}),
            false,
          )
        }
      >
        {o.feedback_id ? "Edit feedback" : "Rate your order"}
      </button>
      {old && (
        <Dialog title={"Order #" + o.id + " feedback"} close={close}>
          <p>
            {!old.id && rules.feedback_rewards
              ? "Earn " +
                money(rules.feedback_amount) +
                " for any rating, valid for " +
                rules.feedback_days +
                " days. "
              : old.id
                ? "Editing does not earn another reward. "
                : ""}
            Only the overall rating is required.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.target);
              const data = { comment: f.get("comment"), reviews: [] };
              for (const k of ["overall", "food", "service", "wait"])
                data[k] = Number(f.get(k)) || null;
              for (const i of o.items) {
                const stars = Number(f.get("line" + i.id)),
                  comment = f.get("text" + i.id);
                if (stars) data.reviews.push({ line_id: i.id, stars, comment });
                else if (comment.trim())
                  return tell("Choose a rating for " + i.item_name);
              }
              run(async () => {
                const result = await api(
                  "orders/" + o.id + "/feedback",
                  data,
                  old.id ? "PATCH" : "POST",
                );
                close();
                tell(
                  !old.id && result.reward
                    ? money(result.reward) + " credited to Rewards"
                    : "Thank you for your feedback",
                );
              });
            }}
          >
            {["overall", "food", "service", "wait"].map((k, i) => (
              <Stars
                key={k}
                name={k}
                title={
                  ["Overall", "Food quality", "Service", "Waiting time"][i]
                }
                value={old[k]}
                required={!i}
              />
            ))}
            <textarea
              name="comment"
              aria-label="Order comment"
              placeholder="What could we improve?"
              maxLength={1000}
              defaultValue={old.comment}
            />
            <h3>Rate individual dishes</h3>
            {o.items.map((i) => {
              const r = old.reviews?.find((r) => r.line_id === i.id);
              return (
                <div key={i.id}>
                  <Stars
                    title={i.item_name}
                    name={"line" + i.id}
                    value={r?.stars}
                  />
                  <input
                    aria-label={i.item_name + " comment"}
                    placeholder="Optional comment"
                    maxLength={1000}
                    name={"text" + i.id}
                    defaultValue={r?.comment}
                  />
                </div>
              );
            })}
            <button disabled={busy}>Save feedback</button>
            <button type="button" className="link" onClick={close}>
              Maybe later
            </button>
          </form>
        </Dialog>
      )}
    </>
  );
}
