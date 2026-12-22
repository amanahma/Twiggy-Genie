"use client";

import { useEffect, useState } from "react";
import { api } from "../api";

export default function ProfilePage() {
  const [profile,setProfile]=useState<any>(null);
  const [message,setMessage]=useState("");
  useEffect(()=>{api<any>("/api/me/profile").then(setProfile).catch(e=>setMessage(e.message));},[]);
  async function save(event:React.FormEvent){event.preventDefault();try{setProfile(await api("/api/me/profile",{method:"PUT",body:JSON.stringify(profile)}));setMessage("Profile saved");}catch(e){setMessage(e instanceof Error?e.message:"Could not save");}}
  if(!profile)return <main className="container">Loading profile...</main>;
  return <main className="container"><h1>Profile</h1><form onSubmit={save} style={{display:"grid",gap:12,maxWidth:480}}><label>Diet<select value={profile.diet} onChange={e=>setProfile({...profile,diet:e.target.value})}><option>veg</option><option>eggetarian</option><option>jain</option><option>nonveg</option></select></label><label>Budget<input type="number" value={profile.budget} onChange={e=>setProfile({...profile,budget:Number(e.target.value)})}/></label><label>City<select value={profile.city||"Bengaluru"} onChange={e=>setProfile({...profile,city:e.target.value})}>{["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"].map(city=><option key={city}>{city}</option>)}</select></label><button className="button button-primary" type="submit">Save profile</button></form>{message&&<p role="status" aria-live="polite">{message}</p>}</main>;
}
