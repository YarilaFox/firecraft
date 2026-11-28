# Performance diagnostics

Build with `npm run build`. Inspect the exact EXE without launching it:

    python diagnose-performance.py

The SHA-256 identifies the inspected artifact. New binaries contain a compiled
Debug/Release marker based on Rust debug_assertions, and print it at startup or
with --firecraft-build-info. This is the assertions setting, not a claim about
every Cargo optimization override. An old unmarked EXE is reported as unknown;
its release/ directory alone is not proof.

Record a real reproduction after a successful build:

    python diagnose-performance.py --record --url https://example.com

Close that browser normally to flush output. Each run gets a new directory in
build-logs/performance-*/ containing report.json, runtime.log, timings.tsv and
timeline.html. The report includes each phase's observed maximum and the count
of spans lasting at least 50 ms; absent observations have no reported maximum.
No installed browser is stopped or overwritten by diagnostics.
These local files may contain visited URLs.

Read the actual renderer and OpenGL version in runtime.log. software_signature=true
identifies WARP, SwiftShader, llvmpipe, softpipe, GDI Generic and other explicit
software signatures. false means no known software signature, not proven GPU
acceleration. This probes the compositor's real GL context, not a separate WebGL
canvas or the machine's GPU inventory.

ScriptEvaluate measures script entries and callbacks, including synchronous native
work and nested calls. Layout is Servo's existing layout timer. Painting measures
WebRender update/render. Compositing measures inclusive CPU frame orchestration
around Painting, not GPU execution or display scanout. Do not sum these overlapping
categories or describe ScriptEvaluate as pure JS CPU time. Events missing from a
recording are unknown, not zero. A representative freeze must actually be reproduced
before identifying a bottleneck; startup timing alone is insufficient.

Current verification: the pre-existing EXE has no marker and remains open in a
different session. Its build assertions and active renderer have not been established.
The new source must finish building before a diagnostic run validates these hooks.

Verification result: npm run build failed after source compilation when Cargo tried
removing the existing servoshell.exe (os error 5, access denied). The pre-existing
process still owns that file. Diagnostic inspection reports the unchanged old EXE
as unmarked/unknown. Python report checks passed, but no real stall recording was
obtained. All four visual references were opened; screenshot capture was refused
by the environment's approval policy, so there is no fresh visual comparison.
