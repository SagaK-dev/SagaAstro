# Experimental capture / candidate analysis

The local CLI uses OpenCV, optional dependencies and explicit user selection.
Device probing opens each chosen index and reads one frame; this may be slow
or blocked by drivers. It is not an exhaustive enumeration. Network stream
protocols are not offered. A file extension allowlist is not a sandbox for
untrusted video codecs or embedded references: only use trusted local files.
Do not enable the camera without the user's permission.

The detector uses median of the previous N frames, positive residuals, a
median absolute deviation heuristic threshold, 8-connected components and
PCA projection length/linearity. Defaults are provisional pixel units, not
a measured SNR or probability. Global brightness changes are unresolved.
Single-frame candidates and static artifacts can be false positives.
Background warmup and frame shape changes yield explicit WARMUP state.

JSONL is incremental; a missing end record means incomplete processing.
Host UTC is not source exposure UTC. A hash at start is not proof the source
stayed unchanged. Camera drops, exposure, angular velocity, event durations,
meteor shower membership and calibrated celestial position remain unknown.
No raw clip preservation or end-to-end scientific repeatability yet.
