#!/usr/bin/env python3
"""Local browser regression for interrupted uploads, annotations, locked review and PDF fallback.
Requires the expanded demo and its running API/media worker; recording readiness is a test double.
"""
import argparse
from pathlib import Path
import tempfile
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from pypdf import PdfWriter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://localhost:5173")
    parser.add_argument("--delivery", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--test", default="4")
    parser.add_argument(
        "--skip-uploads",
        action="store_true",
        help="Skip already-verified upload recovery when checking review/submission.",
    )
    parser.add_argument(
        "--submit",
        action="store_true",
        help="Finally submit the disposable demo attempt and verify teacher marking/results.",
    )
    parser.add_argument(
        "--teacher-session",
        type=Path,
        default=Path("artifacts/question-system/teacher-session.json"),
    )
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/question-system")
    )
    args = parser.parse_args()
    if urlsplit(args.origin).hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("Local instances only.")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="exatest-retry-"
    ) as temporary, sync_playwright() as p:
        fixture = Path(temporary) / "retry.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        with fixture.open("wb") as stream:
            writer.write(stream)
        browser = p.webkit.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        context.add_init_script(
            'Object.defineProperty(navigator,"mediaDevices",{value:{getUserMedia:async()=>new MediaStream(),enumerateDevices:async()=>[]}});window.MediaRecorder=class {constructor(s){this.stream=s;this.mimeType="audio/wav"}static isTypeSupported(){return false}};'
        )
        page = context.new_page()
        page.set_default_timeout(20000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.origin + "/take/" + args.delivery, wait_until="networkidle")
        page.get_by_role("button", name="Check this device", exact=True).click()
        page.get_by_text("Device checks passed.", exact=False).wait_for()
        page.get_by_label("Student username", exact=True).fill("example-student")
        page.get_by_label("Password", exact=True).fill("ExampleStudent!28")
        page.get_by_role("button", name="Start or resume test", exact=True).click()
        page.locator(".question-dots button").first.wait_for()

        def select(number):
            page.locator(".question-dots button").nth(number - 1).click()
            page.get_by_text(f"Question {number} of 22", exact=True).wait_for()

        if not args.skip_uploads:
            state = {"abort": True, "asset": None}
            parts = []

            def interrupt(route):
                request = route.request
                if (
                    request.method == "POST"
                    and request.headers.get("content-type", "").startswith(
                        "application/json"
                    )
                    and request.post_data_json.get("action") == "complete"
                    and state["abort"]
                ):
                    state["asset"] = request.url.rsplit("/", 1)[-1]
                    state["abort"] = False
                    route.abort("internetdisconnected")
                else:
                    route.continue_()

            def observe(request):
                if (
                    "/uploads/" in request.url
                    and request.method == "POST"
                    and "multipart/form-data" in request.headers.get("content-type", "")
                ):
                    parts.append(request.url)

            page.on("request", observe)
            page.route("**/api/v1/uploads/*", interrupt)
            select(13)
            page.locator(".media-answer input[type=file]").set_input_files(str(fixture))
            page.get_by_text("Device copy retained: retry.pdf", exact=True).wait_for()
            asset = state["asset"]
            before = len(parts)
            assert asset and before == 1
            page.reload(wait_until="networkidle")
            page.locator(".question-dots button").first.wait_for()
            select(13)
            page.get_by_role("button", name="Resume upload", exact=True).click()
            page.locator(f'[data-asset-id="{asset}"]').get_by_text(
                "Saved and validated", exact=True
            ).wait_for(timeout=45000)
            assert len(parts) == before, "Acknowledged bytes were uploaded again"
            print(
                "Interrupted upload survived reload and resumed without retransmitting its acknowledged part.",
                flush=True,
            )
            state["abort"] = True
            page.locator(".media-answer input[type=file]").set_input_files(str(fixture))
            page.get_by_text("Device copy retained: retry.pdf", exact=True).wait_for()
            cancelled = state["asset"]
            page.get_by_role("button", name="Discard device copy", exact=True).click()
            page.get_by_role("button", name="Discard upload", exact=True).click()
            page.locator(".pending-attachment").wait_for(state="detached")
            assert (
                page.request.get(args.origin + "/api/v1/uploads/" + cancelled).json()[
                    "state"
                ]
                == "cancelled"
            )
            print("Discard cancelled the unfinished server session.", flush=True)
        select(9)
        leaf = page.locator(".dropdown-selections .annotation-target").first
        leaf.evaluate(
            'element=>{const node=document.createTreeWalker(element,NodeFilter.SHOW_TEXT).nextNode();const range=document.createRange();range.setStart(node,0);range.setEnd(node,Math.min(3,node.length));const selection=getSelection();selection.removeAllRanges();selection.addRange(range);element.dispatchEvent(new MouseEvent("mouseup",{bubbles:true}));}'
        )
        with page.expect_response(
            lambda response: response.url.endswith("/save")
            and response.request.method == "POST"
        ):
            page.get_by_role("button", name="Highlight yellow", exact=True).click()
        if not page.locator(".question-notes textarea").first.is_visible():
            page.get_by_role("button", name="Notes", exact=False).click()
        with page.expect_response(
            lambda response: response.url.endswith("/save")
            and response.request.method == "POST"
        ):
            page.locator(".question-notes textarea").first.fill(
                "Demo annotation note " + str(time.monotonic_ns())
            )
        page.locator(".dropdown-selections mark.yellow").wait_for()
        teacher = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            storage_state=str(args.teacher_session),
        )
        review = teacher.new_page()
        review.set_default_timeout(20000)
        review.on("pageerror", lambda error: errors.append(str(error)))
        review.goto(args.origin + "/review/" + args.attempt, wait_until="networkidle")
        review.locator(".review-question-nav button").nth(8).click()
        review.locator(".dropdown-trigger").wait_for()
        assert review.locator(".dropdown-trigger").is_disabled()
        review.locator(".dropdown-selections mark.yellow").wait_for()
        assert (
            review.get_by_role("button", name="Flag for review", exact=True).count()
            == 0
        )
        review.screenshot(
            path=str(args.output / "teacher-student-view.png"), full_page=True
        )
        review.goto(
            args.origin + "/review/" + args.attempt + "?mode=sheet",
            wait_until="networkidle",
        )
        review.locator(
            ".answer-sheet .readonly-option.response-correct"
        ).first.wait_for()
        assert review.locator(".code-editor-shell iframe").count() == 1
        print(
            "Rich option annotations persist into locked student-layout and all-choice teacher review.",
            flush=True,
        )
        preview = teacher.new_page()
        preview.set_default_timeout(20000)
        preview.route("**/pdf.worker-*.mjs", lambda route: route.abort())
        preview.goto(
            args.origin + "/tests/" + args.test + "?tab=preview",
            wait_until="networkidle",
        )
        preview.locator(".pdf-viewer img").first.wait_for(timeout=45000)
        preview.locator(".essay-pdf-split").first.screenshot(
            path=str(args.output / "pdf-compatible-preview.png")
        )
        page.set_viewport_size({"width": 390, "height": 844})
        select(12)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert page.locator(".timer").evaluate(
            "element=>{const box=element.getBoundingClientRect();return box.left>=0 && box.right<=innerWidth}"
        ), "The timer must remain fully visible on narrow screens"
        page.screenshot(path=str(args.output / "student-mobile.png"), full_page=True)
        print("Protected PDF fallback and narrow student layout passed.", flush=True)
        if args.submit:
            page.set_viewport_size({"width": 1440, "height": 1000})
            select(22)
            page.get_by_role("button", name="Review & submit", exact=True).last.click()
            page.get_by_role("button", name="Submit", exact=True).click()
            page.get_by_role(
                "heading", name="Ready to hand it in?", exact=True
            ).wait_for()
            page.get_by_role("button", name="Submit test", exact=True).click()
            page.get_by_role(
                "heading", name="Your test is submitted.", exact=True
            ).wait_for()
            review.goto(
                args.origin + "/review/" + args.attempt, wait_until="networkidle"
            )
            review.locator(".review-question-nav button").nth(18).click()
            review.get_by_label("Points awarded", exact=True).fill("3")
            review.get_by_label("Feedback for student", exact=True).fill(
                "Verified code response feedback"
            )
            review.get_by_role("button", name="Save marking", exact=True).click()
            review.get_by_text("All marking changes saved", exact=True).wait_for()

            def api_call(tab, path, body=None, method="POST"):
                result = tab.evaluate(
                    """async ({path,body,method})=>{
                    const token=document.cookie.split('; ').find(x=>x.startsWith('csrftoken='))?.split('=')[1]||'';
                    const response=await fetch('/api/v1'+path,{method,headers:{'Content-Type':'application/json','X-CSRFToken':decodeURIComponent(token)},...(body===null?{}:{body:JSON.stringify(body)})});
                    return {status:response.status,data:await response.json()};
                }""",
                    {"path": path, "body": body, "method": method},
                )
                assert result["status"] == 200, result
                return result["data"]

            original = api_call(review, "/deliveries/" + args.delivery, method="GET")
            try:
                api_call(
                    review,
                    "/deliveries/" + args.delivery,
                    {"released": False, "show_answers": False},
                    "PATCH",
                )
                hidden = api_call(page, "/attempts/" + args.attempt + "/read", {})
                assert "grades" not in hidden and all(
                    "key" not in q for q in hidden["questions"]
                )
                api_call(
                    review, "/deliveries/" + args.delivery, {"released": True}, "PATCH"
                )
                released = api_call(page, "/attempts/" + args.attempt + "/read", {})
                code_question = released["questions"][18]["id"]
                assert (
                    released["grades"][code_question]["feedback"]
                    == "Verified code response feedback"
                )
                assert all("key" not in q for q in released["questions"])
                api_call(
                    review,
                    "/deliveries/" + args.delivery,
                    {"show_answers": True},
                    "PATCH",
                )
                answers = api_call(page, "/attempts/" + args.attempt + "/read", {})
                assert "key" in answers["questions"][8]
                page.get_by_role("link", name="View results", exact=True).click()
                page.get_by_role("heading", name="Your results", exact=True).wait_for()
                page.get_by_text(
                    "Verified code response feedback", exact=True
                ).wait_for()
                page.screenshot(
                    path=str(args.output / "student-results.png"), full_page=True
                )
            finally:
                api_call(
                    review,
                    "/deliveries/" + args.delivery,
                    {
                        "released": original["released"],
                        "show_answers": original["show_answers"],
                    },
                    "PATCH",
                )
            print(
                "Submission, teacher marking, release boundaries and structured results passed.",
                flush=True,
            )
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
