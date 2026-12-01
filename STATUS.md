# Evidence status

| Area | Status |
|---|---|
| M0–M1 configuration, profile revisions, drafts, exchange and recovery | Implemented; cross-platform tests; full GUI/migrations/provenance open |
| M2 capture, tracking, archive and observation launcher | Implemented prototype; mock/synthetic/encoded replay tests; real hardware/GUI NOT_RUN |
| M3.1 offline time and ICRS/AltAz | Prototype; final IERS-B default, bounded IERS-A opt-in; independent accuracy NOT_ESTABLISHED |
| M3.2 ideal/restricted distorted optical models and fixed-attitude intrinsics | Implemented prototype; synthetic tests |
| M3.3 manual and RANSAC attitude fit, withheld diagnostics, bounded triangle hypotheses | Prototype; no VALID calibration; all-sky solving NOT_IMPLEMENTED |
| M4 local declared-provenance catalog, point sources, predicted/associated diagnostic overlay | Prototype; actual catalog licensing and real-sky identification NOT_ESTABLISHED |
| M4 local Gaia import, approximate proper motion, offline IERS-A and solar-system predictions | Prototype; run 46370794523 12/12; actual catalog/rights and independent accuracy open |
| M5 great-circle geometry, shower activity, track diagnostic and evaluation | Prototype; integration run 46371521496 12/12 |
| Automatic physical classification, apparent-radiant correction and confirmed shower membership | NOT_IMPLEMENTED / NOT_ESTABLISHED |
| M3/M5 spherical neighbor triangle index and pixel endpoints | Prototype; run 46371997869 12/12 |
| M6 history, exact-source replay, GUI history and synthetic benchmark | Implemented; run 46372400031 14/14; 143 tests in combined jobs |
| P0 exact uint8 median/MAD and paired benchmark | Implemented; CI pending |
| Real hardware, native GUI operation, long duration, full pipeline performance, independent scientific validation | NOT_RUN / NOT_ESTABLISHED |

CI evidence: baseline 098f4fc run 46368218750 12/12 (85 tests per combined job); c8f4d80 run 46368670185 12/12; 7d197cb run 46368876874 12/12. Subsequent changes require their own CI. Latest PR description records checked run IDs.

No real Gaia export or rights clearance.

P0: exact optimized detector and paired measurements; M6 synthetic replay and internal wheel smoke added. Run 46389171098 detector 48.924 FPS (reference 13.359), replay default 28.163 FPS; PNG 0 slower/larger. Windows timing assertion failed; correction committed, latest CI pending. Full real camera performance remains NOT_RUN.

Windows timing correction 8296eed run 46389436397 completed 18/18. Opt-in deferred PNG archive and comparisons added; new CI pending.

Deferred archive run 46390341485 replay job: 1080p dense 26.902 vs 35.489 FPS, sparse 28.350 vs 60.142 FPS; paired same-source run 46390514734 archive-equivalence job 141751502005: 14.825 vs 36.619 FPS, 61 records, 1 manifest, 6 PNG hashes identical; 300-frame stress 301 records, 5 manifests, 30 PNG hashes identical. Latest paced synthetic/resource tests pending. Real hardware soak remains NOT_RUN.

Baseline 39f315b run 46391116411 paced trial 281/300, 19 queue drops, Ubuntu 168 tests OK; prior d9f0b7d run 46390905672 20/20, 167 tests, 300/300. New queue instrumentation, parallel batches, paired policy comparison and manual soak definition added; latest CI pending. Stable real-camera 30 FPS NOT_ESTABLISHED.

Run 46391116411 concluded failure (17 success, 3 cancelled macOS jobs; no failed job shown). Run 46393945693 paired comparison completed; combined astronomy jobs each 176 tests OK; dense paced drop gate failed all policies despite fewer drops with buffering. GUI tuning and verifier hardening added, new CI pending. No stable 30 FPS claim.

