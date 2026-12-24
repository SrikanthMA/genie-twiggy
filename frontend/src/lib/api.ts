/** Two ways to reach Twiggy: REST for accounts and browsing, MCP for everything that touches a cart or an order. */

export class ApiError extends Error {
  constructor(public code: string, message: string, public details: Record<string, unknown> = {}, public status = 0) {
    super(message);
  }
}

const OFFLINE = "Can't reach Twiggy. Check your connection and try again.";

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: init.method ?? (init.body ? "POST" : "GET"),
      headers: init.body ? { "Content-Type": "application/json" } : undefined,
      body: init.body ? JSON.stringify(init.body) : undefined,
    });
  } catch {
    throw new ApiError("OFFLINE", OFFLINE);
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error;
    throw new ApiError(e?.code ?? "HTTP", e?.message ?? `Twiggy answered with an error (${res.status}).`, e?.details, res.status);
  }
  return data as T;
}

let nextId = 1;

/** Call one of the eight MCP tools, exactly as an outside assistant would. */
export async function tool<T>(name: string, args: Record<string, unknown> = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/mcp", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18" },
      body: JSON.stringify({ jsonrpc: "2.0", id: nextId++, method: "tools/call", params: { name, arguments: args } }),
    });
  } catch {
    throw new ApiError("OFFLINE", OFFLINE);
  }
  const data = await res.json().catch(() => null);
  if (data?.error || !data?.result) {
    throw new ApiError(res.status === 401 ? "UNAUTHENTICATED" : "MCP", res.status === 401 ? "Log in to continue." : (data?.error?.message ?? OFFLINE), {}, res.status);
  }
  const { isError, structuredContent, content } = data.result;
  if (isError) {
    const e = structuredContent?.error;
    throw new ApiError(e?.code ?? "TOOL", e?.message ?? content?.[0]?.text ?? "That didn't work.", e?.details);
  }
  return structuredContent as T;
}

/** Read a server-sent event stream made with fetch, so cookies and POST bodies work. */
export async function readEvents(res: Response, on: (event: string, data: any) => void): Promise<void> {
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    let end: number;
    while ((end = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data) on(event, JSON.parse(data));
    }
  }
}

export const rupees = (n: number) => `₹${n.toLocaleString("en-IN")}`;
export const words = (s: string) => s.replaceAll("_", " ");
export const baseName = (dish: string) => dish.split(" (")[0];
