import { useEffect, useRef, useState } from "react";
import { Battery, BatteryCharging, Clock3, X } from "lucide-react";
type BatteryState = { level: number | null; charging: boolean | null };
type Manager = EventTarget & { level: number; charging: boolean };
export const batterySeverity = (state: BatteryState) =>
  state.level !== null && state.charging === false
    ? state.level <= 10
      ? 2
      : state.level <= 20
        ? 1
        : 0
    : 0;
export const batteryReading = (
  level: number,
  charging: boolean,
): BatteryState =>
  Number.isFinite(level) && level >= 0 && level <= 1
    ? { level: Math.round(level * 100), charging }
    : { level: null, charging: null };
export function createBatteryReporter(clock = Date.now) {
  let last: { at: number; value: BatteryState } | null = null;
  return {
    payload(next: BatteryState) {
      return !last ||
        clock() - last.at >= 60000 ||
        batterySeverity(next) > batterySeverity(last.value) ||
        last.value.charging !== next.charging
        ? { ...next }
        : undefined;
    },
    ack(value: BatteryState | undefined) {
      if (value) last = { at: clock(), value };
    },
  };
}
export function useStudentDevice(active: boolean) {
  const [state, setState] = useState<BatteryState>({
      level: null,
      charging: null,
    }),
    [warning, setWarning] = useState("");
  const current = useRef(state),
    announced = useRef(0),
    reporter = useRef(createBatteryReporter());
  useEffect(() => {
    if (!active) return;
    let disposed = false,
      manager: Manager | undefined;
    const update = () => {
      if (disposed || !manager) return;
      const next = batteryReading(manager.level, manager.charging);
      current.current = next;
      setState(next);
      const severity = batterySeverity(next);
      if (next.charging || (next.level !== null && next.level > 25)) {
        announced.current = 0;
        setWarning("");
      }
      if (severity > announced.current) {
        announced.current = severity;
        setWarning(
          (severity === 2 ? "Battery critically low: " : "Low battery: ") +
            next.level +
            "%. Connect your charger. Your proctor will receive a battery update when connected.",
        );
      }
    };
    const getBattery = (
      navigator as Navigator & { getBattery?: () => Promise<Manager> }
    ).getBattery;
    if (getBattery)
      void getBattery
        .call(navigator)
        .then((value) => {
          manager = value;
          if (disposed) return;
          update();
          value.addEventListener("levelchange", update);
          value.addEventListener("chargingchange", update);
        })
        .catch(() => {});
    return () => {
      disposed = true;
      manager?.removeEventListener("levelchange", update);
      manager?.removeEventListener("chargingchange", update);
    };
  }, [active]);
  return {
    state,
    warning,
    dismiss: () => setWarning(""),
    payload: () => reporter.current.payload(current.current),
    ack: reporter.current.ack,
  };
}
export function StudentDeviceIndicators({
  offset,
  state,
}: {
  offset: number;
  state: BatteryState;
}) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(timer);
  }, []);
  const date = new Date(now + offset),
    time = date.toLocaleTimeString(undefined, {
      hour: "2-digit",
      minute: "2-digit",
    });
  const Icon = state.charging ? BatteryCharging : Battery;
  return (
    <div className="device-indicators" aria-label="Device status">
      <span title="Current local time">
        <Clock3 size={15} />
        <time dateTime={date.toISOString()}>{time}</time>
      </span>
      <span
        className={batterySeverity(state) ? "battery-low" : ""}
        title={
          state.level === null
            ? "Battery status unavailable in this browser"
            : state.charging
              ? "Battery charging"
              : "Battery discharging"
        }
        aria-label={
          state.level === null
            ? "Battery status unavailable"
            : state.level +
              " percent battery" +
              (state.charging ? ", charging" : "")
        }
      >
        <Icon size={17} />
        {state.level === null ? "—" : state.level + "%"}
      </span>
    </div>
  );
}
export function BatteryNotice({
  message,
  dismiss,
}: {
  message: string;
  dismiss: () => void;
}) {
  return message ? (
    <div className="battery-notice" role="status">
      <Battery size={16} />
      <span>{message}</span>
      <button
        className="icon-plain"
        type="button"
        aria-label="Dismiss battery warning"
        onClick={dismiss}
      >
        <X size={15} />
      </button>
    </div>
  ) : null;
}
