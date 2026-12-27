# D05 schematic startup at 27 °C

Run from the repository root using ngspice 47 and the [maintained GF180 primitive models](https://github.com/efabless/globalfoundries-pdk-libs-gf180mcu_fd_pr/tree/aacc04cc30ed119baaa616dff266cca7006dc3d6/models/ngspice) at the linked commit. Use a separate scratch output folder.

```text
python scripts/run_d05_startup.py --models <checkout>/models/ngspice --ngspice <path-to-ngspice-executable> --source Tapeout/review/fab-v8-10/D05_Gelochip_source.spice --out outputs/d05-startup
```

The native level-3 model stopped near 0.8525 µs with the VOUT clamp junction near the 0.25 V sidewall transition. The original failed runs and `status.json` document that path. The new runner works around the failure in the simulation deck only. The submitted GDS and LVS source are unchanged.

At TT and 27 °C the runner moves series resistance outside each diode using RS / area and the temperature correction from 25 °C. The original diode retains its current model, perimeter leakage and area capacitance. A parallel junction represents perimeter charge with CJO = CJP × 160 µm, VJ = PHP, M = MJSW and FC = 0.5. Its saturation current is 1e-30 A. This approximation introduces a second numerical gmin path. The temporary library disables the corresponding internal RS and CJP to avoid double counting. Do not extrapolate the transformation to other model revisions, dimensions, corners or temperatures.

The runner checks the native 30 MHz early averages through 0.8 µs against the split model within 2 mV and checks the 30 MHz high-drive averages at half timestep within 5 mV. These are numerical regression tolerances. Neither check establishes full model equivalence after the transition.

See [the results](startup.json) and the matching rf*.log files. Each full run starts at zero drive phase and uses 25 Ω per source, 0.31623 V peak per side times the stated gain, and a 30 kΩ load. The 3.55× gain is assumed. Unity drive produces only millivolts. A real matching network, primary pads, extracted parasitics, clamp current, PVT variation and commercial chip-level checks remain outside this test.
