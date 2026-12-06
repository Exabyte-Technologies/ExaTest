import type { Attempt } from "./types";
import { RecoveryDetails } from "./RecoveryTools";
export function ReceiptRecovery({ attempt }: { attempt: Attempt }) {
  return (
    <section className="receipt-recovery">
      <h2>Return to your submission</h2>
      <p>Keep a recovery code or email yourself a copy for later.</p>
      <RecoveryDetails attempt={attempt.id} email />
    </section>
  );
}
