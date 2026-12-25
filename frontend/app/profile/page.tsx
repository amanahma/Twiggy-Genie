"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";

type Allergen = "dairy" | "egg" | "gluten" | "peanut" | "shellfish" | "soy" | "tree_nut";
type Address = { line: string | null; lat?: number | null; lng?: number | null };
type Profile = {
  diet: string;
  allergens: Allergen[];
  unknown_allergens: string[];
  budget: number;
  city: string | null;
  address: Address | null;
};

const ALLERGENS: { value: Allergen; label: string }[] = [
  { value: "dairy", label: "Dairy" },
  { value: "egg", label: "Egg" },
  { value: "gluten", label: "Gluten" },
  { value: "peanut", label: "Peanut" },
  { value: "shellfish", label: "Shellfish" },
  { value: "soy", label: "Soy" },
  { value: "tree_nut", label: "Tree nut" },
];

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [addressLine, setAddressLine] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    api<Profile>("/api/me/profile")
      .then((saved) => {
        setProfile(saved);
        setAddressLine(saved.address?.line || "");
      })
      .catch((cause) => setMessage(cause instanceof Error ? cause.message : "Could not load profile."));
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!profile) return;
    setMessage("");
    const address: Address = {
      ...profile.address,
      line: addressLine.trim() || null,
    };
    try {
      const saved = await api<Profile>("/api/me/profile", {
        method: "PUT",
        body: JSON.stringify({
          diet: profile.diet,
          allergens: profile.allergens,
          budget: profile.budget,
          city: profile.city,
          address,
        }),
      });
      setProfile(saved);
      setAddressLine(saved.address?.line || "");
      setMessage("Saved");
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : "Could not save profile.");
    }
  }

  if (!profile) {
    return <main className="container">{message ? <p role="alert">{message}</p> : "Loading profile..."}</main>;
  }

  return (
    <main className="container">
      <h1>Profile</h1>
      <form onSubmit={save} style={{ display: "grid", gap: 16, maxWidth: 520 }}>
        <label>
          Diet
          <select value={profile.diet} onChange={(event) => setProfile({ ...profile, diet: event.target.value })}>
            <option>veg</option>
            <option>eggetarian</option>
            <option>jain</option>
            <option>nonveg</option>
          </select>
        </label>

        <fieldset
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "10px 18px",
            border: "1px solid var(--border)",
            borderRadius: 12,
            padding: 14,
            margin: 0,
          }}
        >
          <legend>Allergens</legend>
          {ALLERGENS.map(({ value, label }) => (
            <label key={value} style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
              <input
                type="checkbox"
                style={{ width: 18, height: 18, padding: 0, accentColor: "var(--accent)" }}
                checked={profile.allergens.includes(value)}
                onChange={(event) =>
                  setProfile({
                    ...profile,
                    allergens: event.target.checked
                      ? [...profile.allergens, value]
                      : profile.allergens.filter((allergen) => allergen !== value),
                  })
                }
              />
              {label}
            </label>
          ))}
        </fieldset>

        <label>
          Budget (₹)
          <input
            type="number"
            min={1}
            value={profile.budget}
            onChange={(event) => setProfile({ ...profile, budget: Number(event.target.value) })}
          />
        </label>

        <label>
          City
          <select
            value={profile.city || "Bengaluru"}
            onChange={(event) => setProfile({ ...profile, city: event.target.value })}
          >
            {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </label>

        <label>
          Address
          <input value={addressLine} onChange={(event) => setAddressLine(event.target.value)} />
        </label>

        <button className="button button-primary" type="submit">Save profile</button>
        {message && <p role={message === "Saved" ? "status" : "alert"} aria-live="polite">{message}</p>}
      </form>
    </main>
  );
}
