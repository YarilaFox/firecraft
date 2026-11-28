# FireCraft Engine

Separate Rust crate: servo/components/firecraft-engine. Servoshell connects it
through Servo WebViewDelegate load notifications and cleans up closed tabs.
It measures total load and time to HeadParsed, flags loads >=3 seconds, and
keeps at most 256 active measurements. Logs retain durations only, no URLs or
page content. Slow loads are symptoms, not proof of JavaScript bottlenecks.

Analysis only: no script translation/injection, DOM mutation, scheduling changes,
network changes or UI changes. The optimization gate rejects script rewriting
and scheduling changes. Safe application remains disabled until each optimization
has a concrete Servo hook, equivalence contract, differential site tests (DOM,
events, async ordering, errors, visual output), default-off rollout and rollback.
Future profiler adapters must supply actual evidence before proposing changes.
JavaScript remains executed by Servo's existing engine.

Tests: cargo test -p firecraft-engine --offline (from servo).
Browser build: npm run build (from app).

## Verification and scope

Run `servo/target/release/servoshell.exe --firecraft-engine-info` to identify
the module linked into that executable without opening a browser window. The
same diagnostic is printed on normal startup. This proves linkage, not that a
particular page has completed a load.

To see actual completed-load reports, start the browser with
`RUST_LOG=servoshell::running_app_state=info` and visit a page. Reports originate
in `notify_load_status_changed`, not generated examples. They contain load and
HeadParsed durations only. JavaScript, layout, painting and compositing spans
from `diagnose-performance.py --record` are separate Servo profiler output;
they are not currently fed into the FireCraft Engine module. Therefore real
load timing is connected in source, but full page-performance analysis in this
module is not implemented. A successful build alone cannot verify live data.