11dd202 run 46394892783 encountered capture mock compatibility errors; explicit readonly_frames option restores default protocol. New CI pending. Post-roll parallel batching and copy telemetry are experimental.

Recorded input range commit 9e4e5e6 run 46396014313 completed 21/21; Ubuntu combined 190 tests. Progress commit d520cd4 run 46396299238 Ubuntu combined 194 tests OK, other jobs pending at check. Recorded event CSV/JSON and Ubuntu codec smoke added, new CI pending. Actual user recording and validated exposure time NOT_RUN/NOT_ESTABLISHED. 600-second branch soak not visible via PR-only connector; no completion claimed.

Progress commit d520cd4 run 46396299238 completed 21/21, Ubuntu combined 194 tests. Event report commit 0584ac2 run 46396781782 Ubuntu combined 195 tests OK; codec job and other jobs pending at check. Added sequential batch, independent failure accounting, range status verification and CLI nonzero on incomplete requested range; new CI pending.

Recorded batch fc237ec run 46397093919 22/22. Added still-photo decode, point/linear feature extraction, EXIF whitelist, explicit 16-bit stretch, original/overlay hashes, batch, GUI and optional prior-guided stellar diagnostic. Photo CI pending; real user photos and independent accuracy NOT_RUN.

Photo smoke ee55a84 run 46401220088 Windows/macOS/Ubuntu each 8 tests successful; astronomy integration and remaining jobs pending at check. FITS primary images, same-raster astronomy tests, actual photo GUI smoke and optional pixel-only HEIF added; latest CI pending. No actual user photo or RAW/HDR/astrometry validation.

Previous HEIF commit 8de7d0c run 46401789093 completed 26/26. Large 8-bit photo resize opt-in and source coordinate mapping added; latest CI pending.

Large photo commit 0390834 run 46408496273 Ubuntu combined 212 discovered, 211 passed, optional HEIF skip. Restricted FITS WCS and known-landmark photo registration/difference added; latest CI pending. No real source validation.

WCS commit 5662bce run 46408623029 Ubuntu 214 discovered, 213 passed, one HEIF skip; reference-pixel test passed. Added bounded automatic translation seed, pair verification and WCS metadata whitelist; new CI pending.

Baseline 0b4b825 run 46409226200 completed 26/26. Native tiled photo extraction added with local thresholds and boundary flags, CI pending.

Native tile run 46411357418 Ubuntu 221 discovered, 220 passed, optional HEIF skipped; native 16.8 MP and seam tests passed. Similarity association and aligned grayscale stack added; latest CI pending.

Native tiled bc20efb run 46411357418 and similarity 05cee79 run 46411508919 completed 26/26 each. Pair/stack desktop window and rotated actual raster regression added; latest CI pending.

Stack cb3cd85 run 46411801700 completed 26/26. GUI 7c3aecd run 46412036737 Ubuntu 227 discovered, 226 passed, one HEIF skip; photo GUI single/pair/stack smoke passed. Labeled photo evaluation added; latest CI pending, actual real imagery not run.

Baseline f2385a3 run 46412356812 checked 25 success, one pending macOS package job; new optional sparse connected-core line stitching added, CI pending.

Added opt-in relative aperture normalization and bounded median/MAD stack rejection, GUI controls and rejected contribution map; new CI pending. No real photometric validation.

Run 46413318390 Ubuntu astronomy 236 discovered, 235 passed, HEIF skipped; three video jobs failed missing PIL in new stack integration test. Added dependency-aware test guard (photo/astronomy jobs still execute integration). Dataset micro evaluation added, new CI pending.

Seam run 46413116871 completed 26/26. Robust stack run 46413318390 23/26 (three missing PIL test errors). Fix/dataset run 46413594834 Ubuntu 237 discovered, 236 passed, one optional HEIF skip; new 48 MP file and batch stitch tests pending.

