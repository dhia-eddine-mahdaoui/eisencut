"""Named looks. Every value can be overridden per edit or per clip."""
BASE = dict(ex=0, con=.18, piv=.42, sat=1.0, temp=0, tint=0, lift=0, crisp=.26, hue=0, shA="#000000", hiA="#000000", split=0,
            d0="#000000", d1="#808080", d2="#ffffff", duo=0,
            bloom=.35, halation=.18, halC="#ff5028", grain=.35, vignette=.35, ca=.10, dust=0, embers=0, leak=0, flare=0, partC="#ffffff", bars=0, curve=None)
LOOKS = {
    "clean": dict(con=.10, bloom=.18, halation=.05, grain=.12, vignette=.15, ca=.05),
    "cinema": dict(con=.24, sat=.95, shA="#001a24", hiA="#1c0f00", split=.9, bloom=.4, vignette=.42, dust=.25),
    "crimson": dict(con=.42, sat=.7, d0="#070002", d1="#a3101a", d2="#ffd9d2", duo=.62, bloom=.6, halation=.5, halC="#ff1020", vignette=.55, dust=.5, partC="#ff8a80"),
    "midnight": dict(con=.34, sat=.72, temp=-.45, d0="#01050d", d1="#1d5f94", d2="#e8f7ff", duo=.42, bloom=.55, halation=.2, halC="#3a8cff", vignette=.55, dust=.4, partC="#a9d8ff"),
    "ember": dict(con=.40, sat=1.12, temp=.45, shA="#1a0300", hiA="#241000", split=.9, bloom=.62, halation=.5, halC="#ff4a10", vignette=.5, embers=.6),
    "noir": dict(con=.62, sat=0, crisp=.6, bloom=.4, halation=.12, halC="#ffffff", grain=.75, vignette=.65, ca=.05, dust=.35),
    "gilded": dict(con=.34, sat=.75, temp=.35, d0="#0a0502", d1="#8a5a22", d2="#fff1cf", duo=.38, bloom=.5, halation=.35, halC="#ffae40", vignette=.5, dust=.6, partC="#ffd890"),
    "dream": dict(con=-.02, sat=.92, lift=.05, temp=.12, bloom=.95, halation=.35, halC="#ffb0c0", grain=.3, vignette=.2, crisp=.1, leak=.35, dust=.35),
    "frost": dict(con=.34, sat=.55, temp=-.3, shA="#00141c", hiA="#041018", split=1, bloom=.45, halation=.1, halC="#80c8ff", vignette=.4, dust=.5),
    "neon": dict(con=.42, sat=1.35, shA="#12002a", hiA="#001820", split=1, bloom=.8, halation=.45, halC="#ff2ad0", vignette=.45, ca=.6),
    "faded": dict(con=.06, sat=.72, lift=.09, temp=.12, bloom=.3, halation=.3, grain=.7, vignette=.3, leak=.25),
}


def look(*parts) -> dict:
    out = dict(BASE)
    for p in parts:
        if not p:
            continue
        if isinstance(p, str):
            p = {"preset": p}
        p = dict(p); n = p.pop("preset", None)
        if n:
            if n not in LOOKS:
                raise ValueError(f"unknown look '{n}'. Use one of {', '.join(LOOKS)}")
            out = dict(BASE); out.update(LOOKS[n])                 # a preset is a whole look, never a mix with the one before
        bad = [k for k in p if k not in BASE]
        if bad:
            raise ValueError(f"unknown look setting {bad}. Settings: {', '.join(BASE)}")
        out.update(p)
    return out
