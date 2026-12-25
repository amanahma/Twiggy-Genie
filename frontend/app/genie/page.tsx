"use client";

import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ServerEvent, streamSSE } from "../../lib/sse";

type CartItem = {
  dish_id: string;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
};

type CartState = {
  items: CartItem[];
  restaurant: string | null;
  subtotal: number;
  total: number;
  budget: number;
  over_budget: boolean;
  requires_high_value: boolean;
  eta_minutes: number;
};

type Preview = {
  confirmation_id: string;
  items: CartItem[];
  total: number;
  eta_minutes: number;
  requires_high_value: boolean;
  over_budget: boolean;
  budget?: number;
  warnings: string[];
};

type PlacedOrder = {
  id: string;
  status: string;
  items: CartItem[];
  total: number;
  eta_minutes: number;
  minutes_remaining: number;
  can_cancel: boolean;
};

type Message = { id: string; role: "user" | "assistant"; text: string };
type Trace = {
  id: string;
  name: string;
  arguments: unknown;
  status: "running" | "ok" | "blocked";
  summary: string;
};

const CONVERSATION_KEY = "twiggy_genie_conversation";
const SAMPLES = [
  "Something spicy under ₹300, no peanuts",
  "A light Jain lunch",
  "Chicken biryani for two",
  "Make it two",
];
const ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const ORDER_LABELS = ["Placed", "Accepted", "Preparing", "Out for delivery", "Delivered"];

function renderBoldText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, index) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    }
    return <span key={index}>{part}</span>;
  });
}

