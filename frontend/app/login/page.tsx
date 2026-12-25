"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../api";
import { AUTH_EVENT } from "../Header";
import { USER_ID_KEY } from "../../lib/genieChatStorage";

export default function LoginPage() {
  const router = useRouter();
  const [tab, setTab] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (window.location.hash === "#signup") setTab("signup");
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      const data = await api<{token:string;user:{id:string}}>(`/api/auth/${tab}`, {method:"POST", body:JSON.stringify(tab === "signup" ? {email,password,name} : {email,password})});
      localStorage.setItem("twiggy_token", data.token);
      localStorage.setItem(USER_ID_KEY, data.user.id);
      window.dispatchEvent(new Event(AUTH_EVENT));
      router.push("/");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Authentication failed");
    }
  }

  return <main className="container"><h1>{tab === "login" ? "Sign in" : "Create account"}</h1><div className="chips" style={{justifyContent:"flex-start", marginBottom:16}}><button className="button" onClick={()=>setTab("login")}>Login</button><button className="button" onClick={()=>setTab("signup")}>Sign up</button></div><form onSubmit={submit} style={{display:"grid",gap:12,maxWidth:420}}>{tab==="signup"&&<input placeholder="Name" value={name} onChange={e=>setName(e.target.value)} required />}<input type="email" placeholder="Email" value={email} onChange={e=>setEmail(e.target.value)} required /><input type="password" placeholder="Password" value={password} onChange={e=>setPassword(e.target.value)} required /><button className="button button-primary" type="submit">Continue</button></form>{message&&<p role="alert" aria-live="assertive">{message}</p>}</main>;
}
