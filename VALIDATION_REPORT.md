# Validation report

M0 automated tests are supplied for configuration ranges and nullability,
privacy defaults, calibration invalidation, immutable revisions, concurrent
edit conflicts, archive behavior, and unsupported DB schema.
CI is configured for three OSes and two Python versions. Until a run completes,
test execution status is NOT_RUN. GUI smoke tests, real hardware, astronomy
accuracy, detection metrics and performance remain NOT_RUN.
Scientific validation is NOT_ESTABLISHED.

## M0 baseline audit
Run 46267201353: Ubuntu and macOS Python 3.11/3.12 passed; Windows 3.11/3.12 failed. Windows 3.12 job 141359709159 log: test_unknown_schema_rejected cleanup WinError 32, unclosed sqlite3 connection. Fix 464d9e2fd23ed87efc3aa80d9f0ae1246955aa5b adds explicit close and rename regression check. M1 tests added for exchange, recovery, draft conflicts, history and inventory; new run pending.

Run 46267388031 (Windows connection fix): success. M1 run 46267561923:
4/6 jobs passed; Windows 3.11/3.12 failed in three exchange tests with
Errno 9 at os.fsync on a read-only descriptor (jobs 141360871182 and
141360871262). Commit c4b9f59c19308622c96da20ecc9aa7790f2f3c37 opens the
temporary file read-write before syncing. New CI pending.
M2 adds four mocked capture tests and five synthetic detector tests.
No real meteor, actual camera, GUI, calibration, or latency benchmark was run.

Baseline e0b6c12, run 46267805750: nine jobs succeeded, all three video jobs ran 32 tests. M2.2–5 adds mock producer, association, archive and synthetic session tests. Latest CI pending; real devices and recordings NOT_RUN.

M2.2–3 run 46268518705 succeeded; M2.4–5 run 46268624089 passed all nine jobs. Review follow-up reserves trigger bytes, drains terminal queue, adds endpoint hashes and an internal consistency verifier. Latest CI pending. Verification is not authentication.

Run 46268624089 video job logs: Ubuntu 141364224238, Windows 141364224407, macOS 141364224475 each ran 50 tests with OK. M2.6 adds command construction tests and generated MJPG encode/decode replay; codec availability is explicit. Real hardware and GUI smoke remain NOT_RUN.

Baseline 0c7ae96 run 46268908985: 9/9 success, 60 tests per video job, generated AVI replay passed. M2.6 archive worker, reconnect and clock diagnostics added; new CI pending.

M3 tests cover J2000 JD, approximate GMST sanity, coordinate roundtrip, angular-distance references, invalid input, final IERS coverage, ideal optical geometry. Not independent astrometric accuracy validation. New CI pending.

M2.6 commit 229f98c run 46367708817 completed successfully (9/9 jobs). Manual known-correspondence alignment adds synthetic rotation recovery, wrong withheld input, overlap, degeneracy and reflection tests. No real star matching or independent validation.

M3.2 distortion/intrinsics run 46368670185 and point-source/catalog/matching run 46368876874 each completed successfully (12/12). Triangle and integrated plate diagnostics, overlay, context checks and local synthetic image/csv replay added; latest CI pending. No actual star catalog or independent measured sky image used.

Baseline 54cd006 run 46369382420 12/12, 109 tests per combined astronomy/video job. f8a9fc4 run 46370794523 12/12; 9c27800 run 46371027352 12/12. Added session track diagnostic, interval evaluation and separate user review; subsequent CI pending. No actual Gaia/MDC catalogs, real labeled meteors, independent ephemeris comparison or scientific calibration used.

Baseline 2611dc2 run 46371521496 12/12, 131 combined tests. Index/endpoint/feature run 46371997869 12/12. History/replay, virtual display smoke and benchmark added; subsequent CI pending. All fixtures synthetic. Real hardware and science gates open.

