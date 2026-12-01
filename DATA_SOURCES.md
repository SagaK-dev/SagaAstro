# Data sources — initial offline astronomy

- Astropy: https://docs.astropy.org/en/stable/time/
- Earth orientation: https://docs.astropy.org/en/stable/utils/iers.html
- AltAz: https://docs.astropy.org/en/stable/api/astropy.coordinates.AltAz.html
- IERS final Bulletin B via astropy-iers-data installed package. Explicit local
  table, SHA-256 and package versions recorded. Out-of-table time rejected.
- No astronomical catalog, live ephemeris, TLE or meteor shower data yet.
- Dependency ranges are provisional, not a reproducible lockfile. License and
  redistribution audit remains open. No data files vendored in repository.

Local CSV import now supported with caller-declared source/version/license/frame/epoch, CSV SHA-256 and manifest SHA-256. No real catalog data fetched or redistributed; no license verification or proper-motion propagation.

Gaia DR3 candidate: ESA data model https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html and credit instructions https://gea.esac.esa.int/archive/documentation/GDR3/Miscellaneous/sec_credit_and_citation_instructions/ . Live archive returned a DR4 preparation notice at review; cached documentation describes credit requirements, not a completed redistribution review. No actual export downloaded. Local converter requires user export/query, hashes and declared unverified rights. Gaia G magnitude is not visual V. Direction-only proper motion at TCB J2016.0, no parallax/perspective acceleration. Built-in Astropy/ERFA solar-system ephemerides: https://docs.astropy.org/en/stable/coordinates/solarsystem.html . Offline IERS-A opt-in, final IERS-B default; prediction lead limited and labeled.

Meteor shower data candidate: IAU Meteor Data Center https://ceres.ta3.sk/iaumdcdb/ ; format discussion https://doi.org/10.1051/0004-6361/202244964 . Catalog geocentric radiants before Earth gravity differ from apparent local radiants; no direct comparison. Data rights, version and per-day to per-solar-degree drift conversion require explicit review. No data downloaded or bundled.

Display name/segment data is a separate caller-provided JSON bound to the catalog CSV SHA-256, with declared source and license. Local catalog browser validates structural integrity only, does not establish data rights, identity, or official constellation geometry. See PHOTO.md.
