"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { clearSavedGenieChat, USER_ID_KEY } from "../lib/genieChatStorage";

export const AUTH_EVENT = "twiggy-auth-change";

export default function Header() {
  const router = useRouter();
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    const syncAuth = () => setLoggedIn(Boolean(localStorage.getItem("twiggy_token")));
    syncAuth();
    window.addEventListener("storage", syncAuth);
    window.addEventListener(AUTH_EVENT, syncAuth);
    return () => {
      window.removeEventListener("storage", syncAuth);
      window.removeEventListener(AUTH_EVENT, syncAuth);
    };
  }, []);

  function logout() {
    clearSavedGenieChat();
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem(USER_ID_KEY);
    sessionStorage.clear();
    window.dispatchEvent(new Event(AUTH_EVENT));
    router.push("/login");
  }

  return (
    <header className="topbar">
      <a className="brand" href="/">Twiggy Genie</a>
      {loggedIn ? (
        <nav className="nav" aria-label="Primary navigation">
          <a href="/">Home</a>
          <a href="/genie">Genie</a>
          <a href="/cart">Cart</a>
          <a href="/orders">Orders</a>
          <a href="/profile">Profile</a>
          <button className="button" type="button" onClick={logout}>Logout</button>
        </nav>
      ) : (
        <nav className="nav" aria-label="Primary navigation">
          <a className="button" href="/login">Login</a>
          <a className="button button-primary" href="/login#signup">Sign up</a>
        </nav>
      )}
    </header>
  );
}
