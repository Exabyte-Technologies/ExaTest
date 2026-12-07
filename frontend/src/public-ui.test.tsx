import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { ExamTimer } from "./ExamTimer";
import { PublicHome } from "./PublicHome";
import { StudentDeviceIndicators } from "./StudentDevice";
describe("student header refinements", () => {
  it("omits unavailable battery information while retaining the clock", () => {
    const html = renderToStaticMarkup(
      <StudentDeviceIndicators
        offset={0}
        state={{ level: null, charging: null }}
      />,
    );
    expect(html).toContain("<time");
    expect(html).not.toContain("lucide-battery");
    expect(html).not.toContain("Battery status unavailable");
    expect(html).not.toContain("%");
  });
  it("keeps a real zero battery visible and distinguishes charging", () => {
    const empty = renderToStaticMarkup(
      <StudentDeviceIndicators
        offset={0}
        state={{ level: 0, charging: false }}
      />,
    );
    expect(empty).toContain("0 percent battery");
    expect(empty).toContain("battery-low");
    const charging = renderToStaticMarkup(
      <StudentDeviceIndicators
        offset={0}
        state={{ level: 10, charging: true }}
      />,
    );
    expect(charging).toContain("charging");
    expect(charging).not.toContain("battery-low");
  });
  it("contains the hide control inside the timer after the clock and countdown", () => {
    const html = renderToStaticMarkup(
      <ExamTimer
        seconds={125}
        hidden={false}
        mandatory={false}
        toggle={() => {}}
      />,
    );
    expect(html).toMatch(
      /lucide-clock[\s\S]*2:05[\s\S]*<button[\s\S]*Hide time[\s\S]*<\/button><\/div>/,
    );
  });
  it("shows the hidden eye in hidden state and forces a disabled visible final warning", () => {
    const hidden = renderToStaticMarkup(
      <ExamTimer seconds={60} hidden mandatory={false} toggle={() => {}} />,
    );
    expect(hidden).toContain("Time hidden");
    expect(hidden).toContain("lucide-eye-off");
    expect(hidden).not.toContain("1:00");
    const forced = renderToStaticMarkup(
      <ExamTimer seconds={60} hidden mandatory toggle={() => {}} />,
    );
    expect(forced).toContain("urgent");
    expect(forced).toContain("1:00");
    expect(forced).toContain("disabled");
    expect(forced).not.toContain("Time hidden");
  });
});
it("public tour links to real guides and teacher sign-in without claiming planned question types", () => {
  const html = renderToStaticMarkup(
    <MemoryRouter>
      <PublicHome />
    </MemoryRouter>,
  );
  expect(html).toContain('href="/docs/"');
  expect(html).toContain('href="/login"');
  expect(html).toContain("seven question types");
  expect(html).toContain("Documentation");
  expect(html).not.toContain("Tawk_API");
  expect(html).not.toContain("matching questions");
});
