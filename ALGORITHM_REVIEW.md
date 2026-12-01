# P0 discovery algorithm self-review
Scope: discovery, focal proposal, attitude, sampled moving associations, satellite exposure and batch output. No UI redesign, no independent human reviewer.

| Finding | Correction | Remaining limitation |
|---|---|---|
| Discrete focal grid can miss actual focal | Pair-angle quadratic proposals, seed-only focal optimization, withheld residual gate | Centered undistorted pinhole only, finite reference/triangle/source budget, competing solutions can abstain; actual lens calibration not established |
| Repeated expensive index construction | Shared seed index; brightest <=1500, all <=5000 participate in final mutual association | Faint/omitted references and dense fields can cause misses |
| Moving predictions treated as detections | All sampled point hits compete with other objects and reference stars; exact-time candidate vs sampled coincidence | Unknown exposure/orbit/illumination and omitted references, no confirmed identity |
| Long unknown time aliases short satellite pass | <=120s bounded fine samples, max 512 midpoint SGP4 calls, report actual spacing | >120s coarse only; no continuous pass search, unknown time not solved |
| Satellite trail not examined in discovery | Explicit midpoint/exposure five-point path, full unordered chord endpoint match | Fixed-camera assumption, no partial/curved trails, exposure timing unverified |
| Candidate absence can be misleading | Explicit no-in-view-sample and abstention labels | No true nondetection guarantee |
| One condition shared across photos | Non-GUI batch with independent per-photo windows, source hashes, selection annotations and recomputation | Same environment needed; not authentication or actual observation accuracy |

Review status: IMPLEMENTED_EXPERIMENTAL, scientific acceptance NOT_ESTABLISHED. Synthetic fixtures and documented historical orbit reference are regression evidence, not independent observed sky. Required before claiming completion: independently labeled actual camera photos including wide/narrow fields, unknown focal, rotated/cropped/distorted images, varied exposure and light pollution, near-horizon stars, star/planet/satellite conflicts, no-object negatives, historical TLE/clock/site truth. Report coverage (abstentions included), per-class precision/recall and position errors, missed satellite passes under known timing, runtime/memory on actual machine; publish failures and data rights. No validation metrics invented.

Evaluation infrastructure added: source-bound blank labels, strict and sampled-inclusive policies, identity vs localization, full reviewed photo coverage with abstentions counted as missed. No real ground truth supplied yet. Tests synthetic only.

Real-catalog stress measurement added (HYG v4.1 coordinates with synthetic JPEGs, fixed seed; not independent actual photo data). No accuracy threshold is asserted. This exposes dense-catalog/focal-budget failures instead of excluding them.

Actual HYG-coordinate synthetic benchmark artifact 15472391408 (ZIP SHA256 3f4ba6b3d937c9ea161299573604f020bb687db6a7601a32af21d77b09677d2a verified) showed 0/24 correct in each of 4 modes, blank negative no false candidates. Fixed preliminary seed-only rotation refit, isolated ambiguous pairs, progressive bright index and tightened association; remeasurement pending. Do not claim completion.

Remeasured same catalog+render conditions after dense-catalog repair: 94/96 true positive repeated instances, 0 FP, 2 FN. Artifact 15471438899 ZIP SHA256 verified 8e7e845d6ae7da92a5afd10e44e615cb67ef931f1939471552097cae23fac4b1. Two JPEGs, each tested twice; small synthetic dataset, not independent observed accuracy. New pinned-fixture regression gate >=22/24 and zero FP per positive case, blank abstention, exact input hashes, no scientific acceptance. Actual camera distortion, field diversity, moving bodies and satellite accuracy still open.

Next review: add bounded local k1 recovery, with seed-only parameter optimization, optimized zero-distortion comparison, spatial coverage, inverse-domain and final mutual-association checks. Not a general distorted-lens solver: initial unique seed required, withheld identities hypothesis-selected, fixed center, no tangential or higher terms. CI pending.

Broader real-coordinate synthetic fields added; prior pinned regression remains mandatory. New diversity measurement is not independent observed accuracy; investigate failures before setting a threshold.

Diversity first measurement 133/192 TP, 0 FP, 59 FN, all eight cases executed. Narrow unknown FOV ambiguous; negative-k1 unknown FOV refinement unresolved. Negative-k1 known FOV passed fixed pose but missed nine stars. Corrected radial refinement trigger to consider successful fixed pose and preserve all prior gate identities. Refined model still requires all seed/withheld mutual checks and improvement. Remeasurement pending; no real image acceptance.
