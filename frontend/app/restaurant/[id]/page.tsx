"use client";

import { useEffect, useState } from "react";
import { api } from "../../api";

export default function RestaurantPage({ params }: { params: { id: string } }) {
  const [menu, setMenu] = useState<any>(null);
  const [toast, setToast] = useState("");
  useEffect(() => {
    api<any>(`/api/restaurants/${params.id}/menu`).then(setMenu).catch((error) => setToast(error.message));
  }, [params.id]);
  async function add(dishId: string) {
    try {
      await api("/api/cart/items", {method:"POST", body:JSON.stringify({dish_id:dishId, quantity:1, mode:"add"})});
      setToast("Added to cart");
    } catch (error) {
      setToast(error instanceof Error ? error.message : "Could not add dish");
    }
  }
  if (!menu) return <main className="container">Loading menu...</main>;
  return <main className="container"><h1>{menu.restaurant.name}</h1><p className="muted">{menu.restaurant.description}</p><div className="grid">{menu.dishes.map((dish:any)=><article className="card" key={dish.id}><strong>{dish.name}</strong><p className="muted">₹{dish.price} · {dish.veg_type} · {dish.eta_minutes} min</p><button className="button" disabled={dish.blocked} onClick={()=>add(dish.id)}>{dish.blocked ? dish.blocked_reason : "Add"}</button></article>)}</div>{toast&&<div className="toast" role="status" aria-live="polite">{toast}</div>}</main>;
}
