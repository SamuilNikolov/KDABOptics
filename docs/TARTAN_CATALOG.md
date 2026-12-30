# Can the public KAGC recordings supply an independent weather test?

**The TartanAviation catalog lists 28 rain videos on seven dates. Eighteen are from one date. All five snow videos share a single date.** Counting videos alone overstates the number of weather occasions available to test the camera. The calculations below concern recording metadata at Allegheny County Airport (KAGC). No new detection, calibration or field accuracy results were obtained.

[Count and split table](metrics/tartan_catalog.csv) · [Calculation](../airwatch/tartan_catalog.py) · [Enumeration tests](../airwatch/test_tartan_catalog.py) · [Proposed local collection](ROOFTOP_VALIDATION.md)

## Independence of the measurements

Patrikar et al. describe a camera trigger based on an 8 km ADS-B geofence. They also describe using projected reports to screen detections before human review. They interpolated report positions to 24 Hz for comparison with video. Accordingly, the absence of a recording does not establish that no aircraft passed. An association validated with the supplied labels also shares information with the position report under test. [Original paper, Vision Data Acquisition and Post-Processing](https://pmc.ncbi.nlm.nih.gov/articles/PMC11926361/)

The authors describe a calibrated projection with a north-east-down frame and a pose estimated from correspondences. The reviewed public index did not establish the numeric camera model, independent landmark residuals, exposure clock error or a time interval for the state represented by each report. A subtitle timestamp is useful for alignment, but the nominal frame period alone cannot supply an exposure error budget. The paper describes one-second interpolation of the processed trajectory archive. Neither that time grid nor the 24 Hz positions establish observed packet cadence or loss. [Published methods and data records](https://pmc.ncbi.nlm.nih.gov/articles/PMC11926361/) [AirLab file descriptions](https://theairlab.org/tartanaviation/)

The [published catalog](https://github.com/castacks/TartanAviation/blob/077a04abac1e50953c45b72524edd79e3a21d9bd/croissant.json) names raw KAGC trajectory archives for 2021 and 2022. Eleven vision files have 2023 starts, including the default sample. Seven start after the date given for the end of KAGC trajectory collection in the paper. Neither observation rules out synchronized data inside the video archive. We require direct verification of individual report epochs before using those records for a timing or latency study.

## Recording opportunities

We grouped the [vision index](https://github.com/castacks/TartanAviation/blob/077a04abac1e50953c45b72524edd79e3a21d9bd/vision/weather_stats.csv) by the full start timestamp in the filename and separately by its calendar date. We retained the published time convention without converting it to UTC. The 550 names contain 505 distinct start times on 56 dates. At 45 starts there were two camera prefixes, with equal weather fields. A shared start suggests a common recording opportunity. It cannot prove the aircraft is the same. Different starts can still cover one flight.

| Catalog condition | Files | Distinct starts | Dates | Most files on one date |
|---|---:|---:|---:|---:|
| All | 550 | 505 | 56 | 49 |
| Rain | 28 | 23 | 7 | 18 |
| Snow | 5 | 4 | 1 | 5 |
| Mist | 2 | 2 | 2 | 1 |
| Visibility at most 5 statute miles | 7 | 6 | 2 | 5 |
| Lowest layer broken or overcast | 108 | 100 | 24 | 13 |

Conditions can overlap. Visibility and sky cover use catalog values. A weather flag cannot establish the fraction of a clip affected by rain, precipitation on the lens or the contrast of an aircraft against the sky.

## Consequences for evaluation

Consider three illustrative holdouts, sampled uniformly without replacement. Under each design, all other units are available for model development. For a randomly selected rain file conditional on its inclusion in evaluation, we calculated the probability that a different development file has the same start time or date. These overlap probabilities concern scheduling. They do not measure actual model bias.

| Held-out units | Shared start | Shared date | No rain in evaluation | At least two rain dates in evaluation |
|---|---:|---:|---:|---:|
| 110 of 550 files | 28.62% | 95.27% | 0.16% | 88.99% |
| 101 of 505 starts | 0% | 95.27% | 0.52% | 87.94% |
| 11 of 56 dates | 0% | 0% | 19.57% | 41.80% |

For example, ten rain files have a second file at the same start. The probability of a shared start for a held-out rain file is (10/28) × (440/549). Among all files the corresponding probability is 13.11%. Conversely, withholding eleven entire dates leaves a 58.20% probability of observing rain on fewer than two held-out dates. File counts and training overlap therefore answer different questions.

**Calculation.** Let N denote the number of units and k the number held out. With m units on a given date, conditional on one specified unit being held out, the probability of withholding the entire date is C(k−1,m−1)/C(N−1,m−1). Average the complement over the files in the weather group. For h units containing the condition and hᵢ of them on date i, the probability of no such unit in evaluation is C(N−h,k)/C(N,k). Exactly one date contributes with probability Σᵢ [C(N−h+hᵢ,k)−C(N−h,k)]/C(N,k). Here C is the binomial coefficient, taken as zero if the requested sample is too large.

The table stores probabilities as fractions of one. Blank overlap columns denote empty groups. The expected number of fully withheld dates containing the condition sums C(k,m)/C(N,m) over those dates. The [tests](../airwatch/test_tartan_catalog.py) compare the formulas with exhaustive assignments on a synthetic catalog containing multiple cameras, mixed-weather dates and absent strata. The study is exploratory and uses no fitted detector.

## Pilot decision

* Use the original MP4 and independent image-only labels. Withhold the annotated AVI, aircraft-type metadata, projected positions and supplied boxes until optical selection and the independent review have been saved. Preserve the native video timeline. Repeated or resampled frames cannot be counted as distinct exposures.
* Reserve entire acquisition dates and keep linked passages together across cameras and clip boundaries. Check aircraft overlap separately where identities can be verified. For a rain comparison, show individual date results and their denominators. A single snow date can support a case study. Between-date snow variability is unmeasured.
* Require independent geometry and a common time basis before attempting the [primary projection comparison](REPORT_PROJECTION.md). Log the original positions and delivery times before any interpolation. The planned rooftop series records throughout scheduled intervals and includes report outages.
* The authors' [public archive listing](https://github.com/castacks/TartanAviation/blob/077a04abac1e50953c45b72524edd79e3a21d9bd/ta_download.py) was unreachable from this machine on two bounded attempts. A request for only the directory of the [sample ZIP](https://github.com/castacks/TartanAviation/tree/077a04abac1e50953c45b72524edd79e3a21d9bd#vision) also timed out. The complete sample is listed at 2.0 GB, above the available storage margin for this run. No raw clip or embedded report file was downloaded. The annotated preview was excluded. Revisit transfer only with a bounded raw source and adequate storage.

## Reproduction and attribution

We used the dataset described by J. Patrikar et al., [Image, speech, and ADS-B trajectory datasets for terminal airspace operations](https://doi.org/10.1038/s41597-025-04775-6), Scientific Data 12, 468 (2025). The authors [license the data](https://github.com/castacks/TartanAviation/tree/077a04abac1e50953c45b72524edd79e3a21d9bd#license) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The counts and holdout calculations are our own transformations of the public metadata. No video or original data rows are redistributed.

Download the [CSV](https://raw.githubusercontent.com/castacks/TartanAviation/077a04abac1e50953c45b72524edd79e3a21d9bd/vision/weather_stats.csv) and [catalog](https://raw.githubusercontent.com/castacks/TartanAviation/077a04abac1e50953c45b72524edd79e3a21d9bd/croissant.json) to a local study directory, retaining their original bytes. The script checks both input hashes and the CSV checksum in the catalog. Use a fresh output file. No video download, network connection or external packages are required for the calculation.

```powershell
python -B -S -m airwatch.tartan_catalog Results/weather_stats.csv Results/croissant.json Results/splits.csv
python -B -S -m unittest airwatch.test_tartan_catalog
```
