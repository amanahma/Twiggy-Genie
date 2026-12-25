import { API_URL } from "../app/api";

export type ServerEvent = {
  event: string;
  data: Record<string, unknown>;
};

type StreamOptions = {
  method?: "GET" | "POST";
  body?: unknown;
  signal?: AbortSignal;
  onEvent: (event: ServerEvent) => void;
};

export class StreamError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) {
    super(message);
    this.name = "StreamError";
  }
}

export async function streamSSE(path: string, options: StreamOptions): Promise<void> {
  const token = typeof window === "undefined" ? null : localStorage.getItem("twiggy_token");
  const response = await fetch(`${API_URL}${path}`, {
    method: options.method || (options.body === undefined ? "GET" : "POST"),
    headers: {
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });

  if (!response.ok) {
    let message = "Could not connect to Genie.";
    let code: string | undefined;
    try {
      const payload = await response.json();
      message = payload?.error?.message || message;
      code = payload?.error?.code;
    } catch {
      // Use the safe generic message for non-JSON API failures.
    }
    throw new StreamError(message, response.status, code);
  }
  if (!response.body) {
    throw new Error("The server did not start a stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "message";
  let dataLines: string[] = [];

  const dispatch = () => {
    if (!dataLines.length) {
      eventName = "message";
      return;
    }
    const raw = dataLines.join("\n");
    dataLines = [];
    const currentEvent = eventName;
    eventName = "message";
    try {
      const data: unknown = JSON.parse(raw);
      if (data && typeof data === "object" && !Array.isArray(data)) {
        options.onEvent({ event: currentEvent, data: data as Record<string, unknown> });
      }
    } catch {
      options.onEvent({ event: "error", data: { message: "Genie returned an unreadable event." } });
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let boundary = buffer.indexOf("\n");
      while (boundary >= 0) {
        let line = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 1);
        if (line.endsWith("\r")) line = line.slice(0, -1);
        if (line === "") {
          dispatch();
        } else if (!line.startsWith(":")) {
          const colon = line.indexOf(":");
          const field = colon < 0 ? line : line.slice(0, colon);
          let valueText = colon < 0 ? "" : line.slice(colon + 1);
          if (valueText.startsWith(" ")) valueText = valueText.slice(1);
          if (field === "event") eventName = valueText;
          if (field === "data") dataLines.push(valueText);
        }
        boundary = buffer.indexOf("\n");
      }
      if (done) break;
    }
    if (buffer.length || dataLines.length) {
      if (buffer.startsWith("data:")) dataLines.push(buffer.slice(5).trimStart());
      dispatch();
    }
  } finally {
    reader.releaseLock();
  }
}
