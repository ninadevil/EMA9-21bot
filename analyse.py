#!/usr/bin/env python3
"""CMC Crossback – statistische Auswertung exportierter Trades.

Eingaben (beliebig viele Dateien, je Datei = ein Parametersatz/Variante):
  • Bot-Export:          /export im Telegram-Bot  (CSV, Trennzeichen ;)
  • TradingView-Export:  Strategietester → "Liste der Trades" → Export (CSV/XLSX)
                         R wird aus dem Kommentar-Feld "rk=" (Risiko je Setup) berechnet.

Beispiele:
  python analyse.py trades.csv
  python analyse.py nq_rr2.csv nq_rr3.csv nq_rr4.csv --labels RR2 RR3 RR4 --cost 0.05
  python analyse.py export.csv --split 60 20 20 --folds 6 --mc 10000 --out out/

Ausgabe: out/report.md (+ CSV-Tabellen, equity.png falls matplotlib vorhanden)
"""
import argparse
import os
import re
import sys

import numpy as np
import pandas as pd

BE_TOL = 0.05
WEEKDAYS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
TZ = "Europe/Berlin"


# ════════════════════════════════════════════════════════════════════════════
#  Einlesen
# ════════════════════════════════════════════════════════════════════════════
def _read_any(path: str) -> pd.DataFrame:
    if path.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    for sep in (";", ","):
        df = pd.read_csv(path, sep=sep, encoding="utf-8-sig")
        if df.shape[1] > 3:
            return df
    return df


def _col(df: pd.DataFrame, *keys: str):
    for c in df.columns:
        lc = str(c).lower()
        if any(k in lc for k in keys):
            return c
    return None


