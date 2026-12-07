import { describe, expect, it, afterEach, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { can, commandPermission, togglePermission } from "./access";
import {
  batteryReading,
  batterySeverity,
  createBatteryReporter,
  StudentDeviceIndicators,
  BatteryNotice,
} from "./StudentDevice";
afterEach(() => vi.useRealTimers());
describe("granular teacher permissions", () => {
  it("does not infer rights from a preset name or ownership-looking label", () => {
    expect(can({ permissions: ["view_progress"] }, "grade_work")).toBe(false);
    expect(can({ permissions: ["grade_work"] }, "grade_work")).toBe(true);
    expect(can({}, "view_progress")).toBe(false);
    expect(commandPermission.pause).toBe("pause_student");
    expect(commandPermission.resume).toBe("pause_student");
    expect(commandPermission.set_timed).toBe("set_timing");
  });
  it("keeps prerequisite access consistent when toggling advanced permissions", () => {
    const dependencies = {
      grade_work: ["view_work"],
      export_reports: ["view_work"],
      export_recovery: ["recovery"],
    };
    const graded = togglePermission(
      ["view_progress"],
      "grade_work",
      true,
      dependencies,
      "view_progress",
    );
    expect(graded).toEqual(["grade_work", "view_progress", "view_work"]);
    expect(
      togglePermission(
        [...graded, "export_reports"],
        "view_work",
        false,
        dependencies,
        "view_progress",
      ),
    ).toEqual(["view_progress"]);
    expect(
      togglePermission(
        ["view_progress"],
        "view_progress",
        false,
        dependencies,
        "view_progress",
      ),
    ).toEqual(["view_progress"]);
  });
});
describe("advisory battery reporting", () => {
  it("validates and rounds native readings and classifies only discharging thresholds", () => {
    expect(batteryReading(0.204, false)).toEqual({
      level: 20,
      charging: false,
    });
    expect(batteryReading(NaN, false)).toEqual({ level: null, charging: null });
    expect(batteryReading(1.1, true)).toEqual({ level: null, charging: null });
    expect(batterySeverity({ level: null, charging: null })).toBe(0);
    expect(batterySeverity({ level: 0, charging: false })).toBe(2);
    expect(batterySeverity({ level: 10, charging: false })).toBe(2);
    expect(batterySeverity({ level: 20, charging: false })).toBe(1);
    expect(batterySeverity({ level: 21, charging: false })).toBe(0);
    expect(batterySeverity({ level: 3, charging: true })).toBe(0);
  });
  it("coalesces normal changes for one minute but immediately reports severity/charging changes", () => {
    let now = 0;
    const reporter = createBatteryReporter(() => now),
      initial = { level: 80, charging: false };
    reporter.ack(reporter.payload(initial));
    now = 8000;
    expect(reporter.payload({ level: 79, charging: false })).toBeUndefined();
    expect(reporter.payload({ level: 20, charging: false })).toEqual({
      level: 20,
      charging: false,
    });
    reporter.ack({ level: 20, charging: false });
    now = 16000;
    expect(reporter.payload({ level: 19, charging: false })).toBeUndefined();
    expect(reporter.payload({ level: 10, charging: false })).toBeDefined();
    reporter.ack({ level: 10, charging: false });
    expect(reporter.payload({ level: 10, charging: true })).toBeDefined();
    now = 76000;
    expect(reporter.payload({ level: 9, charging: false })).toBeDefined();
  });
  it("retains unacknowledged critical telemetry for the next existing request", () => {
    const reporter = createBatteryReporter(() => 0),
      critical = { level: 5, charging: false };
    expect(reporter.payload(critical)).toEqual(critical);
    expect(reporter.payload(critical)).toEqual(critical);
    reporter.ack(critical);
    expect(reporter.payload(critical)).toBeUndefined();
  });
  it("renders a compact clock and honest unavailable/charging indicators without prompting", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-07T01:00:00Z"));
    const unsupported = renderToStaticMarkup(
      <StudentDeviceIndicators
        offset={60000}
        state={{ level: null, charging: null }}
      />,
    );
    expect(unsupported).toContain('dateTime="2026-12-07T01:01:00.000Z"');
    expect(unsupported).not.toContain("Battery status unavailable");
    expect(unsupported).not.toContain("lucide-battery");
    expect(unsupported).not.toContain("0%");
    const charging = renderToStaticMarkup(
      <StudentDeviceIndicators
        offset={0}
        state={{ level: 10, charging: true }}
      />,
    );
    expect(charging).toContain("10 percent battery, charging");
    expect(charging).not.toContain("battery-low");
    expect(
      renderToStaticMarkup(
        <BatteryNotice message="Connect your charger" dismiss={() => {}} />,
      ),
    ).toContain('role="status"');
  });
});
