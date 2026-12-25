"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AUTH_EVENT } from "./Header";

export default function GenieButton() {
  const pathname = usePathname();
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

  if (!loggedIn || pathname === "/genie" || pathname?.startsWith("/genie/") || pathname === "/login") {
    return null;
  }

  return (
    <Link
      className="genie-fab"
      href="/genie"
      aria-label="Chat with Genie"
      title="Chat with Genie"
    >
      <span aria-hidden="true">🧞</span>
    </Link>
  );
}
