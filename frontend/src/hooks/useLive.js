import { useEffect, useState } from "react";
import { base } from "../api/client";
export function useLive(refresh) {
  const [live, setLive] = useState(false);
  useEffect(() => {
    let closed = false,
      socket,
      timer,
      batch,
      poll,
      attempt = 0;
    function sync() {
      clearTimeout(batch);
      batch = setTimeout(refresh, 160);
    }
    function connect() {
      const url = new URL(base + "/ws", location.href);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      socket = new WebSocket(url);
      socket.onopen = () => {
        attempt = 0;
        setLive(true);
        clearInterval(poll);
      };
      socket.onmessage = (e) => {
        const event = JSON.parse(e.data);
        if (event.type === "PING") socket.send("PONG");
        else sync();
      };
      socket.onclose = (e) => {
        if (closed) return;
        setLive(false);
        if (e.code === 4401) {
          window.dispatchEvent(new Event("expired"));
          return;
        }
        clearInterval(poll);
        poll = setInterval(sync, 12000);
        timer = setTimeout(connect, Math.min(30000, 1000 * 2 ** attempt++));
      };
    }
    timer = setTimeout(connect, 0);
    const clock = setInterval(sync, 60000);
    window.addEventListener("focus", sync);
    return () => {
      closed = true;
      clearTimeout(timer);
      clearTimeout(batch);
      clearInterval(poll);
      clearInterval(clock);
      window.removeEventListener("focus", sync);
      if (!socket) return;
      socket.onclose = null;
      socket.close();
    };
  }, [refresh]);
  return live;
}