Baseline b1da211 run 46372400031 14/14, 143 combined tests; GUI virtual smoke PASS; detector-only 9.954 FPS median 97.849 ms p95 137.249 ms, artifact 15355455573. Optimized detector first measurement run 46388419142 benchmark job 141744488913: 53.009 FPS median 16.763 ms p95 35.357 ms. Different runs; paired comparison and current full replay/wheel CI pending. No real camera/real sky or release verification.

Run 46388815545 benchmark jobs: same-runner 8.503 vs 33.915 detector FPS (3.989x), 17 exact records; history 41,472,000 vs 10,368,000 bytes; RSS median both 284,213,248 bytes. Recorded 60-frame 1080p replay 14.397 FPS, 107,229,010 session bytes; target unmet. Artifacts 15360724831 and 15361912558. Subsequent follow-up isolates equivalence RSS, adds stage totals, lossless compression policy and CI comparison; new CI pending.

5e42c04 run 46389171098: Ubuntu combined 156 tests OK; Windows video job 141747014173 failed test_replay_compression_and_timings (encode_seconds=0.0). High-resolution perf_counter intervals and deterministic timing regression added. Latest CI pending; other jobs may remain queued. Replay benchmark artifact 15362555329: default 28.163 FPS, PNG 0 25.003 FPS, both below target. No claim of real camera 30 FPS.

8296eed run 46389436397 completed 18/18. Deferred archive tests cover quiet source, event manifest equality with sufficient ring budget, gap reset, raw byte cap, trigger reservation and integrated quiet replay. Current CI pending.

4169785 run 46390341485 replay job 141750921986 artifact 15362437381 verified dense and sparse 1080p deferred throughput above 30 FPS on that runner. cf8cadc run 46390514734 archive-equivalence job 141751502005 artifact 15361844267 verified single-input alternating replay equality: 60-frame 1080p 14.825/36.619 FPS eager/deferred; 300-frame 640x480 91.432/189.973 FPS, exact semantic records and PNG hashes. Ubuntu/macOS combined jobs logged 164 tests OK; Windows pending at record time. Paced synthetic and resource monitoring added, CI pending.

Run 46390514734 19/19, 164 combined tests. Run 46390905672 20/20, 167 combined tests and paced 300/300; 46391116411 paced 281/300, 19 drops. Parallel trigger batch, ordered evidence equivalence, exact queue high-water and fixed residence histogram, paced comparison added; CI pending. Manual soak not executed.

46393945693: combined astronomy Ubuntu 141763060456, Windows 141763060523, macOS 141763060616 each 176 tests OK; archive equivalence 141763060334 artifact 15364608376; paced comparison 141763060564 artifact 15363859054. Sparse drops 9/0/0 and dense 29/19/6 over two trials each; no dense trial passed. Manual soak NOT_RUN. Queue/evidence consistency verifier and GUI tuning added, latest CI pending.

11dd202 run 46394892783 unit/video errors: Image mocks lack setflags. Corrected by explicit read-only mode, enabled only on observe's NumPy path; added reuse-buffer/read-only ownership regression. No performance result promoted from failed run.

9e4e5e6 run 46396014313 21/21, Ubuntu combined job 141770078595 190 tests OK, including exact recorded range/reanalysis and short/empty range. d520cd4 run 46396299238 Ubuntu combined job 141771054752 194 tests OK (progress and cooperative stop), overall pending at check. Added recorded event report and actual encoded synthetic codec matrix; new CI pending. No user footage or independently verified UTC/PTS. Latest previous 6a6da04 run 46395376227 20 successful jobs, macOS astronomy queued at check. Branch soak result unavailable via PR-filtered run listing.

d520cd4 run 46396299238 completed 21/21. 0584ac2 run 46396781782 Ubuntu combined 141772708278 195 tests OK, including recorded CSV/JSON export. Batch/range completion review added; latest CI pending.

fc237ec run 46397093919 completed 22/22. Still-photo test matrix added for synthetic image fixtures, EXIF orientation, 16-bit stretch, source preservation, tampering and batch continuation. New CI pending. No real sky photo used.

