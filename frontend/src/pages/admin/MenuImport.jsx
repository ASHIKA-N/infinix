import { useState, useEffect, useRef } from "react";
import { Camera, ImageUp, ArrowLeft } from "lucide-react";
import { api, money, label, date } from "../../api/client";
import { useStore } from "../../context/Store";
import "./menuImport.css";
const path = "admin/menu/imports";
const accept = "image/jpeg,image/png,image/webp";
function Photo({ file, remove, replace }) {
  const [url, set] = useState();
  useEffect(() => {
    const u = URL.createObjectURL(file);
    set(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return (
    <div>
      <a href={url} target="_blank" rel="noopener noreferrer">
        <img src={url} alt="Menu board · open full size" />
      </a>
      {remove && (
        <>
          <button className="link" onClick={remove}>
            Remove
          </button>
          <label className="pick">
            Replace
            <input
              type="file"
              accept={accept}
              onChange={(e) => replace(e.target.files)}
            />
          </label>
        </>
      )}
    </div>
  );
}
function Summary({ result }) {
  return (
    <article>
      <h2>Publication summary</h2>
      <p>
        {result.new} new · {result.updated} updated · {result.unchanged}{" "}
        unchanged selections · {result.ignored} ignored
      </p>
      <p>
        {result.changes.filter((c) => c.before && c.after.price).length} price
        changes ·{" "}
        {
          result.changes.filter(
            (c) => c.before && c.after.is_available !== undefined,
          ).length
        }{" "}
        availability changes
      </p>
      {result.changes.map((c, i) => (
        <div className="import-change" key={i}>
          <b>
            {label(c.kind)} · {c.before?.name || c.after.name}
          </b>
          {Object.entries(c.after)
            .filter(([k]) => k !== "name")
            .map(([k, v]) => {
              const format = (x) =>
                k === "price"
                  ? money(x)
                  : typeof x === "boolean"
                    ? x
                      ? "Available"
                      : "Paused"
                    : x;
              return (
                <small key={k}>
                  {label(k)} · {c.before && format(c.before[k]) + " → "}
                  {format(v)}
                </small>
              );
            })}
        </div>
      ))}
    </article>
  );
}
function Editor({ row: r, menu, edit, remove }) {
  const current = menu.find((m) => m.id === r.target);
  const bind = (k) => ({
    value: r[k] ?? "",
    onChange: (e) => edit({ [k]: e.target.value, verified: false }),
  });
  function match(value) {
    const m = menu.find((i) => String(i.id) === value);
    edit({
      target: m?.id || value,
      name: m?.name || r.original,
      category: m?.category || r.category,
      is_available: m?.is_available ?? "",
      verified: false,
    });
  }
  return (
    <tr data-selected={r.selected}>
      <td>
        <label>
          <input
            type="checkbox"
            checked={r.selected}
            onChange={(e) => edit({ selected: e.target.checked })}
          />
          Include
        </label>
        <span className="status" data-action={r.action}>
          {label(r.action)}
        </span>
        <small>{r.observed}</small>
        {r.warnings.map((v, i) => (
          <em key={i}>{v}</em>
        ))}
        {r.warnings.length > 0 && (
          <label>
            <input
              type="checkbox"
              checked={r.verified}
              onChange={(e) => edit({ verified: e.target.checked })}
            />
            Verified this row
          </label>
        )}
      </td>
      <td>
        <label>
          Match
          <select
            value={r.target}
            onChange={(e) => match(e.target.value)}
            required
          >
            <option value="">Resolve match</option>
            <option value="new">New dish</option>
            {menu
              .filter((i) => !i.archived)
              .map((m) => (
                <option key={m.id} value={m.id}>
                  {r.suggested.includes(m.id) ? "Possible · " : ""}
                  {m.name}
                </option>
              ))}
          </select>
        </label>
        {current && (
          <small>
            {current.name} · {money(current.price)} · {current.category} ·{" "}
            {current.stock === 0
              ? "Sold out"
              : current.is_available
                ? "Available"
                : "Paused"}
          </small>
        )}
        <label>
          Dish name
          <input
            required
            maxLength={120}
            readOnly={!!current}
            {...bind("name")}
          />
        </label>
      </td>
      <td>
        <label>
          Price (₹)
          <input
            type="number"
            required
            min=".01"
            max="10000"
            step=".01"
            {...bind("price")}
          />
        </label>
        <label>
          Category
          <input
            required
            list="board-categories"
            maxLength={80}
            {...bind("category")}
          />
        </label>
        <small>{r.extracted}</small>
      </td>
      <td>
        <label>
          Availability
          <select
            required
            value={String(r.is_available)}
            onChange={(e) =>
              edit({
                is_available:
                  e.target.value === "" ? "" : e.target.value === "true",
                verified: false,
              })
            }
          >
            <option value="">Choose</option>
            <option
              value="true"
              disabled={current?.stock === 0 && !current.is_available}
            >
              Available
            </option>
            <option value="false">Paused</option>
          </select>
        </label>
        {r.availability && (
          <small>
            Photo · {label(r.availability)} {r.diet}
          </small>
        )}
        <button type="button" className="link" onClick={remove}>
          Remove row
        </button>
      </td>
    </tr>
  );
}
function prepare(r) {
  const m = r.matched;
  return {
    ...r,
    uid: crypto.randomUUID(),
    original: r.name,
    extracted:
      "Photo · " +
      (r.price ? money(r.price) : "Unknown price") +
      " · " +
      (r.category || "Unknown category"),
    selected: true,
    target: m?.id || (r.action === "POSSIBLE_DUPLICATE" ? "" : "new"),
    name: m?.name || r.name,
    category: m?.category || r.category || "",
    is_available: m?.is_available ?? "",
    verified: false,
  };
}
export default function MenuImport({ close }) {
  const { refresh, tell } = useStore();
  const [config, setConfig] = useState(),
    [offset, page] = useState(0),
    [files, setFiles] = useState([]),
    [job, setJob] = useState(),
    [rows, setRows] = useState([]),
    [mode, setMode] = useState("merge"),
    [pause, setPause] = useState([]),
    [preview, setPreview] = useState(),
    [error, fail] = useState(""),
    [busy, wait] = useState("");
  const locked = useRef(false);
  async function task(name, work) {
    if (locked.current) return;
    locked.current = true;
    wait(name);
    fail("");
    try {
      await work();
    } catch (e) {
      fail(e.message);
    } finally {
      wait("");
      locked.current = false;
    }
  }
  async function history(n = 0) {
    setConfig(await api(path + "?offset=" + n));
    page(n);
  }
  useEffect(() => {
    task("Loading", () => history());
  }, []);
  function load(data) {
    setJob(data);
    setRows(data?.rows?.map(prepare) || []);
    setMode("merge");
    setPause([]);
    setPreview(null);
    fail("");
    window.scrollTo(0, 0);
  }
  function add(list, index) {
    if (!list.length) return;
    const next = [...files];
    next.splice(index ?? next.length, index === undefined ? 0 : 1, ...list);
    if (
      next.length > config.max_images ||
      next.some(
        (f) =>
          !accept.split(",").includes(f.type) ||
          f.size > config.max_mb * 1024 ** 2,
      )
    )
      return fail("Check the file type, image count and size limits.");
    setFiles(next);
    fail("");
  }
  function extract() {
    const body = new FormData();
    files.forEach((f) => body.append("files", f));
    task("Reading menu…", async () => {
      load(await api(path, body));
      await history();
    });
  }
  const ready = job?.status === "READY_FOR_REVIEW";
  const chosen = rows.filter((r) => r.selected);
  const missing =
    job?.menu?.filter(
      (m) =>
        !m.archived &&
        m.is_available &&
        m.stock !== 0 &&
        !job.rows.some((r) => r.matched?.id === m.id) &&
        !chosen.some((r) => r.target === m.id),
    ) || [];
  const url = path + "/" + job?.id;
  function check() {
    if (
      chosen.some(
        (r) =>
          !r.name?.trim() ||
          !r.category?.trim() ||
          !(+r.price > 0) ||
          !r.target ||
          r.is_available === "" ||
          (r.warnings.length && !r.verified),
      )
    )
      return fail(
        "Complete the highlighted fields, resolve matches and verify flagged rows.",
      );
    const data = {
      version: job.version,
      mode,
      pause: missing
        .filter((m) => pause.includes(m.id) && mode === "replace")
        .map((m) => m.id),
      rows: chosen.map(
        ({ index, target, name, category, price, is_available, verified }) => ({
          index,
          target,
          name,
          category,
          price,
          is_available,
          verified,
        }),
      ),
    };
    task("Checking changes…", async () => {
      const result = await api(url + "/preview", data);
      setPreview({ result, data });
      window.scrollTo(0, 0);
    });
  }
  function publish() {
    task("Publishing…", async () => {
      const result = await api(url + "/publish", {
        ...preview.data,
        preview: preview.result.preview,
        confirm: true,
      });
      load({ ...job, status: "PUBLISHED", result });
      tell("Menu published");
      await refresh();
      await history();
    });
  }
  function discard() {
    if (confirm("Discard this import? The live menu will stay unchanged."))
      task("Discarding…", async () => {
        await api(url + "/discard", {});
        load(null);
        setFiles([]);
        await history();
      });
  }
  return (
    <section className="menu-import">
      <div className="row">
        <h2>Import Menu with AI</h2>
        <button disabled={!!busy} className="soft" onClick={close}>
          <ArrowLeft size={16} />
          Manual menu
        </button>
      </div>
      <div className="board-steps">
        {["Upload", "Review", "Confirm"].map((v, i) => (
          <b
            key={v}
            aria-current={
              i === (preview || job?.status === "PUBLISHED" ? 2 : ready ? 1 : 0)
                ? "step"
                : undefined
            }
          >
            {i + 1} · {v}
          </b>
        ))}
      </div>
      {busy && <p role="status">{busy}</p>}
      {error && <p role="alert">{error}</p>}
      {!config && !busy && (
        <button onClick={() => task("Loading", () => history())}>Retry</button>
      )}
      <fieldset disabled={!!busy}>
        {config && !job && (
          <article>
            {config.enabled ? (
              <>
                <div
                  className="drop-board"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (!busy) add(e.dataTransfer.files);
                  }}
                >
                  <h2>Drop menu photos here</h2>
                  <p>
                    Up to {config.max_images} JPG, PNG or WebP images ·{" "}
                    {config.max_mb} MB each
                  </p>
                  <p>
                    Only upload menu boards. Crop out people, phone numbers and
                    private details before sending to Gemini.
                  </p>
                  <div className="tools">
                    <label className="pick">
                      <ImageUp size={18} />
                      Choose images
                      <input
                        type="file"
                        multiple
                        accept={accept}
                        onChange={(e) => {
                          add(e.target.files);
                          e.target.value = "";
                        }}
                      />
                    </label>
                    <label className="pick">
                      <Camera size={18} />
                      Take photo
                      <input
                        type="file"
                        accept={accept}
                        capture="environment"
                        onChange={(e) => {
                          add(e.target.files);
                          e.target.value = "";
                        }}
                      />
                    </label>
                  </div>
                </div>
                <div className="boards">
                  {files.map((file, i) => (
                    <Photo
                      key={i}
                      file={file}
                      replace={(list) => add(list, i)}
                      remove={() => setFiles(files.filter((_, j) => j !== i))}
                    />
                  ))}
                </div>
                <button disabled={!files.length} onClick={extract}>
                  Extract Menu Items
                </button>
              </>
            ) : (
              <p>AI extraction disabled. Use the manual menu.</p>
            )}
          </article>
        )}
        {job && (
          <>
            <h3>
              Import #{job.id} · {label(job.status)}
            </h3>
            <small>
              {job.administrator} · {date(job.created)} · {job.model} ·{" "}
              {job.images} image(s) {job.quality && label(job.quality)}
            </small>
            {job.error && <p role="alert">{job.error}</p>}
            {job.warnings.map((w, i) => (
              <p key={i}>{w}</p>
            ))}
            {ready && !preview && (
              <>
                <div className="review-intro">
                  <div>
                    <h2>Review dishes</h2>
                    <p>
                      Compare names and prices with the photo. Choose{" "}
                      <b>New dish</b> to edit a matched name. Existing stock
                      stays unchanged.
                    </p>
                    <div className="import-counts">
                      <b>{job.count} extracted</b>
                      {[
                        "NEW_ITEM",
                        "PRICE_CHANGED",
                        "UNCHANGED",
                        "POSSIBLE_DUPLICATE",
                        "NEEDS_REVIEW",
                        "AVAILABILITY_SUGGESTION",
                      ].map((k) => {
                        const n = job.rows.filter((r) => r.action === k).length;
                        return n ? (
                          <span key={k}>
                            {label(k)} <b>{n}</b>
                          </span>
                        ) : null;
                      })}
                    </div>
                  </div>
                  {!!files.length && (
                    <div className="boards">
                      {files.map((f, i) => (
                        <Photo file={f} key={i} />
                      ))}
                    </div>
                  )}
                </div>
                <datalist id="board-categories">
                  {[...new Set(job.menu.map((m) => m.category))].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </datalist>
                <table>
                  <thead>
                    <tr>
                      <th>Review</th>
                      <th>Dish</th>
                      <th>Proposed values</th>
                      <th>Service</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <Editor
                        key={r.uid}
                        row={r}
                        menu={job.menu}
                        edit={(v) =>
                          setRows(
                            rows.map((x) => (x === r ? { ...x, ...v } : x)),
                          )
                        }
                        remove={() => setRows(rows.filter((x) => x !== r))}
                      />
                    ))}
                  </tbody>
                </table>
                <button
                  className="soft"
                  onClick={() =>
                    setRows([
                      ...rows,
                      prepare({
                        index: null,
                        name: "",
                        action: "NEW_ITEM",
                        warnings: [],
                        suggested: [],
                      }),
                    ])
                  }
                >
                  Add missed dish
                </button>
                <label>
                  Import mode
                  <select
                    value={mode}
                    onChange={(e) => {
                      setMode(e.target.value);
                      setPause([]);
                    }}
                  >
                    <option value="merge">Merge into current menu</option>
                    <option value="replace">
                      Replace today's availability selection
                    </option>
                  </select>
                </label>
                {mode === "replace" && (
                  <article>
                    <b>Pause only the missing dishes you select</b>
                    {missing.map((m) => (
                      <label key={m.id}>
                        <input
                          type="checkbox"
                          checked={pause.includes(m.id)}
                          onChange={(e) =>
                            setPause(
                              e.target.checked
                                ? [...pause, m.id]
                                : pause.filter((id) => id !== m.id),
                            )
                          }
                        />
                        {m.name} · {money(m.price)}
                      </label>
                    ))}
                  </article>
                )}
                <div className="review-actions">
                  <b>
                    {chosen.length} of {rows.length} dishes selected
                  </b>
                  <button onClick={check}>Preview changes</button>
                </div>
              </>
            )}
            {preview && (
              <>
                <Summary result={preview.result} />
                <div className="tools">
                  <button
                    className="soft"
                    onClick={() => {
                      setPreview(null);
                      fail("");
                    }}
                  >
                    Back to review
                  </button>
                  <button onClick={publish}>
                    Publish {preview.result.changes.length} Changes
                  </button>
                </div>
              </>
            )}
            {job.status === "PUBLISHED" && <Summary result={job.result} />}
            {job.original?.menu_items && (
              <details>
                <summary>Original extraction</summary>
                {job.original.menu_items.map((r, i) => (
                  <p key={i}>
                    {r.observed_text} · {r.name} {r.portion} ·{" "}
                    {r.price ?? "Unknown"} {r.review_reason}
                  </p>
                ))}
              </details>
            )}
            <div className="tools">
              {ready && (
                <button
                  className="soft"
                  onClick={() =>
                    confirm("Reload current menu and reset unsaved edits?") &&
                    task("Refreshing", async () => load(await api(url)))
                  }
                >
                  Reload current menu
                </button>
              )}
              {(ready || job.status === "FAILED") && (
                <button className="link" onClick={discard}>
                  Discard import
                </button>
              )}
              <button
                className="soft"
                onClick={() => {
                  load(null);
                  task("Loading", () => history());
                }}
              >
                {job.status === "FAILED"
                  ? "Retry with photos"
                  : "Upload or view history"}
              </button>
            </div>
          </>
        )}
        {!job && config && (
          <>
            <h2>My import history</h2>
            {!config.history.length && <p>No imports yet.</p>}
            {config.history.map((r) => (
              <article key={r.id}>
                <div className="row">
                  <b>
                    #{r.id} · {label(r.status)}
                  </b>
                  <button
                    className="soft"
                    onClick={() =>
                      task("Loading", async () => {
                        setFiles([]);
                        load(await api(path + "/" + r.id));
                      })
                    }
                  >
                    View import
                  </button>
                </div>
                <small>
                  {date(r.created)} · {r.administrator} · {r.model}
                </small>
                <p>
                  {r.count} extracted · {r.new} new · {r.updated} updated ·{" "}
                  {r.ignored} ignored
                </p>
                {r.published && <small>Published {date(r.published)}</small>}
                {r.error}
                {r.warnings.join(" ")}
              </article>
            ))}
            <div className="tools">
              <button
                disabled={!offset}
                onClick={() => task("Loading", () => history(offset - 20))}
              >
                Previous
              </button>
              <button
                disabled={config.history.length < 20}
                onClick={() => task("Loading", () => history(offset + 20))}
              >
                Next
              </button>
            </div>
          </>
        )}
      </fieldset>
      {error && job && <p role="alert">{error}</p>}
    </section>
  );
}
