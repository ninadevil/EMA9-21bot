"""Kennzahlen der Test-Trades (in R)."""
from collections import defaultdict

BE_TOL = 0.05


def summarize(rs: list[float]) -> dict:
    n = len(rs)
    wins = [r for r in rs if r > BE_TOL]
    losses = [r for r in rs if r < -BE_TOL]
    cum = peak = max_dd = 0.0
    streak = max_streak = 0
    for r in rs:
        cum += r
        peak = max(peak, cum)
        max_dd = max(max_dd, peak - cum)
        if r < -BE_TOL:
            streak += 1
            max_streak = max(max_streak, streak)
        elif r > BE_TOL:
            streak = 0
    sum_w, sum_l = sum(wins), sum(losses)
    return {
        "n": n,
        "wins": len(wins),
        "losses": len(losses),
        "be": n - len(wins) - len(losses),
        "winrate": (len(wins) / n * 100) if n else None,
        "avg_win": (sum_w / len(wins)) if wins else None,
        "avg_loss": (sum_l / len(losses)) if losses else None,
        "pf": (sum_w / abs(sum_l)) if sum_l else None,
        "exp_r": (sum(rs) / n) if n else None,
        "total_r": sum(rs),
        "max_dd_r": max_dd,
        "recovery": (sum(rs) / max_dd) if max_dd else None,
        "max_streak": max_streak,
    }


def sample_note(n: int) -> str:
    if n < 30:
        return "⚠️ Weniger als 30 Trades – statistisch kaum belastbar."
    if n < 100:
        return "⚠️ Weniger als 100 Trades – nur eingeschränkt belastbar."
    return "Stichprobe ≥ 100 Trades."


def fmt(v, pat="{:.2f}", none="–"):
    return none if v is None else pat.format(v)


def render(title: str, s: dict) -> str:
    return (
        f"<b>{title}</b>\n"
        f"Trades: {s['n']}  (✅ {s['wins']} / ❌ {s['losses']} / ➖ {s['be']})\n"
        f"Trefferquote: {fmt(s['winrate'], '{:.1f} %')}\n"
        f"Ø Gewinn / Ø Verlust: {fmt(s['avg_win'])} R / {fmt(s['avg_loss'])} R\n"
        f"Profit Factor: {fmt(s['pf'])}\n"
        f"Expectancy: {fmt(s['exp_r'], '{:.3f}')} R\n"
        f"Summe: {fmt(s['total_r'])} R\n"
        f"Max. Drawdown: {fmt(s['max_dd_r'])} R  ·  Recovery: {fmt(s['recovery'])}\n"
        f"Max. Verlustserie: {s['max_streak']}\n"
        f"<i>{sample_note(s['n'])}</i>"
    )


def breakdown(rows, key: str) -> dict[str, dict]:
    groups: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        groups[str(r[key] or "–")].append(r["r_total"])
    return {k: summarize(v) for k, v in sorted(groups.items())}


def variant_key(r) -> str:
    """Eine Testvariante = Sweep-Zeitpunkt + Entry-Trigger + Ordertyp + Stop- und Exit-Modell
    (+ Instanz-Kennung, falls gesetzt). Verschiedene Varianten werden nie gemeinsam ausgewertet."""
    rr = r["rr"]
    tp = str(r["tp_model"] or "–") + (f" 1:{rr:g}" if rr else "")
    parts = [str(r["sweep_mode"] or "–"), str(r["entry_trigger"] or "–"),
             str(r["order_type"] or r["entry_type"] or "–"), "SL " + str(r["sl_model"] or "–")[:1], tp]
    inst = r["instance"] if "instance" in r.keys() else ""
    if inst:
        parts.append(f"Instanz {inst}")
    return " · ".join(parts)


def by_variant(rows) -> dict[str, list]:
    groups: dict[str, list] = defaultdict(list)
    for r in rows:
        groups[variant_key(r)].append(r)
    return dict(sorted(groups.items(), key=lambda kv: -len(kv[1])))