f6f041f run 46400967518 22/22 (photo dependencies not explicitly installed). ee55a84 run 46401220088 photo-smoke jobs 141787894609 Windows, 141787894890 macOS, 141787895177 Ubuntu each 8 tests OK. Added FITS, sky association, GUI and HEIF smoke; latest CI pending. HEIF astrometry explicitly disabled; synthetic fixtures only.

8de7d0c run 46401789093 completed 26/26. Large-photo tests include actual generated 20 MP JPEG, source unchanged, explicit mapping of synthetic centroid, resized catalog guard. New CI pending.

0390834 run 46408496273 Ubuntu combined 141812941419: 212 discovered, 211 passed, optional HEIF skip. WCS reference-pixel test and photo pair translation/holdout/difference tests added; latest CI pending.

5662bce run 46408623029 Ubuntu combined 141813368290 214 discovered, 213 passed, optional HEIF skip; WCS known reference and unsupported tests OK. Automatic photo association and ambiguity/tamper regressions added, latest CI pending.

0b4b825 run 46409226200 completed 26/26. Native tiled tests cover core ownership, seam, long-boundary rejection and generated 16.8 MP source; new CI pending.

bc20efb run 46411357418 Ubuntu job 141822812974: 221 discovered, 220 passed, optional HEIF skip; native tile seam/large/boundary tests OK. Triangle similarity and stack regression tests added; new CI pending. No real sky validation.

46411357418 and 46411508919 completed 26/26. Similarity Ubuntu combined 141823324461: 224 discovered, 223 passed, optional HEIF skip; reordered rotated/scaled point associations, ambiguity and budget tests passed. Actual raster rotation and pair/stack GUI smoke added; latest CI pending.

46411801700 completed 26/26; Ubuntu combined 141824333589 226 discovered, 225 passed, 1 optional HEIF skip. 46412036737 Ubuntu 141825151135 227 discovered, 226 passed, 1 optional HEIF skip; rotated raster end-to-end passed. Photo GUI job 141825151386 PHOTO_GUI_SMOKE_PASS: single photo, pair and stack. Added labeled photo candidate metrics, new CI pending. Synthetic only.

Sparse seam stitching tests: 650-pixel line crossing three cores, diagonal disconnected segments, foreground cap and true edge exclusion. CI pending; synthetic only.

Stack regressions: synthetic gain/offset, low-coverage rejection guard, full aligned stack and hash tampering. New CI pending.

Run 46413116871 Ubuntu job 141828856436 233 discovered, 232 passed, one HEIF skip; seam tests passed. Run 46413318390 Ubuntu astronomy job 141829566769 236 discovered, 235 passed, one HEIF skip, robust stack tests passed. Video jobs 141829566607/141829566737/141829566951 failed missing PIL in test, fixed optional dependency guard. Dataset aggregation tests added; latest CI pending.

46413116871 completed 26/26. 46413318390 completed 23/26 due only to reported missing PIL video-test errors. 46413594834 Ubuntu 141830521171 237 discovered, 236 passed, one optional HEIF skip; dataset micro aggregation passed. Added explicit robust-stack photo CI and 48 MP native stitched file and batch tests; latest CI pending.

46413838823 completed 26/26. RAW adds numeric Bayer test and generated DNG decoder smoke, optional dependency isolated; pending CI. No real camera RAW fixture.

e95169f run 46415099367 raw-smoke 141835666091 success (numeric Bayer and generated DNG); astronomy Ubuntu 141835666333 success. Added unordered endpoint geometry, antipodal ambiguity, same-photo FITS radiant and input-binding tests; new CI pending.

Added annotated recorded range export test, decoded output count and source/log nonmutation/hash guards; latest CI pending. Not source pixel identity or timestamp validation.