export default function GeniePage() {
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [traces, setTraces] = useState<Trace[]>([]);
  const [cart, setCart] = useState<CartState | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [confirmationStage, setConfirmationStage] = useState("confirm");
  const [largeOrderConfirmed, setLargeOrderConfirmed] = useState(false);
  const [order, setOrder] = useState<PlacedOrder | null>(null);
  const [error, setError] = useState("");
  const [input, setInput] = useState("");
  const [running, setRunning] = useState(false);
  const [canceling, setCanceling] = useState(false);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const chatController = useRef<AbortController | null>(null);
  const orderController = useRef<AbortController | null>(null);
  const trackedOrderId = useRef("");

  useEffect(() => {
    setConversationId(sessionStorage.getItem(CONVERSATION_KEY) || "");
    api<CartState>("/api/cart").then(setCart).catch((cause) => {
      setError(cause instanceof Error ? cause.message : "Could not load your cart.");
    });
    return () => {
      chatController.current?.abort();
      orderController.current?.abort();
    };
  }, []);

  useEffect(() => {
    transcriptRef.current?.scrollTo({ top: transcriptRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, traces]);

  function startOrderTracking(orderId: string) {
    if (trackedOrderId.current === orderId) return;
    orderController.current?.abort();
    trackedOrderId.current = orderId;
    const controller = new AbortController();
    orderController.current = controller;
    void streamSSE(`/api/orders/${encodeURIComponent(orderId)}/events`, {
      method: "GET",
      signal: controller.signal,
      onEvent: (event) => {
        if (event.event !== "status") return;
        const status = String(event.data.status || "");
        setOrder((current) => current ? {
          ...current,
          status,
          minutes_remaining: Number(event.data.minutes_remaining || 0),
          can_cancel: status === "PLACED" || status === "ACCEPTED",
        } : current);
      },
    }).catch((cause) => {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : "Order tracking stopped unexpectedly.");
      }
    });
  }

  function handleEvent(event: ServerEvent) {
    const data = event.data;
    if (event.event === "conversation" && typeof data.id === "string") {
      setConversationId(data.id);
      sessionStorage.setItem(CONVERSATION_KEY, data.id);
    } else if (event.event === "token" && typeof data.text === "string") {
      setMessages((current) => {
        const next = [...current];
        const last = next[next.length - 1];
        if (last?.role === "assistant") {
          next[next.length - 1] = { ...last, text: last.text + data.text };
        }
        return next;
      });
    } else if (event.event === "tool_call") {
      setTraces((current) => [...current, {
        id: String(data.id || `${Date.now()}`),
        name: String(data.name || "tool"),
        arguments: data.arguments || {},
        status: "running",
        summary: "Running",
      }]);
    } else if (event.event === "tool_result") {
      setTraces((current) => current.map((trace) => trace.id === data.id ? {
        ...trace,
        status: data.ok === true ? "ok" : "blocked",
        summary: String(data.summary || (data.ok === true ? "Completed" : "Blocked")),
      } : trace));
      if (data.name === "add_to_cart" && data.ok === true) {
        setPreview(null);
        setLargeOrderConfirmed(false);
      }
    } else if (event.event === "cart") {
      setCart(data as unknown as CartState);
    } else if (event.event === "preview") {
      setPreview(data as unknown as Preview);
      setConfirmationStage("confirm");
      setLargeOrderConfirmed(false);
    } else if (event.event === "needs_confirmation") {
      setConfirmationStage(String(data.stage || "confirm"));
      setPreview((current) => current ? {
        ...current,
        confirmation_id: String(data.confirmation_id || current.confirmation_id),
        total: Number(data.total ?? current.total),
        requires_high_value: data.requires_high_value === true,
      } : current);
    } else if (event.event === "order") {
      const placed = data as unknown as PlacedOrder;
      setOrder(placed);
      setPreview(null);
      startOrderTracking(placed.id);
    } else if (event.event === "error") {
      setError(String(data.message || "Genie could not complete that request."));
    }
  }

  async function sendMessage(message: string | null, action?: "confirm") {
    if (running) return;
    if (!localStorage.getItem("twiggy_token")) {
      setError("Sign in first to chat with Genie.");
      return;
    }
    setError("");
    setRunning(true);
    const assistantId = `assistant-${Date.now()}`;
    if (message) {
      setMessages((current) => [
        ...current,
        { id: `user-${Date.now()}`, role: "user", text: message },
        { id: assistantId, role: "assistant", text: "" },
      ]);
    } else {
      setMessages((current) => [...current, { id: assistantId, role: "assistant", text: "" }]);
    }
    const controller = new AbortController();
    chatController.current = controller;
    try {
      await streamSSE("/api/genie/chat", {
        method: "POST",
        signal: controller.signal,
        body: {
          message,
          conversation_id: conversationId || null,
          ...(action ? {
            action,
            confirmation_id: preview?.confirmation_id || null,
            confirm_high_value: largeOrderConfirmed,
          } : {}),
        },
        onEvent: handleEvent,
      });
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : "Genie could not complete that request.");
        setMessages((current) => current.filter((item) => item.id !== assistantId || item.text.length > 0));
      }
    } finally {
      setRunning(false);
      chatController.current = null;
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const message = input.trim();
    if (!message) return;
    setInput("");
    void sendMessage(message);
  }

  function inputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function newChat() {
    sessionStorage.removeItem(CONVERSATION_KEY);
    setConversationId("");
    setMessages([]);
    setTraces([]);
    setPreview(null);
    setLargeOrderConfirmed(false);
    setError("");
  }

  async function cancelOrder() {
    if (!order) return;
    setCanceling(true);
    try {
      const result = await api<PlacedOrder>(`/api/orders/${encodeURIComponent(order.id)}/cancel`, { method: "POST" });
      setOrder(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not cancel this order.");
    } finally {
      setCanceling(false);
    }
  }

  const progressIndex = order ? ORDER_STAGES.indexOf(order.status) : -1;
  const budgetPercent = cart && cart.budget > 0 ? Math.min(100, (cart.total / cart.budget) * 100) : 0;

  return (
    <>
      <a className="skip-link" href="#genie-chat">Skip to chat</a>
      <header className="topbar">
        <a className="brand" href="/">Twiggy Genie</a>
        <nav className="nav" aria-label="Primary navigation">
          <a href="/">Home</a>
          <a href="/cart">Cart</a>
          <a href="/orders">Orders</a>
          <a className="button" href="/profile">Profile</a>
        </nav>
      </header>
      <main className="genie-page">
        <div className="genie-heading">
          <div>
            <p className="genie-eyebrow">YOUR FOOD ASSISTANT</p>
            <h1>Chat with Genie</h1>
            <p className="muted">Tell Genie what sounds good. Your order is placed only after you confirm.</p>
          </div>
          <button type="button" className="button" onClick={newChat} disabled={running}>New chat</button>
        </div>

        {error && <div className="genie-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={() => setError("")} aria-label="Dismiss error">×</button>
        </div>}

        <div className="genie-layout">
          <section className="genie-chat-panel card" id="genie-chat" aria-label="Genie conversation">
            <div className="genie-transcript" ref={transcriptRef} aria-live="polite" aria-relevant="additions text">
              {messages.length === 0 && <div className="genie-welcome">
                <span className="genie-avatar" aria-hidden="true">G</span>
                <div><strong>Hi, I’m Genie.</strong><p>Tell me what you’d like to eat and I’ll find a safe option.</p></div>
              </div>}
              {messages.map((message) => <div className={`genie-message genie-message-${message.role}`} key={message.id}>
                {message.role === "assistant" && <span className="genie-avatar" aria-hidden="true">G</span>}
                <div className="genie-bubble">{message.text ? (message.role === "assistant" ? renderBoldText(message.text) : message.text) : (running && message.role === "assistant" ? <span className="genie-thinking">Genie is thinking…</span> : null)}</div>
              </div>)}
              {traces.length > 0 && <div className="genie-traces" aria-label="Tool activity">
                {traces.map((trace) => <details className={`genie-trace genie-trace-${trace.status}`} key={trace.id}>
                  <summary>
                    <span aria-hidden="true">{trace.status === "running" ? "…" : trace.status === "ok" ? "✓" : "!"}</span>
                    <strong>{trace.name}</strong><span>{trace.summary}</span>
                  </summary>
                  <pre>{JSON.stringify(trace.arguments, null, 2)}</pre>
                </details>)}
              </div>}
            </div>

            <div className="genie-composer">
              <div className="genie-samples" aria-label="Sample prompts">
                {SAMPLES.map((sample) => <button type="button" className="genie-sample" key={sample} disabled={running} onClick={() => {
                  setInput(sample);
                }}>{sample}</button>)}
              </div>
              <form onSubmit={submit}>
                <label className="sr-only" htmlFor="genie-input">Message Genie</label>
                <textarea id="genie-input" value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={inputKeyDown} placeholder="What are you craving?" disabled={running} rows={2} />
                <div className="genie-compose-actions">
                  <span className="muted">Enter to send · Shift+Enter for a new line</span>
                  {running ? <button className="button" type="button" onClick={() => chatController.current?.abort()}>Stop</button> :
                    <button className="button button-primary" type="submit" disabled={!input.trim()}>Send</button>}
                </div>
              </form>
            </div>
          </section>

          <aside className="genie-side-panel" aria-label="Cart and order">
            <section className="card genie-side-card">
              <div className="genie-section-heading"><h2>Your cart</h2><a href="/cart">Open cart</a></div>
              {cart && cart.items.length > 0 ? <>
                <ul className="genie-cart-items">
                  {cart.items.map((item) => <li key={item.dish_id}>
                    <span>{item.name} <small>× {item.quantity}</small></span><strong>₹{item.line_total}</strong>
                  </li>)}
                </ul>
                <div className="genie-total-row"><span>Total</span><strong>₹{cart.total}</strong></div>
                <div className="genie-budget-label"><span>Budget · ₹{cart.budget}</span><span>{Math.round(budgetPercent)}%</span></div>
                <div className="genie-budget-track" role="progressbar" aria-label="Cart budget used" aria-valuenow={Math.round(budgetPercent)} aria-valuemin={0} aria-valuemax={100}>
                  <span className={cart.over_budget ? "over" : ""} style={{ width: `${budgetPercent}%` }} />
                </div>
                {cart.over_budget && <p className="genie-warning">This cart is above your budget.</p>}
                <p className="muted genie-eta">Estimated delivery: {cart.eta_minutes} min</p>
              </> : <p className="muted">Your cart is empty. Ask Genie to find something.</p>}
            </section>

            {preview && <section className="card genie-side-card genie-preview">
              <p className="genie-eyebrow">ORDER PREVIEW</p>
              <h2>Review before placing</h2>
              {confirmationStage === "confirm_high_value" && <p className="genie-warning">Confirm once more to place this large order.</p>}
              <ul className="genie-cart-items">
                {preview.items.map((item) => <li key={item.dish_id}>
                  <span>{item.name} <small>× {item.quantity}</small></span><strong>₹{item.line_total}</strong>
                </li>)}
              </ul>
              <div className="genie-total-row"><span>Total</span><strong>₹{preview.total}</strong></div>
              <p className="muted genie-eta">Estimated delivery: {preview.eta_minutes} min</p>
              {preview.warnings.map((warning) => <p className="genie-warning" key={warning}>{warning}</p>)}
              {preview.requires_high_value && <label className="genie-checkbox">
                <input type="checkbox" checked={largeOrderConfirmed} onChange={(event) => setLargeOrderConfirmed(event.target.checked)} />
                <span>I confirm this large order</span>
              </label>}
              <button type="button" className="button button-primary genie-confirm" disabled={running || (preview.requires_high_value && !largeOrderConfirmed)} onClick={() => void sendMessage(null, "confirm")}>
                Confirm and place order
              </button>
            </section>}

            {order && <section className="card genie-side-card genie-order">
              <p className="genie-eyebrow">ORDER TRACKER</p>
              <h2>Order in progress</h2>
              <p>₹{order.total} · {order.minutes_remaining} min remaining</p>
              <ol className="genie-stepper">
                {ORDER_LABELS.map((label, index) => <li className={index <= progressIndex ? "reached" : ""} key={label}>
                  <span aria-hidden="true">{index <= progressIndex ? "✓" : index + 1}</span>{label}
                </li>)}
              </ol>
              {order.can_cancel && <button type="button" className="button genie-cancel" disabled={canceling} onClick={() => void cancelOrder()}>
                {canceling ? "Cancelling…" : "Cancel order"}
              </button>}
            </section>}
          </aside>
        </div>
      </main>
    </>
  );
}
