"use client";

import { useState } from "react";
import { api } from "../api";

export default function LoginPage() {
  const [tab, setTab] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    try {
      const data = await api<{token:string}>(`/api/auth/${tab}`, {method:"POST", body:JSON.stringify(tab === "signup" ? {email,password,name} : {email,password})});
      localStorage.setItem("twiggy_token", data.token);
      setMessage("Signed in");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Authentication failed");
    }
  }

  return <main className="container"><h1>{tab === "login" ? "Sign in" : "Create account"}</h1><div className="chips" style={{justifyContent:"flex-start", marginBottom:16}}><button className="button" onClick={()=>setTab("login")}>Login</button><button className="button" onClick={()=>setTab("signup")}>Sign up</button></div><form onSubmit={submit} style={{display:"grid",gap:12,maxWidth:420}}>{tab==="signup"&&<input placeholder="Name" value={name} onChange={e=>setName(e.target.value)} required />}<input type="email" placeholder="Email" value={email} onChange={e=>setEmail(e.target.value)} required /><input type="password" placeholder="Password" value={password} onChange={e=>setPassword(e.target.value)} required /><button className="button button-primary" type="submit">Continue</button></form>{message&&<p role="status" aria-live="polite">{message}</p>}</main>;
}