46415099367 and 46415486079 completed 27/27; RAW generated DNG dedicated job 141835666091 2/2, radiant FITS geometry Ubuntu job 141836982402 243 discovered, 241 passed, 2 optional skips. 46415826083 Ubuntu job 141838139241 244 discovered, 242 passed, 2 optional skips; annotated range round-trip count and mapping passed. Event-specific export/verification and tamper tests added; new CI pending.

46416140156 completed 27/27. Added exact rational PTS tests, generated VFR H264/ffprobe comparison, reanalysis and tamper verification; new CI pending.

Extended generated VFR fixture to check FFV1 output relative timestamps with ffprobe and verify both CFR and VFR exports. CI pending.

46418943116 28/28, Ubuntu astronomy job 141848779199 246 discovered/244 passed/2 optional skips; PTS job 141848779186 VFR_PTS_SMOKE_PASS. 46419226897 PTS job 141849760411 passed input/FFV1 output PTS checks against ffprobe, same decoder CFR. Added virtual-display VFR export and evidence metadata tamper checks; new CI pending.

46419573119 completed 28/28. Named display tests cover catalog hash binding, duplicate segment, ambiguity, horizon and FOV, prediction-only planets; new CI pending.

Named sky synthetic integration now checks fitted model, catalog names/chords, two offline solar predictions, named overlay tamper detection and virtual-display photo GUI. New CI pending. No real observation accuracy claim.

46424661165 Ubuntu astronomy 141868419106 249 discovered/247 passed/2 optional skips; named prediction separation and catalog binding tests passed. Added name search/count/truncation/hash regression; latest CI pending.

46424948420 Ubuntu 141869403362 250 discovered/248 passed/2 optional skips; integrated synthetic named photo and star/planet conflict tests passed. Named sky GUI 141869402062 NAMED_SKY_GUI_SMOKE_PASS. Added constellation group label and catalog browser worker test; latest CI pending.

Dashboard tests cover latest-only replacement, bounded JPEG, immutable input, night rendering and recorded replay detection/archive equality with preview disabled/enabled. New CI pending. Synthetic only.

Dashboard GUI smoke covers real local child process, 60-frame generated video, final preview/status and session verification. New CI pending; no physical camera or native display evidence.

46426478961 Ubuntu 141874648938 preview tests passed, 254 discovered/252 passed/2 skips. 46426750612 Ubuntu 141875558520 255 discovered/253 passed/2 skips; GUI 141875558491 DASHBOARD_GUI_SMOKE_PASS (60 frames). Added cooperative stop test and alternating paired synthetic 1080p30 dashboard benchmark, pending CI. No real hardware validation.

46427167684 Ubuntu 141877009145 256 discovered/254 passed/2 optional skips, cooperative stop and preview finalization passed. GUI 141877008918 DASHBOARD_GUI_SMOKE_PASS; benchmark 141877008949 4/4 paced synthetic gate passes, artifact 15382950628 SHA256 7320612ea886255b3ef7cfc605a34167ec0a5b400d644281c52032ad4bb9720f verified. No hardware or native GUI performance claim. Final stop binding hardening pending CI.

Live sky tests cover explicit PTS-zero UTC, path and decoder guards, shape change latch, offline predicted positions, bounded cache and reversed time suppression. New CI pending; real hardware and sky accuracy unverified.

Live sky integration smoke checks source-raster projected synthetic catalog star, PTS-derived UTC, preview status and provenance, exact detection/tracking/PTS and archived PNG hash equivalence. No actual sky data, independent astrometry or hardware acceptance. CI pending.

46429162900 Ubuntu 141883972550 259 discovered/257 passed/2 optional skips, cache and time guard passed. 46429463839 Ubuntu 141885036922 261 discovered/259 passed/2 skips; live-sky-smoke 141885036688 LIVE_SKY_GUI_SMOKE_PASS (16 generated recorded frames, PTS anchor, source star coordinates within 0.1 px of synthetic center, exact semantic and PNG hash parity). Added preflight failure and repeat/generation guards, predicted objects table smoke; newest CI pending. Not independent astrometry.

