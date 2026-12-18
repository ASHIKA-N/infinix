import { useState } from "react";
import { useStore } from "../../context/Store";
import { api, money } from "../../api/client";
import { Dialog, Empty } from "../../components/Shared";
import { ScanText } from "lucide-react";
import MenuImport from "./MenuImport";
import Dish from "../../components/Dish";
const blank = {
  name: "",
  category: "",
  description: "",
  price: "",
  prep_minutes: 5,
  is_available: true,
  archived: false,
};
export default function Menu() {
  const { menu, run, busy } = useStore();
  const [item, set] = useState(null),
    [q, search] = useState(""),
    [cat, choose] = useState(""),
    [filter, select] = useState("");
  const [importing, open] = useState(false);
  if (importing) return <MenuImport close={() => open(false)} />;
  const categories = [...new Set(menu.map((i) => i.category))];
  const list = menu.filter(
    (i) =>
      (!cat || cat === i.category) &&
      i.name.toLowerCase().includes(q.toLowerCase()) &&
      (filter === "Archived"
        ? i.archived
        : !i.archived &&
          (!filter ||
            (i.is_available && i.stock !== 0) === (filter === "Available"))),
  );
  const update = (i, data) =>
    run(() => api("admin/menu/" + i.id, data, "PATCH"));
  function field(k) {
    return {
      value: item[k] ?? "",
      onChange: (e) => set({ ...item, [k]: e.target.value }),
    };
  }
  return (
    <>
      <div className="tools">
        <input
          aria-label="Search items"
          placeholder="Search items"
          value={q}
          onChange={(e) => search(e.target.value)}
        />
        <select
          aria-label="Filter category"
          value={cat}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <select
          aria-label="Availability"
          value={filter}
          onChange={(e) => select(e.target.value)}
        >
          <option value="">Current menu</option>
          <option>Available</option>
          <option>Unavailable</option>
          <option>Archived</option>
        </select>
        <button onClick={() => set(blank)}>Add dish</button>
        <button className="soft" onClick={() => open(true)}>
          <ScanText size={18} />
          Import Menu with AI
        </button>
      </div>
      {!list.length && <Empty>No matching dishes.</Empty>}
      {list.map((i) => (
        <article key={i.id} className="row menurow">
          <Dish name={i.name} url={i.image_url} />
          <div>
            <b>{i.name}</b>
            <small>
              {i.category} · {i.prep_minutes} min ·{" "}
              {i.stock === null ? "Stock untracked" : i.stock + " left"}
            </small>
          </div>
          <b>{money(i.price)}</b>
          <button
            disabled={busy}
            className="soft"
            onClick={() => update(i, { is_available: !i.is_available })}
          >
            {i.is_available ? "Pause" : "Resume"}
          </button>
          <button onClick={() => set(i)}>Edit</button>
          <button
            className="link"
            disabled={busy}
            onClick={() => update(i, { archived: !i.archived })}
          >
            {i.archived ? "Restore" : "Archive"}
          </button>
        </article>
      ))}
      {item && (
        <Dialog
          title={item.id ? "Edit dish" : "New dish"}
          close={() => set(null)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              run(async () => {
                const { id, ...data } = item;
                for (const k of ["image_url", "stock", "diet"])
                  if (!data[k] && data[k] !== 0) data[k] = null;
                await api(
                  "admin/menu" + (id ? "/" + id : ""),
                  data,
                  id ? "PATCH" : "POST",
                );
                set(null);
              });
            }}
          >
            <label>
              Dish name
              <input required maxLength="120" {...field("name")} />
            </label>
            <label>
              Category
              <input list="cats" required {...field("category")} />
            </label>
            <datalist id="cats">
              {categories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </datalist>
            <label>
              Description
              <textarea {...field("description")} />
            </label>
            <label>
              Price (₹)
              <input
                required
                type="number"
                min=".01"
                step=".01"
                {...field("price")}
              />
            </label>
            <label>
              Preparation minutes
              <input
                required
                type="number"
                min="1"
                max="180"
                {...field("prep_minutes")}
              />
            </label>
            <label>
              Stock available · blank to disable tracking
              <input type="number" min="0" {...field("stock")} />
            </label>
            <label>
              Diet
              <select {...field("diet")}>
                <option value="">Unspecified</option>
                <option>Veg</option>
                <option>Non-veg</option>
              </select>
            </label>
            <label>
              Image URL
              <input
                type="url"
                pattern="https://.*"
                placeholder="https://"
                {...field("image_url")}
              />
            </label>
            {item.image_url?.startsWith("https://") && (
              <Dish name={item.name} url={item.image_url} />
            )}
            <label>
              <input
                type="checkbox"
                checked={item.is_available}
                onChange={(e) =>
                  set({ ...item, is_available: e.target.checked })
                }
              />
              Available
            </label>
            <button disabled={busy}>Save dish</button>
          </form>
        </Dialog>
      )}
    </>
  );
}
