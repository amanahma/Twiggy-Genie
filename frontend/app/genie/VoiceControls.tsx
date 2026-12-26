"use client";

import { useEffect, useRef, useState } from "react";

type Recognition = {
  lang: string;
  interimResults: boolean;
  start: () => void;
  abort: () => void;
  onresult: ((event: { results: { [i: number]: { [j: number]: { transcript: string } } } }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
};

function getRecognition(): (new () => Recognition) | undefined {
  const w = window as unknown as Record<string, new () => Recognition>;
  return w.SpeechRecognition || w.webkitSpeechRecognition;
}

const icon = {
  width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
  strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const,
};

export function MicButton({ disabled, onTranscript, onError }: {
  disabled: boolean;
  onTranscript: (text: string) => void;
  onError: (message: string) => void;
}) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const recognition = useRef<Recognition | null>(null);

  useEffect(() => {
    setSupported(Boolean(getRecognition()));
    return () => recognition.current?.abort();
  }, []);

  function toggle() {
    if (listening) {
      recognition.current?.abort();
      return;
    }
    const Speech = getRecognition();
    if (!Speech) return;
    window.speechSynthesis?.cancel(); // don't let the mic hear Genie
    const listener = new Speech();
    listener.lang = "en-IN";
    listener.interimResults = false;
    listener.onresult = (event) => onTranscript(event.results[0][0].transcript);
    listener.onerror = (event) => {
      if (event.error === "aborted") return;
      onError(event.error === "not-allowed" ? "Microphone permission was denied." : "I couldn't hear that. Please try again.");
    };
    listener.onend = () => setListening(false);
    recognition.current = listener;
    setListening(true);
    listener.start();
  }

  if (!supported) return null;
  return (
    <button type="button" className={listening ? "genie-mic listening" : "genie-mic"} onClick={toggle} disabled={disabled}
      aria-pressed={listening} aria-label={listening ? "Stop listening" : "Speak your order"} title="Speak your order">
      <svg {...icon} aria-hidden="true">
        <rect x="9" y="3" width="6" height="11" rx="3" />
        <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
      </svg>
    </button>
  );
}

export function SpeakButton({ text }: { text: string }) {
  const [speaking, setSpeaking] = useState(false);
  const active = useRef(false);

  useEffect(() => () => {
    if (active.current) window.speechSynthesis?.cancel();
  }, []);

  function toggle() {
    if (!window.speechSynthesis) return;
    const wasSpeaking = active.current;
    window.speechSynthesis.cancel();
    if (wasSpeaking) {
      active.current = false;
      setSpeaking(false);
      return;
    }
    const speech = new SpeechSynthesisUtterance(text.replace(/\*\*/g, "").replace(/₹\s?(\d+)/g, "$1 rupees"));
    speech.lang = "en-IN";
    speech.onend = speech.onerror = () => {
      active.current = false;
      setSpeaking(false);
    };
    active.current = true;
    setSpeaking(true);
    window.speechSynthesis.speak(speech);
  }

  return (
    <button type="button" className="genie-speak" onClick={toggle}
      aria-label={speaking ? "Stop reading" : "Read aloud"} title={speaking ? "Stop reading" : "Read aloud"}>
      <svg {...icon} aria-hidden="true">
        {speaking
          ? <rect x="7" y="7" width="10" height="10" rx="1" />
          : <path d="M4 9v6h4l5 4V5L8 9H4zM17 8.5a5 5 0 0 1 0 7M19.5 6a9 9 0 0 1 0 12" />}
      </svg>
    </button>
  );
}