8a6ae06 run 46413838823 completed 26/26. Optional Bayer RAW decoder and synthetic DNG smoke added; CI pending. Actual camera formats and scientific calibration not established.

RAW e95169f run 46415099367 dedicated raw-smoke job 141835666091 success, Ubuntu astronomy success. Added same-photo apparent radiant geometry with strict source/report/time/frame binding; latest CI pending. No geocentric-to-apparent conversion or membership.

Added recorded diagnostic annotated CFR MJPEG export with exact source/log hash checks and source frame mapping; new CI pending. No VFR or audio preservation.

RAW e95169f 46415099367 and radiant 1c75198 46415486079 completed 27/27 each. Video overlay 2e3e377 run 46415826083 Ubuntu 244 discovered, 242 passed, 2 optional skips. Event-select export and verification added, latest CI pending.

2b8e6c3 run 46416140156 completed 27/27. Optional PyAV PTS decoder and rational interval verification implemented, dedicated VFR CI pending.

Added same-decoder CFR output, event trigger rational PTS and restricted exact 1 ms grid VFR FFV1 Matroska export/verification; new CI pending. No arbitrary time base or final duration preservation.

2ed3444 run 46418943116 completed 28/28; generated VFR input exact PTS passed. cf9ae56 run 46419226897 dedicated PTS smoke success including VFR output. Added decoder selection and annotated export GUI, PTS evidence consistency and compatibility guard; latest CI pending.

bc03b41 run 46419573119 completed 28/28. Added optional catalog-bound display names, caller-declared constellation segments and solar-system predicted positions; CI pending.

Added named photo GUI controls, separate detected crosses and conservative star/planet conflict suppression; new CI pending. Names/segments remain caller supplied; real data not validated.

Named overlay b0206d5 run 46424661165 Ubuntu astronomy 249 discovered/247 passed/2 optional skips. Added read-only local catalog browser and CLI search; latest CI pending.

Named GUI b47b433 run 46424948420 Ubuntu astronomy 250 discovered/248 passed/2 optional skips, named-sky-gui-smoke success. Added visible constellation group labels and catalog GUI smoke; latest CI pending.

08c0758 run 46425369899 last checked 23 success, 6 macOS queued. Optional latest-only dashboard transport with host telemetry and night preview added; CI pending.

Dashboard GUI integration, cooperative stop and virtual-display recorded child smoke added; latest CI pending.

ef69370 run 46426478961 Ubuntu astronomy 254 discovered/252 passed/2 optional skips; preview parity passed. 1d064b8 run 46426750612 Ubuntu astronomy 255 discovered/253 passed/2 skips and dashboard GUI smoke success. Added optional RSS, active-session policy, cooperative stop regression and paired 1080p paced preview benchmark; latest CI pending.

5a2b355 run 46427167684 Ubuntu astronomy 256 discovered, 254 passed, 2 optional skips; cooperative stop, dashboard GUI and paired 1080p30 benchmark passed. Four trials 150/150 each, zero host capture drops; artifact 15382950628. Added active-child stop binding and optional resource sampler failure isolation; newest CI pending.

f878d87 run 46427671733 last checked 24/30 success, 6 macOS queued. Added opt-in fixed-prior live sky predictor with explicit time/geometry/label provenance; new CI pending.

Fixed-prior live sky GUI configuration and all-processed-frame geometry/clock guards implemented; dedicated generated recorded PyAV/Tk integration smoke added. CI pending.

936ca3e run 46429162900 Ubuntu astronomy 259 discovered/257 passed/2 optional skips; 95ad7ec run 46429463839 Ubuntu astronomy 261 discovered/259 passed/2 skips; live-sky-smoke passed. Added preflight tool and predicted object table, newest CI pending.

Previous dccef02 run 46429870067 completed 29 success, 1 cancelled (macOS Python 3.11 unit); not all green. Added untrained post-session candidate rules with abstention and bounded track traversal. CI pending.

