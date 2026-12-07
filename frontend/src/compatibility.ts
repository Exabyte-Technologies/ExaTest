/** JSON-only editor/API records; avoids requiring structuredClone in older WebViews. */
export function copyJSON<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

/** RFC 4122 v4 using Web Crypto, including WebViews predating randomUUID. */
export function newId(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join(
    "",
  );
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function detectFlexGap(): void {
  const probe = document.createElement("div");
  probe.className = "flex-gap-probe";
  probe.appendChild(document.createElement("div"));
  probe.appendChild(document.createElement("div"));
  document.body.appendChild(probe);
  const supported = probe.scrollHeight === 3;
  document.body.removeChild(probe);
  document.documentElement.classList.toggle("no-flex-gap", !supported);
}

/** FileReader keeps uploads usable on WebViews predating Blob.arrayBuffer(). */
export function blobBuffer(blob: Blob): Promise<ArrayBuffer> {
  if (typeof blob.arrayBuffer === "function") return blob.arrayBuffer();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      if (reader.result !== null && typeof reader.result !== "string")
        resolve(reader.result);
      else reject(new Error("The selected file could not be read."));
    };
    reader.onerror = () =>
      reject(reader.error || new Error("The selected file could not be read."));
    reader.onabort = () =>
      reject(new Error("Reading the selected file was interrupted."));
    reader.readAsArrayBuffer(blob);
  });
}
