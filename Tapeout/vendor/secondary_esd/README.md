# Supplied SSCS 5V secondary ESD cell

Unmodified layout and supporting source files from the SSCS Chipathon repository. See SOURCE.json for the pinned upstream revision and GDS digest. Apache-2.0 license and upstream NOTICE included.

The source schematic describes a pad-side series ppolyf_u resistor and protected-side complementary 6V diodes. The layout's resistor generator metadata specifies W=40um, L=10um; its example schematic uses W=16um, L=4um. The candidate references actual layout dimensions and public-deck nominal resistance 87.5 ohm. The supplied resistor sits over N-well. The integration source connects bulk to VDD, verified by the FOSSi deck and by tracing the taps to VCC. The builder cuts M1 and M2 in the placed copies only. Historical standalone reports for the original vendor cell used an older substrate-only extraction.

The public physical checks do not establish ESD current capacity or RF performance.