46429870067: 29 success, macOS unit 3.11 cancelled. Candidate classification synthetic morphology and abstention tests added; CI pending; no real labels or accuracy established.

Classification evaluation regressions cover abstention/unknown truth, exact coverage and class-specific counts. Dedicated generated video smoke checks rule result, decoder restriction, nonmutation, GUI export and label/report alteration rejection. New CI pending; no real observations.

46593657875 completed 30/30; Ubuntu astronomy 142457355386 266 discovered/264 passed/2 optional skips, morphology and abstention tests passed. Added archived frame overlap, manifest hashes and blank label template rejection smoke; new CI pending.

46594164811 completed success (previous classification). New multi-photo target search and satellite module pending dedicated tests; no empirical identity or accuracy claim.

Target-search CI added: historical reference SGP4 subpoint/height, generated star/satellite point+trail and planet photos, GUI, missing UTC/duplicate photo and tamper rejection. New CI pending. Synthetic fixtures are not independent object identification.

46595606750 target-search-smoke job 142463820205: 3/3 tests passed, TARGET_SEARCH_GUI_SMOKE_PASS. Synthetic stars and satellite in two frames each (point then line), body/star in two frames each, known historical ISS geodetic subpoint/height, stale/checksum rejection, duplicate/missing UTC and output tampering passed. Typed editor save/reload included in next GUI smoke; pending. No actual observed object identity established.

46596024791 completed success. New orientation-free target tests remove orientation from satellite fixture and check separate seed/withheld sources, non-target reference IDs, repeated candidates and pixel accuracy; empty input abstains. CI pending.

Model creation guards, exclusive output and orientation-free GUI integration added. CI pending; no real calibration.

46599847919 Ubuntu astronomy 142478021722 273 discovered/266 passed/7 optional skips. Dedicated artifact 15463580652 present (GitHub-reported SHA256 60344e6f54f3b804b59bb7475d8e1f469b09c202fab92bff96eec26bfa4c14a9, not independently downloaded). Added orientation changes and ambiguity/distractor/wrong intrinsics tests; newest CI pending.

46600221664 completed success. Discovery engine added; dedicated regressions and GUI pending. No real observations supplied.

Discovery tests cover rough time interval, candidate constellation, local satellite sampled predictions, selective overlay, local HYG/Western fixture import and GUI photo switching. New CI pending. No real accuracy claim.

46601741838 completed success; target-search-smoke 142484415928 logged 3 discovery tests and DISCOVERY_GUI_SMOKE_PASS. New review regressions for point coincidence, star and moving-object conflicts, saturated/multiple sources, stale/no in-view samples. Pending CI.

Added non-grid focal, unknown-FOV end-to-end, duplicate-pattern and hypothesis-budget regressions. Dedicated CI pending. Synthetic only.

46602910126 dedicated 142488365489 PASS including non-grid focal and unknown-FOV photo, ambiguity/budget and moving conflict tests. Ubuntu 142488365250 287 discovered/276 passed/11 skips. New short-window sample budget and exact exposure full-line synthetic regression pending. Actual photo precision and broad satellite pass coverage not established.

Batch regression checks two photos, unknown scale, independent exact midpoint/exposure, star/satellite point/line outputs, recomputation and PNG modification/duplicate rejection. Latest CI pending.

46603921652 target-search-smoke 142491758147 passed 22 tests plus GUI smokes; Ubuntu 142491758288 290 discovered/277 passed/13 skips. Overall failed with cancelled 142491758409; retry requested. New evaluation tests cover localization mismatch, abstention, sampled policy, source coordinates, unordered line, blank review and hash mismatch. CI pending.

Catalog stress benchmark uses actual HYG v4.1 coordinates (CC BY-SA 4.0), synthetic rendering, explicit and unknown FOV, distractors and blank negative; CI pending. Distinguish measurement job success from candidate accuracy.

