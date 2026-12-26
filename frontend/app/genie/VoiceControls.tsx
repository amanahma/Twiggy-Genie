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

type Props = {
  running: boolean;
  reply: string; // Genie's latest reply, or "" if there is none
  onTranscript: (text: string) => void;
  onError: (message: string) => void;
};

function getRecognition(): (new () => Recognition) | undefined {
  const w = window as unknown as Record<string, new () => Recognition>;
  return w.SpeechRecognition || w.webkitSpeechRecognition;
}

export default function VoiceControls({ running, reply, onTranscript, onError }: Props) {
  const [canListen, setCanListen] = useState(false);
  const [listening, setListening] = useState(false);
  const [speakOn, setSpeakOn] = useState(false);
  const recognition = useRef<Recognition | null>(null);
  const wasRunning = useRef(false);

  // Check browser support, and stop everything when leaving the page
  useEffect(() => {
    setCanListen(Boolean(getRecognition()));
    return () => {
      recognition.current?.abort();
      window.speechSynthesis?.cancel();
    };
  }, []);

  // Speak once, when a reply has finished streaming
  useEffect(() => {
    if (wasRunning.current && !running && speakOn && reply && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      const speech = new SpeechSynthesisUtterance(reply.replace(/\*\*/g, "").replace(/₹\s?(\d+)/g, "$1 rupees"));
      speech.lang = "en-IN";
      window.speechSynthesis.speak(speech);
    }
    wasRunning.current = running;
  }, [running, reply, speakOn]);

  // New chat clears the reply, so stop talking
  useEffect(() => {
    if (!reply) window.speechSynthesis?.cancel();
  }, [reply]);

  function toggleMic() {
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

  function toggleSpeaker() {
    if (speakOn) window.speechSynthesis?.cancel();
    setSpeakOn(!speakOn);
  }

  return (
    <div style={{ display: "flex", gap: 8 }}>
      {canListen && (
        <button type="button" className={listening ? "button button-primary" : "button"} onClick={toggleMic} disabled={running}
          aria-pressed={listening} aria-label={listening ? "Stop listening" : "Speak your order"}>
          {listening ? "⏹️" : "🎤"}
        </button>
      )}
      <button type="button" className="button" onClick={toggleSpeaker}
        aria-pressed={speakOn} aria-label={speakOn ? "Turn voice replies off" : "Turn voice replies on"}>
        {speakOn ? "🔊" : "🔇"}
      </button>
    </div>
  );
}
