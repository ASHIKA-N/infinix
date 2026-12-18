import { useEffect, useState, lazy, Suspense } from "react";
import { api, brand, go, label } from "./api/client";
import { Provider, useStore } from "./context/Store";
import { Logo, Notifications } from "./components/Shared";
import Login from "./pages/Login";
import {
  Wallet,
  CalendarClock,
  Star,
  Award,
  LayoutGrid,
  ShoppingBag,
  ReceiptText,
  User,
  LogOut,
  ChartColumn,
  ClipboardList,
  CookingPot,
  ScanLine,
  BookOpen,
  History,
  Settings,
} from "lucide-react";
const Student = lazy(() => import("./pages/student/StudentPortal"));
const Admin = lazy(() => import("./pages/admin/AdminDashboard"));
const staff = {
  overview: LayoutGrid,
  incoming: ClipboardList,
  kitchen: CookingPot,
  pickup: ScanLine,
  menu: BookOpen,
  history: History,
  reports: ChartColumn,
  scheduled: CalendarClock,
  requests: Award,
  credits: Wallet,
  feedback: Star,
  settings: Settings,
};
const students = {
  menu: LayoutGrid,
  cart: ShoppingBag,
  orders: ReceiptText,
  rewards: Wallet,
  profile: User,
};
function Shell() {
  const { user, admin, orders, live, run, logout } = useStore();
  const [route, set] = useState(location.hash);
  const [count, setCount] = useState(0);
  const links = admin ? staff : students;
  const path = route.slice(2).split("/")[0];
  const page = Object.hasOwn(links, path) ? path : Object.keys(links)[0];
  useEffect(() => {
    function change() {
      set(location.hash);
      window.scrollTo(0, 0);
    }
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    document.title = label(page) + " · " + brand;
  }, [page]);
  const active = admin
    ? orders.filter((o) => o.status === "PENDING_APPROVAL").length
    : orders.length;
  return (
    <div className={admin ? "admin" : "student"}>
      <header>
        <Logo />
        <nav>
          {Object.entries(links).map(([key, Icon]) => {
            const n =
              key === "cart"
                ? count
                : ["incoming", "orders"].includes(key)
                  ? active
                  : 0;
            return (
              <a
                key={key}
                aria-current={key === page ? "page" : undefined}
                href={"#/" + key}
              >
                <Icon size={19} />
                {key === "orders" ? "My orders" : label(key)}
                {!!n && <b>{n}</b>}
              </a>
            );
          })}
        </nav>
        <div className="account">
          <small className={live ? "live" : ""}>
            {live ? "Live" : "Reconnecting"}
          </small>
          <Notifications />
          <span className="avatar">
            {user.picture ? (
              <img
                referrerPolicy="no-referrer"
                src={user.picture}
                alt={user.name}
              />
            ) : (
              user.name[0]
            )}
          </span>
          <span className="name">{user.name}</span>
          <button
            className="icon"
            aria-label="Log out"
            onClick={() => run(logout, false)}
          >
            <LogOut size={19} />
          </button>
        </div>
      </header>
      <main>
        <Suspense fallback={<div className="skeleton" />}>
          {admin ? (
            <Admin route={route} page={page} />
          ) : (
            <Student page={page} route={route} setCount={setCount} />
          )}
        </Suspense>
      </main>
    </div>
  );
}
export default function App() {
  const [user, set] = useState(),
    [error, fail] = useState("");
  async function start() {
    try {
      set(await api("auth/me"));
    } catch (e) {
      if (!e.message.includes("Session expired")) fail(e.message);
      set(null);
    }
  }
  useEffect(() => {
    for (const key of [
      "canteen_staff_token",
      "canteen_student_token",
      "canteen_student_user",
    ])
      localStorage.removeItem(key);
    start();
    function expire() {
      set(null);
      fail("Your session ended. Please sign in.");
    }
    window.addEventListener("expired", expire);
    return () => window.removeEventListener("expired", expire);
  }, []);
  async function logout() {
    await api("auth/logout", {});
    set(null);
    fail("");
    go("");
  }
  if (user === undefined) return <div className="skeleton" />;
  if (!user)
    return (
      <Login
        error={error}
        finish={(u) => {
          go(u.role === "ADMIN" ? "overview" : "menu");
          set(u);
        }}
      />
    );
  return (
    <Provider user={user} logout={logout}>
      <Shell />
    </Provider>
  );
}
