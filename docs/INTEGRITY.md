# Checking visual tracks against position reports

Run this downstream of a single calibrated rectilinear detail camera with the normal wingspan estimator and no runway constraint. The visual pipeline must work without access to reports. The earlier [angular comparison](RECOGNITION.md#measurement-model) remains available for reproduction. The new comparison keeps distinct packet votes and can also evaluate a group without assigning blame to one aircraft.

```sh
python -m airwatch.integrity --frames observations.jsonl --reports reports.jsonl
python -m airwatch.run --source 0 --calibration camera.json | python -m airwatch.integrity --report-port 49108
```

Use one JSON object per line or loopback datagram. Feed a normalized receiver export. A raw radio message needs decoding upstream. The live reader buffers up to 250 ms of optical records at regular frame rates and counts rejected datagrams. The final flush uses packets already received. Restart both sides after a clock reset. Keep clocks synchronized independently of a suspected timing fault.

```json
{"id":"sim01","t":455.6,"lon":-81.06,"lat":29.18,"h":-17.2,"ground_speed_mps":41.2,"vertical_speed_mps":1.7}
```

Times increase per ID in the same seconds as optical exposures. Height is WGS84 ellipsoid metres. Do not pass pressure altitude as geometric height. Optional ground speed and climb are in m/s. Optional `model`, `heading_deg`, `pitch_deg`, and `roll_deg` require separate trusted metadata or simulator truth. Leave unavailable fields out. Ground track is different from aircraft heading. The [FAA ADS-B FAQ](https://www.faa.gov/air_traffic/technology/equipadsb/resources/faq) explains the altitude and velocity fields.

## Interpretation

- Use fast, synchronized reports for this experiment, nominally 5 Hz. The checker accepts the latest packet no more than 65 ms before an image. It never reads a future position. Four distinct matches within 0.35° and separated from alternatives on either side by more than 0.08° establish a historical link. Nearby recent reports remain competitors for 300 ms. Sparse or unsynchronized feeds can leave comparisons unavailable.
- A locked ID stays fixed. Three distinct packets exceeding 0.16° produce `angular_mismatch`. Beyond 0.35° the prior link has only historical support. Competing matches suppress individual alarms. After 0.75 s without a usable update, a continuing optical track can report a gap. Two seconds without updates or 650 ms without a visual observation retire the link. A new acquisition may be wrong if the initial interval was unreliable.
- `scene_check` examines the currently locked and observed subset. On coherent updates it finds the smallest possible worst bearing residual over every one-to-one assignment to fresh reports. Three successive violations produce `set_mismatch`. If the historical assignment fails but another assignment fits, the result is `identity_conflict`. The latter can arise from a visual ID switch, an incorrect starting association, or swapped reports. An unobserved aircraft cannot be verified. A perfectly coincident pair may be indistinguishable.
- Signed `report_right_m` and `report_up_m` are components of the report perpendicular to the visual ray at the reported position. These quantify a mismatch in the image plane. They cannot recover a displacement along the ray. Position, height, slant range, speed and attitude residuals use optical minus reported values. A 1.5 s optical fit with scatter rejection supplies conditional speed estimates. Three range differences larger than both 150 m and 12% of the visual estimate produce a conditional warning. Treat model, motion and range as diagnostics. Missing measurements never count as agreement.
- All thresholds are experimental. Neither a discrepancy nor a gap identifies its cause. The [FAA interference guide](https://www.faa.gov/about/office_org/headquarters_offices/avs/offices/afx/afs/afs400/afs410/GNSS/GPS_GNSS_Interference_Resource_Guide.pdf) describes overlapping symptoms. Receiver coverage, time alignment, camera calibration, data quality and tracking errors also require investigation. Do not use these results operationally.
