# Data sources

| Source | Stored or displayed product | Temporal/spatial meaning | Current limitation |
|---|---|---|---|
| SIATA | Station observations and station catalog | Point observations with their published/normalized valid time | Some rainfall and level feeds expose capture time or unvalidated units; these are excluded from temporal analysis. |
| Open-Meteo | Regional hourly forecasts | Gridded model cell returned for the valley query coordinates | Not an official SIATA station forecast; values retain issue time, valid time, cell coordinates and provider metadata. |
| NASA POWER | Regional meteorological analysis | Daily, gridded analysis near the coordinate derived from active SIATA stations | Delayed publication and coarse spatial resolution; never presented as local station measurements. |
| NASA GIBS / GPM IMERG, MODIS | Browser map tiles | Visual satellite products with catalog time/validity | Display only; no pixel-to-value extraction or ML feature generation. |
| IDEAM public radar S3 index | Recent file metadata | Catalog of available archive objects | No live radar decoding or georeferenced image ingestion. |
| Copernicus CDS, NOAA NCEI | Not integrated | Candidate sources only | No validated local series, credentials, or enabled connector in this deployment. |
| Typesafe | Not integrated | No provider call | This checkout has no verified SDK, endpoint, or request/response contract. |

Regional query coordinates are derived from the median of active SIATA station coordinates. A query is unavailable if fewer than three usable coordinates exist; the system does not substitute an invented point. Provider-returned coordinates and source metadata are persisted with regional records.

## Use in the product

- Station maps and air-quality summaries use SIATA observations after freshness and quality checks.
- The regional forecast panel labels Open-Meteo as a model forecast and only computes hourly accumulations when the complete requested sequence is present.
- NASA POWER is shown as regional analysis. GIBS tiles are visual context only.
- IDEAM is currently a delayed metadata catalog, not an operational nowcasting source.

The connected contracts and source-run states are exposed by `/api/sources`, `/api/sources/data`, and `/api/sources/gibs`. A configured credential alone is not evidence that a model call ran.
