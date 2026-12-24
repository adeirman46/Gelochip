# Supplied SSCS 5V secondary ESD cell

Unmodified layout and supporting source files from the SSCS Chipathon repository. See SOURCE.json for the pinned upstream revision and GDS digest. Apache-2.0 license and upstream NOTICE included.

The source schematic describes a pad-side series ppolyf_u resistor and protected-side complementary 6V diodes. The layout's resistor generator metadata specifies W=40um, L=10um; its example schematic uses W=16um, L=4um. The candidate references actual layout dimensions and public-deck nominal resistance 87.5 ohm. The example resistor symbol uses VDD for bulk, while the physical ppolyf_u primitive is over P-substrate (VSS under the public PV rules); the candidate reference uses VSS. The four-terminal reference is independently tested by DRC/LVS; its logs and extracted evidence are in the review package, not used as schematic inputs.

Physical DRC/LVS success is not RF characterization or system-level ESD qualification. Supply choice, loading, startup and normal output clamp currents require electrical closure.