Added track-label agreement evaluation, conservative pending-gap context and history GUI classification export. Dedicated generated-video/PyAV/Tk smoke pending CI.

b25d54f run 46593657875 completed 30/30, Ubuntu astronomy 266 discovered/264 passed/2 optional skips. Added archived-frame overlap/manifest binding and blank review template, latest CI pending.

P0 changed to multi-photo specified-target search. Added local TLE SGP4 direction and prior-guided per-image search/report; CI pending. Actual observations not validated.

Added P0 desktop target search and dedicated historical TLE/reference and synthetic photo regression; CI pending. No actual sky acceptance.

73d18e8 run 46595606750 target-search-smoke 142463820205 passed 3/3 tests and TARGET_SEARCH_GUI_SMOKE_PASS. Dedicated tests cover historical ISS reference, generated satellite point+trail and body/star searches. Typed desktop configuration editor now added; latest CI pending.

Previous bfd5e18 run 46596024791 completed success. P0 orientation-free known-intrinsics photo attitude solver integrated; synthetic positive and abstention tests added, CI pending. No independent real-sky validation.

P0 known-intrinsics model builder and result alignment status added. GUI smoke exercises orientation-free model; latest CI pending.

0e51a70 run 46599847919 first page 30 successful; target-search-smoke artifact 15463580652 present. Added rotated photo, competing pattern, distractor and wrong-intrinsics regressions. Latest CI pending.

Previous 0742966 run 46600221664 completed success. Added experimental rough-window automatic discovery engine and selective overlay. CI pending; no actual data acceptance.

Added multi-photo discovery GUI, local reference importer and dedicated synthetic discovery tests. CI pending. Real catalog and photos not yet evaluated.

67df979 run 46601741838 completed success, discovery GUI and 3 discovery tests passed. P0 algorithm review: shared seed index, explicit motion candidate conflict graph and negative sample diagnostics added. Latest CI pending.

P0 continuous pinhole focal proposal from angular pair quadratic, seed-only refinement and withheld validation added; no UI additions. Dedicated tests pending.

05edb3c run 46602615637 completed success. ffad9ca run 46602910126 dedicated 142488365489 passed 6 target + 3 attitude + 1 model + 4 discovery + 2 focal + 3 motion tests and GUI smokes; Ubuntu 287 discovered/276 passed/11 optional skips. Short-window satellite sampling and exact exposure trail association added, new CI pending.

Added independently configured offline photo batch, candidate summary and deterministic recomputation verifier. CI pending. UI design unchanged; P0 real photo acceptance not established.

Previous run 46603921652 completed failure: 29 returned jobs success, macOS Python 3.12 cancelled; log unavailable (404), retry requested. Target-search-smoke and Ubuntu astronomy successful. Added independent review/evaluation tooling; latest CI pending.

Added pinned-revision HYG v4.1 real-coordinate synthetic catalog stress job. CI pending; no actual observation acceptance.

46603921652 retry completed success. 46619407492 catalog-stress artifact 15472391408 downloaded and SHA verified; HYG 4000-star synthetic benchmark all four modes 0/24 correct. Explicit FOV seed-pixel conflict; unknown FOV 4096 hypothesis limit. Fixed algorithm heuristics; new CI pending.

7f150b3 catalog-stress 46620014557/142546968480 completed success; artifact 15471438899 downloaded and SHA verified. Same HYG source/subset, 94/96 repeated star instances correct and 0 FP (50deg 23/24 twice; 70deg 24/24 twice). Added pinned-fixture regression gate; newest CI pending. Real sky NOT_ESTABLISHED.

4e2f12d catalog regression passed; previous overall run 46620370243 still queued (first page 29 success/1 queued). Added local radial k1 fallback for unique but failed initial pose; tests pending.

Added four-field catalog diversity measurement; new CI pending.

