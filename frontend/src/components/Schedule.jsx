import { useState } from "react";
import { useResource } from "../hooks/useResource";
import { useStore } from "../context/Store";
import { api } from "../api/client";
export function local(t, zone) {
  return new Date(t).toLocaleString("en-IN", {
    timeZone: zone,
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}
export function Slot({ items, value, onChange }) {
  const { cfg } = useStore();
  const slots = useResource("pickup-slots", { items });
  const selected = slots?.find((s) => s.pickup === value && s.remaining);
  return (
    <>
      <label>
        Pickup time · {cfg.zone}
        <select
          value={selected ? value : ""}
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="">
            {!slots
              ? "Loading…"
              : slots.length
                ? "Choose a time"
                : "No slots available"}
          </option>
          {slots?.map((s) => (
            <option key={s.pickup} value={s.pickup} disabled={!s.remaining}>
              {local(s.pickup, cfg.zone)} ·{" "}
              {s.remaining ? s.remaining + " left" : "Full"}
            </option>
          ))}
        </select>
      </label>
      {selected ? (
        <small>
          Kitchen release planned for {local(selected.release, cfg.zone)}. Times
          are estimates and require staff approval.
        </small>
      ) : value && slots ? (
        <em>Time unavailable. Choose again.</em>
      ) : null}
    </>
  );
}
export function Reschedule({ o }) {
  const { admin, busy, run, tell, cfg } = useStore(),
    [time, set] = useState(""),
    [open, toggle] = useState(false);
  if (
    !o.scheduled_pickup_at ||
    o.released_at ||
    !["APPROVED", "PENDING_APPROVAL"].includes(o.status)
  )
    return null;
  function save(pickup) {
    run(async () => {
      await api("orders/" + o.id + "/reschedule", { pickup });
      set("");
      toggle(false);
      tell(admin ? "Proposal sent" : "Pickup time changed");
    });
  }
  return (
    <>
      {o.proposed_pickup_at && (
        <p>
          Proposed pickup · {local(o.proposed_pickup_at, cfg.zone)}{" "}
          {!admin && (
            <button disabled={busy} onClick={() => save(o.proposed_pickup_at)}>
              Accept time
            </button>
          )}
        </p>
      )}
      <button className="link" onClick={() => toggle(!open)}>
        {admin ? "Propose new time" : "Reschedule"}
      </button>
      {open && (
        <>
          <Slot
            items={o.items.map(({ menu_item_id, quantity }) => ({
              menu_item_id,
              quantity,
            }))}
            value={time}
            onChange={set}
          />
          <button disabled={!time || busy} onClick={() => save(time)}>
            {admin ? "Send proposal" : "Confirm time"}
          </button>
        </>
      )}
    </>
  );
}
