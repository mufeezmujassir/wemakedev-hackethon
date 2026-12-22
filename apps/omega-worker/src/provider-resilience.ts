export type ProviderFailureKind =
  | "CONTEXT_TOO_LARGE"
  | "RATE_LIMITED"
  | "INVALID_CREDENTIALS"
  | "ACCESS_RESTRICTED"
  | "NETWORK_TIMEOUT"
  | "TEMPORARY_OUTAGE"
  | "INVALID_OUTPUT"
  | "PERMANENT_APPLICATION";

export type ProviderFailure = {
  kind: ProviderFailureKind;
  status?: number;
  retryAfterMs?: number;
  message: string;
};

function numberHeader(value: unknown): number | undefined {
  const number = Number(value);
  return Number.isFinite(number) && number >= 0 ? number : undefined;
}

export function retryAfterMs(headers: Headers | Record<string, string | undefined> | undefined, now = Date.now()): number | undefined {
  if (!headers) return undefined;
  const value = headers instanceof Headers
    ? headers.get("retry-after") ?? headers.get("x-ratelimit-reset")
    : headers["retry-after"] ?? headers["Retry-After"] ?? headers["x-ratelimit-reset"];
  if (!value) return undefined;
  const seconds = numberHeader(value);
  if (seconds !== undefined && /^\d+(?:\.\d+)?$/.test(value.trim())) return Math.ceil(seconds * 1000);
  const date = Date.parse(value);
  return Number.isNaN(date) ? undefined : Math.max(0, date - now);
}

export function classifyProviderError(error: unknown): ProviderFailure {
  const value = error as { status?: number; statusCode?: number; response?: { status?: number; headers?: Headers }; code?: string; message?: string };
  const status = value?.status ?? value?.statusCode ?? value?.response?.status;
  const message = value?.message ?? String(error);
  const lower = message.toLowerCase();
  const retry = retryAfterMs(value?.response?.headers);
  if (status === 413 || lower.includes("context length")) return { kind: "CONTEXT_TOO_LARGE", status, message };
  if (status === 429 || lower.includes("rate limit") || lower.includes("too many requests")) return { kind: "RATE_LIMITED", status, retryAfterMs: retry, message };
  if (status === 401 || lower.includes("unauthorized") || lower.includes("invalid api key")) return { kind: "INVALID_CREDENTIALS", status, message };
  if (status === 403 || lower.includes("forbidden") || lower.includes("access denied")) return { kind: "ACCESS_RESTRICTED", status, message };
  if (["EAI_AGAIN", "ENETUNREACH", "ECONNREFUSED"].includes(value?.code ?? "") || lower.includes("fetch failed")) return { kind: "TEMPORARY_OUTAGE", status, message };
  if (value?.code === "ETIMEDOUT" || value?.code === "ECONNRESET" || lower.includes("timeout")) return { kind: "NETWORK_TIMEOUT", status, retryAfterMs: retry, message };
  if (status !== undefined && status >= 500 || lower.includes("service unavailable") || lower.includes("temporarily unavailable")) return { kind: "TEMPORARY_OUTAGE", status, retryAfterMs: retry, message };
  if (status === 400 && (lower.includes("response") || lower.includes("output") || lower.includes("validation") || lower.includes("invalid"))) return { kind: "INVALID_OUTPUT", status, message };
  if (lower.includes("json") || lower.includes("schema") || lower.includes("structured output")) return { kind: "INVALID_OUTPUT", status, message };
  return { kind: "PERMANENT_APPLICATION", status, message };
}

export function boundedBackoffMs(attempt: number, baseMs: number, maxMs: number, random = Math.random()): number {
  const exponential = Math.min(maxMs, baseMs * 2 ** Math.max(0, attempt));
  return Math.min(maxMs, Math.round(exponential * (0.75 + Math.max(0, Math.min(1, random)) * 0.5)));
}

export function withinTokenBudget(input: string, outputBudget: number, inputBudget: number): boolean {
  const inputTokens = Math.ceil(input.length / 4);
  return inputTokens <= inputBudget && outputBudget > 0;
}

export class ProviderResilienceError extends Error {
  constructor(readonly failure: ProviderFailure) {
    super(`Provider ${failure.kind} ${failure.status ?? ""}`);
    this.name = "ProviderResilienceError";
  }
}
