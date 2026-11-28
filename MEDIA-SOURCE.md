# Experimental MediaSource implementation

The native Servo fork now contains MediaSource, SourceBuffer and SourceBufferList
WebIDL/DOM implementations. URL.createObjectURL(MediaSource) registers a traced,
global-owned object URL, revokeObjectURL removes it, and HTMLMediaElement attaches
the source directly to its existing GStreamer player instead of fetching the URL.
A reload detaches the source and closes its state. appendBuffer copies the exact
BufferSource view, queues media tasks, and emits update/error/updateend. endOfStream
signals the real backend. No injected JavaScript or alternate browser engine.

This is an experimental subset, not complete Media Source Extensions support.
Enable explicitly with --pref media_source_enabled=true. Default is false until
runtime media tests pass. Only one sequential multiplexed WebM buffer is accepted;
codec support also requires the actual backend's can_play_type result. MP4,
independent audio/video buffers, timestamp remapping, parser reset, segment removal,
reopening an ended source and worker handles are not implemented. Unsupported
operations raise NotSupportedError; a second buffer raises QuotaExceededError.
An append is limited to 16 MiB. Backend backpressure currently emits an error,
so callers must not assume successful delivery or retry without testing.
No YouTube, seeking, adaptive bitrate or playback verification is claimed.

Verification page: media-source-smoke.html (open in the experimental build).
The page checks API/lifecycle/errors and optionally accepts a WebM file to feed
through SourceBuffer; passing JavaScript checks alone does not establish playback.

## Build verification (2026-11-29)

npm run build completed successfully after WebIDL overload, DOM field visibility,
event atom and JSContext fixes. Release executable SHA256:
ea9cc726e874ece9d445978d50cac0f724451a8e9a2a7662e6d89eef95689e4a
Smoke page script syntax passed Node's parser. Runtime assertions were not run.
Opened all four reference PNGs; no browser UI layout code was changed.
A fresh native_window_capture request was denied because it requires approval
and the session approval policy is never. No fresh screenshot comparison or
playback verification is claimed. The experimental preference stays false.

rebuild_check was requested after the successful build. It returned timed_out after one minute: the running build took the check but had not finished; tool explicitly says not to request it again and that the final turn triggers its bounded check.
