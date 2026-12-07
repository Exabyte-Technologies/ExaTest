import { Clock, Eye, EyeOff } from "lucide-react";
export function ExamTimer({
  seconds,
  hidden,
  mandatory,
  toggle,
}: {
  seconds: number;
  hidden: boolean;
  mandatory: boolean;
  toggle: () => void;
}) {
  const visible = !hidden || mandatory;
  const label = mandatory
    ? "Time must stay visible during the final warning"
    : hidden
      ? "Show time"
      : "Hide time";
  return (
    <div
      className={"timer " + (mandatory ? "urgent" : "")}
      role="group"
      aria-label="Exam time remaining"
    >
      <Clock size={18} aria-hidden="true" />
      <span aria-live={mandatory ? "polite" : "off"}>
        {visible
          ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
          : "Time hidden"}
      </span>
      <button
        type="button"
        className="timer-visibility icon-plain"
        aria-label={label}
        title={label}
        disabled={mandatory}
        onClick={toggle}
      >
        {visible ? <Eye size={18} /> : <EyeOff size={18} />}
      </button>
    </div>
  );
}
