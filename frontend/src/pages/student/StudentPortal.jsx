import { useState, useRef } from "react";
import {
  Plus,
  Minus,
  Search,
  Trash2,
  Clock3,
  ArrowRight,
  ShoppingBag,
} from "lucide-react";
import { useStore } from "../../context/Store";
import { CartProvider, useCart } from "../../context/Cart";
import { api, go, money } from "../../api/client";
import { Empty, History } from "../../components/Shared";
import Dish from "../../components/Dish";
import ChatbotWidget from "../../components/chatbot/ChatbotWidget";
import Tracking from "./Tracking";

import Rewards from "../Rewards";
import { useResource } from "../../hooks/useResource";
import { Slot } from "../../components/Schedule";
function Quantity({ item }) {
  const { cart, change } = useCart(),
    n = cart[item.id]?.qty || 0;
  const max = Math.min(20, item.stock ?? 20);
  if (!n)
    return (
      <button
        disabled={!item.is_available || !max}
        aria-label={"Add " + item.name}
        onClick={() => change(item, 1)}
      >
        <Plus size={16} />
        Add
      </button>
    );
  return (
    <div className="step">
      <button
        aria-label={"Decrease " + item.name}
        onClick={() => change(item, n - 1)}
      >
        <Minus size={16} />
      </button>
      {n}
      <button
        disabled={!item.is_available || n >= max}
        aria-label={"Increase " + item.name}
        onClick={() => change(item, n + 1)}
      >
        <Plus size={16} />
      </button>
    </div>
  );
}
function Menu() {
  const { cfg, menu } = useStore(),
    { count } = useCart();
  const [cat, choose] = useState(""),
    [q, search] = useState(""),
    [available, only] = useState(false),
    [sort, order] = useState(""),
    [diet, select] = useState("");
  const rows = menu.filter(
    (i) =>
      (!cat || i.category === cat) &&
      (!available || i.is_available) &&
      (!diet || i.diet === diet) &&
      (i.name + " " + i.description)
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
  );
  if (["rating", "rating_count", "ordered"].includes(sort))
    rows.sort((a, b) => b[sort] - a[sort]);
  else if (sort === "prep")
    rows.sort((a, b) => a.prep_minutes - b.prep_minutes);
  else if (sort) rows.sort((a, b) => (a.price - b.price) * Number(sort));
  return (
    <>
      <section className="hero">
        <div>
          <small>
            {cfg.open ? "OPEN NOW" : "ORDERING CLOSED"} ·{" "}
            {cfg.opens === cfg.closes
              ? "24 hours"
              : cfg.opens + " – " + cfg.closes}
          </small>
          <h1>{cfg.name}</h1>
          <p>
            {cfg.open
              ? "Choose a dish and track your pickup from here."
              : "You can still browse and track existing orders."}
          </p>
        </div>
        {!!count && (
          <button onClick={() => go("cart")}>
            <ShoppingBag size={18} />
            View cart ({count}) <ArrowRight size={16} />
          </button>
        )}
      </section>
      <div className="tools">
        <label className="search">
          <Search size={19} />
          <input
            aria-label="Search menu"
            placeholder="Search dishes or ingredients"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <select aria-label="Price sort" onChange={(e) => order(e.target.value)}>
          <option value="">Sort by price</option>
          <option value="1">Low to high</option>
          <option value="-1">High to low</option>
          <option value="rating">Top rated</option>
          <option value="rating_count">Most reviewed</option>
          <option value="prep">Shortest preparation</option>
          <option value="ordered">Most ordered</option>
        </select>
        {menu.some((i) => i.diet) && (
          <select aria-label="Diet" onChange={(e) => select(e.target.value)}>
            <option value="">All diets</option>
            <option>Veg</option>
            <option>Non-veg</option>
          </select>
        )}
        <label>
          <input
            type="checkbox"
            checked={available}
            onChange={(e) => only(e.target.checked)}
          />{" "}
          Available only
        </label>
      </div>
      <div className="tabs">
        {["", ...new Set(menu.map((i) => i.category))].map((c) => (
          <button key={c} aria-pressed={cat === c} onClick={() => choose(c)}>
            {c || "All dishes"}
          </button>
        ))}
      </div>
      {!rows.length && (
        <Empty>No matching dishes. Try another search or category.</Empty>
      )}
      <div className="grid food">
        {rows.map((i, k) => (
          <article key={i.id} className={!i.is_available ? "sold" : ""}>
            <div className={"photo shade" + (k % 4)}>
              <Dish name={i.name} url={i.image_url} />
            </div>
            <div className="row">
              <small>
                {i.category} {i.diet && " · " + i.diet}
              </small>
              <small>
                <Clock3 size={14} /> {i.prep_minutes} min
              </small>
            </div>
            <h2>{i.name}</h2>
            <small>
              {i.rating_count
                ? Number(i.rating).toFixed(1) +
                  " ★ (" +
                  i.rating_count +
                  " verified)"
                : "Not rated yet"}
            </small>
            <p>{i.description}</p>
            <div className="row">
              <strong>{money(i.price)}</strong>
              {i.is_available ? <Quantity item={i} /> : <em>Unavailable</em>}
            </div>
          </article>
        ))}
      </div>
    </>
  );
}
function Checkout() {
  const { rows, change, set, count, cart } = useCart(),
    { busy, cfg, run, user, rules } = useStore();
  const wallet = useResource("rewards/wallet");
  const [amount, apply] = useState(""),
    [later, schedule] = useState(false),
    [pickup, select] = useState("");
  const [mode, choose] = useState(cfg.upi ? "UPI" : "COUNTER"),
    [warn, note] = useState("");
  const estimate = useResource(
    Number(amount) > 0 && Number(amount) <= wallet?.available
      ? "rewards/estimate?amount=" + encodeURIComponent(amount)
      : null,
  );
  const storageKey = "trayline.checkout." + user.id;
  const key = useRef(JSON.parse(sessionStorage.getItem(storageKey) || "{}"));
  if (!rows.length)
    return (
      <Empty>
        Your cart is empty.
        <button onClick={() => go("menu")}>Browse menu</button>
      </Empty>
    );
  const valid = rows.every(
    (l) => l.item?.is_available && (l.item.stock ?? 20) >= l.qty,
  );
  const total =
    rows.reduce(
      (n, l) => n + Math.round(100 * Number(l.item?.price || 0)) * l.qty,
      0,
    ) / 100;
  const max = Math.min(total, Number(wallet?.available || 0)),
    discount = Number(amount),
    due = (Math.round(total * 100) - Math.round(discount * 100)) / 100;
  const advance = later && !rules.scheduled_counter;
  const payment = advance ? "UPI" : mode;
  const extra = {
    reward_amount: discount,
    order_type: later ? "SCHEDULED" : "ASAP",
    scheduled_pickup_at: later ? pickup : null,
  };
  function checkout() {
    run(async () => {
      const menu = await api("menu");
      const revised = { ...cart };
      let changed = false;
      for (const l of rows) {
        const i = menu.find((x) => x.id === l.id);
        if (!i?.is_available || (i.stock ?? 20) < l.qty)
          throw Error(
            l.name + " no longer available in that quantity. Adjust the cart.",
          );
        if (+i.price !== +l.price) {
          changed = true;
          revised[l.id] = { ...cart[l.id], price: i.price };
        }
      }
      if (changed) {
        set(revised);
        note(
          "Prices changed. Review the revised total and submit again to confirm.",
        );
        return;
      }
      const items = rows.map((l) => ({
        menu_item_id: l.id,
        quantity: l.qty,
        expected_price: l.price,
      }));
      const signature = JSON.stringify([payment, items, extra]);
      if (key.current.signature !== signature)
        key.current = { signature, value: crypto.randomUUID() };
      sessionStorage.setItem(storageKey, JSON.stringify(key.current));
      const o = await api("orders", {
        method: payment,
        ...extra,
        items,
        key: key.current.value,
      });
      sessionStorage.removeItem(storageKey);
      set({});
      go("orders/" + o.id);
    });
  }
  return (
    <div className="split">
      <article>
        <div className="row">
          <h2>{count} items</h2>
          <button className="link" onClick={() => set({})}>
            Clear cart
          </button>
        </div>
        {rows.map((l) => (
          <div key={l.id} className="row line">
            <div>
              <b>{l.name}</b>
              <small>{money(l.item?.price ?? l.price)} each</small>
              {!l.item?.is_available ||
              (l.item.stock != null && l.item.stock < l.qty) ? (
                <em>Adjust or remove</em>
              ) : (
                +l.price !== +l.item.price && <em>Price changed</em>
              )}
            </div>
            {l.item && <Quantity item={l.item} />}
            <b>{money(l.qty * Number(l.item?.price || 0))}</b>
            <button
              className="icon"
              aria-label={"Remove " + l.name}
              onClick={() => change(l, 0)}
            >
              <Trash2 size={18} />
            </button>
          </div>
        ))}
      </article>
      <article>
        <h2>Checkout</h2>
        <div className="row">
          Subtotal <b>{money(total)}</b>
        </div>
        {wallet && (
          <>
            <h3>Apply Trayline Rewards</h3>
            <small>Rewards available {money(wallet.available)}</small>
            {(max > 0 || amount) && (
              <>
                <label>
                  Use rewards (₹)
                  <input
                    type="number"
                    value={amount}
                    min="0"
                    max={max}
                    step=".01"
                    placeholder="0.00"
                    onChange={(e) => apply(e.target.value)}
                  />
                </label>
                <button
                  className="soft"
                  onClick={() => apply(amount ? "" : String(max))}
                >
                  {amount ? "Remove rewards" : "Apply " + money(max)}
                </button>
                <small>
                  Earliest expiry first.{" "}
                  {!rules.combined && "One coupon per order."}{" "}
                  {!rules.partial && "Whole coupons only."}
                </small>
              </>
            )}
          </>
        )}
        {rules.scheduling && (
          <>
            <div className="tabs">
              <button aria-pressed={!later} onClick={() => schedule(false)}>
                ASAP
              </button>
              <button aria-pressed={later} onClick={() => schedule(true)}>
                Schedule pickup
              </button>
            </div>
            {later && (
              <Slot
                value={pickup}
                onChange={select}
                items={rows.map((l) => ({
                  menu_item_id: l.id,
                  quantity: l.qty,
                }))}
              />
            )}
          </>
        )}
        {due > 0 ? (
          <label>
            Payment after approval
            <select value={payment} onChange={(e) => choose(e.target.value)}>
              {cfg.upi && <option value="UPI">UPI QR</option>}
              {cfg.counter && !advance && (
                <option value="COUNTER">Pay at counter</option>
              )}
            </select>
          </label>
        ) : due === 0 ? (
          <b>Fully covered by rewards</b>
        ) : null}
        {advance && due > 0 && (
          <small>Scheduled pickup requires advance payment.</small>
        )}
        {estimate?.map((p) => (
          <small key={p.code}>
            {p.source} · {money(p.amount)} from {p.code.slice(0, 10)}
          </small>
        ))}
        {discount > 0 && (
          <div className="row">
            Rewards <b>-{money(discount)}</b>
            <small>
              Remaining{" "}
              {money(
                Math.max(
                  0,
                  (Math.round((wallet?.available || 0) * 100) -
                    Math.round(discount * 100)) /
                    100,
                ),
              )}
            </small>
          </div>
        )}
        {discount > max || discount < 0 ? (
          <em>Enter up to {money(max)}.</em>
        ) : null}
        {(later || discount > 0) && (
          <small>
            Reservation lasts {rules.hold_minutes} minutes pending approval and
            checkout.
          </small>
        )}
        <div className="row">
          <strong>Total</strong>
          <strong>{money(Math.max(0, due))}</strong>
        </div>
        {warn && <p role="alert">{warn}</p>}
        <button
          disabled={
            busy ||
            !valid ||
            !cfg.open ||
            (due > 0 && !cfg[payment.toLowerCase()]) ||
            discount > max ||
            discount < 0 ||
            (later && (!pickup || !rules.scheduling)) ||
            rows.length > 20
          }
          onClick={checkout}
        >
          {cfg.open ? "Submit order" : "Ordering closed"}
        </button>
        {rows.length > 20 && <em>Maximum 20 different dishes per order.</em>}
      </article>
    </div>
  );
}
function Pages({ page, route }) {
  const { user, logout, run, tell } = useStore(),
    { set, count } = useCart();
  function reorder(o) {
    if (count && !confirm("Replace the current cart with this order?")) return;
    run(async () => {
      const menu = await api("menu"),
        next = {},
        skipped = [];
      for (const line of o.items) {
        const i = menu.find((m) => m.id === line.menu_item_id);
        if (!i?.is_available || (i.stock ?? 20) < line.quantity) {
          skipped.push(line.item_name);
          continue;
        }
        next[i.id] = { name: i.name, qty: line.quantity, price: i.price };
      }
      if (skipped.length) tell("Unavailable: " + skipped.join(", "));
      if (Object.keys(next).length) {
        set(next);
        go("cart");
      }
    });
  }
  if (page === "rewards") return <Rewards route={route} />;
  if (page === "menu") return <Menu />;
  if (page === "cart")
    return (
      <>
        <h1>Your cart</h1>
        <Checkout />
      </>
    );
  if (page === "profile")
    return (
      <article className="narrow">
        <h1>{user.name}</h1>
        <p>{user.email}</p>
        <small>Student account</small>
        <Preferences id={user.id} />
        <button onClick={() => run(logout, false)}>Log out</button>
      </article>
    );
  const history = route === "#/orders/history";
  return (
    <>
      <h1>My orders</h1>
      <div className="tabs">
        <button aria-pressed={!history} onClick={() => go("orders")}>
          Active orders
        </button>
        <button aria-pressed={history} onClick={() => go("orders/history")}>
          Order history
        </button>
      </div>
      {history ? (
        <History reorder={reorder} />
      ) : (
        <Tracking id={Number(route.split("/")[2])} />
      )}
    </>
  );
}
export default function Student({ page, route, setCount }) {
  return (
    <CartProvider setCount={setCount}>
      <Pages page={page} route={route} />
      <ChatbotWidget />
    </CartProvider>
  );
}

function Preferences({ id }) {
  const key = "trayline.notify." + id;
  const [enabled, set] = useState(
    localStorage.getItem(key) === "yes" &&
      window.Notification?.permission === "granted",
  );
  const [msg, explain] = useState("");
  async function request() {
    if (enabled) {
      localStorage.removeItem(key);
      set(false);
      return;
    }
    try {
      if ((await Notification.requestPermission()) === "granted") {
        localStorage.setItem(key, "yes");
        set(true);
      } else
        explain("Notifications are blocked. Your in-app inbox still works.");
    } catch {
      explain("Browser alerts are unavailable. Your in-app inbox still works.");
    }
  }
  return (
    <>
      <small>
        Browser alerts work while this site is open in the background.
      </small>
      {window.Notification ? (
        <button className="soft" onClick={request}>
          {enabled ? "Disable browser alerts" : "Enable browser alerts"}
        </button>
      ) : (
        <p>In-app alerts only on this browser.</p>
      )}
      {msg && <small>{msg}</small>}
    </>
  );
}
