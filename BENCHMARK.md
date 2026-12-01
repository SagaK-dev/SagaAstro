# Performance measurement scope

The synthetic benchmark generates deterministic grayscale uint8 frames with
a moving bright line, warms the background for five frames, and times
TransientDetector.process only. It reports median and nearest-rank p95
processing time and throughput. Source generation, capture, preview, writer,
queue drops, sensor timing, camera latency, GPU, RSS and long-duration
behavior are excluded. CI hosted runners are not representative of the
user's hardware.

CI synthetic-benchmark runs 1920x1080, 12 measured frames and uploads the
JSON artifact; no speed threshold is asserted. A successful benchmark job
means the measurement ran, not that 30 FPS was attained. Real 1080p30
capture, latency <1 s, loss, memory, disk and thermal/soak targets remain
NOT_RUN. Reported synthetic results must not be generalized.

## P0 comparison
Baseline b1da211, run 46372400031, artifact 15355455573: detector-only 9.954 FPS, median 97.849 ms, p95 137.249 ms. Historical runner not a paired comparison. New perf_compare uses the same runner, separate processes, three alternating-order repeats, exact detection-record equality before timing, per-stage median, history payload bytes and supported OS process peak RSS. RSS includes interpreter/dependencies, not device memory. Stage medians have distinct sample counts; do not sum as exact whole-frame latency. Report detector-only 30 FPS separately from full pipeline, which is NOT_RUN. No downsampling or sampled quantiles.
## Recorded-pipeline benchmark
Generated 30 FPS MJPG AVI, decoded without realtime pacing. Timer includes source endpoint hashing, capture/decode, detector, tracking, logs, PNG writer, shutdown. Fixture encoding and post-run archive verification are separately excluded from throughput. Report CPU seconds/elapsed (core equivalents, not utilization percentage), process RSS high water including fixture generation, queue/PNG accounting and total session bytes. No camera, GUI, real-time input pacing or long-duration guarantee. CI uses 60 frames at 1080p.

Follow-up: separate equivalence subprocess avoids contaminating parent's RSS high-water mark before child measurements. Compare PNG default vs explicit level 0 on deterministically generated separate MJPG fixtures; lossless image content, but encoded size and archive truncation can differ. Stage wall sums overlap across threads; do not add them into elapsed time. Capture read includes terminal read; archive record includes ring handling, hashing and disk writes. Queue waits are cumulative, not per-frame latency. No automatic level selection.

Run 46389171098 (5e42c04): isolated detector benchmark 13.359 vs 48.924 FPS, RSS median 263,569,408 vs 155,856,896 bytes, 17 identical records. Recorded replay default 28.163 FPS, 107,229,427 bytes; explicit PNG level 0 25.003 FPS, 218,199,599 bytes. Default encode cumulative 2.029 s vs detector 0.803 s; level 0 encode 2.222 s. Default retained. Both replay speeds <30 FPS; neither measures camera latency. Artifact IDs 15361249806 and 15362555329. Windows video job 141747014173 failed strict positive elapsed assertion for small images; switch measured intervals to perf_counter and test nonnegative finite values plus exact counts and deterministic positive accumulation. New CI pending.

Deferred PNG benchmark: compare eager vs deferred for dense (3/10 candidate fixture) and sparse (2/60 candidate fixture) input, same CI job but separate deterministic MJPG files. PNG format and lossless codec unchanged; raw ring capacity may differ from compressed ring. Measure encoded_frames, byte evictions, throughput and archive consistency; no camera or long-duration claim.

`python -m sagaastro.archive_compare --width 1920 --height 1080 --frames 60` creates one MJPG source and alternates policies. Requires exact detection/tracking rows, event manifests except host metadata and UUID, and verified PNG hashes/bytes for all replays. CI also runs 300-frame 640x480 repeated stress; this is short synthetic replay, NOT a long-duration hardware soak or leakage measurement. Temporary outputs only are deleted.

Paced synthetic replay: nominal deadline per generated frame, late-generation count and host queue drops, exact accounting and archive consistency; catch-up may burst and is not hardware timing. Optional psutil samples process RSS, CPU core equivalents and disk free; GPU remains NOT_RUN. Bounded sample storage, no memory-leak conclusion. CI uses 1080p/30 nominal FPS/10 s, not a long-duration soak. Do not generalize to a camera.

