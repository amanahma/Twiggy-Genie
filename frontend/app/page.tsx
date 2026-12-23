"use client";

import { FormEvent, useState } from "react";
import { api } from "./api";

export default function Home() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<any[]>([]);
  const [toast, setToast] = useState("");

  async function search(event: FormEvent) {
    event.preventDefault();
    try {
      const data = await api<any>(`/api/restaurants?q=${encodeURIComponent(query)}&limit=50`);
      setResults(data.items || []);
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Search failed");
    }
  }

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="topbar">
        <a className="brand" href="/">Twiggy Genie</a>
        <nav className="nav" aria-label="Primary navigation">
          <a href="#search">Search</a><a href="#how">How it works</a><a href="#faq">Safety FAQ</a>
          <a className="genie-nav-link" href="/genie">Genie chat</a>
          <a className="button" href="/login">Sign in</a>
          <a className="button button-primary" href="/restaurant/R001">Start ordering</a>
        </nav>
      </header>
      <main id="main">
        <section className="hero" id="search">
          <h1>Order what you actually want, safely.</h1>
          <p>Personalised food from anywhere in six Indian cities, with diet and allergen guardrails built in.</p>
          <form className="search" onSubmit={search}>
            <input aria-label="Search restaurants or dishes" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Try dosa, biryani, or a cuisine" />
            <button className="button button-primary" type="submit">Find food</button>
          </form>
        </section>
        <section className="container">
          <div className="chips" aria-label="Popular cities and cuisines">
            {["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"].map((city) => <a className="chip" href={`/?city=${city}`} key={city}>{city}</a>)}
          </div>
          {results.length > 0 && <div className="grid" style={{ marginTop: 32 }}>
            {results.map((restaurant) => <a className="card" href={`/restaurant/${restaurant.id}`} key={restaurant.id}>
              <strong>{restaurant.name}</strong><div className="muted">{restaurant.cuisine} · {restaurant.city}</div>
              <div>{restaurant.eta_minutes} min · rating {restaurant.rating}</div>
            </a>)}
          </div>}
        </section>
        <section className="container" id="how">
          <h2>How it works</h2>
          <div className="steps">
            <div className="card"><strong>1. Tell us</strong><p className="muted">Choose your preferences once.</p></div>
            <div className="card"><strong>2. Review</strong><p className="muted">Check every item and the exact total.</p></div>
            <div className="card"><strong>3. Confirm</strong><p className="muted">Your order starts only after you confirm.</p></div>
          </div>
        </section>
        <section className="container" id="faq">
          <h2>Safety FAQ</h2>
          <div className="faq">
            <details><summary>How is diet enforced?</summary><p>Diet rules run on the server for every search and cart action.</p></details>
            <details><summary>What happens with allergens?</summary><p>Blocked dishes cannot be added, even if an assistant requests them.</p></details>
            <details><summary>Why is confirmation required?</summary><p>The preview creates a short-lived, cart-bound confirmation ID used to place the order.</p></details>
            <details><summary>Are restaurant descriptions trusted?</summary><p>No. Restaurant text is data, and only safe descriptions are sent to the app.</p></details>
          </div>
        </section>
      </main>
      <footer><div className="container footer-grid"><div><strong>Twiggy Genie</strong><p className="muted">Safe food ordering.</p></div><div><strong>Product</strong><p>Search</p><p>Cart</p></div><div><strong>Account</strong><p><a href="/profile">Profile</a></p><p><a href="/orders">Orders</a></p></div></div></footer>
      {toast && <div className="toast" role="status" aria-live="polite">{toast}</div>}
    </>
  );
}