def _parse_meta(s: str) -> dict:
    out = {}
    for part in str(s).split("|"):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _num(series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def adx_bucket(v) -> str:
    if pd.isna(v):
        return "unbekannt"
    return "ADX < 20" if v < 20 else "ADX 20–30" if v <= 30 else "ADX > 30"


def spread_bucket(v) -> str:
    if pd.isna(v):
        return "unbekannt"
    return "< 0,5 ATR" if v < 0.5 else "0,5–1 ATR" if v <= 1 else "> 1 ATR"


def load_bot_export(df: pd.DataFrame) -> pd.DataFrame:
    df = df[df["status"] == "closed"].copy()
    ts = df["signal_ts"].fillna(df["received_at"])
    col = lambda name: df[name] if name in df.columns else pd.Series("–", index=df.index)
    rr = _num(col("rr"))
    tp = col("tp_model").astype(str) + rr.map(lambda x: f" 1:{x:g}" if pd.notna(x) else "")
    inst = col("instance").fillna("").astype(str).replace("–", "")
    out = pd.DataFrame({
        "time": pd.to_datetime(ts, unit="ms", utc=True).dt.tz_convert(TZ),
        "exit_time": pd.to_datetime(df["closed_at"], unit="ms", utc=True).dt.tz_convert(TZ),
        "R": df["r_total"].astype(float),
        "asset": df["ticker"].astype(str),
        "timeframe": df["timeframe"].astype(str),
        "side": df["side"].astype(str),
        "session": col("session"),
        "phase": col("phase"),
        "vol_regime": col("vol_regime").fillna("unbekannt"),
        "adx": _num(col("adx")),
        "spread": _num(col("ema_spread")),
        "entry": col("entry_trigger"),
        "sweep": col("sweep_mode"),
        "order": col("order_type").fillna(col("entry_type")),
        "sl": col("sl_model"),
        "tp": tp,
        "instance": inst,
    })
    return out


def load_tv_export(df: pd.DataFrame, asset: str, tf: str) -> pd.DataFrame:
    c_no = _col(df, "trade #", "trade-nr", "trade nr", "trade")
    c_type = _col(df, "type", "typ")
    c_sig = _col(df, "signal")
    c_time = _col(df, "date", "datum", "zeit")
    c_pnl = _col(df, "net p&l", "profit", "gewinn", "p&l")
    if None in (c_no, c_type, c_sig, c_time, c_pnl):
        raise ValueError(f"TradingView-Spalten nicht erkannt: {list(df.columns)}")
    rows = []
    for no, g in df.groupby(c_no):
        ent = g[g[c_type].astype(str).str.lower().str.contains("entry|einstieg")]
        exi = g[g[c_type].astype(str).str.lower().str.contains("exit|ausstieg")]
        if ent.empty or exi.empty:
            continue
        meta = _parse_meta(ent.iloc[0][c_sig])
        if "rk" not in meta:
            continue
        pnl = pd.to_numeric(str(exi.iloc[0][c_pnl]).replace(",", "").replace("\u2212", "-"), errors="coerce")
        rows.append({"id": meta.get("id", str(no)), "meta": meta,
                     "time": pd.to_datetime(ent.iloc[0][c_time]), "exit_time": pd.to_datetime(exi.iloc[0][c_time]),
                     "pnl": pnl, "rk": float(meta["rk"])})
    if not rows:
        raise ValueError("Keine Trades mit rk=-Kommentar gefunden (Pine-Version ≥ 1.0.0 verwenden).")
    t = pd.DataFrame(rows)
    # Teilausstiege eines Setups zusammenfassen
    agg = t.groupby("id").agg(time=("time", "min"), exit_time=("exit_time", "max"), pnl=("pnl", "sum"),
                              rk=("rk", "first"), meta=("meta", "first")).reset_index()
    m = agg["meta"]
    tz = lambda s: s.dt.tz_localize(TZ) if s.dt.tz is None else s.dt.tz_convert(TZ)
    return pd.DataFrame({
        "time": tz(agg["time"]), "exit_time": tz(agg["exit_time"]),
        "R": agg["pnl"] / agg["rk"],
        "asset": asset, "timeframe": tf,
        "side": m.map(lambda x: "long" if x.get("d") == "L" else "short"),
        "session": m.map(lambda x: x.get("ses", "–")), "phase": m.map(lambda x: x.get("ph", "–")),
        "vol_regime": m.map(lambda x: x.get("vr", "unbekannt")),
        "adx": pd.to_numeric(m.map(lambda x: x.get("adx")), errors="coerce"),
        "spread": pd.to_numeric(m.map(lambda x: x.get("sp")), errors="coerce"),
        "entry": m.map(lambda x: x.get("tr", "–")), "sweep": m.map(lambda x: x.get("sw", "–")),
        "order": m.map(lambda x: x.get("ot", "–")), "sl": m.map(lambda x: x.get("sl", "–")),
        "tp": m.map(lambda x: x.get("tp", "–") + (" 1:" + x["rr"] if x.get("tp") == "Fixes CRV" and "rr" in x else "")),
        "instance": m.map(lambda x: x.get("var", "").split("-", 1)[1] if "-" in x.get("var", "") else ""),
    })


def variant_label(row) -> str:
    """Gleiche Definition wie im Bot: Sweep · Trigger · Ordertyp · SL · Exit (+ Instanz)."""
    parts = [str(row["sweep"]), str(row["entry"]), str(row["order"]), "SL " + str(row["sl"])[:1], str(row["tp"])]
    if row.get("instance"):
        parts.append(f"Instanz {row['instance']}")
    return " · ".join(parts)


def load(path: str, asset: str | None, tf: str | None) -> pd.DataFrame:
    df = _read_any(path)
    if "r_total" in df.columns:
        out = load_bot_export(df)
    else:
        base = os.path.basename(path)
        m = re.match(r"([A-Za-z0-9!]+)[_\- ]+(\d+[mhHD]?|[DW])", base)
        out = load_tv_export(df, asset or (m.group(1) if m else base), tf or (m.group(2) if m else "?"))
    out["variant"] = out.apply(variant_label, axis=1) if len(out) else []
    out["adx_bucket"] = out["adx"].map(adx_bucket)
    out["spread_bucket"] = out["spread"].map(spread_bucket)
    return out.sort_values("time").reset_index(drop=True)


def split_variants(label: str, df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Varianten werden nie gemeinsam ausgewertet: je Variante ein eigener Datensatz."""
    groups = {v: g.reset_index(drop=True) for v, g in df.groupby("variant", sort=False)}
    if len(groups) == 1:
        return {label: next(iter(groups.values()))}
    return {f"{label} | {v}": g for v, g in groups.items()}


# ════════════════════════════════════════════════════════════════════════════
#  Kennzahlen
# ════════════════════════════════════════════════════════════════════════════
def max_dd(r: np.ndarray) -> float:
    if len(r) == 0:
        return 0.0
    eq = np.cumsum(r)
    return float(np.max(np.maximum.accumulate(np.maximum(eq, 0)) - eq))


def max_streak(r: np.ndarray) -> int:
    best = cur = 0
    for x in r:
        if x < -BE_TOL:
            cur += 1
            best = max(best, cur)
        elif x > BE_TOL:
            cur = 0
    return best


def metrics(r) -> dict:
    r = np.asarray(r, dtype=float)
    n = len(r)
    w, l = r[r > BE_TOL], r[r < -BE_TOL]
    dd = max_dd(r)
    return {
        "Trades": n, "Gewinner": len(w), "Verlierer": len(l), "BE": n - len(w) - len(l),
        "Trefferquote %": round(len(w) / n * 100, 1) if n else np.nan,
        "Ø Gewinn R": round(w.mean(), 2) if len(w) else np.nan,
        "Ø Verlust R": round(l.mean(), 2) if len(l) else np.nan,
        "Profit Factor": round(w.sum() / abs(l.sum()), 2) if len(l) and l.sum() else np.nan,
        "Expectancy R": round(r.mean(), 3) if n else np.nan,
        "Summe R": round(r.sum(), 2),
        "Max DD R": round(dd, 2),
        "Recovery": round(r.sum() / dd, 2) if dd else np.nan,
        "Max Verlustserie": max_streak(r),
        "Belastbarkeit": "kaum (<30)" if n < 30 else "eingeschränkt (<100)" if n < 100 else "ok",
    }


def table(df: pd.DataFrame, key: str) -> pd.DataFrame:
    return pd.DataFrame({k: metrics(g["R"]) for k, g in df.groupby(key)}).T


def md(df: pd.DataFrame) -> str:
    return df.to_markdown() if hasattr(df, "to_markdown") else df.to_string()


# ════════════════════════════════════════════════════════════════════════════
#  Validierung
# ════════════════════════════════════════════════════════════════════════════
def chrono_split(df, pct):
    n = len(df)
    a = int(n * pct[0] / 100)
    b = int(n * (pct[0] + pct[1]) / 100)
    return {"Entwicklung": df.iloc[:a], "Validierung": df.iloc[a:b], "Out-of-Sample": df.iloc[b:]}


def monte_carlo(r: np.ndarray, n_sims: int, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    res = {"Bootstrap (mit Zurücklegen)": [], "Permutation (Reihenfolge)": []}
    for _ in range(n_sims):
        b = rng.choice(r, size=len(r), replace=True)
        p = rng.permutation(r)
        res["Bootstrap (mit Zurücklegen)"].append((b.sum(), max_dd(b), max_streak(b)))
        res["Permutation (Reihenfolge)"].append((p.sum(), max_dd(p), max_streak(p)))
    rows = {}
    for name, vals in res.items():
        a = np.array(vals)
        rows[name] = {
            "Summe R P5": round(np.percentile(a[:, 0], 5), 2), "Summe R P50": round(np.percentile(a[:, 0], 50), 2),
            "Summe R P95": round(np.percentile(a[:, 0], 95), 2), "P(Summe<0) %": round((a[:, 0] < 0).mean() * 100, 1),
            "Max DD R P50": round(np.percentile(a[:, 1], 50), 2), "Max DD R P95": round(np.percentile(a[:, 1], 95), 2),
            "Verlustserie P95": int(np.percentile(a[:, 2], 95)),
        }
    return pd.DataFrame(rows).T


def walk_forward(sets: dict[str, pd.DataFrame], folds: int) -> tuple[pd.DataFrame, str]:
    """Rollierend: in Fold i wird der Parametersatz mit der besten Expectancy der
    Vorperiode gewählt und auf Fold i angewendet (echte Out-of-Sample-Auswahl)."""
    allt = pd.concat([d["time"] for d in sets.values()])
    edges = pd.date_range(allt.min(), allt.max(), periods=folds + 1)
    rows, oos = [], []
    for i in range(1, folds):
        is_lo, is_hi, oo_hi = edges[i - 1], edges[i], edges[i + 1]
        best, best_e = None, -np.inf
        for name, d in sets.items():
            seg = d[(d["time"] >= is_lo) & (d["time"] < is_hi)]["R"]
            if len(seg) >= 5 and seg.mean() > best_e:
                best, best_e = name, seg.mean()
        if best is None:
            continue
        d = sets[best]
        o = d[(d["time"] >= is_hi) & (d["time"] <= oo_hi)]["R"]
        oos.extend(o.tolist())
        rows.append({"Fold": i, "IS bis": is_hi.date(), "OOS bis": oo_hi.date(), "gewählt": best,
                     "IS Expectancy": round(best_e, 3), "OOS Trades": len(o),
                     "OOS Expectancy": round(o.mean(), 3) if len(o) else np.nan})
    t = pd.DataFrame(rows)
    note = ""
    if len(t) and t["IS Expectancy"].mean():
        eff = np.nanmean(t["OOS Expectancy"]) / t["IS Expectancy"].mean()
        note = (f"Walk-forward-Effizienz (Ø OOS / Ø IS Expectancy): **{eff:.2f}** · "
                f"verkettete OOS-Trades: {len(oos)}, Expectancy {np.mean(oos) if oos else float('nan'):.3f} R")
    return t, note


# ════════════════════════════════════════════════════════════════════════════
#  Bericht
# ════════════════════════════════════════════════════════════════════════════
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--labels", nargs="*")
    ap.add_argument("--asset")
    ap.add_argument("--tf")
    ap.add_argument("--split", nargs=3, type=float, default=[60, 20, 20])
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--mc", type=int, default=5000)
    ap.add_argument("--cost", nargs="*", type=float, default=[0.0, 0.05, 0.10, 0.20],
                    help="zusätzliche Kosten je Trade in R für den Robustheitstest")
    ap.add_argument("--out", default="out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    labels = a.labels or [os.path.splitext(os.path.basename(f))[0] for f in a.files]
    sets = {}
    for lab, f in zip(labels, a.files):
        sets.update(split_variants(lab, load(f, a.asset, a.tf)))
    rep = ["# CMC EMA 9/21 Crossback – Auswertung", "",
           "> Ergebnisse beruhen ausschließlich auf den eingelesenen Dateien. Gruppen unter 30 Trades sind "
           "statistisch kaum, unter 100 nur eingeschränkt belastbar. Jede Testvariante wird getrennt "
           "ausgewertet; Kennzahlen verschiedener Varianten werden nie zusammengefasst.", ""]

    if len(sets) > 1:
        comp = pd.DataFrame({k: metrics(d["R"]) for k, d in sets.items()}).T
        comp.index.name = "Variante / Datei"
        comp.to_csv(f"{a.out}/parametervergleich.csv", sep=";")
        exp = comp["Expectancy R"].astype(float)
        rep += ["## Varianten- und Parametervergleich (jede Zeile getrennt berechnet)", "", md(comp), "",
                f"Spannweite Expectancy: {exp.min():.3f} … {exp.max():.3f} R, Std.-Abw. {exp.std():.3f} R. "
                "Robust ist ein Bereich, in dem benachbarte Parameter ähnlich abschneiden – nicht der einzelne Bestwert.", ""]
        wf, note = walk_forward(sets, a.folds)
        if len(wf):
            wf.to_csv(f"{a.out}/walk_forward.csv", sep=";", index=False)
            rep += ["## Walk-forward (Auswahl in Vorperiode, Test in Folgeperiode)", "", md(wf.set_index("Fold")), "", note, ""]

    for lab, df in sets.items():
        r = df["R"].to_numpy()
        df["Wochentag"] = df["time"].dt.weekday.map(lambda i: WEEKDAYS[i])
        df["Stunde"] = df["time"].dt.hour
        fname = re.sub(r"[^A-Za-z0-9_.-]+", "_", lab)[:80]
        rep += [f"## {lab}", "", f"Variante: {df['variant'].iloc[0]}", "",
                f"Zeitraum: {df['time'].min():%d.%m.%Y} – {df['time'].max():%d.%m.%Y}", "",
                "### Gesamt", "", md(pd.DataFrame({"Gesamt": metrics(r)}).T), ""]
        dur = (df["exit_time"] - df["time"]).dt.total_seconds() / 3600
        rep += [f"Ø Haltedauer: {dur.mean():.1f} h", ""]
        for key, title in (("asset", "Asset"), ("timeframe", "Timeframe"), ("side", "Long/Short"), ("Wochentag", "Wochentag"),
                           ("Stunde", "Handelsstunde (Berlin)"), ("session", "Session"),
                           ("vol_regime", "Marktregime: Volatilität (ATR zu SMA100 der ATR)"),
                           ("adx_bucket", "Marktregime: Trendstärke (ADX beim Signal)"),
                           ("spread_bucket", "Marktregime: EMA-Spreizung des Trendbeins"), ("phase", "Pine-Phase")):
            if df[key].nunique() >= 1:
                t = table(df, key)
                t.to_csv(f"{a.out}/{fname}_{key}.csv", sep=";")
                rep += [f"### Nach {title}", "", md(t), ""]
        sp = chrono_split(df, a.split)
        rep += [f"### Chronologischer Split {a.split[0]:.0f}/{a.split[1]:.0f}/{a.split[2]:.0f}", "",
                md(pd.DataFrame({k: metrics(v["R"]) for k, v in sp.items()}).T), "",
                "Out-of-Sample nur EINMAL am Ende ansehen – danach keine Parameter mehr ändern.", ""]
        if len(r) >= 10:
            mc = monte_carlo(r, a.mc)
            mc.to_csv(f"{a.out}/{fname}_montecarlo.csv", sep=";")
            rep += [f"### Monte Carlo ({a.mc} Simulationen)", "", md(mc), ""]
        cost = pd.DataFrame({f"+{c:.2f} R Kosten": metrics(r - c) for c in a.cost}).T
        rep += ["### Robustheit gegenüber höheren Kosten", "", md(cost), ""]
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(9, 3.5))
            ax.plot(df["time"], np.cumsum(r), lw=1.6)
            ax.axhline(0, color="#999", lw=0.8)
            ax.set_title(f"Equity in R – {lab}")
            ax.set_ylabel("R")
            fig.tight_layout()
            fig.savefig(f"{a.out}/{fname}_equity.png", dpi=120)
            plt.close(fig)
            rep += [f"![Equity]({fname}_equity.png)", ""]
        except ImportError:
            pass

    with open(f"{a.out}/report.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(rep))
    print(f"Bericht: {a.out}/report.md")


if __name__ == "__main__":
    sys.exit(main())
