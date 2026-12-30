"""Strict shuttle source checks: SI dimensions and ordered MIM terminals.

The shuttle CDL capacitor order is TOP, BOTTOM. The public KLayout deck uses
P1=BOTTOM, P2=TOP and a symmetric capacitor, so LVS alone cannot verify order.
"""
from collections import Counter
import re

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
DIMENSION = re.compile(r"\b([lw])\s*=\s*(\S+)", re.I)


def length_m(value):
    match = re.fullmatch(f"({NUMBER})([unp])", value, re.I)
    if not match:
        raise ValueError(f"Explicit SI suffix required for dimension: {value}")
    return float(match[1]) * {"u": 1e-6, "n": 1e-9, "p": 1e-12}[match[2].lower()]


def check_dimensions(source):
    records = []
    for number, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("*"):
            continue
        for name, value in DIMENSION.findall(line):
            meters = length_m(value)
            if not 1e-9 <= meters <= 1e-3:
                raise ValueError(f"Implausible dimension on line {number}: {name}={value}")
            records.append(dict(line=number, parameter=name.lower(), value=value, meters=meters))
    if not records:
        raise ValueError("No explicit device dimensions found")
    return records


def repair_source(source):
    """Idempotently fix the known pre-correction source, including defaults/calls."""
    def dimension(match):
        name, value = match.groups()
        return f"{name}={value}u" if re.fullmatch(NUMBER, value) else match[0]
    source = DIMENSION.sub(dimension, source)
    old = "* EV2 MIM-B devices. Bottom node first, FuseTop node second."
    if old in source:
        source = source.replace(old, "* EV2 MIM-B devices. FuseTop (upper/Metal5) node first, Metal4 bottom node second.")
        lines = []
        for line in source.splitlines():
            fields = line.split()
            if fields and fields[0].upper().startswith("C"):
                assert fields[3] == "$[mim_2p0fF]", line
                fields[1], fields[2] = fields[2], fields[1]
                line = " ".join(fields)
            lines.append(line.rstrip())
        source = "\n".join(lines) + "\n"
    source = "\n".join(line.rstrip() for line in source.splitlines()) + "\n"
    check_dimensions(source)
    return source


def capacitor_records(source):
    result = []
    for line in source.splitlines():
        fields = line.split()
        if fields and fields[0].upper().startswith("C"):
            if fields[3] != "$[mim_2p0fF]":
                raise ValueError(f"Unexpected capacitor model: {line}")
            params = dict(f.lower().split("=", 1) for f in fields[4:])
            length, width = (round(length_m(params[k]) * 1e6, 6) for k in ("l", "w"))
            result.append(dict(name=fields[0], top=fields[1], bottom=fields[2], length_um=length, width_um=width))
    return result


def check_capacitors(source, gds, net_aliases=None, probes=()):
    """Compare every actual FuseTop/Metal4 tile to source, without swapping pins."""
    import klayout.db as kdb
    from prepare_d05_ev2 import labelled_clusters
    if net_aliases is None:
        # Capacitors are declared inside RFEH_CORE. Resolve that independent
        # schematic instance into layout-global nets, including the protected
        # side of an inserted pad resistor. Never equate pad and core nets.
        definition = re.search(r'^\.subckt RFEH_CORE (.+)$', source, re.M)
        instance = re.search(r'^X0 (.+) RFEH_CORE$', source, re.M)
        net_aliases = {}
        if definition and instance:
            pins, nodes = definition[1].split(), instance[1].split()
            if len(pins) != len(nodes) or len(set(nodes)) != len(nodes):
                raise ValueError('Ambiguous RFEH_CORE source mapping')
            net_aliases = dict(zip(nodes, pins))
    clusters, (layout, top, l2n, layers) = labelled_clusters(gds, probes)
    names = {}
    for name, ids in clusters.items():
        if len(ids) != 1:
            raise ValueError(f"Split net {name}")
        names.setdefault(next(iter(ids)), set()).add(name)
    plates = kdb.Region(top.shapes(layout.layer(75, 0))).merged()
    observed = []
    for plate in plates.each():
        box = plate.bbox()
        point = kdb.DPoint(box.center().x * layout.dbu, box.center().y * layout.dbu)
        nets = []
        for layer in ("fusetop", "met4"):
            net = l2n.probe_net(layers[layer], point)
            if net is None or len(names.get(net.cluster_id, set())) != 1:
                raise ValueError(f"Missing/ambiguous {layer} terminal at {point}")
            name = next(iter(names[net.cluster_id]))
            nets.append((net_aliases or {}).get(name, name))
        observed.append((nets[0], nets[1], round(box.height()*layout.dbu, 6), round(box.width()*layout.dbu, 6)))
    expected = [(r["top"], r["bottom"], r["length_um"], r["width_um"]) for r in capacitor_records(source)]
    if len(expected) != 34 or Counter(expected) != Counter(observed):
        raise ValueError(f"Ordered capacitor mismatch. Source-only: {Counter(expected)-Counter(observed)}. Layout-only: {Counter(observed)-Counter(expected)}")
    return dict(tiles=len(observed), ordered_top_bottom_match=True,
                banks=[dict(top=t, bottom=b, length_um=l, width_um=w, tiles=count)
                       for (t, b, l, w), count in sorted(Counter(observed).items())])
