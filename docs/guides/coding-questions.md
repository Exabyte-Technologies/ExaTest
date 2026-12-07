# Coding questions and isolated execution

Coding questions collect source code for **teacher marking**. Run is formative feedback, not automatic correctness grading. Configure a private rubric for expected behavior.

## Author a coding question

Choose a language from the installation's active runtime catalog. ExaTest stores its ID, name and version in the published snapshot. Provide optional starter code and standard input. Preview Run before publishing. A missing or changed runtime blocks publishing/running with an explanatory message; saved source is retained.

The student editor includes line numbers, syntax highlighting where available, indentation, folding, search and undo/redo. It lives in a separate same-origin editor frame with a narrowly scoped style policy. An older WebView can fall back to a plain text editor. Unsupported syntax highlighting does not change the installed execution language. Reset asks for confirmation. Source saves independently from Run, and stale output is labeled when source changes.

![Code editor and actual isolated Run output](../assets/screens/coding.webp)

## Run and limits

Run queues a server-side job and shows stdout, stderr, compiler output, status, CPU time and memory. Default limits are 3 CPU seconds, 10 wall seconds, 512,000 KB memory, 60 processes/threads and a 1 MB file limit; returned text is bounded to 64 KB. Each student/teacher has one active run and up to ten requests per minute. The global app queue is capped at 100. Polling backs off and stops while disabled/unmounted; exam-control changes invalidate output. A stalled job times out so it cannot block future runs indefinitely.

Student programs never execute in Django, the forwarding worker or the browser. ExaTest sends fixed bounded parameters to a separately deployed, authenticated Judge0 service. Network access, callbacks, extra archives, compiler arguments and command-line overrides are disabled. The runtime catalog excludes multi-file/plain-text modes and can be narrowed by the operator.

## Install the runner

Follow `deploy/runner/README.md` in the source repository and the [question services operations guide](question-services.md). Use a dedicated Linux VM with cgroup v2 for production, separated from the application database/media and Docker socket. The local Docker Desktop setup is for controlled verification. Keep runtime versions pinned, apply upstream security updates and rerun isolation probes before enabling a runtime.

Run `process_code_runs --loop` alongside the media worker, and set `CODE_RUNNER_URL`, `CODE_RUNNER_TOKEN` and optional `CODE_RUNNER_LANGUAGES`. A blank runner configuration keeps coding Run unavailable without losing answers. Do not point production code execution at the application host or a public unauthenticated service.