ba8264f 46621606149 target-search-smoke 142552494645 passed 28 cases incl 3 radial tests; Ubuntu 142552494656 297 discovered/283 passed/14 skips. b1a8cf2 46622037729 catalog-stress 142554021621 success; pinned 94/96 regression retained. Diversity artifact 15472079986 downloaded and SHA verified; 133 TP/0 FP/59 FN across 8 cases. Radial trigger refined; latest CI pending.

46622037729 macOS video job 142554021409 failed test_bounded_samples (omitted_samples=0). Previous test assumed thread scheduling within .12 s; changed test to wait for an actual periodic sample with a bounded 5 s timeout, preserving all accounting assertions. Production resource monitor unchanged. New CI pending.

P0: bounded competing focal assignments (maximum four), fixed seed split and held-out pixel gate for each. No truncation, unique pass with at least three withheld associations required; unresolved competitor or multiple passing assignments abstain. Holdout is model selection, not independent validation. Unknown radial proposal remains pending. New CI pending.

P0: unique coarse focal assignments with >=6 seed identities can initialize the existing local rotation/focal/k1 recovery after the undistorted pair fit fails. The coarse solution is never published; accepted radial fit must satisfy existing seed coverage, conditioning, withheld residual, inverse-domain and final association gates. No fallback on ambiguous or budget-limited searches. New CI pending.

Competing focal review: separate numerical nonconvergence (unresolved) from finite interior pair-residual failure. Evaluate the latter at the pixel gate; it cannot win and a pixel-pass inconsistent rival forces abstention. A tested geometric rejection does not imply uniqueness beyond the bounded pinhole candidate set. New CI pending.

P0 verified f70021eb run 46624408211 catalog-stress job 142562220300 success: diversity 188 TP / 0 FP / 4 FN (97.9167% recall, all 8 searches aligned), 30deg unknown FOV 24/24. Cross-photo scale proposal engine now integrated into batch and desktop: first-pass-only donors, strict per-photo gates, max three distinct scales, no chained or ambiguous/budget-limited recovery. New CI pending. Real-photo validation NOT_ESTABLISHED.

P0: constellation raster chord geometry evaluation added, preserving endpoint catalog identities, source pixel mapping, explicit review scope and predicted-vs-supported distinction. Legacy identity-only labels remain compatible. New CI pending.

P0 object benchmark added to catalog-stress CI: seven real-coordinate synthetic scenes covering visible planet, rough time, absent object, ISS point and trail, Orion named edge geometry. Measurements pending. Shared ephemeris/orbit generator models and artificial photometry; real-photo validation remains NOT_ESTABLISHED.

ISS point audit: original artifact independently rehashed; ambiguity occurred after successful projection and exposure eligibility. Added explicit source/star/moving conflict reasons and additional fixed offset point/negative scenes. New measurements pending; no gate relaxation.

ISS point conflict traced to HIP 67494 at 3.289px vs satellite residual 0.040px. Added bounded tight exact-time/caller-FOV point geometry with final reprojection/hull checks and near-star-only negative, pending CI. No scientific acceptance.

3e8daebb run 46635006597 catalog-stress 142599075238 and target-search-smoke 142599075021 succeeded: original ISS point now passes, 5/5 satellite positives, 0 FP including HIP 67494-only negative. Added optional caller-ordered discrete satellite sequence association with explicit gap intervals, no identity/time promotion, same TLE, and bounded sampled points; CI pending.

P0 long satellite window implementation added: vectorized bounded 4h grid and exact local resampling, conservative nonstellar coincidence policy. No continuous pass completeness or independent validation. New CI pending.

P0 long-window sequence integration implemented, mixed scope support and explicit unresolved budget status; unit and integrated tests pending. No promotion of ambiguous per-image evidence.

P0 anchored satellite-only competition sequence implemented with broad rival path exclusion and narrow candidate/anchor requirement. New CI pending; no observed-sky validation.