46619407492 target-search-smoke 142544888753 passed 25 cases + existing GUI; Ubuntu 142544888416 293 discovered/279 passed/14 skips. Actual catalog synthetic benchmark artifact 15472391408 ZIP SHA256 verified 3f4ba6b3d937c9ea161299573604f020bb687db6a7601a32af21d77b09677d2a. HYG input SHA256 d9f69fd86bbf90a4e4d52b4c5c53eacfa6dfc0bfdef85bfd94f095e0bebe4ebd, derived subset aa3df3ed4496eabb7018dcc0d6f0f94df2fcbd6d8f22e91fd2bbdfede6d61892. 50/70deg explicit/unknown FOV each 0 TP,0 FP,24 FN. Blank 0 TP/FP/FN. Latest fixes pending measurement.

46620014557/142546968480 catalog-stress success; artifact 15471438899 ZIP SHA256 8e7e845d6ae7da92a5afd10e44e615cb67ef931f1939471552097cae23fac4b1 verified. HYG source and subset hashes identical to initial 46619407492. 50deg explicit/unknown TP23 FP0 FN1 each; 70deg explicit/unknown TP24 FP0 FN0 each; blank TP0 FP0 FN0. Unknown FOV 243/183 hypotheses, focal 686.1897556436747/457.0301097895756 px. Regression gate added with pinned input hashes and exact fixture case list; new CI pending. No real photos or independent accuracy claim.

Radial refinement tests added for signed k1, zero model, overlapping/incorrect withheld identities; new CI pending. No actual camera calibration or independent accuracy claim.

Eight intended diverse searches with per-object localization, source hashes, misses and FP; CI pending.

46622037729 diversity artifact 15472079986 ZIP SHA256 fdcb9532d3eeeda2a8f36bb64bf67ed0c049a8b21632c4b2796387984cc4a789 independently computed. 201 30deg known 24 TP/0 FN, unknown 0 TP/24 FN AMBIGUOUS_FOCAL_HYPOTHESES; 202 90deg 23 TP/1 FN each; 203 +.018 k1 50deg 24/24 each; 204 -.022 k1 70deg known 15 TP/9 FN, unknown 0 TP/24 FN FOCAL_REFINEMENT_UNRESOLVED. All FP=0. Four synthetic JPEGs twice, 133/192 repeated instances. Existing pinned gate passed. Radial trigger correction pending tests.

macOS video failure at 142554021409: test_resources.ResourceTests.test_bounded_samples expected omitted_samples>=1, observed 0. Replaced fixed sleep with event signaling actual periodic sample; initial+periodic+final samples still require capped storage and omitted counter. This addresses scheduling-dependent test, not a production runtime performance guarantee. CI pending.

Competing centered pinhole focal proposals: retain near-support distinct seed assignments; fail closed on proposal limit or failed seed refinement; evaluate all retained models on the same held-out source partition. Tests cover duplicate patterns, multiple passing models, incomplete evaluation and minimum withheld count. Independent truth, real-camera accuracy and improvement on the four-field diversity fixture remain NOT_RUN pending new CI. No new measured precision/recall claim.

Unknown focal with possible radial distortion: on a unique >=6-association coarse seed and failed undistorted pair fit, run the existing bounded local radial recovery using the unchanged source split. Regression test asserts no coarse publication even when the fixed attitude passes if radial recovery fails, and no recovery for a missing seed. New synthetic catalog results and real-camera accuracy remain NOT_RUN.

First competing-focal commit e17d1cdc, run 46623899398: catalog-stress job 142560462407 success; diversity artifact 15474706183 API-reported SHA256 838650f859faf3146f51ef4cc8c8fca6dffd8d5d3e6d4c838de748248a3dca45; logs show 141 TP/0 FP/51 FN, unchanged. Field 201 unknown FOV COMPETING_FOCAL_REFINEMENT_UNRESOLVED; field 204 unknown FOV FOCAL_REFINEMENT_UNRESOLVED. Target-search-smoke 142560461921 and Ubuntu astronomy 142560462508 succeeded. The current review retains finite, converged but pair-inconsistent rivals for explicit pixel-gate evaluation; any such pixel-pass forces abstention. Numerical failure still blocks selection. New tests cover rejection, ambiguity and disallowing a pair-inconsistent winner. New CI pending; no improved recall claimed.

