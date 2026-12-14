"""Short French alert text, ready to paste into WhatsApp or SMS."""
from .transfer import SELL


def message(room_name, report, moves, events):
    lost = [s for s in report.statuses if s.state == "LOSS"]
    warn = [s for s in report.statuses if s.state == "WARN"]
    if not lost and not warn:
        return f"[{room_name}] Temperature normal. No action."
    lines = [f"ALERT {room_name}"]
    faults = [e for e in events if e.kind == "fault"]
    if faults:
        e = faults[-1]
        lines.append(f"Outage since {e.start:%H:%M}, peak {e.peak_c:.1f} C, {e.minutes} min.")
    for s in lost:
        lines.append(f"LOST: {s.product} {s.kg_at_risk:.0f} kg ({s.value_at_risk_fcfa} FCFA). Discard per HACCP.")
    for s in warn:
        eta = "" if s.minutes_to_loss is None else f" (loss in {s.minutes_to_loss} min)"
        lines.append(f"TO SAVE: {s.product} {s.kg_at_risk:.0f} kg{eta}.")
    for m in moves:
        where = "sell at once" if m.destination == SELL else f"move to {m.destination}"
        lines.append(f"- {m.product} {m.kg:.0f} kg: {where}")
    return "\n".join(lines)
