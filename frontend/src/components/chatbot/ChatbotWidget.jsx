import { useState, useEffect, useRef } from "react";
import { Bot, Minus, X, Trash2, Send, MessageCircle } from "lucide-react";
import { useStore } from "../../context/Store";
import { useCart } from "../../context/Cart";
import { api, money, go } from "../../api/client";
import Dish from "../Dish";
import "./chat.css";

const intro =
  "Hi! I'm your Trayline Assistant. I can help you find food, plan meals within your budget, track orders, and check your rewards.";
const questions = [
  "What food is available today?",
  "Show food under Rs. 50.",
  "Which food has the highest rating?",
  "Suggest a meal under Rs. 100.",
  "Track my order.",
  "Check my rewards balance.",
  "Which coupons are expiring soon?",
  "What pickup slots are available?",
];
function Food({ food }) {
  const { menu } = useStore(),
    { cart, change } = useCart();
  const latest = useRef();
  latest.current = { cart, change };
  const item = menu.find((i) => i.id === food.id);
  const [status, set] = useState(""),
    [busy, wait] = useState(false);
  async function add() {
    wait(true);
    try {
      const fresh = await api("menu/" + food.id);
      const { cart, change } = latest.current;
      const qty = (cart[food.id]?.qty || 0) + 1;
      if (!fresh.is_available || qty > Math.min(fresh.stock ?? 20, 20))
        throw Error("Unavailable in that quantity.");
      if (+fresh.price !== +food.price)
        throw Error("Price changed. Check the menu again.");
      if (qty === 1 && Object.keys(cart).length >= 20)
        throw Error("Your cart already contains 20 dishes.");
      change(fresh, qty);
      set(fresh.name + " added · " + qty + " in cart");
    } catch (e) {
      set(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="chat-food">
      <Dish name={food.name} url={item?.image_url} />
      <div>
        <b>
          {food.name} · {money(food.price)}
        </b>
        <small>
          {item?.is_available ? "Available" : "Unavailable"} ·{" "}
          {item?.prep_minutes} min
        </small>
        <small>
          {item?.rating_count
            ? Number(item.rating).toFixed(1) + " ★ (" + item.rating_count + ")"
            : "Not rated yet"}
        </small>
      </div>
      <button disabled={busy || !item?.is_available} onClick={add}>
        Add to Cart
      </button>
      {status && <small role="status">{status}</small>}
    </div>
  );
}
export default function ChatbotWidget() {
  const { cfg, live } = useStore();
  const [open, show] = useState(false),
    [messages, set] = useState([]),
    [input, type] = useState(""),
    [busy, wait] = useState(false);
  const panel = useRef(),
    log = useRef(),
    field = useRef(),
    pending = useRef(),
    launcher = useRef();
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (open) {
      panel.current.showModal();
      field.current.focus();
    }
  }, [open]);
  useEffect(() => {
    if (open) log.current.scrollTop = log.current.scrollHeight;
  }, [open, messages, busy]);
  function close() {
    panel.current.close();
    show(false);
    launcher.current?.focus();
  }
  function clear() {
    pending.current?.abort();
    pending.current = null;
    wait(false);
    set([]);
    type("");
    field.current?.focus();
  }
  async function send(value, retry = false) {
    const message = value.trim();
    if (!message || pending.current) return;
    const c = new AbortController();
    pending.current = c;
    set((m) =>
      retry ? m.slice(0, -1) : [...m, { mine: true, text: message }],
    );
    if (!retry) type("");
    wait(true);
    try {
      const result = await api(
        "chatbot/message",
        { message },
        "POST",
        c.signal,
      );
      if (!c.signal.aborted) set((m) => [...m, result]);
    } catch (e) {
      if (!c.signal.aborted)
        set((m) => [...m, { text: e.message, retry: message }]);
    } finally {
      if (pending.current === c) {
        pending.current = null;
        wait(false);
        field.current?.focus();
      }
    }
  }
  if (!cfg.chatbot) return null;
  return (
    <>
      <button
        ref={launcher}
        className="chat-launch"
        aria-label="Ask Trayline Assistant"
        title="Ask Trayline Assistant"
        aria-expanded={open}
        onClick={() => show(true)}
      >
        <MessageCircle />
      </button>
      {open && (
        <dialog
          ref={panel}
          className="chat-window"
          aria-label="Trayline Assistant"
          onCancel={(e) => {
            e.preventDefault();
            close();
          }}
        >
          <div className="chat-head">
            <Bot />
            <div>
              <b>Trayline Assistant</b>
              <small>{live ? "● Live menu" : "Reconnecting"}</small>
            </div>
            <button
              className="icon"
              aria-label="Clear conversation"
              onClick={clear}
            >
              <Trash2 size={17} />
            </button>
            <button
              className="icon"
              aria-label="Minimize assistant"
              onClick={close}
            >
              <Minus size={18} />
            </button>
            <button
              className="icon"
              aria-label="Close assistant"
              onClick={close}
            >
              <X size={18} />
            </button>
          </div>
          <div ref={log} className="chat-log" role="log" aria-live="polite">
            <p>{intro}</p>
            {!messages.length && (
              <div className="chat-questions">
                {questions.map((q) => (
                  <button key={q} onClick={() => send(q)}>
                    {q}
                  </button>
                ))}
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={m.mine ? "chat-mine" : "chat-answer"}>
                <p>{m.text}</p>
                {m.foods?.map((f) => (
                  <Food key={f.id} food={f} />
                ))}
                {m.route && (
                  <button
                    className="link"
                    onClick={() => {
                      close();
                      go(m.route);
                    }}
                  >
                    Open {m.route.split("/")[0]} →
                  </button>
                )}
                {m.retry && i === messages.length - 1 && (
                  <button onClick={() => send(m.retry, true)}>Retry</button>
                )}
              </div>
            ))}
            {busy && <small role="status">Checking…</small>}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <textarea
              ref={field}
              aria-label="Ask about your canteen"
              rows={1}
              placeholder="Ask about your canteen…"
              maxLength={500}
              value={input}
              onChange={(e) => type(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  send(input);
                }
              }}
            />
            <button aria-label="Send message" disabled={busy || !input.trim()}>
              <Send size={18} />
            </button>
          </form>
        </dialog>
      )}
    </>
  );
}
