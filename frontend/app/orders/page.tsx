"use client";

import { useEffect, useState } from "react";
import { api } from "../api";

export default function OrdersPage() {
  const [orders,setOrders]=useState<any[]>([]);
  useEffect(()=>{api<any[]>("/api/orders").then(setOrders).catch(()=>setOrders([]));},[]);
  return <main className="container"><h1>Orders</h1><div className="grid">{orders.map(order=><a className="card" href={`/orders/${order.id}`} key={order.id}><strong>{order.status}</strong><p>₹{order.total} · {order.eta_minutes} min</p></a>)}</div></main>;
}