Parallel trigger/pre-roll batch experiment: 1–4 threads, at most one batch pending, no out-of-order writes. Encoding wall time includes thread creation/join; no speedup guaranteed. FIFO high-water/residence measured under queue lock; bounded aggregate only. Archive queue includes finish sentinel. Compare drop counts, latency and memory jointly.

Paced policy comparison: serial 4/2 queues, three-worker 4/2, three-worker 8/4. Alternate order and compare sparse/dense, two 5-second trials per policy in CI. PASS requires all scheduled frames processed and no source deadline overrun > one frame period. A successful CI job records outcomes, not necessarily performance PASS. 600-second manual synthetic soak workflow is a definition only until explicitly executed; workflow_dispatch requires workflow on default branch. Event/PNG budget can suppress later evidence; report counters and do not claim full archival coverage. Hardware soak remains NOT_RUN.

Run 46393945693 paced-policy-comparison job 141763060564 artifact 15363859054: two 5-second 1080p nominal 30 FPS trials per policy/pattern. Sparse drops 9/0/0, pass 0/2/2; dense drops 29/19/6, pass 0/0/0 (serial/parallel/buffered parallel). Dense worst capture residence 201.317/207.162/318.586 ms; sampled peak RSS 263168000/261382144/298807296 bytes. No automatic policy promotion. Parallel exact replay job 141763060334 artifact 15364608376: 61 analysis rows, 1 manifest, 6 PNG hashes equal, eager 27.543/deferred 59.334 FPS; this compares archive policies, not isolated parallel speedup. 300-frame stress used serial deferred.

Read-only sharing avoids the second frame copy on the internal observe path. Post-roll batching only consumes already queued frames, no deliberate delay. Persistent encoder pool has explicit worker shutdown. Optional paced_replay --cv-threads 1..8 is a process-global experimental setting restored after the trial; not for simultaneous calls in one process. Reports record effective OpenCV thread count. Prior run 46394892783 failed four non-NumPy mock capture tests due to setflags assumption; retain default capture protocol and opt in only in observe.

CI adds a 20-second dense trial with OpenCV threads=1; not paired against the default for the same duration, so do not attribute differences solely to thread limiting. Branch synthetic soak runs 600 seconds at 1080p/30 FPS when branch-soak.yml itself changes on the development branch, avoiding a ten-minute job on every commit. Source pacing, drops, RSS and archive limits are measured; not hardware or leak proof. Result pending until actual run completes.

`python -m sagaastro.dashboard_benchmark --seconds 5 --repeats 2 --output dashboard-comparison.json` runs alternating same-runner 1080p30 paced synthetic replay with/without the preview transport, deferred archive, capture/encode queues 8/4, 3 encoding workers and one OpenCV thread. Logs frame accounting, preview replacements, queue metrics and resource samples. Does not include Tk drawing, physical camera, or long soak. No fixed performance acceptance claim; retain all trial outcomes including drops.

### Recorded dashboard transport comparison
Commit 5a2b355a56f02a29867571c2ec96454c65bc1c44, run 46427167684 job 141877008949, artifact 15382950628 archive SHA-256 7320612ea886255b3ef7cfc605a34167ec0a5b400d644281c52032ad4bb9720f (download verified). All four 5 s trials processed 150/150 with zero capture queue drops, zero source late-over-period and consistent sessions; all archived PNG totals 65,360,774 bytes. In trial order OFF/ON/ON/OFF, processed FPS 29.6285/29.7248/29.7527/29.7488, process CPU core equivalents 0.9309/1.1004/0.9667/0.9648, sampled peak RSS bytes 245350400/295854080/306237440/366518272, max capture FIFO residence ms 13.825754/20.879386/22.201488/25.661358. Both ON trials offered 150, published 21, replaced 129, zero preview errors; separate from capture loss. Same process sequential samples may retain allocations; no causal RSS saving, no performance improvement claim, no physical camera or Tk draw benchmark.
