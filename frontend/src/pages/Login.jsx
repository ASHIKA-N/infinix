import { useEffect, useRef, useState } from "react";
import { GoogleOAuthProvider, useGoogleOAuth } from "@react-oauth/google";
import { api } from "../api/client";
import { Logo } from "../components/Shared";
import Dish from "../components/Dish";
const client = import.meta.env.VITE_GOOGLE_CLIENT_ID;

// Both screens share one Google identity callback. Only the button label changes.
function GoogleButton({ register, submit, fail }) {
  const { clientId, scriptLoadedSuccessfully } = useGoogleOAuth();
  const container = useRef(null);
  const initialized = useRef(false);
  const callback = useRef();
  callback.current = ({ credential }) =>
    credential
      ? submit("google", { credential })
      : fail("Google sign-in failed. Please retry.");
  useEffect(() => {
    if (!scriptLoadedSuccessfully) return;
    const identity = window.google.accounts.id;
    if (!initialized.current) {
      identity.initialize({
        client_id: clientId,
        callback: (result) => callback.current(result),
      });
      initialized.current = true;
    }
    container.current.replaceChildren();
    identity.renderButton(container.current, {
      type: "standard",
      size: "large",
      text: register ? "signup_with" : "signin_with",
    });
  }, [clientId, scriptLoadedSuccessfully, register]);
  return <div ref={container} />;
}
export default function Login({ finish, error }) {
  const [cfg, set] = useState(null),
    [register, toggle] = useState(false),
    [busy, wait] = useState(false),
    [msg, fail] = useState(error),
    [link, save] = useState("");
  useEffect(() => {
    api("canteen")
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  async function submit(type, body) {
    wait(true);
    fail("");
    try {
      finish((await api("auth/" + type, body)).user);
    } catch (e) {
      fail(e.message);
      if (type === "google" && e.message.includes("link Google"))
        save(body.credential);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="login">
      <aside>
        <Logo />
        <Dish name="Lunch" />
        <div>
          <small>01 / CAMPUS DINING</small>
          <h1>
            Lunch on
            <br />
            your schedule.
          </h1>
          <p>Order ahead. Stop by when it’s ready.</p>
        </div>
      </aside>
      <section>
        <Logo />
        <small>{cfg?.name}</small>
        <h1>{register ? "Create account" : "Welcome back"}</h1>
        {msg && <p role="alert">{msg}</p>}
        {!cfg && <button onClick={() => location.reload()}>Reconnect</button>}
        {cfg && client && cfg.google ? (
          <GoogleOAuthProvider
            clientId={client}
            onScriptLoadError={() =>
              fail(
                "Google couldn't load. Check your connection and reload this page.",
              )
            }
          >
            <GoogleButton register={register} submit={submit} fail={fail} />
          </GoogleOAuthProvider>
        ) : (
          cfg && <p className="hint">Google sign-in is not configured.</p>
        )}
        {link && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submit("google", {
                credential: link,
                link_password: e.target.elements.link.value,
              });
            }}
          >
            <label>
              Existing password
              <input type="password" required name="link" />
            </label>
            <button disabled={busy}>Link Google account</button>
          </form>
        )}
        {cfg?.local && (
          <>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                submit(
                  register ? "register" : "login",
                  Object.fromEntries(new FormData(e.target)),
                );
              }}
            >
              {register && (
                <label>
                  Full name
                  <input name="name" minLength={2} maxLength={120} required />
                </label>
              )}
              <label>
                Email
                <input
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  placeholder="you@university.edu"
                />
              </label>
              <label>
                Password
                <input
                  name="password"
                  type="password"
                  autoComplete={register ? "new-password" : "current-password"}
                  required
                  minLength={register ? 8 : 1}
                  maxLength={128}
                  placeholder={
                    register ? "At least 8 characters" : "Your password"
                  }
                />
              </label>
              <button disabled={busy}>
                {busy
                  ? "Please wait…"
                  : register
                    ? "Create student account"
                    : "Sign in"}
              </button>
            </form>
          </>
        )}
        {(cfg?.local || (client && cfg?.google)) && (
          <button
            className="link"
            onClick={() => {
              toggle(!register);
              fail("");
              save("");
            }}
          >
            {register
              ? "Already registered? Sign in"
              : "New student? Create an account"}
          </button>
        )}
      </section>
    </div>
  );
}
