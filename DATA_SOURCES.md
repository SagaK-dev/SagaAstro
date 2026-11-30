# Data sources — initial offline astronomy

- Astropy: https://docs.astropy.org/en/stable/time/
- Earth orientation: https://docs.astropy.org/en/stable/utils/iers.html
- AltAz: https://docs.astropy.org/en/stable/api/astropy.coordinates.AltAz.html
- IERS final Bulletin B via astropy-iers-data installed package. Explicit local
  table, SHA-256 and package versions recorded. Out-of-table time rejected.
- No astronomical catalog, live ephemeris, TLE or meteor shower data yet.
- Dependency ranges are provisional, not a reproducible lockfile. License and
  redistribution audit remains open. No data files vendored in repository.
