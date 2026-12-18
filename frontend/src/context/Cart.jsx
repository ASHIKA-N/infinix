import { createContext, useContext, useState, useEffect } from "react";
import { useStore } from "./Store";
const Cart = createContext();
export const useCart = () => useContext(Cart);
export function CartProvider({ children, setCount }) {
  const { user, menu } = useStore();
  const key = "trayline.cart." + user.id;
  const [cart, set] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(key)) || {};
    } catch {
      return {};
    }
  });
  const rows = Object.entries(cart).map(([id, line]) => ({
    ...line,
    item: menu.find((i) => i.id === +id),
    id: +id,
  }));
  const count = rows.reduce((n, l) => n + l.qty, 0);
  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(cart));
    setCount(count);
  }, [cart, count, key, setCount]);
  function change(item, qty) {
    const next = { ...cart };
    if (!qty) delete next[item.id];
    else
      next[item.id] = {
        name: item.name,
        price: item.price,
        qty: Math.min(20, qty),
      };
    set(next);
  }
  return (
    <Cart.Provider value={{ rows, count, change, set, cart }}>
      {children}
    </Cart.Provider>
  );
}
