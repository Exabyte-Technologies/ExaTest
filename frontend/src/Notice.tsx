import type { ReactNode } from "react";
import { CheckCircle2, Info, TriangleAlert } from "lucide-react";

export type NoticeKind = "error" | "warning" | "info" | "success";
export type Feedback = { kind: NoticeKind; text: string };

export function Notice({
  children,
  kind = "error",
}: {
  children: ReactNode;
  kind?: NoticeKind;
}) {
  const Icon =
    kind === "success" ? CheckCircle2 : kind === "info" ? Info : TriangleAlert;
  return (
    <div
      className={"notice " + kind}
      role={kind === "error" ? "alert" : "status"}
    >
      <Icon size={18} aria-hidden="true" />
      <div className="notice-content">{children}</div>
    </div>
  );
}
