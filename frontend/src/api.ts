export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public data?: unknown,
  ) {
    super(message);
  }
}
function detail(data: unknown): string {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.map(detail).join(" ");
  if (data && typeof data === "object") {
    if ("detail" in data) return detail(data.detail);
    return Object.values(data).map(detail).join(" ");
  }
  return "The request could not be completed.";
}
export async function api<T>(
  path: string,
  body?: unknown,
  method?: string,
  signal?: AbortSignal,
): Promise<T> {
  const token =
    document.cookie
      .split("; ")
      .find((v) => v.startsWith("csrftoken="))
      ?.split("=")[1] || "";
  const form = body instanceof FormData;
  const timeout = signal ? undefined : new AbortController();
  const timeoutId = timeout
    ? globalThis.setTimeout(() => timeout.abort(), 30000)
    : undefined;
  try {
    const response = await fetch("/api/v1" + path, {
      method: method || (body === undefined ? "GET" : "POST"),
      credentials: "same-origin",
      signal: signal || timeout?.signal,
      headers: {
        ...(form ? {} : { "Content-Type": "application/json" }),
        "X-CSRFToken": decodeURIComponent(token),
      },
      body: body === undefined ? undefined : form ? body : JSON.stringify(body),
    });
    let parsed = true;
    const json =
      response.status === 204
        ? {}
        : await response.json().catch((error) => {
            if (signal?.aborted || timeout?.signal.aborted) throw error;
            parsed = false;
            return {
              detail: "The server could not complete this request. Try again.",
            };
          });
    if (!parsed && response.ok) throw new ApiError(502, detail(json));
    if (!response.ok) throw new ApiError(response.status, detail(json), json);
    return json as T;
  } catch (error) {
    if (timeout?.signal.aborted)
      throw new ApiError(
        408,
        "The server did not respond in time. Your entries remain on this page. Refresh the status before retrying an action.",
      );
    throw error;
  } finally {
    if (timeoutId !== undefined) globalThis.clearTimeout(timeoutId);
  }
}
export function downloadCSV(name: string, rows: (string | number)[][]) {
  const safe = (x: string | number) => {
    let s = String(x);
    if (/^[=+@\-\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  };
  const url = URL.createObjectURL(
    new Blob([rows.map((r) => r.map(safe).join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}
export async function sebProof(deliveryId: string) {
  const expected = location.origin + "/take/" + deliveryId;
  if (location.href !== expected) history.replaceState(null, "", expected);
  const seb = (
    window as unknown as {
      SafeExamBrowser?: {
        security?: {
          updateKeys?: (cb: () => void) => void;
          configKey?: string;
          browserExamKey?: string;
        };
      };
    }
  ).SafeExamBrowser;
  if (seb?.security?.updateKeys)
    await Promise.race([
      new Promise<void>((resolve) => seb.security!.updateKeys!(resolve)),
      new Promise<void>((resolve) => setTimeout(resolve, 1500)),
    ]);
  return {
    url: expected,
    ...(seb?.security?.configKey ? { configKey: seb.security.configKey } : {}),
    ...(seb?.security?.browserExamKey
      ? { browserExamKey: seb.security.browserExamKey }
      : {}),
  };
}
