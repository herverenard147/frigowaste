"""One self-contained HTML file: temperature chart, budget bars, actions. No external resource."""
from html import escape

from .transfer import SELL

COLORS = {"OK": "#2e7d32", "WARN": "#e65100", "LOSS": "#b71c1c"}


def _chart(readings, limits, w=720, h=240, pad=36):
    t0, t1 = readings[0][0], readings[-1][0]
    span = max((t1 - t0).total_seconds(), 1)
    temps = [c for _, c in readings] + list(limits.values())
    lo, hi = min(temps) - 1, max(temps) + 1
    x = lambda t: pad + (t - t0).total_seconds() / span * (w - 2 * pad)
    y = lambda c: h - pad - (c - lo) / (hi - lo) * (h - 2 * pad)
    pts = " ".join(f"{x(t):.1f},{y(c):.1f}" for t, c in readings)
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Temperature over time" width="100%">',
           f'<rect width="{w}" height="{h}" fill="#fafafa"/>',
           f'<polyline points="{pts}" fill="none" stroke="#1565c0" stroke-width="2"/>']
    by_limit = {}
    for name, c in limits.items():
        by_limit.setdefault(c, []).append(name)
    for c, names in sorted(by_limit.items()):
        name = ", ".join(names)
        out.append(f'<line x1="{pad}" x2="{w - pad}" y1="{y(c):.1f}" y2="{y(c):.1f}" '
                   f'stroke="#9e9e9e" stroke-dasharray="4 3"/>'
                   f'<text x="{w - pad}" y="{y(c) - 3:.1f}" font-size="10" text-anchor="end" fill="#555">'
                   f'{escape(name)} {c:g} C</text>')
    out.append(f'<text x="{pad}" y="{h - 8}" font-size="10" fill="#555">{t0:%d/%m %H:%M}</text>'
               f'<text x="{w - pad}" y="{h - 8}" font-size="10" text-anchor="end" fill="#555">{t1:%d/%m %H:%M}</text>')
    out.append("</svg>")
    return "".join(out)


def render(room_name, readings, products, report, moves, events, alert_text):
    limits = {p.name: p.safe_max_c for p in products}
    rows = []
    for s in report.statuses:
        pct = min(s.used / s.budget * 100, 100)
        eta = "-" if s.minutes_to_loss is None else f"{s.minutes_to_loss} min"
        rows.append(
            f'<tr><td>{escape(s.product)}</td>'
            f'<td><span style="color:{COLORS[s.state]};font-weight:700">{s.state}</span></td>'
            f'<td><div style="background:#e0e0e0;width:160px;height:10px">'
            f'<div style="background:{COLORS[s.state]};width:{pct:.0f}%;height:10px"></div></div>'
            f'{s.used}/{s.budget} deg.h</td><td>{s.kg_at_risk:.0f}</td>'
            f'<td>{s.value_at_risk_fcfa}</td><td>{eta}</td></tr>')
    ev = "".join(f"<li>{e.start:%d/%m %H:%M}: {e.kind}, {e.minutes} min, pic {e.peak_c:.1f} C</li>" for e in events) \
        or "<li>Aucun depassement</li>"
    mv = "".join(f"<li>{escape(m.product)} {m.kg:.0f} kg &rarr; "
                 f"{'vendre tout de suite' if m.destination == SELL else escape(m.destination)}</li>"
                 for m in moves) or "<li>Rien a deplacer</li>"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>FrigoWaste - {escape(room_name)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:780px;margin:1rem auto;padding:0 1rem;color:#212121}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:6px 8px;border-bottom:1px solid #ddd;text-align:left}}
pre{{background:#f5f5f5;padding:10px;white-space:pre-wrap}}</style></head><body>
<h1>FrigoWaste - {escape(room_name)}</h1>{_chart(readings, limits)}
<h2>Produits</h2><table><tr><th>Produit</th><th>Etat</th><th>Budget</th><th>kg</th><th>FCFA</th><th>Perte dans</th></tr>{''.join(rows)}</table>
<h2>Evenements</h2><ul>{ev}</ul><h2>Plan de transfert</h2><ul>{mv}</ul>
<h2>Message d'alerte</h2><pre>{escape(alert_text)}</pre>
<p><small>Seuils et prix fictifs a remplacer par le plan HACCP. Donnees simulees si le fichier vient de frigowaste.simulate.</small></p>
</body></html>"""
