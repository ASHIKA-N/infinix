import { useState, useEffect } from "react";
import { api } from "../api/client";
import { useStore } from "../context/Store";
export function useResource(path, body) {
  const { revision, run } = useStore(),
    [value, set] = useState();
  const json = JSON.stringify(body);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const timer = setTimeout(
      () =>
        run(async () => {
          const result = await api(
            path,
            json ? JSON.parse(json) : undefined,
            json ? "POST" : "GET",
            controller.signal,
          );
          if (!controller.signal.aborted) set({ path, json, result });
        }, false),
      100,
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [path, json, revision]);
  return value?.path === path && value?.json === json
    ? value?.result
    : undefined;
}
export function useList(path, size = 20, defaults = {}) {
  const [query, set] = useState({ offset: 0, ...defaults });
  const params = new URLSearchParams(
    Object.entries(query).filter(([, v]) => v !== ""),
  );
  const data = useResource(path + "?" + params);
  const bind = (k) => ({
    value: query[k] ?? "",
    onChange: (e) => set({ ...query, [k]: e.target.value, offset: 0 }),
  });
  return {
    data,
    bind,
    offset: query.offset,
    size,
    move: (n) => set({ ...query, offset: query.offset + n * size }),
  };
}