Run 46624408211 at f70021eb4cbc1340014a9c89645458d3e1aab902 catalog-stress 142562220300 succeeded, Ubuntu astronomy 142562220278 and Windows astronomy 142562219836 succeeded. Diversity log 188 TP/0 FP/4 FN, all eight searches available; 30deg unknown 24/24, 70deg unknown 23/24. Artifact 15474931359 API SHA256 96a5b5e0f44131f8785f38521ed5c4b0afe5f526e0ca4c1e882143e1c7c4eeba; pinned artifact 15473623315 API SHA256 cc55f19854b1ff039eff48fa2003ad02eebef6d10fae8421145f7be2afb193a2. ZIP bytes not independently verified in this step. Cross-photo policy tests cover actual per-photo invocation, donor provenance, frozen donor set, two passing scales, unresolved rival, explicit FOV, donor limits, mismatched aspect, distorted donor, duplicate and changed inputs. New CI pending; no measured cross-photo improvement yet.

Series integration test added: 16 synthetic catalog stars generated from explicit geometric ENU directions, two different camera rolls, exact caller time. Inject NO_FOCAL_CONSENSUS only in the unknown-FOV proposal stage; then exercise real catalog, extraction, independent fixed-intrinsics solver and overlay candidate coordinates for the recipient. Assert >=12 correct localized stars, zero unexpected IDs. This is controlled fault injection, not natural failure recall or independent real-camera evaluation. CI pending.

Pattern geometry review tests: reversed endpoint order with matching identity accepted; wrong endpoint identity, swapped endpoint positions, missing edge and duplicate truth rejected/scored; prediction-only overlay geometry scored separately from pattern candidate status. Duplicate prediction-only keys rejected. New CI pending.

New catalog_objects measurement: pinned HYG inputs, historical ISS TLE SHA, explicit true camera/time and independently generated pixel geometry from known pose, strict vs sampled metrics per kind, negative scenes and reviewed Orion chord endpoint geometry. Shares ephemeris/orbit library with discovery; not independent astrophysical truth. CI pending.

Initial object benchmark CI e75ab549 run 46630800481 job 142584496337: existing pinned star regression and diversity completed, object measurement failed before rendering on ModuleNotFoundError sgp4. Fixed catalog-stress job to install same bounded sgp4 dependency as target-search-smoke. Prior 7a76fc05 run 46630556894 target-search-smoke 142583649090 succeeded including named-endpoint and duplicate-key tests; Ubuntu astronomy at e75ab549 also succeeded. Retest pending.

Retest bc4afd82 run 46631021135 job 142585262820: SGP4 dependency resolved; fixture generator stopped on no planet >=15 degrees above horizon among the four initial dark December 2019 epochs. Expanded predeclared historical night grid to July/October 2020 and December 2022 as well, select highest altitude visible planet using ephemeris only (not discovery results); record selection dates/thresholds and chosen object in report. New CI pending. No object metric yet.

Downloaded original object artifact 15478847730 and independently computed ZIP SHA256 3b593f485d7d61181bb0a21d208871623c0104aad76ff44be54a0c66cb85699f (matches API). ISS point: predicted (319.504096,239.496379), point_eligible=true, exact caller time, AMBIGUOUS_MOVING_ASSOCIATION, no accepted association. Original artifact did not distinguish catalog/source/moving rivalry. Added bounded diagnostics without weakening any gate; added fixed +20/+40/+60s ISS point scenes and +40s absent negative, original retained. New CI pending.

