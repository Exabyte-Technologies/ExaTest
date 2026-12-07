#!/usr/bin/env python3
"""Local WebKit exercise of the expanded demo. Capture devices are explicit test doubles.

Prerequisites: seed_demo --expanded, API/frontend, process_media and process_code_runs,
plus the isolated runner. This tests real HTTP/upload/processing flows, not physical SEB.
"""
import argparse
import base64
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit
import wave
from playwright.sync_api import sync_playwright
from pypdf import PdfWriter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://localhost:5173")
    parser.add_argument("--delivery", required=True)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/question-system")
    )
    args = parser.parse_args()
    if urlsplit(args.origin).hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("This demonstration test is restricted to a local instance.")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="exatest-browser-fixtures-") as temp:
        temp = Path(temp)
        wav = io.BytesIO()
        with wave.open(wav, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(8000)
            out.writeframes(b"\0\0" * 8000)
        audio = base64.b64encode(wav.getvalue()).decode()
        video = temp / "response.mp4"
        subprocess.run(
            [
                shutil.which("ffmpeg") or "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=160x120:r=12:d=1",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(video),
            ],
            check=True,
            timeout=20,
        )
        video_data = base64.b64encode(video.read_bytes()).decode()
        pdf = temp / "response.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        with pdf.open("wb") as stream:
            writer.write(stream)
        # Preserve a real MediaStream for video.srcObject. Only the capture source is fake;
        # MediaAnswer's IndexedDB, chunk checksums, HTTP, revision guards and FFmpeg are real.
        fake_capture = f"""Object.defineProperty(navigator,"mediaDevices",{{value:{{getUserMedia:async()=>new MediaStream(),enumerateDevices:async()=>[]}}}});
window.MediaRecorder=class {{
 constructor(stream,options={{}}){{this.stream=stream;this.state="inactive";this.video=!!options.videoBitsPerSecond;this.mimeType=this.video?"video/mp4":"audio/wav";}}
 static isTypeSupported(){{return false}}
 start(){{this.state="recording";const data=atob(this.video?"{video_data}":"{audio}");this.bytes=Uint8Array.from(data,c=>c.charCodeAt(0));this.split=Math.floor(this.bytes.length/2);this.timer=setTimeout(()=>{{this.sent=true;this.ondataavailable?.({{data:new Blob([this.bytes.slice(0,this.split)],{{type:this.mimeType}})}})}},100);}}
 stop(){{if(this.state==="inactive")return;this.state="inactive";clearTimeout(this.timer);this.ondataavailable?.({{data:new Blob([this.bytes.slice(this.sent?this.split:0)],{{type:this.mimeType}})}});this.onstop?.();}}
}};"""
        with sync_playwright() as p:
            browser = p.webkit.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            context.add_init_script(fake_capture)
            page = context.new_page()
            page.set_default_timeout(20000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(args.origin + "/take/" + args.delivery, wait_until="networkidle")
            if page.get_by_role("button", name="Check this device", exact=True).count():
                page.get_by_role("button", name="Check this device", exact=True).click()
                page.get_by_text("Device checks passed.", exact=False).wait_for()
            page.get_by_label("Student username", exact=True).fill("example-student")
            page.get_by_label("Password", exact=True).fill("ExampleStudent!28")
            page.get_by_role("button", name="Start or resume test", exact=True).click()
            page.locator(".question-dots button").first.wait_for()

            def select(number):
                page.locator(".question-dots button").nth(number - 1).click()
                page.get_by_text(f"Question {number} of 22", exact=True).wait_for()
                print(f"Question {number}", flush=True)

            select(8)
            page.get_by_label("Blank planet", exact=True).fill("Mercury")
            select(9)
            page.get_by_role("button", name="Choose an answer", exact=True).click()
            page.get_by_role("option", name="Mercury", exact=True).click()
            select(10)
            page.get_by_role("button", name="Use this order", exact=True).click()
            select(11)
            board = page.get_by_role("group", name="A square grid", exact=True)
            board.locator("img").evaluate(
                "image=>image.complete && image.naturalWidth ? Promise.resolve() : image.decode()"
            )
            bounds = board.bounding_box()
            board.click(
                position={
                    "x": bounds["width"] * 0.3,
                    "y": bounds["height"] * 0.3,
                }
            )
            marker = board.locator(".hotspot-marker")
            assert abs(float(marker.evaluate("e=>parseFloat(e.style.left)")) - 30) < 1
            select(12)
            page.get_by_role("button", name="Clear matches", exact=True).click()
            page.get_by_role("button", name="France", exact=True).click()
            page.get_by_role("button", name="Paris", exact=True).click()
            assert page.locator(".matching-lines line").count() == 1
            page.locator(".matching-response").screenshot(
                path=str(args.output / "student-matching.png")
            )

            def completed_response(response):
                request = response.request
                return (
                    request.method == "POST"
                    and "/uploads/" in response.url
                    and request.headers.get("content-type", "").startswith(
                        "application/json"
                    )
                    and request.post_data_json.get("action") == "complete"
                )

            select(13)
            with page.expect_response(completed_response) as completed:
                page.locator(".media-answer input[type=file]").set_input_files(str(pdf))
            asset_id = completed.value.json()["id"]
            try:
                page.locator(f'[data-asset-id="{asset_id}"]').get_by_text(
                    "Saved and validated", exact=True
                ).wait_for()
            except Exception:
                print(page.locator("body").inner_text()[-5000:], flush=True)
                page.screenshot(
                    path=str(args.output / "failed-upload.png"), full_page=True
                )
                raise
            page.locator(".media-answer").screenshot(
                path=str(args.output / "student-file.png")
            )
            select(14)
            page.get_by_role(
                "radio", name="The instructions were clear: Agree", exact=True
            ).check()
            select(15)
            cells = page.locator(".question-table input")
            cells.nth(0).fill("Mercury")
            cells.nth(1).fill("12")
            select(16)
            page.get_by_role("button", name="Mercury", exact=True).click()
            page.get_by_role("button", name="Place selected item here", exact=True).nth(
                0
            ).click()
            page.get_by_role("button", name="Venus", exact=True).click()
            page.get_by_role("button", name="Place selected item here", exact=True).nth(
                1
            ).click()
            select(17)
            page.get_by_role("button", name="red", exact=True).click()
            select(18)
            canvas = page.locator(".drawing-board")
            box = canvas.bounding_box()
            page.mouse.move(
                box["x"] + box["width"] * 0.2, box["y"] + box["height"] * 0.2
            )
            page.mouse.down()
            page.mouse.move(
                box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.6, steps=10
            )
            page.mouse.up()
            select(19)
            frame = page.frame_locator(".code-editor-shell iframe")
            frame.locator(".cm-content").fill("print(42)")
            page.get_by_role("button", name="Run code", exact=True).click()
            page.wait_for_function(
                '()=>document.querySelector(".code-console")?.textContent.includes("42")',
                timeout=45000,
            )
            page.locator(".code-question").screenshot(
                path=str(args.output / "student-code.png")
            )
            for number, element in [(20, "audio"), (21, "video")]:
                select(number)
                if page.get_by_role(
                    "button", name="Record a replacement", exact=True
                ).count():
                    page.get_by_role(
                        "button", name="Record a replacement", exact=True
                    ).click()
                    page.get_by_role(
                        "button", name="Record replacement", exact=True
                    ).click()
                else:
                    page.get_by_role(
                        "button", name="Start recording", exact=True
                    ).click()
                page.get_by_role("button", name="Stop recording", exact=True).wait_for()
                page.wait_for_timeout(250)
                with page.expect_response(completed_response) as completed:
                    page.get_by_role(
                        "button", name="Stop recording", exact=True
                    ).click()
                asset_id = completed.value.json()["id"]
                attachment = page.locator(f'[data-asset-id="{asset_id}"]')
                attachment.get_by_text("Saved and validated", exact=False).wait_for(
                    timeout=45000
                )
                player = attachment.locator(element)
                player.wait_for()
                assert player.get_attribute("src")
                player.evaluate("el=>el.play()")
                page.wait_for_function(
                    "id=>document.querySelector('[data-asset-id=\"'+id+'\"] audio, [data-asset-id=\"'+id+'\"] video')?.currentTime>0",
                    arg=asset_id,
                )
                page.locator(".media-answer").screenshot(
                    path=str(args.output / f"student-{element}.png")
                )
            select(22)
            slider = page.get_by_role("slider")
            slider.focus()
            slider.press("Home")
            page.get_by_role("button", name="Review & submit", exact=True).last.click()
            page.get_by_role("heading", name="Check your work", exact=True).wait_for()
            page.screenshot(
                path=str(args.output / "student-review.png"), full_page=True
            )
            assert not errors, errors
            context.storage_state(path=str(args.output / "student-session.json"))
            print(
                "Passed all advanced student controls, real uploads/processing, code Run and review navigation. Capture source was a test double; physical recording/SEB is unverified.",
                flush=True,
            )
            browser.close()


if __name__ == "__main__":
    main()
