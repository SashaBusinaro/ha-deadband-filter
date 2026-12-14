# Changelog

## [2.0.1](https://github.com/SashaBusinaro/ha-deadband-filter/compare/v2.0.0...v2.0.1) (2026-12-14)


### Bug Fixes

* only attach source device entry for config entry entities ([ba8dcf4](https://github.com/SashaBusinaro/ha-deadband-filter/commit/ba8dcf4cbbc4af2c0f9fbddb9f668495fd8e0e86))

## [2.0.0](https://github.com/SashaBusinaro/ha-deadband-filter/compare/v1.0.2...v2.0.0) (2026-12-14)


### ⚠ BREAKING CHANGES

* Default threshold combination mode when both delta and percentage are configured is now all (AND / max(delta, %)) instead of OR. Volatile last_published_time, last_published_value, and suppressed_updates attributes have been removed from extra_state_attributes (available on demand via Diagnostics). Config entries now read filter thresholds exclusively from entry.options.

### Features

* default threshold mode to all, streamline attributes, and fix runtime bugs ([421a3ea](https://github.com/SashaBusinaro/ha-deadband-filter/commit/421a3ea82de9da79dec0309aed88a265805b81e1))

## [1.0.2](https://github.com/SashaBusinaro/ha-deadband-filter/compare/v1.0.1...v1.0.2) (2026-09-03)


### Bug Fixes

* resolve source entity name from entity registry before state fallback ([348a5a9](https://github.com/SashaBusinaro/ha-deadband-filter/commit/348a5a9a34388e2a796344b3a8f425ec31fb0ebb))

## [1.0.1](https://github.com/SashaBusinaro/ha-deadband-filter/compare/v1.0.0...v1.0.1) (2026-09-03)


### Bug Fixes

* safe state restoration attribute access and add services.yaml ([cd8a912](https://github.com/SashaBusinaro/ha-deadband-filter/commit/cd8a91205c1b1ddbcb34ad19fdc73006af06f2d6))

## [1.0.0](https://github.com/SashaBusinaro/ha-deadband-filter/compare/v0.1.0...v1.0.0) (2026-09-03)


### Features

* implement deadband_filter sensor platform ([f43363c](https://github.com/SashaBusinaro/ha-deadband-filter/commit/f43363ced4367d639ba482faaa152340e6db900e))

## Changelog

<!-- Managed by release-please. Do not edit manually. -->
