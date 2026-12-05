import { useState } from "react";
import { api } from "./api";
import type { Attempt } from "./types";

export function ReceiptRecovery({ attempt }: { attempt: Attempt }) {
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [qr, setQR] = useState<{ image: string; url: string } | null>(null);
  return <section className="receipt-recovery">
    <h2>Your recovery code</h2>
    <code className="recovery-value">{attempt.recovery_code}</code>
    <p>Use this code to return to your submitted results.</p>
    <button onClick={async () => {
      try { setQR(await api("/attempts/" + attempt.id + "/recovery/qr", {})); }
      catch (err) { setNotice(err instanceof Error ? err.message : "Please try again."); }
    }}>Generate recovery QR</button>
    {qr && <div><img src={qr.image} width={220} alt="One-time recovery QR" /><a href={qr.url}>Open recovery link</a></div>}
    <form onSubmit={async (event) => {
      event.preventDefault(); setBusy(true);
      try {
        await api("/attempts/" + attempt.id + "/recovery/email", { email });
        setNotice("Recovery email sent.");
      } catch (err) { setNotice(err instanceof Error ? err.message : "Email could not be sent."); }
      finally { setBusy(false); }
    }}>
      <label className="field">Email your recovery code
        <input type="email" value={email} maxLength={254} required
          onChange={(event) => setEmail(event.target.value)} />
      </label>
      <button disabled={busy}>Send recovery email</button>
    </form>
    {notice && <p role="status">{notice}</p>}
  </section>;
}