Diagnostic run 46634416631 catalog job 142597048680 logs: original ISS point has one source, residual 0.039713px, one catalog rival HIP 67494 at 3.289439px, no other moving rivals. Added three offset point cases all pass, two absent cases no false candidates; 4/5 satellites incl trail, 0 FP, 253/264 stars. New tightly gated exact satellite geometry proposed using final stellar reprojection and two convex hulls, no fit-source reuse, strict point/exposure margin and no other moving rivals; added near-star-only adversarial negative. New CI pending. Heuristic not physical uncertainty.

49df6253 CI run 46634835103 compileall failed because test and documentation text were appended to adjacent files. Corrected file boundaries, no change to production policy. Retest pending.

3e8daebb run 46635006597 object artifact 15481487544 API SHA256 9617e62d7f54a2cc8e91da9e559ee2d950e77ee6321a303ede40f7c84f44e65a; 5 TP/0 FP/0 FN satellite, original point passed with 10 training/13 withheld and max final reprojection .058401px. Near-star-only negative still ambiguous, no FP. Sequence tests compare dynamic programming to exhaustive small cases and cover timing, TLE, order, competing targets, missing/ambiguous/coarse samples, duplicate bytes/site. No independent ephemeris or real camera acceptance. Cross-photo FOV retry disables tight caller-FOV gate.

Added real-solver rough-time sequence benchmark (three distinct renders, +/-2s windows, different rolls), absent middle, wrong cadence, reversed order; sequence regression is enforced in catalog-objects CLI after writing report. Batch integration verifies optional sequence results and detects tampering; point+trail cannot satisfy point-only sequence. CI pending.

Long-window implementation: vectorized EOP table selection with per-grid status codes, SGP4 array and topocentric transformations, per-time stellar SVD rotation, bounded global sample counts, local proposal-only refinement, no interpolation acceptance or silently truncated proposal selection. Long sweep does not erase existing stellar matches solely because a path crosses them. New CI pending.

Long-window tests: 4h grid bounds, chord proposal/no gap bridging and overflow; vector vs scalar topocentric projection at five exact epochs and stale TLE; long-sweep star preservation, unique nonstellar source, near-star and moving/source conflicts, tight reporting threshold and budget abstention. Three fixed 30min/2h synthetic scenes, asymmetric off-grid truth, positive/absent, enforced regression. CI pending.

Sequence long-window policy tests include mixed short/long windows with multiple viable paths, competing IDs, unresolved budget, >512 samples within valid long budget, malformed counts, ambiguous points, and different TLEs. Pending CI.

Expanded catalog_objects integration: 4h end-to-end and mixed 30min/2h/4h sequence, independent image solves, positive cadence, absent middle, incompatible cadence, reverse order, synthetic identical-orbit distinct-ID rival. Preserve deliberate ambiguity as a miss in aggregate rather than omit it. CI pending.

Anchored competition: separate unselected hypothesis with full wide-gate sample list, validate against actual sampled pixels; identical TLE catalogs, no unrepresented rivals, require unique wide path ID plus tight path and independent per-photo anchor. Tests cover recovery, wide-only rival, no anchor, missing evidence, tampering and alignment diagnostic. CI pending.

Distinct-plane crossing regression and wrong cadence added. The second TLE is synthetic; record its full TLE, SHA, direction fitting residual, angular separation at fixed epochs, each per-photo state and all sequence trial counts. No solver-driven scene selection or individual image status promotion. CI pending.

5d0bdad0 run 46641731317 catalog-stress 142622366184: distinct-plane positive FAIL, wrong cadence PASS. Angular separations 4.883582/0.000443/3.653946deg at fixed offsets 20/40/60s. ISS anchors first and last, both ambiguous middle. Rival first frame only hit HIP 71957 at stellar .024965px / satellite 3.576855px; conservative unrepresented ambiguity blocked sequence. Added narrow stellar-only point exclusion policy and boundary tests, original scene retained. Retest pending.
