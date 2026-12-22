"use client";

import { useEffect, useState } from "react";
import { api } from "../api";

export default function CartPage() {
  const [cart,setCart]=useState<any>(null);
  const [preview,setPreview]=useState<any>(null);
  const [highConfirm,setHighConfirm]=useState(false);
  const [toast,setToast]=useState("");
  async function load(){try{setCart(await api("/api/cart"));}catch(e){setToast(e instanceof Error?e.message:"Could not load cart");}}
  useEffect(()=>{load();},[]);
  async function previewOrder(){try{setPreview(await api("/api/orders/preview",{method:"POST"}));setToast("Preview is ready");}catch(e){setToast(e instanceof Error?e.message:"Preview failed");}}
  async function place(){try{await api("/api/orders",{method:"POST",body:JSON.stringify({confirmation_id:preview.confirmation_id,confirm_high_value:highConfirm})});setPreview(null);setToast("Order placed");await load();}catch(e){setToast(e instanceof Error?e.message:"Could not place order");}}
  return <main className="container"><h1>Cart</h1>{cart&&<><div className="card"><p>Total: ₹{cart.total}</p><p>ETA: {cart.eta_minutes} minutes</p>{cart.over_budget&&<p className="muted">This is above your profile budget.</p>}{cart.requires_high_value&&<p className="muted">This order requires a second confirmation.</p>}{cart.items.map((item:any)=><p key={item.dish_id}>{item.name} × {item.quantity} — ₹{item.line_total}</p>)}</div><button className="button" onClick={previewOrder}>Preview order</button></>}{preview&&<div className="card" style={{marginTop:16}}><h2>Order preview</h2><p>Total: ₹{preview.total}</p><p>ETA: {preview.eta_minutes} minutes</p>{preview.warnings.map((warning:string)=><p className="muted" key={warning}>{warning}</p>)}{preview.requires_high_value&&<label><input type="checkbox" checked={highConfirm} onChange={e=>setHighConfirm(e.target.checked)} /> I confirm this large order</label>}<button className="button button-primary" disabled={!preview || (preview.requires_high_value&&!highConfirm)} onClick={place}>Confirm and place order</button></div>}{toast&&<div className="toast" role="status" aria-live="polite">{toast}</div>}</main>;
}
