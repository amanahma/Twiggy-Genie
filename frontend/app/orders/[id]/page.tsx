"use client";

import { useEffect, useState } from "react";
import { api } from "../../api";

export default function OrderDetail({params}:{params:{id:string}}) {
  const [order,setOrder]=useState<any>(null);
  useEffect(()=>{
    const load=()=>api<any>(`/api/orders/${params.id}`).then(setOrder).catch(()=>{});
    load(); const timer=setInterval(load,3000); return()=>clearInterval(timer);
  },[params.id]);
  async function cancel(){await api(`/api/orders/${params.id}/cancel`,{method:"POST"}).then(setOrder).catch(()=>{});}
  if(!order)return <main className="container">Loading order...</main>;
  return <main className="container"><h1>Order status</h1><p>{order.status} · {order.minutes_remaining} minutes remaining</p><div className="steps">{order.timeline.map((step:any,index:number)=><div className="card" key={step.stage}><strong>{step.stage}</strong><p className="muted">{step.reached ? "Reached" : `${step.minutes} min`}</p></div>)}</div>{order.can_cancel&&<button className="button" onClick={cancel}>Cancel</button>}</main>;
}
