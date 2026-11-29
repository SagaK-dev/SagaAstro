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
