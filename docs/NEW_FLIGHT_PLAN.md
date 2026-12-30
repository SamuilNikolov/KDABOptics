# A separate trajectory for the camera experiment

The [archive screen](TRAJECTORY_SPLIT.md) found repeated circuit motion in the available evaluation recordings. This work separates an engineering pilot from a later evaluation on new simulated flights. Pilot measurements and images are excluded from all claims about unseen trajectories. No qualifying field flight is implied.

## Pilot scope

Test a single 16-second airborne pass from the fixed simulated rooftop camera. Use a constant-speed turn and a constant climb rate in local east, north and up coordinates. If the heading changes at angular rate $\omega$ and the horizontal speed is $v$, the displacement from midpoint time to time $t$ follows the chord of the turn, with length $vt\,\mathrm{sinc}(\omega t/2)$ and heading halfway through that arc. Here $\mathrm{sinc}(x)=\sin(x)/x$. Pitch includes an assumed 3° incidence correction and bank follows $\arctan(v\omega/g)$. These are kinematic scene inputs. The experiment does not validate flight dynamics or claim a flyable arrival procedure.

* Use only local scenery, a 1,280 × 720 rectilinear camera, fixed aim for the whole clip and 30 simulation samples per second. Center the intended motion before rendering from its angular extrema. Verify the camera pose and delivered projection independently on the recorded frames.
* For every requested instant, hold the simulation at that epoch, replace the target's default pose and command articulation inside the local player. Require two acknowledged stream frames before retaining one. A seek clears the previous override. Record the actual actor position and attitude, the applied timestamps, and all serial numbers separately from image data. Validate that the actor is rendered at the commanded location. Fan phase can depend on wall time. This acquisition experiment does not measure real-time delivery.
* Save only camera calibration, a frame index and imagery in the detector directory. The receiver simulation and the pose log are absent from this directory. The pilot may reveal failures in acquisition or tracking. A missing optical lock remains a measurement.
* Keep records of a failed or incomplete attempt separately. Ignore incomplete directories when counting acquired trajectories. Never replace the original default motion assets, change the interactive editor or use a live flight-data service.

## Required before evaluation inference

Freeze the new motion parameters and their pilot exclusions, weather recipes, camera poses and acceptance rules. Verify no reuse of complete paths from the detector development circuits. Check angular coverage, projected scale, course relative to the line of sight, other traffic and trajectory separation. Different camera views and skies of the same path count as one flight. If a geometric sensitivity analysis is all that is possible, label those results separately.

Pin the inference models, the optical-only two-second association rule, report source, timing assumptions, shifts, thresholds, missingness logic and output checks. Declare the primary comparisons before measuring them. Include unshifted controls and use common simulated random draws for all shifted counterparts. Preserve signed direction, loss of image support, packet timing and seed membership. A controlled comparison of viewpoints requires the same motion and report realizations for each view. Classify simulated alternate camera positions as virtual observation points.
