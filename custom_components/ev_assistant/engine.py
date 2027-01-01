"""
engine.py — Fremdlade- und Fahrten-Erkennung (reine Logik, KEINE HA-Abhaengigkeiten).

Per pytest testbar. Dieselbe Datei kann auch in ev_profile genutzt werden.

Erkennung: "Fremdladen" = SoC steigt, waehrend die Heim-Wallbox NICHT laedt
(Korrelationssignal `home_charging` aus evcc/Warp). Kein GPS noetig.

Fahrtenbuch (TripDetector weiter unten): eine Fahrt = Zeitraum zwischen zwei
Standzeiten des monoton steigenden Kilometerstands. Ebenfalls kein GPS noetig.

Energie (aussagekraeftig = AC am Ladepunkt, inkl. Ladeverluste):
  - `power_kw` je Sample vorhanden -> ueber Session integriert (~Zaehlerwert):
      power_is_ac=True  : AC-seitig (OBC-Input) -> energy_ac = Integral
      power_is_ac=False : DC-seitig (Pack V*I)  -> energy_batt = Integral
  - ohne Leistung: SoC-Delta -> Batterie-netto -> /charge_efficiency = AC-Schaetzung
  energy_kwh      = AC, inkl. Verluste (abgerechnet)
  energy_batt_kwh = Batterie-netto
"""

import math
import re
import unicodedata
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Optional


@dataclass(frozen=True)
class ChargeSample:
    ts: float
    soc: float
    home_charging: bool
    power_kw: Optional[float] = None
    # Optional, ueber SignalDebouncer gefiltert (siehe dort): True/False nur
    # bei einem ueber debounce_s bestaetigten Steckerstatus, sonst None
    # (kein Steckersensor konfiguriert, oder Bestaetigung steht noch aus) --
    # ChargeDetector faellt bei None auf die idle_timeout_s-Heuristik zurueck.
    plugged_in: Optional[bool] = None
    # Ob das Fahrzeug nachweislich am EIGENEN Ladepunkt (Wallbox) angesteckt
    # ist -- ANDERS als plugged_in (beliebiger Stecker-Sensor, der auch an
    # einer fremden Ladesaeule True ist, dort aber gerade die zu erkennende
    # Fremdladung bedeutet). True/False aus dem Ladepunkt-Status
    # (wallbox_connected_entity bzw. evcc "connected", siehe coordinator.py::
    # _home_connected()), None wenn keiner von beiden vorliegt -- dann
    # unveraendertes Verhalten.
    home_connected: Optional[bool] = None
    # True = echte, neue SoC-Meldung der Quelle (State-Listener), False =
    # periodischer Re-Feed des zuletzt bekannten, gecachten SoC (60-s-Tick
    # in coordinator.py::_periodic_check(), damit idle_timeout_s greift).
    # Nur eine echte Meldung darf den Zeit-Anker des Start-Plausibilitaets-
    # Checks nachfuehren: sonst misst der Check bei grob meldenden Quellen
    # (Cloud-SoC in Stufen von +4..+14 pp alle paar Minuten) die Zeit seit
    # dem letzten TICK statt seit der letzten Meldung und haelt jede
    # Schnellladestufe fuer einen Sensor-Glitch (Issue #56).
    fresh: bool = True


@dataclass
class ChargeEvent:
    start_ts: float
    end_ts: float
    soc_start: float
    soc_end: float
    energy_kwh: float
    energy_batt_kwh: float
    energy_source: str
    kind: str = "extern"

    @property
    def delta_soc(self) -> float:
        return round(self.soc_end - self.soc_start, 1)

    @property
    def duration_s(self) -> float:
        return round(self.end_ts - self.start_ts, 0)

    @property
    def losses_kwh(self) -> float:
        return round(self.energy_kwh - self.energy_batt_kwh, 2)

    def as_dict(self) -> dict:
        return {
            "start_ts": self.start_ts,
            "end_ts": self.end_ts,
            "soc_start": round(self.soc_start, 1),
            "soc_end": round(self.soc_end, 1),
            "delta_soc": self.delta_soc,
            "energy_kwh": round(self.energy_kwh, 2),
            "energy_batt_kwh": round(self.energy_batt_kwh, 2),
            "losses_kwh": self.losses_kwh,
            "energy_source": self.energy_source,
            "duration_min": round(self.duration_s / 60.0, 1),
            "kind": self.kind,
        }


# Obergrenze fuer ChargeDetector._rejections, falls der Aufrufer nie
# pop_rejections() ruft (Detektor allein, z.B. in Tests) -- aelteste fliegen raus.
_MAX_PENDING_REJECTIONS = 20


def format_rejection(r: dict) -> str:
    """Text fuer den Ereignisprotokoll-Eintrag `fremdladung_unplausibel`
    aus einem Eintrag von ChargeDetector.pop_rejections()."""
    kw = r["kw"]
    kw_txt = "unendlich" if kw == float("inf") else f"~{kw:.0f}"
    label = {"start": "Start", "schritt": "Schritt", "session": "Session"}.get(r["stelle"], r["stelle"])
    return (
        f"{label}: SoC {r['soc_von']:g}->{r['soc_bis']:g}%, {r['dt_s']:.0f} s, "
        f"{kw_txt} kW > {r['limit_kw']:g} kW, verworfen"
    )


class RejectionThrottle:
    """Drosselt Ereignisprotokoll-Eintraege fuer verworfene Ladungen: dieselbe
    Verwerfung (Stelle + SoC von/bis) wird nur einmal gemeldet -- der
    Schrittcheck in _update_charging() wiederholt sich sonst mit dem
    gecachten SoC bei jedem 60-s-Tick -- und pro Stelle hoechstens alle
    min_interval_s. Rein im Speicher (nicht persistiert)."""

    def __init__(self, min_interval_s: float = 600.0):
        self.min_interval_s = min_interval_s
        self._seen: set = set()
        self._last_by_stelle: dict = {}

    def allow(self, r: dict, now: float) -> bool:
        key = (r["stelle"], round(r["soc_von"], 1), round(r["soc_bis"], 1))
        if key in self._seen:
            return False
        last = self._last_by_stelle.get(r["stelle"])
        if last is not None and now - last < self.min_interval_s:
            return False
        if len(self._seen) >= 200:
            self._seen.clear()
        self._seen.add(key)
        self._last_by_stelle[r["stelle"]] = now
        return True


class ChargeDetector:
    """Zustandsautomat. Samples per update() einspeisen; liefert bei
    Session-Ende ein ChargeEvent, sonst None."""

    def __init__(
        self,
        usable_kwh: float = 45.0,
        charge_efficiency: float = 0.88,
        power_is_ac: bool = True,
        start_delta: float = 3.0,
        noise: float = 0.5,
        idle_timeout_s: float = 600.0,
        drop_ends: float = 1.0,
        regen_implausible_delta_pct: float = 15.0,
        implausible_power_ratio: float = 0.6,
        max_power_gap_s: float = 3600.0,
        max_plausible_charge_kw: float = 150.0,
    ):
        self.usable_kwh = usable_kwh
        self.charge_efficiency = charge_efficiency
        self.power_is_ac = power_is_ac
        self.start_delta = start_delta
        self.noise = noise
        self.idle_timeout_s = idle_timeout_s
        self.drop_ends = drop_ends
        # Ab dieser SoC-Sprunghoehe gilt ein Anstieg bei bestaetigt
        # ausgestecktem Fahrzeug NICHT mehr als plausible Rekuperation,
        # sondern als waehrend einer Erkennungsluecke verpasste Fremdladung
        # (siehe _update_idle()) -- Default identisch zu const.py::
        # IMPLAUSIBLE_REGEN_DELTA_PCT.
        self.regen_implausible_delta_pct = regen_implausible_delta_pct
        # Ab welcher Unterschreitung (Leistungs- vs. SoC-Schaetzung, beide in
        # Batterie-kWh) die Leistungsschaetzung als unplausibel niedrig gilt
        # und durch die SoC-Schaetzung ersetzt wird (siehe _energy()) --
        # Default identisch zu const.py::IMPLAUSIBLE_POWER_RATIO.
        self.implausible_power_ratio = implausible_power_ratio
        # Deckel fuer die Trapez-Integration in _integrate_power() -- Default
        # identisch zu const.py::MAX_POWER_GAP_S.
        self.max_power_gap_s = max_power_gap_s
        # Ab dieser impliziten Ladeleistung (erkannte kWh / Dauer in Stunden)
        # gilt eine erkannte Ladung als physikalisch unplausibel und wird in
        # _finalize() verworfen statt als (Fremd-)Ladung gemeldet -- siehe
        # dortigen Kommentar sowie const.py::MAX_PLAUSIBLE_CHARGE_KW (Default
        # identisch dazu). Faengt SoC-Sensor-Spikes ab (z.B. rohe CAN-Bus-
        # Werte, siehe packages/eauto/soc.yaml), OHNE echte, aber ueber eine
        # lange Telemetrie-Luecke verpasste Ladungen zu verwerfen (siehe
        # regen_implausible_delta_pct-Kommentar) -- deren Dauer ist gross
        # genug, dass die implizite Rate klein bleibt.
        self.max_plausible_charge_kw = max_plausible_charge_kw

        # Verworfene Ladungen/Spruenge der drei Plausibilitaets-Checks, vom
        # Aufrufer per pop_rejections() abgeholt und ins Ereignisprotokoll
        # geschrieben (der Detektor selbst bleibt rein, kein Logger/Callback).
        # Bewusst NICHT in get_state() -- fluechtig.
        self._rejections: list = []

        self._active = False
        self._anchor_soc: Optional[float] = None
        self._anchor_ts: Optional[float] = None
        self._start_ts = 0.0
        self._start_soc = 0.0
        self._peak_soc = 0.0
        self._last_rise_ts = 0.0
        self._e_power_kwh = 0.0
        self._have_power = False
        self._last_power: Optional[float] = None
        self._last_power_ts: Optional[float] = None

    def update(self, s: ChargeSample) -> Optional[ChargeEvent]:
        if self._anchor_soc is None:
            self._anchor_soc = s.soc
            self._anchor_ts = s.ts
        if not self._active:
            return self._update_idle(s)
        return self._update_charging(s)

    def pop_rejections(self) -> list:
        """Holt (und leert) die seit dem letzten Aufruf verworfenen Ladungen.
        Jeder Eintrag: stelle ("start" = Startschritt in _update_idle(),
        "schritt" = Einzelschritt in _update_charging(), "session" = Gesamt-
        rate in _finalize()), soc_von, soc_bis, dt_s, kw (implizite
        AC-Leistung, ggf. inf), limit_kw."""
        out, self._rejections = self._rejections, []
        return out

    def _reject(self, stelle: str, soc_von: float, soc_bis: float, dt_s: float, kw: float) -> None:
        self._rejections.append({
            "stelle": stelle, "soc_von": soc_von, "soc_bis": soc_bis,
            "dt_s": dt_s, "kw": kw, "limit_kw": self.max_plausible_charge_kw,
        })
        del self._rejections[:-_MAX_PENDING_REJECTIONS]

    @property
    def active(self) -> bool:
        """Ob aktuell eine Fremdladung erkannt/laeuft (fuer Signale, die von
        aussen auf diesen Zustand reagieren muessen, z.B. SoC-Schwellenwert-
        Benachrichtigungen -- siehe coordinator.py::_check_soc_thresholds())."""
        return self._active

    def get_state(self) -> dict:
        """Momentaufnahme des Zustandsautomaten (Anker, laufende Session,
        Peak, ...) zum Persistieren -- siehe load_state(). Ohne das wuerde
        ein HA-Neustart eine gerade laufende (noch nicht abgeschlossene)
        Erkennung stillschweigend verwerfen, da diese Werte sonst nur im
        Arbeitsspeicher existieren."""
        return {
            "active": self._active,
            "anchor_soc": self._anchor_soc,
            "anchor_ts": self._anchor_ts,
            "start_ts": self._start_ts,
            "start_soc": self._start_soc,
            "peak_soc": self._peak_soc,
            "last_rise_ts": self._last_rise_ts,
            "e_power_kwh": self._e_power_kwh,
            "have_power": self._have_power,
            "last_power": self._last_power,
            "last_power_ts": self._last_power_ts,
        }

    def load_state(self, state: Optional[dict]) -> None:
        """Stellt einen zuvor per get_state() gesicherten Zustand wieder
        her. Ohne gespeicherten Zustand (None/leer) bleibt der frische
        __init__-Zustand unveraendert."""
        if not state:
            return
        self._active = state.get("active", False)
        self._anchor_soc = state.get("anchor_soc")
        self._anchor_ts = state.get("anchor_ts")
        self._start_ts = state.get("start_ts", 0.0)
        self._start_soc = state.get("start_soc", 0.0)
        self._peak_soc = state.get("peak_soc", 0.0)
        self._last_rise_ts = state.get("last_rise_ts", 0.0)
        self._e_power_kwh = state.get("e_power_kwh", 0.0)
        self._have_power = state.get("have_power", False)
        self._last_power = state.get("last_power")
        self._last_power_ts = state.get("last_power_ts")

    def _update_idle(self, s: ChargeSample) -> Optional[ChargeEvent]:
        if s.home_charging:
            self._anchor_soc = s.soc
            self._anchor_ts = s.ts
            return None
        if s.home_connected is True:
            # Fahrzeug haengt nachweislich am eigenen Ladepunkt, laedt aber
            # gerade nicht (home_charging False): ein SoC-Anstieg ist dann
            # keine Fremdladung, sondern z.B. BMS-Rebalancing nach Ladeende
            # (SoC steigt ueber Stunden um 1-2 %, Issue #7). Anker trotzdem
            # nachfuehren (auch bei Anstieg), sonst wuerde derselbe Anstieg
            # bei der naechsten Messung erneut gegen start_delta geprueft.
            # Bewusst NICHT ueber plugged_in: der Stecker-Sensor ist auch an
            # einer fremden Ladesaeule True, wo genau die Fremdladung laeuft.
            # Kein Ladepunkt-Status verfuegbar (home_connected bleibt None):
            # unveraendertes Verhalten.
            self._anchor_soc = s.soc
            self._anchor_ts = s.ts
            return None
        if s.soc <= self._anchor_soc:
            self._anchor_soc = s.soc
            # Zeit-Anker nur bei echter Meldung (ChargeSample.fresh), nicht bei
            # den 60-s-Wiederholungen eines unveraenderten Werts -- siehe dort
            # und den Start-Plausibilitaets-Check weiter unten.
            if s.fresh:
                self._anchor_ts = s.ts
            return None
        if s.soc - self._anchor_soc >= self.start_delta:
            delta = s.soc - self._anchor_soc
            if s.plugged_in is False and delta < self.regen_implausible_delta_pct:
                # Bestaetigt AUSGESTECKT (siehe SignalDebouncer) UND ein fuer
                # Rekuperation (Bremsenergie-Rueckgewinnung waehrend der
                # Fahrt) plausibler, kleiner Anstieg -- keine Fremdladung.
                # Anker trotzdem auf den neuen (hoeheren) Wert nachfuehren,
                # sonst wuerde derselbe Anstieg bei der naechsten Messung
                # erneut ausgewertet. Kein Steckersensor konfiguriert
                # (plugged_in bleibt immer None): unveraendertes Verhalten,
                # ein SoC-Anstieg startet weiterhin eine Erkennung.
                #
                # Ein SEHR GROSSER Anstieg trotz "ausgesteckt"
                # (>= regen_implausible_delta_pct) ist dagegen mit
                # ueberwiegender Wahrscheinlichkeit keine Rekuperation,
                # sondern eine waehrend einer Erkennungsluecke (z.B.
                # Telemetrie-Ausfall der Quell-Integration ueber mehrere
                # Tage) verpasste Fremdladung -- die unten trotzdem als
                # Ladungs-Start gewertet wird, statt still verworfen zu
                # werden.
                self._anchor_soc = s.soc
                self._anchor_ts = s.ts
                return None
            # Plausibilitaets-Check auf den STARTSCHRITT (Vorfall 2026-09-29:
            # SoC stand 1h38m auf 79%, fiel fuer 2.5s auf 74% -- Wach-Fenster-
            # Glitch, Stecker flackerte zeitgleich -- und sprang auf 78/79%
            # zurueck; der Anker rutschte auf den Dip, die Rueckkehr wurde als
            # Ladung gewertet, die Gesamtrate von 142 kW lag knapp unter
            # max_plausible_charge_kw). Gleiche Logik wie der Einzelschritt-
            # Check in _update_charging(): ein Anstieg mit unmoeglicher Rate
            # ueber die seit dem Anker vergangene Zeit ist ein Sensor-Glitch.
            # Anker nachfuehren, keine Ladung starten. Echte, ueber lange
            # Telemetrie-Luecken verpasste Ladungen bleiben unberuehrt (grosse
            # Zeitspanne -> kleine Rate). Die Zeit ist die seit der letzten
            # ECHTEN SoC-Meldung (_anchor_ts wird nur bei fresh nachgefuehrt),
            # nicht seit dem letzten Tick.
            start_kw = self._implied_soc_kw(delta, (s.ts - self._anchor_ts) / 3600.0)
            if start_kw > self.max_plausible_charge_kw:
                self._reject("start", self._anchor_soc, s.soc, s.ts - self._anchor_ts, start_kw)
                self._anchor_soc = s.soc
                self._anchor_ts = s.ts
                return None
            self._active = True
            self._start_ts = self._anchor_ts
            self._start_soc = self._anchor_soc
            self._peak_soc = s.soc
            self._last_rise_ts = s.ts
            self._e_power_kwh = 0.0
            self._have_power = s.power_kw is not None
            self._last_power = s.power_kw
            self._last_power_ts = s.ts
        return None

    def _integrate_power(self, s: ChargeSample) -> None:
        if s.power_kw is None:
            return
        if self._last_power is not None and self._last_power_ts is not None:
            dt_h = (s.ts - self._last_power_ts) / 3600.0
            # Eine Luecke ueber max_power_gap_s (z.B. seltene/ausgefallene
            # Meldungen) wird NICHT linear ueberbrueckt -- zwei zufaellig
            # niedrige Messpunkte an den Raendern einer langen Luecke wuerden
            # sonst eine tatsaechlich viel hoehere Ladeleistung dazwischen
            # unterschlagen (siehe _energy()/const.py::MAX_POWER_GAP_S).
            # last_power/_ts trotzdem aktualisieren, damit der naechste
            # Schritt wieder normal integrieren kann.
            if 0 < dt_h <= self.max_power_gap_s / 3600.0:
                self._e_power_kwh += 0.5 * (self._last_power + s.power_kw) * dt_h
                self._have_power = True
        self._last_power = s.power_kw
        self._last_power_ts = s.ts

    def _implied_soc_kw(self, delta_soc_pct: float, dt_h: float) -> float:
        """Grobe, rein SoC-basierte AC-aequivalente Ladeleistung fuer einen
        SoC-Sprung ueber dt_h Stunden -- gemeinsame Grundlage fuer die
        Plausibilitaets-Checks in _update_charging() (pro Einzelschritt,
        siehe dort) und _finalize() (gesamte Session). Bewusst OHNE die
        Leistungs-/_energy()-Schaetzung (die ist fuer die tatsaechliche
        Energiebilanz der Session gedacht, hier reicht eine schnelle
        Sanity-Pruefung). dt_h <= 0 gilt automatisch als unplausibel
        (unendliche Rate) -- ein realer SoC-Sprung braucht immer messbare
        Zeit."""
        if dt_h <= 0:
            return float("inf")
        e_batt = delta_soc_pct / 100.0 * self.usable_kwh
        e_ac = e_batt / self.charge_efficiency
        return e_ac / dt_h

    def _update_charging(self, s: ChargeSample) -> Optional[ChargeEvent]:
        self._integrate_power(s)
        if s.home_charging:
            return self._finalize(s)
        if s.soc > self._peak_soc + self.noise:
            # Plausibilitaets-Check auf DIESEN EINEN Anstiegsschritt (nicht
            # nur auf die gesamte Session in _finalize()) -- Nutzerfrage
            # 2026-09-23 "spikes nach oben werden genauso abgefangen?": ohne
            # das wuerde ein Sensor-Spike MITTEN in einer schon laenger
            # laufenden, echten Ladung von der bereits verstrichenen echten
            # Ladezeit "verduennt" und die _finalize()-Durchschnittsrate
            # bliebe trotz eines fuer sich genommen unmoeglichen Sprungs
            # unauffaellig. Ein unplausibler Schritt wird ignoriert (kein
            # neuer Peak, Zustand bleibt unveraendert) statt uebernommen --
            # eine spaetere Korrektur zurueck auf einen echten Wert faellt
            # dann einfach unter den (unveraenderten, echten) Peak und wird
            # ganz normal als Ladeende erkannt, statt selbst wie ein Abfall
            # auszusehen.
            step_kw = self._implied_soc_kw(s.soc - self._peak_soc, (s.ts - self._last_rise_ts) / 3600.0)
            if step_kw > self.max_plausible_charge_kw:
                self._reject("schritt", self._peak_soc, s.soc, s.ts - self._last_rise_ts, step_kw)
                return None
            self._peak_soc = s.soc
            self._last_rise_ts = s.ts
            return None
        if s.soc < self._peak_soc - self.drop_ends:
            return self._finalize(s)
        # Bestaetigt ausgesteckt (siehe SignalDebouncer) -> sofort beenden,
        # unabhaengig von idle_timeout_s -- das Fahrzeug meldet den SoC bei
        # manchen Herstellern nur grob/langsam, idle_timeout_s waere sonst
        # entweder zu kurz (faelschlich gesplittete Ladung, siehe
        # merge_pending()) oder zu lang (Ladeende verzoegert erkannt).
        if s.plugged_in is False:
            return self._finalize(s)
        # Bestaetigt noch eingesteckt -> idle_timeout_s NICHT anwenden, sonst
        # wuerde eine durchgehende Ladung mit grob/langsam gemeldetem SoC
        # trotz vorhandenem Steckersensor weiterhin faelschlich gesplittet.
        # Kein Steckersensor konfiguriert (plugged_in bleibt immer None):
        # unveraendertes Verhalten, idle_timeout_s bleibt die einzige Instanz.
        if s.plugged_in is None and s.ts - self._last_rise_ts >= self.idle_timeout_s:
            return self._finalize(s)
        return None

    def _energy(self, delta_soc: float):
        """Waehlt zwischen Leistungs- und SoC-Schaetzung. Die Leistungs-
        Integration (_integrate_power()) kann bei grober/lueckenhafter
        Telemetrie (z.B. Stellantis-App) die tatsaechliche Ladeleistung um
        ein Vielfaches unterschaetzen, obwohl ein grosses SoC-Delta die
        Ladung plausibel belegt -- ein Feldfall zeigte 2.45 statt ~26 kWh
        bei 42%->100% SoC. Daher wird bei vorhandenem SoC-Delta IMMER auch
        die SoC-Schaetzung berechnet und mit der (auf Batterie-kWh
        normalisierten) Leistungsschaetzung verglichen: unterschreitet die
        Leistung `implausible_power_ratio * SoC-Schaetzung`, gilt sie als
        unplausibel niedrig und die SoC-Schaetzung wird stattdessen
        verwendet (energy_source "soc_power_implausible", damit Diagnostics/
        Historie sichtbar machen, warum nicht die Leistung genutzt wurde).
        Liegt die Leistung >= SoC-Schaetzung (auch nur knapp), bleibt das
        bisherige Verhalten (Leistung gewinnt) UNVERAENDERT -- der Fall "SoC
        grob, Leistung zuverlaessig und hoeher" darf nicht ueberschrieben
        werden. Ohne SoC-Delta (delta_soc <= 0) unveraendert wie bisher."""
        if self._have_power and self._e_power_kwh > 0:
            if self.power_is_ac:
                e_ac = self._e_power_kwh
                e_batt_power = e_ac * self.charge_efficiency
            else:
                e_batt_power = self._e_power_kwh
            if delta_soc > 0:
                e_batt_soc = delta_soc / 100.0 * self.usable_kwh
                if e_batt_power < self.implausible_power_ratio * e_batt_soc:
                    return e_batt_soc / self.charge_efficiency, e_batt_soc, "soc_power_implausible"
            if self.power_is_ac:
                return e_ac, e_batt_power, "power_ac"
            return e_batt_power / self.charge_efficiency, e_batt_power, "power_dc"
        e_batt = delta_soc / 100.0 * self.usable_kwh
        return e_batt / self.charge_efficiency, e_batt, "soc"

    def _finalize(self, s: ChargeSample) -> Optional[ChargeEvent]:
        delta = self._peak_soc - self._start_soc
        e_ac, e_batt, source = self._energy(delta)
        ev = ChargeEvent(
            start_ts=self._start_ts,
            end_ts=self._last_rise_ts,
            soc_start=self._start_soc,
            soc_end=self._peak_soc,
            energy_kwh=e_ac,
            energy_batt_kwh=e_batt,
            energy_source=source,
        )
        self._active = False
        self._anchor_soc = s.soc
        self._anchor_ts = s.ts
        self._e_power_kwh = 0.0
        self._have_power = False
        self._last_power = None
        self._last_power_ts = None
        if delta < self.start_delta:
            return None
        # Plausibilitaets-Check auf die IMPLIZITE Ladeleistung (siehe
        # const.py::MAX_PLAUSIBLE_CHARGE_KW) -- ein SoC-Sensor-Spike (z.B.
        # rohes CAN-Bus-Signal, siehe packages/eauto/soc.yaml) kann einen
        # grossen Sprung in Millisekunden/wenigen Sekunden erzeugen, was
        # physikalisch keine echte Ladung sein kann. Dauer <= 0 (identische
        # oder invertierte Zeitstempel) gilt automatisch als unplausibel.
        duration_h = (self._last_rise_ts - self._start_ts) / 3600.0
        implied_kw = e_ac / duration_h if duration_h > 0 else float("inf")
        if implied_kw > self.max_plausible_charge_kw:
            self._reject("session", self._start_soc, self._peak_soc, duration_h * 3600.0, implied_kw)
            return None
        return ev


class SignalDebouncer:
    """Filtert kurze Flacker-/Aussetzer-Zustaende eines Stecker-
    (Connectivity-)Sensors heraus, bevor sie als ChargeSample.plugged_in in
    den ChargeDetector einfliessen.

    Hersteller-/Dongle-APIs melden den Steckerstatus teils kurzzeitig
    fehlerhaft oder verzoegert (z.B. MQTT-Reconnects mit
    unavailable/unknown/off fuer 1-3s, ohne dass tatsaechlich ausgesteckt
    wurde) -- ein einzelner abweichender Rohwert darf daher nicht sofort
    durchschlagen. Ein unbekannter Rohwert (None, z.B. unavailable/unknown)
    wird ignoriert und haelt den zuletzt bestaetigten Wert; ein
    abweichender on/off-Wert muss `debounce_s` lang DURCHGEHEND anliegen
    (jede Unterbrechung durch einen erneut abweichenden oder unbekannten
    Wert setzt die Wartezeit zurueck), bevor er uebernommen wird."""

    def __init__(self, debounce_s: float = 300.0):
        self.debounce_s = debounce_s
        self._debounced: Optional[bool] = None
        self._pending: Optional[bool] = None
        self._pending_since: Optional[float] = None

    def update(self, ts: float, raw: Optional[bool]) -> Optional[bool]:
        if raw is None or raw == self._debounced:
            self._pending = None
            self._pending_since = None
            return self._debounced
        if raw != self._pending:
            self._pending = raw
            self._pending_since = ts
            return self._debounced
        if ts - self._pending_since >= self.debounce_s:
            self._debounced = raw
            self._pending = None
            self._pending_since = None
        return self._debounced

    def get_state(self) -> dict:
        """Momentaufnahme zum Persistieren, analog ChargeDetector.get_state()
        -- ohne das wuerde ein HA-Neustart einen gerade laufenden (noch
        nicht ueber debounce_s bestaetigten) Steckerstatus-Wechsel
        verwerfen."""
        return {
            "debounced": self._debounced,
            "pending": self._pending,
            "pending_since": self._pending_since,
        }

    def load_state(self, state: Optional[dict]) -> None:
        if not state:
            return
        self._debounced = state.get("debounced")
        self._pending = state.get("pending")
        self._pending_since = state.get("pending_since")


class EfficiencyCalibrator:
    """Kalibriert den Ladewirkungsgrad (AC->Batterie) aus echten
    Heim-Ladesessions: SoC-Delta * usable_kwh (Batterie-Energie) gegen die
    von einem Wallbox-Energiezaehler gemessene AC-Energie derselben Session.

    Rein ereignisgetrieben ueber Home-Charging-Uebergaenge (start()/end()
    bei True<->False-Wechsel des Heim-Laden-Signals) -- kein SoC-Sampling
    noetig wie bei ChargeDetector, daher bewusst als eigene, minimale
    Zustandsmaschine statt Erweiterung von ChargeDetector.
    """

    def __init__(
        self,
        usable_kwh: float,
        min_soc_delta: float = 5.0,
        min_efficiency: float = 0.5,
        max_efficiency: float = 1.0,
    ):
        self.usable_kwh = usable_kwh
        self.min_soc_delta = min_soc_delta
        self.min_efficiency = min_efficiency
        self.max_efficiency = max_efficiency
        self._anchor_soc: Optional[float] = None
        self._anchor_wallbox_kwh: Optional[float] = None

    def start(self, soc: float, wallbox_kwh: Optional[float]) -> None:
        self._anchor_soc = soc
        self._anchor_wallbox_kwh = wallbox_kwh

    def end(self, soc: float, wallbox_kwh: Optional[float]) -> Optional[float]:
        """Schliesst die Session ab und liefert eine neue Effizienz-
        Stichprobe (0..1), oder None wenn die Session nicht auswertbar war
        (zu kurz / Wallbox-Wert fehlt(e) / unplausibles Ergebnis)."""
        anchor_soc = self._anchor_soc
        anchor_wallbox_kwh = self._anchor_wallbox_kwh
        self._anchor_soc = None
        self._anchor_wallbox_kwh = None

        if anchor_soc is None or anchor_wallbox_kwh is None or wallbox_kwh is None:
            return None
        soc_delta = soc - anchor_soc
        wallbox_delta = wallbox_kwh - anchor_wallbox_kwh
        if soc_delta < self.min_soc_delta or wallbox_delta <= 0:
            return None

        battery_kwh = soc_delta / 100.0 * self.usable_kwh
        efficiency = battery_kwh / wallbox_delta
        if not (self.min_efficiency <= efficiency <= self.max_efficiency):
            return None
        return round(efficiency, 4)


def average_efficiency(samples: list[float], max_samples: int = 10) -> Optional[float]:
    """Gleitender Durchschnitt der letzten `max_samples` Effizienz-Stichproben."""
    recent = samples[-max_samples:]
    return round(sum(recent) / len(recent), 4) if recent else None


@dataclass(frozen=True)
class TripSample:
    ts: float
    odo_km: float
    # Optional, ueber SignalDebouncer gefiltert (siehe dort): True/False nur
    # bei einem ueber debounce_s bestaetigten Motor-/Fahr-Status, sonst None
    # (kein Motor-Sensor konfiguriert, oder Bestaetigung steht noch aus) --
    # TripDetector faellt bei None auf den reinen Odometer-Vergleich zurueck.
    # Der Odometer bleibt in jedem Fall die einzige Quelle fuer die Strecke.
    driving: Optional[bool] = None


@dataclass
class TripEvent:
    start_ts: float
    end_ts: float
    odo_start: float
    odo_end: float

    @property
    def km(self) -> float:
        return round(self.odo_end - self.odo_start, 2)

    @property
    def duration_min(self) -> float:
        return round((self.end_ts - self.start_ts) / 60.0, 1)

    def as_dict(self) -> dict:
        return {
            "start_ts": self.start_ts,
            "end_ts": self.end_ts,
            "odo_start": round(self.odo_start, 2),
            "odo_end": round(self.odo_end, 2),
            "km": self.km,
            "duration_min": self.duration_min,
        }


class TripDetector:
    """Segmentiert einen monoton steigenden Kilometerstand in einzelne
    Fahrten, getrennt durch Standzeiten -- kein GPS noetig. Anders als
    ChargeDetector (SoC kann fallen/schwanken) braucht es kein Peak-
    Tracking/drop_ends: der Kilometerstand steigt nur, daher trennt hier
    eine Standzeit >= idle_timeout_s zwei Fahrten.

    Optionales TripSample.driving (siehe dort) ersetzt "Odometer gestiegen"
    als Bewegungssignal, wenn eine Hersteller-API den Kilometerstand zu grob
    oder selten aktualisiert, um Fahrtbeginn/-ende direkt daraus abzuleiten.
    idle_timeout_s bleibt dieselbe Kulanzzeit fuer kurze Fahrpausen (z.B.
    Stopp-Start-Automatik an der Ampel) -- ein bestaetigtes "Motor aus" endet
    die Fahrt NICHT sofort, anders als plugged_in=False bei ChargeDetector,
    weil ein kurzes Motor-Aus mitten in der Fahrt normal ist. Der Odometer
    bleibt in jedem Fall die einzige Quelle fuer odo_start/odo_end/km."""

    def __init__(self, min_km: float = 0.5, idle_timeout_s: float = 300.0):
        self.min_km = min_km
        self.idle_timeout_s = idle_timeout_s

        self._anchor_odo: Optional[float] = None
        self._anchor_ts: Optional[float] = None
        self._active = False
        self._start_ts = 0.0
        self._start_odo = 0.0
        self._last_odo = 0.0
        self._last_move_ts = 0.0

    @property
    def active(self) -> bool:
        """Ob gerade eine Fahrt laeuft -- oeffentlich lesbar, damit der
        Coordinator den idle->aktiv-Uebergang erkennen kann (z.B. um beim
        Fahrtbeginn einen GPS-/Zonen-Schnappschuss als Start-Ort-Vorschlag
        zu speichern, siehe coordinator.py::_run_trip_detection)."""
        return self._active

    def update(self, s: TripSample) -> Optional[TripEvent]:
        if self._anchor_odo is None:
            self._anchor_odo = s.odo_km
            self._anchor_ts = s.ts
            self._last_odo = s.odo_km
            self._last_move_ts = s.ts
            return None
        if not self._active:
            return self._update_idle(s)
        return self._update_driving(s)

    def get_state(self) -> dict:
        """Momentaufnahme zum Persistieren, analog ChargeDetector.get_state()
        -- ohne das wuerde eine gerade laufende (noch nicht abgeschlossene)
        Fahrt einen HA-Neustart nicht ueberleben."""
        return {
            "anchor_odo": self._anchor_odo,
            "anchor_ts": self._anchor_ts,
            "active": self._active,
            "start_ts": self._start_ts,
            "start_odo": self._start_odo,
            "last_odo": self._last_odo,
            "last_move_ts": self._last_move_ts,
        }

    def load_state(self, state: Optional[dict]) -> None:
        if not state:
            return
        self._anchor_odo = state.get("anchor_odo")
        self._anchor_ts = state.get("anchor_ts")
        self._active = state.get("active", False)
        self._start_ts = state.get("start_ts", 0.0)
        self._start_odo = state.get("start_odo", 0.0)
        self._last_odo = state.get("last_odo", 0.0)
        self._last_move_ts = state.get("last_move_ts", 0.0)

    def _moved(self, s: TripSample) -> bool:
        """Bewegungssignal: Odometer-Anstieg ODER bestaetigter Motor-/Fahr-
        Status (falls konfiguriert) -- eine Quelle ersetzt die andere nicht
        vollstaendig, ein echter Odometer-Sprung zaehlt daher immer, selbst
        wenn driving zufaellig False meldet."""
        if s.odo_km > self._last_odo:
            return True
        return bool(s.driving)

    def _update_idle(self, s: TripSample) -> Optional[TripEvent]:
        if self._moved(s):
            self._active = True
            self._start_ts = self._anchor_ts
            self._start_odo = self._anchor_odo
            self._last_odo = max(self._last_odo, s.odo_km)
            self._last_move_ts = s.ts
            return None
        # Keine Bewegung -> Anker (letzter bekannter Ruhepunkt, Zeit UND
        # Kilometerstand) nachfuehren, damit eine spaeter beginnende Fahrt ab
        # dem Ende der tatsaechlichen Standzeit gezaehlt wird statt ab deren
        # Anfang -- bei reinem Odometer-Vergleich ist odo_km hier ohnehin
        # unveraendert, bei motor-basierter Erkennung haelt das den Anker
        # trotz ggf. verzoegert eintreffender Odometer-Werte aktuell.
        # max() statt s.odo_km direkt (analog zur aktiven Fahrt oben):
        # _moved() hat bereits ausgeschlossen, dass s.odo_km > _last_odo ist,
        # ein niedrigerer Wert hier kann also nur ein kurzer Sensor-Glitch
        # im Stand sein -- ohne die Schranke wuerde der Anker auf den
        # Glitch-Wert absinken und die naechste echte Fahrt faelschlich viel
        # zu lang aussehen lassen (start_odo kommt aus dem Anker).
        self._anchor_ts = s.ts
        self._anchor_odo = max(self._last_odo, s.odo_km)
        return None

    def _update_driving(self, s: TripSample) -> Optional[TripEvent]:
        if self._moved(s):
            self._last_odo = max(self._last_odo, s.odo_km)
            self._last_move_ts = s.ts
            return None
        if s.ts - self._last_move_ts >= self.idle_timeout_s:
            return self._finalize(s)
        return None

    def _finalize(self, s: TripSample) -> Optional[TripEvent]:
        ev = TripEvent(
            start_ts=self._start_ts,
            end_ts=self._last_move_ts,
            odo_start=self._start_odo,
            odo_end=self._last_odo,
        )
        self._active = False
        self._anchor_odo = self._last_odo
        self._anchor_ts = s.ts
        return ev if ev.km >= self.min_km else None


def pop_pending(pending_list: list, start_ts: Optional[float]) -> Optional[dict]:
    """Entfernt und liefert die passende offene Ladung aus `pending_list`
    (in-place): bei angegebenem `start_ts` die mit exakt passendem Start,
    sonst die aelteste (FIFO, die Liste ist append-only chronologisch
    sortiert). Gibt None zurueck, wenn nichts (passendes) offen ist.

    Mehrere Fremdladungen koennen gleichzeitig offen sein (z.B. zwei
    Ladestopps auf einem Roadtrip vor dem ersten Bestaetigen) — diese
    Funktion waehlt aus, welche log_charge/discard_pending gerade meint."""
    if not pending_list:
        return None
    if start_ts is not None:
        for i, p in enumerate(pending_list):
            if p.get("start_ts") == start_ts:
                return pending_list.pop(i)
        return None
    return pending_list.pop(0)


def merge_pending(pending_list: list, new: dict, drop_tolerance: float = 0.5) -> None:
    """Haengt `new` an `pending_list` an (in-place) -- ausser die letzte
    offene Ladung geht ohne SoC-Abfall direkt in `new` ueber, dann wird
    stattdessen mit ihr zusammengefuehrt.

    Grund: der ChargeDetector finalisiert rein ueber idle_timeout_s. Meldet
    ein Fahrzeug seinen SoC nur grob/langsam (z.B. alle 10-20 Minuten in
    ganzen Prozent), reisst eine tatsaechlich durchgehende Fremdladung
    dadurch faelschlich in mehrere "offene Ladungen" (siehe Coordinator
    _handle_pending). Ein SoC-Abfall zwischen zwei Ladungen bedeutet
    dagegen, dass dazwischen gefahren wurde -- das bleibt ein
    zuverlaessiges, vom Meldeintervall unabhaengiges Signal fuer zwei
    tatsaechlich getrennte Ladestopps (z.B. auf einem Roadtrip) und wird
    nicht zusammengefuehrt."""
    if pending_list:
        last = pending_list[-1]
        if new["soc_start"] >= last["soc_end"] - drop_tolerance:
            last["end_ts"] = new["end_ts"]
            last["soc_end"] = new["soc_end"]
            last["delta_soc"] = round(last["soc_end"] - last["soc_start"], 1)
            last["energy_kwh"] = round(last["energy_kwh"] + new["energy_kwh"], 2)
            last["energy_batt_kwh"] = round(last["energy_batt_kwh"] + new["energy_batt_kwh"], 2)
            last["losses_kwh"] = round(last["energy_kwh"] - last["energy_batt_kwh"], 2)
            last["duration_min"] = round((last["end_ts"] - last["start_ts"]) / 60.0, 1)
            if last["energy_source"] != new["energy_source"]:
                last["energy_source"] = "mixed"
            return
    pending_list.append(new)


def calculate_savings(
    km_driven: Optional[float],
    home_kwh: Optional[float],
    home_price_kwh: Optional[float],
    fremdladen_kosten: float,
    verbrenner_l_100km: Optional[float],
    verbrenner_price_per_liter: Optional[float],
    home_cost: Optional[float] = None,
) -> Optional[dict]:
    """Gesamtkosten der EV-Nutzung (Heimladen + Fremdladen) gegen einen
    Vergleichs-Verbrenner (Verbrauch x Kraftstoffpreis auf derselben
    Strecke). Gibt None zurueck, wenn eine der zwingend noetigen Groessen
    fehlt (km_driven, verbrenner_l_100km, verbrenner_price_per_liter) --
    home_kwh/home_price_kwh sind einzeln optional: fehlen sie, wird nur
    mit den (immer vorhandenen) Fremdladungskosten gerechnet.
    home_cost: wenn angegeben, wird dieser Wert direkt verwendet statt
    home_kwh * home_price_kwh (z.B. wenn evcc die Kosten pro Fahrzeug
    bereits korrekt berechnet hat)."""
    if km_driven is None or verbrenner_l_100km is None or verbrenner_price_per_liter is None:
        return None
    heimladen_kosten = 0.0
    if home_cost is not None:
        heimladen_kosten = round(home_cost, 2)
    elif home_kwh is not None and home_price_kwh is not None:
        heimladen_kosten = round(home_kwh * home_price_kwh, 2)
    kosten_ev_gesamt = round(heimladen_kosten + fremdladen_kosten, 2)
    kosten_verbrenner = round((km_driven / 100.0) * verbrenner_l_100km * verbrenner_price_per_liter, 2)
    return {
        "heimladen_kosten": heimladen_kosten,
        "kosten_ev_gesamt": kosten_ev_gesamt,
        "kosten_verbrenner_geschaetzt": kosten_verbrenner,
        "ersparnis": round(kosten_verbrenner - kosten_ev_gesamt, 2),
    }


def calculate_co2_savings(
    km_driven: Optional[float],
    ev_kwh_total: Optional[float],
    co2_per_kwh_kg: Optional[float],
    verbrenner_l_100km: Optional[float],
    co2_per_liter_kg: float,
) -> Optional[dict]:
    """CO2-Bilanz der EV-Nutzung (aus der Strommenge seit Einrichtung)
    gegen einen Vergleichs-Verbrenner (Verbrauch x CO2-Faktor auf derselben
    Strecke) -- analog calculate_savings(), nur CO2 (kg) statt EUR. Gibt
    None zurueck, wenn eine der noetigen Groessen fehlt (km_driven,
    ev_kwh_total, co2_per_kwh_kg, verbrenner_l_100km); co2_per_liter_kg hat
    immer einen Wert (Fallback-Konstante, siehe const.py)."""
    if km_driven is None or ev_kwh_total is None or co2_per_kwh_kg is None or verbrenner_l_100km is None:
        return None
    co2_ev_kg = round(ev_kwh_total * co2_per_kwh_kg, 2)
    co2_verbrenner_kg = round((km_driven / 100.0) * verbrenner_l_100km * co2_per_liter_kg, 2)
    return {
        "co2_ev_kg": co2_ev_kg,
        "co2_verbrenner_kg": co2_verbrenner_kg,
        "co2_ersparnis_kg": round(co2_verbrenner_kg - co2_ev_kg, 2),
    }


def weekday_usage_profile(
    daily_kwh: dict, first_date: str, last_date: str, min_days: int = 7
) -> Optional[dict]:
    """Durchschnittlicher kWh-Bedarf pro Wochentag (0=Montag..6=Sonntag),
    aus taeglich aufsummierten Fahrtenbuch-kWh (siehe coordinator.py fuer
    die Aggregation aus den einzelnen Fahrten).

    `daily_kwh` (ISO-Datum -> kWh) enthaelt nur Tage mit mindestens einer
    Fahrt. Tage OHNE Fahrt fehlen darin, zaehlen aber trotzdem mit 0 kWh in
    den Durchschnitt -- sonst wuerde z.B. "faehrt nie sonntags" faelschlich
    ignoriert statt den Sonntags-Schnitt korrekt niedrig zu halten. Dafuer
    wird ueber JEDEN Kalendertag zwischen first_date und last_date
    (inklusive) iteriert, nicht nur ueber die Tage in daily_kwh.

    first_date/last_date (ISO, inklusive) legen den Beobachtungszeitraum
    fest. Gibt None zurueck, wenn der Zeitraum kuerzer als `min_days` ist
    (zu wenig Historie fuer ein aussagekraeftiges Profil) -- min_days=7
    garantiert dabei automatisch, dass jeder Wochentag mindestens einmal
    vorkommt (jede zusammenhaengende Folge von >=7 Tagen deckt alle 7
    Wochentage ab)."""
    start = date.fromisoformat(first_date)
    end = date.fromisoformat(last_date)
    total_days = (end - start).days + 1
    if total_days < min_days:
        return None
    totals = [0.0] * 7
    counts = [0] * 7
    d = start
    while d <= end:
        wd = d.weekday()
        counts[wd] += 1
        totals[wd] += daily_kwh.get(d.isoformat(), 0.0)
        d += timedelta(days=1)
    return {wd: round(totals[wd] / counts[wd], 2) for wd in range(7)}


def last_trip_end_ort(fahrten: Optional[list], pending_trips: Optional[list]) -> Optional[str]:
    """Endort der zeitlich letzten erfassten Fahrt -- Vorschlag fuer den
    Startort der naechsten Fahrt. Ein Fahrzeug startet normalerweise dort,
    wo es zuletzt abgestellt wurde; die Personenzone zum Fahrtbeginn kann bei
    verzoegerten Standort-/Fahrzeugmeldungen schon nicht mehr stimmen (#95).

    Gesucht wird ueber BESTAETIGTE Fahrten (`fahrten`, Feld end_ort) und noch
    OFFENE (`pending_trips`, deren Vorschlag end_ort_vorschlag) die mit dem
    groessten end_ts (ohne end_ts start_ts). Bei gleichem Zeitpunkt gewinnt die
    bestaetigte Fahrt (der Endort ist dort bewusst eingetragen oder korrigiert).
    Hat die zeitlich letzte Fahrt keinen Endort (leer/None), gibt es KEINEN
    Rueckgriff auf eine aeltere Fahrt (deren Endort waere veraltet) -- None,
    der Aufrufer faellt dann auf die Personenzone zurueck. Das separate
    Fahrtenarchiv zaehlt nicht mit: die letzte Fahrt steht praktisch immer in
    der aktuellen Liste, sonst greift derselbe Rueckfall."""
    best_ts: Optional[float] = None
    best_ort: Optional[str] = None
    candidates = [(rec, "end_ort", True) for rec in fahrten or []]
    candidates += [(rec, "end_ort_vorschlag", False) for rec in pending_trips or []]
    for rec, key, confirmed in candidates:
        if not isinstance(rec, dict):
            continue
        ts = rec.get("end_ts")
        if ts is None:
            ts = rec.get("start_ts")
        if not isinstance(ts, (int, float)):
            continue
        if best_ts is None or ts > best_ts or (ts == best_ts and confirmed):
            best_ts = ts
            ort = rec.get(key)
            best_ort = ort.strip() if isinstance(ort, str) and ort.strip() else None
    return best_ort


def trip_weekday_kwh_parts(rec: dict) -> Optional[tuple]:
    """Beitrag EINER Fahrt zu weekday_usage_profile_from_totals(): ("exact",
    kwh), wenn verbrauch_kwh bekannt ist -- sonst ("est_km", km), wenn
    zumindest km bekannt ist (die eigentliche kWh-Schaetzung fuer diesen
    Fall erfolgt ERST beim Lesen, siehe dort, nicht schon hier). None ohne
    beides. Der Wochentag selbst kommt aus start_ts -- das ist Sache des
    Aufrufers (coordinator.py, dt_util-Abhaengigkeit)."""
    kwh = rec.get("verbrauch_kwh")
    if kwh is not None:
        return "exact", float(kwh)
    km = rec.get("km")
    if km is not None:
        return "est_km", float(km)
    return None


def weekday_usage_profile_from_totals(
    weekday_kwh_totals: dict,
    weekday_km_est_totals: dict,
    avg_consumption_kwh_per_100km: Optional[float],
    first_date: str,
    last_date: str,
    min_days: int = 7,
) -> Optional[dict]:
    """Wie weekday_usage_profile(), aber aus zwei laufend gepflegten
    Lebenszeit-Summen je Wochentag (String-Schluessel "0".."6", 0=Montag,
    siehe trip_weekday_kwh_parts(), inkrementell gepflegt in coordinator.py::
    _apply_trip_baselines()) statt aus taeglich aufsummierten
    Fahrtenbuch-kWh der vollen Liste.

    `weekday_kwh_totals`: Summe verbrauch_kwh der Fahrten MIT bekanntem
    Verbrauch -- exakt, zeitlich eingefroren. `weekday_km_est_totals`:
    km-Summe der Fahrten OHNE bekannten Verbrauch -- deren kWh-Beitrag wird
    ERST HIER mit dem AKTUELLEN Fahrzeug-Lebenszeit-Durchschnittsverbrauch
    (`avg_consumption_kwh_per_100km`) multipliziert, exakt wie es die alte
    volle-Liste-Berechnung bei JEDEM Aufruf fuer ALLE derartigen Fahrten tat
    (nicht mit dem zum Zeitpunkt der jeweiligen Fahrt gueltigen Wert) --
    dadurch bleibt das Ergebnis identisch zur alten Berechnung, auch fuer
    laengst archivierte/gekuerzte Fahrten. Ohne avg_consumption_kwh_per_100km
    tragen solche Fahrten 0 bei (identisch zur alten "kwh bleibt None ->
    wird uebersprungen"-Regel)."""
    start = date.fromisoformat(first_date)
    end = date.fromisoformat(last_date)
    total_days = (end - start).days + 1
    if total_days < min_days:
        return None
    counts = [0] * 7
    d = start
    while d <= end:
        counts[d.weekday()] += 1
        d += timedelta(days=1)
    result = {}
    for wd in range(7):
        key = str(wd)
        exact = (weekday_kwh_totals or {}).get(key, 0.0)
        est_km = (weekday_km_est_totals or {}).get(key, 0.0)
        est_kwh = (
            est_km * avg_consumption_kwh_per_100km / 100.0
            if avg_consumption_kwh_per_100km is not None
            else 0.0
        )
        result[wd] = round((exact + est_kwh) / counts[wd], 2)
    return result


def trip_consumption_contribution(rec: dict) -> Optional[tuple]:
    """Beitrag EINER Fahrt zu trip_avg_consumption_kwh_from_totals(),
    aufgeteilt in ("exact", kwh) -- rec["verbrauch_kwh"] ist bereits final
    -- oder ("delta_soc", bruchteil) -- ein reiner delta_soc-Wert OHNE die
    zum Zeitpunkt der Abfrage gueltige nutzbare Akkukapazitaet, die wird
    ERST beim Lesen angewendet (siehe dort) statt schon hier eingefroren,
    damit das Ergebnis unabhaengig davon identisch zur alten
    Live-Berechnung bleibt, wann/ob die nutzbare Kapazitaet zwischenzeitlich
    (Options-Aenderung) angepasst wurde. None ohne beides."""
    verbrauch = rec.get("verbrauch_kwh")
    if verbrauch is not None:
        return "exact", float(verbrauch)
    delta_soc = rec.get("delta_soc")
    if delta_soc is not None:
        return "delta_soc", max(0.0, -delta_soc) / 100.0
    return None


def trip_avg_consumption_kwh_from_totals(
    exact_sum_kwh: float,
    exact_count: int,
    deltasoc_sum_frac: float,
    deltasoc_count: int,
    usable_kwh: float,
) -> Optional[float]:
    """Wie coordinator._trip_avg_consumption_kwh(), aber aus vier laufend
    gepflegten Lebenszeit-Summen (siehe trip_consumption_contribution(),
    inkrementell gepflegt in coordinator.py::_apply_trip_baselines()) statt
    aus der vollen fahrten-Liste. None ohne einen einzigen beitragenden
    Eintrag."""
    total_count = exact_count + deltasoc_count
    if total_count <= 0:
        return None
    total_kwh = exact_sum_kwh + deltasoc_sum_frac * usable_kwh
    return round(total_kwh / total_count, 2)


def split_by_age(records: list, ts_field: str, cutoff_ts: float) -> tuple:
    """Teilt `records` (fahrten ODER history) nach `ts_field` (z.B.
    "start_ts"/"erfasst_ts") in (aktuell, alt) -- "aktuell" behaelt die
    urspruengliche Reihenfolge, "alt" enthaelt alle Eintraege mit
    ts_field < cutoff_ts ODER FEHLENDEM ts_field (konservativ als "alt"
    behandelt, damit kaputte/unvollstaendige Legacy-Eintraege nicht auf
    ewig in der haeufig gespeicherten Liste haengen bleiben -- sie landen
    aber trotzdem im Archiv, nicht im Nichts, siehe coordinator.py::
    _async_truncate_lifetime_lists()).

    Reine Funktion, mutiert `records` nicht. Idempotent: ein erneuter
    Aufruf mit dem "aktuell"-Ergebnis (und unveraendertem/spaeterem
    cutoff_ts) liefert (aktuell, []) zurueck -- alle verbliebenen
    Eintraege sind dann bereits >= cutoff_ts."""
    aktuell, alt = [], []
    for rec in records:
        ts = rec.get(ts_field)
        if ts is not None and ts >= cutoff_ts:
            aktuell.append(rec)
        else:
            alt.append(rec)
    return aktuell, alt


def charge_cost(
    kwh: float, price_kwh: float, start_fee: float = 0.0, block_fee: float = 0.0, time_fee: float = 0.0,
) -> float:
    """Gesamtkosten einer Fremdladung: kWh x Preis/kWh plus bis zu drei
    optionale pauschale Zusatzgebuehren -- getrennte Felder, da manche
    Ladenetze/Ladepunkte auf demselben Beleg mehrere gleichzeitig
    berechnen: Startgebuehr (fester Betrag je Ladevorgang), Blockiergebuehr
    (fuer zu langes Stehenlassen nach Ladeende) und Zeitgebuehr (nach
    Ladedauer statt/zusaetzlich zu kWh abgerechnet, z.B. bei manchen
    Schnelllade-Netzen). Alle drei sind unabhaengig von der geladenen
    Menge."""
    return round(kwh * price_kwh + start_fee + block_fee + time_fee, 2)


def charge_before_pv_decision(
    available_kwh: float, needed_kwh: float, pv_forecast_kwh: Optional[float] = None
) -> bool:
    """True heisst: jetzt laden (z.B. aus dem Netz) statt auf morgige PV zu
    warten.

    Ohne pv_forecast_kwh (keine PV-Prognose-Entitaet konfiguriert): einfacher
    Vergleich, ob der aktuelle Akkustand allein fuer den morgigen Bedarf
    reicht.

    Mit pv_forecast_kwh: die morgen erwartete PV-Erzeugung darf eine Luecke
    schliessen, die der aktuelle Akkustand allein nicht abdeckt -- das ist
    der eigentliche Sinn der Empfehlung ("heute ohne PV nachladen, oder
    reicht es, bis zur PV von morgen zu warten"). `pv_forecast_kwh` ist die
    PV, die DEM AUTO bleibt (Prognose minus Hausverbrauch, siehe
    coordinator.py::_pv_morgen_fuer_auto_kwh()); ohne Hausprofil die rohe
    Prognose fuers ganze Haus."""
    if pv_forecast_kwh is None:
        return available_kwh < needed_kwh
    return (available_kwh + pv_forecast_kwh) < needed_kwh


def remaining_today_kwh(
    weekday_avg_kwh: float, kwh_used_today: float, day_fraction_elapsed: float = 0.0,
) -> float:
    """Rest-Bedarf fuer den heutigen Tag: der Wochentags-Durchschnitt fuer
    HEUTE (siehe weekday_usage_profile_from_totals()) abzueglich der bereits
    heute gefahrenen kWh -- wie viel vom TYPISCHEN Tagesbedarf noch vor einem
    liegt, nicht was heute insgesamt gebraucht wird (das bereits Gefahrene
    ist schon im aktuellen SoC-Verbrauch eingepreist, siehe available_kwh()).
    Nie negativ -- ein Tag, an dem schon mehr als der Schnitt gefahren wurde,
    braucht rechnerisch keinen weiteren Rest (0.0), nicht einen negativen
    "Ueberschuss" (der wuerde in der Summe mit morgen/uebermorgen faelschlich
    den Gesamtbedarf senken).

    `day_fraction_elapsed` (0.0-1.0, Anteil des seit Mitternacht Lokalzeit
    vergangenen Kalendertages, siehe coordinator.py::_day_fraction_
    elapsed()) skaliert den Durchschnitt SELBST mit (1 - day_fraction_
    elapsed), VOR dem Abzug des bereits Verbrauchten -- weicher Abbau ueber
    den Tagesverlauf statt eines fix bis 23:59 geltenden Durchschnitts.
    Produktionsfall 2026-09-23: SoC ~44%, 20 Uhr, bereits 12,5 von
    durchschnittlich 15 kWh Mittwochsbedarf verbraucht -- der flache
    Vergleich zeigte noch 2,5 kWh Restbedarf (loeste unnoetiges Nachladen
    aus), obwohl der Tag praktisch vorbei war. Mit Taper: 15 kWh * (1 -
    20/24) = 2,5 kWh skalierter Durchschnitt, davon 12,5 kWh bereits
    verbraucht abgezogen -> 0 kWh Rest (auf 0 geklammert statt negativ).
    Default 0.0 (kein Abbau) haelt das alte Verhalten bei, wenn keine
    Tageszeit uebergeben wird."""
    day_fraction_elapsed = max(0.0, min(1.0, day_fraction_elapsed))
    tapered_avg = weekday_avg_kwh * (1.0 - day_fraction_elapsed)
    return round(max(0.0, tapered_avg - kwh_used_today), 2)


def net_need_after_pv_kwh(need_kwh: float, pv_forecast_kwh: float) -> float:
    """Reduziert einen Bedarfswert (hier: remaining_today_kwh()) um eine
    erwartete PV-Erzeugung (hier: Rest-Prognose fuer heute) -- generische,
    kleine Funktion, unabhaengig von "heute" oder "morgen", da dieselbe
    Rechnung (Bedarf minus erwartete PV, nie negativ) schon in
    charge_before_pv_decision() implizit steckt, dort aber inline statt als
    wiederverwendbare Funktion. Nie negativ -- mehr erwartete PV als Bedarf
    bedeutet 0 kWh Netzbedarf, nicht einen negativen "Ueberschuss" (der
    wuerde den Gesamtbedarf in einer Summe faelschlich senken)."""
    return round(max(0.0, need_kwh - pv_forecast_kwh), 2)


def weekday_usage_profile_window_kwh(
    profile: dict, start_weekday: int, num_days: int
) -> float:
    """Summe des Wochentags-Bedarfs (siehe weekday_usage_profile_from_totals())
    ueber `num_days` aufeinanderfolgende Tage ab `start_weekday` (0=Montag),
    mit Wraparound ueber die Wochengrenze. Fehlt ein Wochentag im Profil
    (sollte bei vollstaendigem 7-Tage-Profil nicht vorkommen), traegt er 0 bei
    statt zu werfen -- konsistent mit dem "fehlender Tag = 0 kWh"-Verhalten
    von weekday_usage_profile()."""
    total = 0.0
    for i in range(num_days):
        wd = (start_weekday + i) % 7
        total += profile.get(wd, 0.0)
    return round(total, 2)


def normalize_evcc_mode(raw_mode: Optional[str], always_charge: Optional[str]) -> Optional[str]:
    """Uebersetzt evccs seit 0.316.0 (2026-09-22, "Mode Redesign: rename pv
    to smart, replace minpv with always charge", PR #32490) neues Loadpoint-
    Schema zurueck in unser eigenes pv/minpv/now-Vokabular. evcc meldet auf
    dem LESE-Pfad (`/api/state`, dieselbe Quelle wie coordinator.py::
    _current_loadpoint()) seitdem NIE MEHR "pv"/"minpv" -- "pv" wurde zu
    "smart" umbenannt, "minpv" komplett entfernt und durch ein separates
    Loadpoint-Feld `alwaysCharge` (off/on/once) ersetzt. Das SCHREIBEN von
    "pv"/"minpv" bleibt laut PR abwaertskompatibel (wird automatisch auf
    smart+alwaysCharge gemappt) -- nur der Lese-Vergleich (Self-Heal-Drift-
    Erkennung in _async_apply_evcc_mode_control(), sowie die Panel-Anzeige
    des LIVE-evcc-Modus) muss dem folgen, sonst wuerde jeder Vergleich gegen
    unser eigenes geschriebenes "pv"/"minpv" faelschlich immer als
    "unterschiedlich" gelten (evcc meldet ja immer "smart" zurueck).

    "smart" + alwaysCharge "on"/"once" == das alte "minpv" (nie pausieren,
    mindestens Mindestleistung). "smart" + alwaysCharge "off"/None == das
    alte "pv" (reiner Solar-Ueberschuss). Alles andere (z.B. "now"/"off",
    oder falls always_charge fehlt weil eine 0.316.0-Datenquelle das Feld
    einmal nicht liefert) wird unveraendert durchgereicht -- inkl. einer
    ALTEN evcc-Version, die noch direkt "pv"/"minpv" meldet (kein
    always_charge-Feld vorhanden -> faellt auf raw_mode zurueck)."""
    if raw_mode == "smart":
        return "minpv" if always_charge in ("on", "once") else "pv"
    return raw_mode


def determine_evcc_mode(available_kwh: float, min_kwh: float, target_kwh: float) -> str:
    """3-Stufen-Dringlichkeit fuer den evcc-Lademodus, aus dem Vergleich der
    aktuell verfuegbaren Batteriekapazitaet mit dem Nutzungsprofil-basierten
    Mindest- (Rest heute + naechster Tag) und Ziel-Bedarf (Rest heute +
    naechste N Tage, siehe weekday_usage_profile_window_kwh()):

    - available_kwh >= target_kwh -> "pv"    (genug Puffer, reine Solarladung)
    - min_kwh <= available_kwh < target_kwh  -> "minpv" (Mindestleistung + PV)
    - available_kwh < min_kwh -> "now"        (Netzladen erzwingen)

    Erwartet min_kwh <= target_kwh (target deckt einen laengeren Zeitraum ab
    als min per Definition -- siehe coordinator.py::_evcc_mode_targets(), wo
    beide aus demselben monoton nicht-negativen Wochentagsprofil aufsummiert
    werden). Bei Verletzung dieser Annahme (z.B. inkonsistente manuelle
    Werte) gewinnt sicherheitshalber der strengere Fall: ist available_kwh
    < min(min_kwh, target_kwh), ist das Ergebnis immer "now"."""
    lower = min(min_kwh, target_kwh)
    if available_kwh < lower:
        return "now"
    if available_kwh < target_kwh:
        return "minpv"
    return "pv"


def kwh_to_soc_percent(kwh: float, usable_kwh: float) -> Optional[int]:
    """Rechnet einen kWh-Wert in einen ganzzahligen SoC-Prozentsatz um (evcc
    erwartet Min-/Ziel-SoC in Prozent, nicht kWh) -- gerundet, auf 0..100
    geklemmt. None bei usable_kwh <= 0 (Konfigurationsfehler, nicht durch
    Validierung im Config-Flow abgedeckt -- CONF_USABLE_KWH ist dort
    vol.Coerce(float) ohne Untergrenze)."""
    if usable_kwh <= 0:
        return None
    pct = round(kwh / usable_kwh * 100.0)
    return max(0, min(100, pct))


def soc_reached_full_charge(soc: float, threshold: float) -> bool:
    """Ob `soc` den Vollladungs-Schwellwert (VOLLLADUNG_SOC_THRESHOLD)
    erreicht/ueberschritten hat -- viele Fahrzeuge melden nie exakt 100%,
    daher ein Schwellwert knapp darunter statt exakter Gleichheit (siehe
    coordinator.py::_maybe_mark_vollladung_erreicht())."""
    return soc >= threshold


def vollladung_confirm(
    soc: float,
    threshold: float,
    pending_since_ts: Optional[float],
    now_ts: float,
    confirm_s: float,
) -> tuple[bool, Optional[float]]:
    """Bestaetigt eine erreichte Vollladung gegen kurzzeitige SoC-Ausreisser
    (Produktionsvorfall 2026-10-12: ein 2-Sekunden-Wert von 98 % bei
    tatsaechlich 87 % markierte die Vollladung als erledigt). Der SoC muss
    durchgehend `confirm_s` Sekunden >= `threshold` bleiben.

    Rueckgabe (erreicht, neuer pending_since_ts): faellt der SoC unter den
    Schwellwert, verfaellt das Warten (None); der erste Wert darueber startet
    es; ist es lang genug her, ist die Vollladung erreicht (das Warten bleibt
    stehen, solange der SoC oben bleibt). Muss auch ohne neuen Messwert
    regelmaessig aufgerufen werden, weil ein auf 98-100 % stehender SoC keine
    weiteren Meldungen liefert."""
    if not soc_reached_full_charge(soc, threshold):
        return False, None
    if pending_since_ts is None or pending_since_ts > now_ts:
        return False, now_ts
    return (now_ts - pending_since_ts) >= confirm_s, pending_since_ts


def vollladung_nachlauf_aktiv(
    nachlauf: Optional[dict],
    soc: Optional[float],
    now_ts: float,
    max_s: float,
    soc_done: float,
    plugged: Optional[bool] = None,
) -> bool:
    """Ob die Balancing-Vollladung nach dem Erreichen von VOLLLADUNG_SOC_THRESHOLD
    (98 %) noch bis 100 % durchladen soll. `nachlauf` = {"seit_ts", "erzwungen"}
    aus dem Moment des Erreichens. Endet, sobald der SoC `soc_done` (99,5 %)
    erreicht, nach `max_s` Sekunden (manche Fahrzeuge hoeren bei 99 % auf) oder
    wenn das Fahrzeug abgesteckt ist (`plugged` False). Unbekannter SoC: nicht
    aktiv. Rein, ohne Seiteneffekte."""
    if not nachlauf or soc is None:
        return False
    since = nachlauf.get("seit_ts")
    if since is None or soc >= soc_done or now_ts - since > max_s or plugged is False:
        return False
    return True


def weekly_balancing_due(
    last_full_ts: Optional[float], now_ts: float, interval_days: float
) -> bool:
    """Ob eine woechentliche Balancing-Vollladung faellig ist (siehe
    coordinator.py::_evcc_mode_targets()). last_full_ts=None (frische
    Installation, oder noch nie eine Vollladung beobachtet) gilt als
    faellig, damit die erste Balancing-Ladung ueberhaupt stattfinden kann --
    ohne diesen Fall wuerde eine neue Installation nie den fehlenden
    Zeitstempel "einholen" koennen."""
    if last_full_ts is None:
        return True
    return (now_ts - last_full_ts) >= interval_days * 86400.0


def apply_weekly_balancing_override(
    mode: str, target_soc: Optional[int], due: bool, forced: bool = True
) -> tuple[str, Optional[int]]:
    """Ueberstimmt das profilbasierte evcc-Ziel, wenn eine Balancing-
    Vollladung faellig ist (siehe weekly_balancing_due()) -- sonst (mode,
    target_soc) unveraendert. Steuert bewusst NUR Ziel-SoC + Modus, nicht
    WOHER der Ladestrom kommt (PV/Netz/Speicher entscheidet weiterhin evcc
    selbst, siehe const.py::CONF_WEEKLY_FULL_CHARGE_ENABLED). min_soc/min_kwh/
    target_kwh bleiben in _evcc_mode_targets() bewusst die profilbasierten
    Werte -- nur zur Anzeige/Transparenz, nicht das, was tatsaechlich an evcc
    geschrieben wird.

    Zwei Stufen (siehe weekly_balancing_time_ok()):
      - faellig, `forced=False` (Tag noch nicht vorbei): nur das Ziel auf 100
        anheben, den Modus unveraendert lassen. Ueberschuss (PV, voller
        Speicher) wird so schon jetzt ins Auto geladen, ohne dass Netzstrom
        erzwungen wird (der Modus bleibt pv bzw. wird von
        apply_realtime_pv_override() nur bei wirtschaftlich passendem
        Zuschuss auf minpv angehoben). Nutzerfeedback 2026-10-12: bei vollem
        Speicher und Sonne passierte bis zum Abend nichts.
      - faellig, `forced=True` (PV-Tag praktisch vorbei): Ziel 100 + minpv,
        damit die Vollladung sicher fertig wird."""
    if not due:
        return mode, target_soc
    if not forced:
        return mode, 100
    return "minpv", 100


def tomorrow_need_due(
    sonne_unten: Optional[bool],
    local_hour: int,
    earliest_hour: int = 12,
    fallback_hour: int = 18,
) -> bool:
    """Gehoert der Bedarf von morgen schon zum Soll? Nur am Abend: Sonne unten
    UND nicht vor `earliest_hour` (die Nacht nach Mitternacht zaehlt noch zum
    heutigen Tag, nicht als "Abend davor"). Unbekannter Sonnenstand (None):
    ab `fallback_hour`. Tagsueber (Sonne oben) nie."""
    if sonne_unten is None:
        return local_hour >= fallback_hour
    return bool(sonne_unten) and local_hour >= earliest_hour


def weekly_balancing_time_ok(
    pv_rest_heute_kwh: Optional[float],
    now_local_hour: int,
    pv_rest_threshold_kwh: float,
    fallback_hour: int,
    pv_fuer_auto_kwh: Optional[float] = None,
    need_kwh: Optional[float] = None,
    night_end_hour: int = 6,
    margin: float = 1.0,
    pv_morgen_kwh: Optional[float] = None,
) -> bool:
    """Ob eine faellige woechentliche Balancing-Vollladung (siehe
    weekly_balancing_due()) jetzt tatsaechlich erzwungen werden soll (minpv,
    auch aus dem Netz), statt auf PV-Ueberschuss zu warten. Produktions-
    feedback 2026-09-27: eine z.B. um 13:29 faellig gewordene Vollladung
    schnitt bislang sofort den kompletten restlichen Solartag ab, obwohl noch
    reichlich PV zu erwarten war.

    Mit konfigurierter PV-Restprognose fuer heute (siehe coordinator.py::
    _pv_forecast_today_remaining_kwh()) wird erzwungen, wenn
      - der PV-Tag praktisch vorbei ist (`pv_rest_heute_kwh` <=
        `pv_rest_threshold_kwh`, klein statt exakt 0 gegen Prognose-
        Rundungsrauschen) UND die PV, die dem Auto morgen bleibt
        (`pv_morgen_kwh`: Prognose minus erwarteter Hausverbrauch), den
        Bedarf nicht deckt (`need_kwh` x `margin`) bzw. nicht bekannt ist --
        sonst wuerde zwischen Sonnenuntergang und Mitternacht (die Heute-
        Prognose steht dann auf 0 und springt erst um 0 Uhr auf morgen) Netz-
        strom erzwungen, obwohl morgen genug Sonne kaeme, ODER
      - die PV, die dem Auto noch bleibt (`pv_fuer_auto_kwh`, Prognose minus
        Resthausverbrauch), den Bedarf bis 100 % (`need_kwh` x `margin`) nicht
        mehr deckt -- dann bringt Warten nichts (Winter mit kaum PV, oder
        Abend mit zu wenig Restsonne).
    Reicht die PV dagegen aus, wird NICHT erzwungen: auch nachts nicht. Um
    Mitternacht springt die "verbleibend heute"-Prognose auf den neuen Tag;
    deckt dessen PV den Bedarf, darf die Vollladung nachts pausieren und
    morgens per Ueberschuss fertig werden (Nutzerentscheidung 2026-10-12).
    Fehlen `pv_fuer_auto_kwh`/`need_kwh`, gilt nur die erste Bedingung.

    Ohne konfigurierte Entitaet (`pv_rest_heute_kwh=None`) gibt es keine
    Prognose, an der sich das beurteilen liesse; Fallback ist dann die Nacht:
    ab `fallback_hour` (Nutzerentscheidung 2026-09-27: 23 Uhr) bis
    `night_end_hour`, damit eine faellige Vollladung sonst ganz ohne diese
    Entitaet nicht um Mitternacht wieder abbricht."""
    if pv_rest_heute_kwh is not None:
        if pv_rest_heute_kwh <= pv_rest_threshold_kwh:
            if pv_morgen_kwh is not None and need_kwh is not None:
                return pv_morgen_kwh < need_kwh * margin
            return True
        if pv_fuer_auto_kwh is not None and need_kwh is not None:
            return pv_fuer_auto_kwh < need_kwh * margin
        return False
    return now_local_hour >= fallback_hour or now_local_hour < night_end_hour


def normalize_vehicle_label(s: str) -> str:
    """Normalisiert einen Fahrzeug-Bezeichner fuer robustes Matching in
    coordinator.py::_evcc_vehicle_key()/_evcc_vehicle_api_key(): Diakritika/
    Umlaute per Unicode-NFKD-Zerlegung in ASCII transliteriert (z.B.
    "Škoda" -> "Skoda"), Kleinschreibung, und ALLE Nicht-alphanumerischen
    Zeichen (Leerzeichen, Punkte, Bindestriche...) entfernt statt nur
    ersetzt -- macht "ID.3", "ID 3" und "id3" zum identischen "id3"
    (Produktionsvorfall 2026-09-27: falsches Matching bei einem VW iD3
    fuehrte zu einem stillschweigenden Rueckfall auf evccs standortweite
    Lifetime-Statistik statt der praezisen Pro-Fahrzeug-Session-Summe,
    siehe _home_kwh()). Vollstaendiges Entfernen (statt Ersetzen durch
    Leerzeichen) macht die anschliessende Teilstring-Pruefung robuster als
    die vorherige wortweise Teilmengen-Pruefung, ohne sie zu ersetzen: die
    Wortreihenfolge in Hersteller+Modell-Kombinationen bleibt erhalten, ein
    zusammenhaengender Titel wie "eRifter" bleibt weiterhin als Teilstring
    von "peugeot erifter" -> "peugeoterifter" auffindbar."""
    ascii_s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_s.lower())


# Mindestlaenge (normalisierte Zeichen) des KUERZEREN Vergleichsstrings beim
# Teilstring-Abgleich evcc-Titel <-> eigener Fahrzeugname (siehe
# match_evcc_vehicle()): kurze Strings wie "id" oder "e" wuerden sonst fast
# jeden Titel treffen. 3 laesst echte Kurztitel wie "ID3", "EV6" oder "Zoe"
# noch zu.
EVCC_VEHICLE_MATCH_MIN_LEN = 3


@dataclass(frozen=True)
class EvccVehicleMatch:
    """Ergebnis von match_evcc_vehicle(). `status`: "treffer" (genau ein
    Fahrzeug, `key`/`title` gesetzt), "kein_treffer", "mehrdeutig" (mehrere
    gleichrangige Treffer, `kandidaten` = deren Titel) oder "keine_fahrzeuge"
    (evcc kennt ueberhaupt keins). `kandidaten` ist bei "kein_treffer"/
    "keine_fahrzeuge" die Liste ALLER evcc-Titel (fuer die Fehlermeldung:
    "evcc kennt: ..."), bei "mehrdeutig" nur die passenden."""
    status: str
    key: Optional[str] = None
    title: Optional[str] = None
    kandidaten: tuple = ()
    erwartet_roh: str = ""
    erwartet_norm: str = ""


def match_evcc_vehicle(vehicles: dict, erwartet: Optional[str]) -> EvccVehicleMatch:
    """Ordnet den erwarteten Fahrzeugnamen (konfigurierter evcc-Fahrzeugname
    bzw. "Hersteller Modell") einem Fahrzeug aus evccs `vehicles{}`
    (Schluessel -> Dict mit "title", siehe /api/state) zu. Reine Funktion,
    gemeinsame Grundlage fuer coordinator.py::_evcc_vehicle_api_key() (Schluessel
    fuer die Schreib-API) und _evcc_vehicle_key() (Titel fuer die Sessions) --
    beide Pfade duerfen nie unterschiedlich entscheiden.

    Reihenfolge: (1) EXAKTER Treffer nach normalize_vehicle_label() gewinnt
    -- auch wenn daneben Teilstring-Treffer existieren; mehrere exakte Treffer
    gelten als mehrdeutig. (2) Sonst Teilstring in BEIDE Richtungen (evcc-Titel
    im eigenen Namen ODER eigener Name im evcc-Titel: evcc "Peugeot e-Rifter"
    gegen eigenes "e-Rifter" traf frueher nicht, weil nur die erste Richtung
    geprueft wurde), wobei der kuerzere normalisierte String mindestens
    EVCC_VEHICLE_MATCH_MIN_LEN Zeichen haben muss. Mehrere Teilstring-Treffer
    werden NICHT geraten (kein "erster gewinnt"), sondern als "mehrdeutig"
    gemeldet. Bewusst KEIN Rueckfall "evcc kennt genau ein Fahrzeug -> das":
    zwei EV-Assistant-Eintraege an einem evcc mit einem Fahrzeug wuerden sonst
    in dasselbe Fahrzeug schreiben."""
    erwartet_roh = (erwartet or "").strip()
    erwartet_norm = normalize_vehicle_label(erwartet_roh)
    eintraege = []
    for key, veh in (vehicles or {}).items():
        title = (veh or {}).get("title") if isinstance(veh, dict) else None
        if not title:
            continue
        eintraege.append((key, title, normalize_vehicle_label(title)))
    alle_titel = tuple(title for _, title, _ in eintraege)
    if not eintraege:
        return EvccVehicleMatch("keine_fahrzeuge", erwartet_roh=erwartet_roh, erwartet_norm=erwartet_norm)
    if erwartet_norm:
        exakt = [(k, t) for k, t, n in eintraege if n and n == erwartet_norm]
        if len(exakt) == 1:
            return EvccVehicleMatch("treffer", exakt[0][0], exakt[0][1], (exakt[0][1],), erwartet_roh, erwartet_norm)
        if len(exakt) > 1:
            return EvccVehicleMatch("mehrdeutig", None, None, tuple(t for _, t in exakt), erwartet_roh, erwartet_norm)
        teil = [
            (k, t) for k, t, n in eintraege
            if n and min(len(n), len(erwartet_norm)) >= EVCC_VEHICLE_MATCH_MIN_LEN
            and (n in erwartet_norm or erwartet_norm in n)
        ]
        if len(teil) == 1:
            return EvccVehicleMatch("treffer", teil[0][0], teil[0][1], (teil[0][1],), erwartet_roh, erwartet_norm)
        if len(teil) > 1:
            return EvccVehicleMatch("mehrdeutig", None, None, tuple(t for _, t in teil), erwartet_roh, erwartet_norm)
    return EvccVehicleMatch("kein_treffer", None, None, alle_titel, erwartet_roh, erwartet_norm)


def blended_charge_price(
    surplus_w: float, wallbox_min_power_w: float, feedin_price: float, grid_price: float,
) -> float:
    """Mischpreis (pro kWh, dieselbe Waehrung/Einheit wie `feedin_price`/
    `grid_price`, i.d.R. EUR/kWh) einer Mindestleistungs-Ladesession, bei
    der `surplus_w` aus PV-Ueberschuss kommt und der Rest bis zur
    Mindestladeleistung aus dem Netz zugeschossen wird (siehe
    apply_realtime_pv_override()). PV-Strom ist dabei NICHT kostenlos --
    er kostet die entgangene Einspeiseverguetung (`feedin_price`), die man
    stattdessen fuer den eingespeisten Ueberschuss bekommen haette
    (Nutzerkorrektur 2026-09-24: "kostenlos aus pv ist ja nicht richtig,
    auch pv strom kosten die verlorene einspeiseverguetung"). `surplus_w`
    wird auf [0, wallbox_min_power_w] geklemmt -- ueberschuessiger
    Ueberschuss darueber hinaus zaehlt fuer DIESE Session nicht mit (siehe
    Aufrufer, der ohnehin nur bei surplus_w < wallbox_min_power_w
    aufruft)."""
    surplus_w = max(0.0, min(surplus_w, wallbox_min_power_w))
    grid_topup_w = wallbox_min_power_w - surplus_w
    return round((surplus_w * feedin_price + grid_topup_w * grid_price) / wallbox_min_power_w, 4)


def home_charging_tick_split(
    pv_delta_kwh: Optional[float], haus_delta_kwh: Optional[float], auto_delta_kwh: Optional[float],
) -> Optional[tuple[float, float]]:
    """Ein Tick der Solar-/Netz-Aufteilung einer laufenden Heim-Ladesession
    OHNE evcc (Nutzeranforderung 2026-09-27: "gleiche Kosten ermitteln wie
    evcc es macht, genauso richtig -- sonst macht das keinen Sinn", KEINE
    grobe Naeherung) -- siehe coordinator.py::_process_home_tick(), dort bei
    jeder Aktualisierung von PV-Erzeugung, Hausverbrauch (ohne Auto) oder
    Wallbox-Energiezaehler waehrend einer laufenden Session aufgerufen, mit
    dem jeweiligen Delta seit dem letzten Tick.

    verfuegbarer_ueberschuss = max(0, pv_delta - haus_delta)
    solar_fuer_auto = min(auto_delta, verfuegbarer_ueberschuss)
    netz_fuer_auto = auto_delta - solar_fuer_auto

    None bei fehlendem Sensorwert (z.B. Entity kurzzeitig unavailable) --
    der Aufrufer soll diesen einen Tick dann ueberspringen (Anker NICHT
    weiterschieben), statt mit einem erfundenen Wert weiterzurechnen.
    `auto_delta_kwh <= 0` (kein Ladefortschritt seit dem letzten Tick, z.B.
    reine PV-/Hausverbrauchs-Aenderung ohne Auto-Beitrag) liefert (0, 0)
    statt None -- ein gueltiger, nur leerer Tick."""
    if pv_delta_kwh is None or haus_delta_kwh is None or auto_delta_kwh is None:
        return None
    if auto_delta_kwh <= 0:
        return (0.0, 0.0)
    verfuegbarer_ueberschuss = max(0.0, pv_delta_kwh - haus_delta_kwh)
    solar_fuer_auto = min(auto_delta_kwh, verfuegbarer_ueberschuss)
    return (round(solar_fuer_auto, 4), round(auto_delta_kwh - solar_fuer_auto, 4))


def min_solar_share_price_ceiling(
    min_solar_share_pct: float, feedin_price: float, grid_price: float,
) -> float:
    """Uebersetzt einen Mindest-Solaranteil (Prozent, 0-100) in die
    entsprechende Mischpreis-Obergrenze fuer apply_realtime_pv_override()
    (siehe blended_charge_price()) -- DYNAMISCH aus evccs eigenen LIVE-
    Tarifen berechnet, nicht als einmalig eingetragener EUR/kWh-Wert
    (Nutzerwunsch 2026-09-24: "wenn doch die einspeiseverguetung und
    netzbezugskosten vorhanden sind, dann kann es doch automatisch
    berechnet werden ... bleibt es dynamisch, wenn man den
    netzkostensensor zentral aendert" -- siehe CONF_EVCC_REALTIME_
    OVERRIDE_MIN_SOLAR_SHARE-Kommentar in const.py). Ein Mindest-
    Solaranteil von z.B. 50% heisst: der Mischpreis darf hoechstens dem
    Preis bei GENAU 50% Solaranteil entsprechen -- linear interpoliert
    zwischen `grid_price` (0% Solaranteil) und `feedin_price` (100%
    Solaranteil). `min_solar_share_pct` wird auf [0, 100] geklemmt."""
    share = max(0.0, min(100.0, min_solar_share_pct)) / 100.0
    return round(grid_price - share * (grid_price - feedin_price), 4)


def cap_surplus_to_generation(pv_surplus_w: float, pv_power_w: Optional[float]) -> float:
    """Deckelt den aus -gridPower abgeleiteten "Ueberschuss" auf die echte
    PV-Erzeugung: Exportiert der Hausspeicher mehr, als das Haus braucht
    (z.B. 3 kW Entladung, 38 W PV, ~700 W Netzeinspeisung in der
    Daemmerung), ist das KEIN PV-Ueberschuss -- die Hochstufung auf "minpv"
    startete sonst eine Ladung, die faktisch aus Speicher und Netz kam, und
    der Solaranteil/Mischpreis wurde auf Speicherstrom gerechnet (Vorfall
    2026-10-19, siehe apply_realtime_pv_override()). Ohne PV-Messung
    (None) unveraendert. Negative Werte bleiben unveraendert."""
    if pv_power_w is None:
        return pv_surplus_w
    return min(pv_surplus_w, max(0.0, pv_power_w))


def apply_realtime_pv_override(
    base_mode: str,
    pv_surplus_w: float,
    wallbox_min_power_w: float,
    hysteresis_w: float = 100.0,
    last_effective_mode: Optional[str] = None,
    feedin_price: Optional[float] = None,
    grid_price: Optional[float] = None,
    max_blended_price: Optional[float] = None,
    pv_power_w: Optional[float] = None,
    min_surplus_share_pct: float = 0.0,
) -> str:
    """Zweite, schnellere Entscheidungsebene ueber determine_evcc_mode()/
    apply_weekly_balancing_override() (deren Ergebnis hier als `base_mode`
    reinkommt): hebt "pv" auf "minpv" an, wenn der AKTUELLE PV-Ueberschuss
    zwar positiv, aber unter der Mindestladeleistung der Wallbox liegt --
    in reinem "pv"-Modus wuerde die Wallbox dann gar nicht laden und der
    Ueberschuss ungenutzt ins Netz gehen (siehe coordinator.py::
    _evcc_realtime_pv_surplus_w()). Greift NUR bei base_mode == "pv" --
    "now"/"minpv" kommen bereits von der (strengeren) Tages-Logik und
    werden nie abgeschwaecht, nur die pv->minpv-Richtung ist erlaubt.

    Hysterese gegen Flattern (Aufruf ca. alle _EVCC_POLL_INTERVAL_S, siehe
    coordinator.py): `last_effective_mode` ist das beim letzten Aufruf
    zurueckgegebene (oder tatsaechlich an evcc geschriebene) Ergebnis.
    - War es NICHT "minpv" (noch kein Override aktiv, oder base_mode war
      zuletzt selbst schon minpv/now): ein Override schaltet erst bei
      pv_surplus_w < wallbox_min_power_w ein (unterer Rand).
    - War es "minpv": ein Rueckschalten auf "pv" erst bei
      pv_surplus_w >= wallbox_min_power_w + hysteresis_w (oberer Rand,
      deutlich ueber der Schwelle). Dazwischen (wallbox_min_power_w <=
      pv_surplus_w < wallbox_min_power_w + hysteresis_w) bleibt der
      zuletzt aktive Zustand einfach bestehen -- ohne dieses Totband
      wuerde ein PV-Ueberschuss, der knapp um die Schwelle schwankt
      (Wolken, kurze Verbraucher-Spitzen im Haus), den Modus im
      Minutentakt hin- und herspringen lassen.

    Optionale wirtschaftliche Kappung (Nutzerwunsch 2026-09-24: "ich
    würde schon netzstrom dazu nehmen, aber nur wenn wirtschaftlich
    passt"): wird ein Netz-Zuschuss noetig (jeder ansonsten "minpv"-
    Kandidat), UND sind alle drei `feedin_price`/`grid_price`/
    `max_blended_price` gesetzt, wird der resultierende Mischpreis (siehe
    blended_charge_price()) gegen `max_blended_price` geprueft -- liegt
    er darueber, bleibt es bei "pv" (Ueberschuss wird stattdessen
    eingespeist), statt trotzdem teuren Netzstrom zuzukaufen. Fehlt
    einer der drei Werte (z.B. evcc meldet gerade keine Tarife, oder die
    Option ist nicht konfiguriert), bleibt das Verhalten unveraendert
    (reine Watt-Schwelle wie zuvor) -- rein additiv, Default aus.

    Zwei Schutzbedingungen gegen Bilanzrauschen (nachts/Daemmerung
    reichen wenige Watt -gridPower, um sonst ~1,4 kW Netzstrom zu ziehen,
    Vorfall 0.93.4):
    - Erzeugungs-Gate: ist `pv_power_w` bekannt und <= 0, wird nicht
      hochgestuft. None (kein PV-Zaehler in evcc) = altes Verhalten.
    Der Ueberschuss wird seit 0.99.60 auf die echte PV-Leistung gedeckelt
    (cap_surplus_to_generation()): -gridPower enthaelt auch Strom, den der
    Hausspeicher ins Netz exportiert. Vorfall 2026-10-19 (Daemmerung, 38 W
    PV, Speicher entlaedt 3 kW, ~700 W Export): der "Ueberschuss" stufte
    alle paar Minuten auf "minpv" hoch, das Auto lud in ~4-Minuten-Schueben
    aus Speicher und Netz, und Mindestanteil/Preis-Kappung rechneten auf
    Speicherstrom. Mindestanteil, Totband und Preis-Kappung sehen jetzt nur
    noch echten PV-Strom; ein Speicherexport allein stuft nie hoch.
    - Mindestanteil: Hochstufen erst ab pv_surplus_w >= min_surplus_share_pct
      /100 * wallbox_min_power_w. War der letzte Modus "minpv", bleibt er bis
      pv_surplus_w < Schwelle - hysteresis_w (nie unter 0).
    Die Preis-Kappung gilt zusaetzlich (die strengere gewinnt)."""
    if base_mode != "pv":
        return base_mode
    pv_surplus_w = cap_surplus_to_generation(pv_surplus_w, pv_power_w)
    if pv_surplus_w <= 0:
        return "pv"
    if pv_power_w is not None and pv_power_w <= 0:
        return "pv"
    min_surplus_w = max(0.0, min_surplus_share_pct) / 100.0 * wallbox_min_power_w
    if last_effective_mode == "minpv":
        if pv_surplus_w < max(0.0, min_surplus_w - hysteresis_w):
            return "pv"
        candidate = "pv" if pv_surplus_w >= wallbox_min_power_w + hysteresis_w else "minpv"
    else:
        if pv_surplus_w < min_surplus_w:
            return "pv"
        candidate = "pv" if pv_surplus_w >= wallbox_min_power_w else "minpv"
    if (
        candidate == "minpv"
        and feedin_price is not None
        and grid_price is not None
        and max_blended_price is not None
    ):
        price = blended_charge_price(pv_surplus_w, wallbox_min_power_w, feedin_price, grid_price)
        if price > max_blended_price:
            return "pv"
    return candidate


def apply_opportunistic_surplus_target(
    mode: str,
    target_soc: Optional[int],
    pv_surplus_w: Optional[float],
    pv_power_w: Optional[float],
    was_active: bool,
    pending_since_ts: Optional[float],
    now_ts: float,
    min_hold_s: float,
    ceiling_soc: int = 100,
    sonne_unten: Optional[bool] = None,
) -> tuple[Optional[int], bool, Optional[float]]:
    """Hebt target_soc voruebergehend auf `ceiling_soc` an, wenn Modus "pv"
    ist (Tagesbedarf laut Profil bereits gedeckt, siehe determine_evcc_mode())
    UND ueberhaupt echter, positiver PV-Ueberschuss da ist -- ohne diese
    Anhebung wuerde evccs eigene limitSoc-Kappung jeden ueber den Tagesbedarf
    hinausgehenden Ueberschuss ungenutzt Richtung Netz/Speicher durchlassen
    (Nutzerfrage 2026-09-20: "was passiert wenn min soc erreicht wurde und
    doch pv ueberschuss vorhanden ist?"). Bewusst nur bei mode == "pv", nie
    bei "minpv"/"now" -- dort ist der Tagesbedarf selbst noch nicht gedeckt,
    eine Anhebung dort waere keine Ueberschuss-Nutzung mehr, sondern eine
    Verschaerfung der Tages-Logik selbst.

    Schwelle bewusst pv_surplus_w > 0, NICHT erst ab wallbox_min_power_w:
    reicht der Ueberschuss allein nicht fuer reines PV-Laden (z.B. 1280W bei
    1400W Wallbox-Mindestleistung, Nutzerbeispiel 2026-09-20), uebernimmt die
    bereits bestehende apply_realtime_pv_override()-Ebene automatisch die
    Hochstufung auf "minpv" (kleiner Netz-Zuschuss nur fuer die Differenz zur
    Mindestleistung) -- dieselbe Kompromisslogik, die fuer die Vor-Ziel-Phase
    schon gilt, wird hier bewusst identisch weitergefuehrt (Nutzerentscheidung
    2026-09-20: "minpv-Ergaenzung bauen" statt den Rest-Ueberschuss ungenutzt
    einspeisen zu lassen).

    Zeitbasiertes Debouncing statt eines reinen Leistungs-Totbands wie bei
    apply_realtime_pv_override(): Produktionsdaten vom 2026-09-19 zeigten
    PV-Ueberschuss-Spruenge von mehreren kW innerhalb einer Minute (schnell
    ziehende Wolken, sowie ein Hausspeicher-Vollladeereignis) -- ein reines
    Leistungsband, egal wie breit, kann solche Spruenge nicht abfangen.
    target_soc ist hier aber (anders als der reine Modus-Wechsel bei
    apply_realtime_pv_override()) die tatsaechliche evcc-Ladegrenze -- ein
    haeufiger Wechsel wuerde also echtes Start/Stopp-Klappern an der Wallbox
    bedeuten, nicht nur einen belanglosen Modus-Sensorwert. Ein Wechsel
    (aktiv<->inaktiv) wird daher erst uebernommen, wenn die neue Bedingung
    durchgaengig seit mindestens `min_hold_s` angefragt wird (`pending_
    since_ts` haelt den Zeitpunkt fest, seit dem der Wechsel ansteht; wird
    er vorher wieder hinfaellig, verfaellt der Timer -- kein "Punktesammeln"
    ueber mehrere kurze Ausschlaege).

    Rueckgabe (effektives target_soc, ist_aktiv, neuer pending_since_ts) --
    die letzten beiden vom Aufrufer als was_active/pending_since_ts in den
    naechsten Aufruf zurueckzureichen (siehe coordinator.py::
    _evcc_mode_targets(), dort als Instanzattribut gehalten). `was_active`
    wird zeitlich begrenzt persistiert (siehe restore_surplus_target_active()):
    ein Start bei "nicht aktiv" ist NICHT neutral, wenn gerade geladen wird --
    der erste Zyklus nach einem Reload/Neustart schriebe das rohe Profilziel
    als evcc-Ladegrenze, liegt der Fahrzeug-SoC darueber, stoppt evcc sofort
    (Wiederanhebung fruehestens nach min_hold_s plus evccs eigener
    Enable-Verzoegerung; Issue #27). `pending_since_ts` bleibt bewusst
    fluechtig: der Wechsel-Timer startet nach einem Reload neu.

    `pv_power_w` (echte PV-Erzeugung, NICHT die aus gridPower abgeleitete
    pv_surplus_w) ist ein zusaetzliches, notwendiges Gate: pv_surplus_w ist
    lediglich -gridPower (siehe coordinator.py::_evcc_realtime_pv_surplus_w()-
    Docstring) -- bei exakt 0 W echter PV-Erzeugung (Nacht) kann dieser
    Wert trotzdem durch reines Mess-/Rundungsrauschen der Speicher-Haus-
    Bilanz fuer Minuten am Stueck leicht positiv sein (Produktionsvorfall
    2026-09-21, ca. 21:13-21:18 Uhr: 3-13W "Ueberschuss" bei tatsaechlich
    0 W PV-Leistung, fuehrte zu einer echten Ladesession ueber >1,5kW
    Netzbezug -- das genaue Gegenteil von "nur Solar-Ueberschuss nutzen").
    Ohne dieses Gate wuerde reines Bilanzrauschen dieselbe Anhebung ausloesen
    wie echter (wenn auch geringer) Solarertrag. None (kein evcc-State) wird
    wie 0 behandelt -- konservativ nicht aktivieren.

    Halten bei Wolken (0.99.56): ist die Anhebung bereits aktiv, endet sie
    NICHT mehr bei pv_surplus_w <= 0, solange der Basismodus "pv" ist und
    echte PV-Leistung (pv_power_w > 0) anliegt -- im Modus pv laedt evcc ohne
    Ueberschuss ohnehin nicht, ein Absenken des Ziels waere dort nur ein
    Stopp mit mindestens min_hold_s plus evccs Einschaltverzoegerung bis zur
    Wiederanhebung. Der Phantom-Ueberschuss bei 0 W PV (Vorfall 0.93.4) ist
    seit 0.99.55 am Echtzeit-Override abgesichert. Absenken:
    - sofort, wenn `sonne_unten` True ist oder der Basismodus nicht mehr
      "pv" ist;
    - nach min_hold_s durchgehend, wenn pv_power_w <= 0 oder None ist
      (wie bisher, kein Punktesammeln).
    `sonne_unten` None (unbekannt) verhaelt sich wie "Sonne oben".
    Die Aktivierung ist unveraendert."""
    raw_ok = (
        mode == "pv"
        and target_soc is not None
        and target_soc < ceiling_soc
        and pv_surplus_w is not None
        and pv_surplus_w > 0
        and pv_power_w is not None
        and pv_power_w > 0
    )
    if was_active:
        pv_da = pv_power_w is not None and pv_power_w > 0
        if sonne_unten is True or mode != "pv":
            was_active, pending_since_ts = False, None
            raw_ok = False
        else:
            raw_ok = pv_da  # Halten: unabhaengig von Ueberschuss und Ziel < Deckel
    if raw_ok == was_active:
        pending_since_ts = None  # im Einklang -- kein Wechsel ansteht
    elif pending_since_ts is None:
        pending_since_ts = now_ts  # neu anstehender Wechsel -- Timer starten
    elif now_ts - pending_since_ts >= min_hold_s:
        was_active = raw_ok  # Wechsel lang genug angefragt -- uebernehmen
        pending_since_ts = None
    # max() statt nur ceiling_soc: ein hoeheres Ziel (z. B. 100 % der
    # faelligen Balancing-Vollladung) darf durch die Anhebung nie gesenkt werden.
    effective_target_soc = (
        max(ceiling_soc, target_soc) if was_active and target_soc is not None
        else ceiling_soc if was_active else target_soc
    )
    return effective_target_soc, was_active, pending_since_ts


def pv_mode_target(mode: str, target_soc: Optional[int], ceiling_soc: int) -> Optional[int]:
    """Im Basismodus "pv" ist das evcc-Ladeziel immer `ceiling_soc` (das
    eingestellte maximale Ziel-SoC), nie darunter: evcc laedt im Modus pv ohne
    Ueberschuss ohnehin nicht, ein mit dem Bedarf schrumpfendes Ziel waere dort
    nur Schreib-Rauschen und wuerde bei Wolken eine laufende Ladung stoppen.
    Ein hoeheres Ziel (z. B. Balancing 100 %) bleibt (max()). Andere Basismodi
    (minpv/now) und target_soc None bleiben unveraendert."""
    if mode != "pv" or target_soc is None:
        return target_soc
    return max(ceiling_soc, target_soc)


def sticky_min_soc(
    new_min_soc: Optional[int],
    last_min_soc: Optional[int],
    unchanged_otherwise: bool,
    threshold: int = 5,
) -> Optional[int]:
    """Schreib-Gate fuer min_soc: bleibt ein neuer Wert weniger als
    `threshold` Prozentpunkte vom zuletzt geschriebenen entfernt, gilt der
    alte weiter (kein Schreibvorgang wegen 1-%-Schritten der Bedarfsrechnung).
    Nur wenn sonst nichts zu schreiben ist (`unchanged_otherwise`: Modus und
    Ziel gleich) und weder alter noch neuer Wert None oder 0 ist -- der
    Wechsel von/nach 0 (kein Min-SoC) bedeutet etwas anderes und wird immer
    geschrieben."""
    if (
        not unchanged_otherwise
        or new_min_soc is None
        or last_min_soc is None
        or new_min_soc == 0
        or last_min_soc == 0
    ):
        return new_min_soc
    return last_min_soc if abs(new_min_soc - last_min_soc) < threshold else new_min_soc


def restore_surplus_target_active(
    persisted_active: object,
    persisted_ts: object,
    now_ts: float,
    max_age_s: float,
) -> bool:
    """Ob der persistierte Zustand der Ueberschuss-Zielanhebung (siehe
    apply_opportunistic_surplus_target()) nach einem Reload/Neustart
    wiederhergestellt wird (Issue #27: sonst bricht eine laufende PV-Ladung
    ab, weil der erste Zyklus das rohe Profilziel als evcc-Limit schreibt).

    Nur wenn das Flag selbst als aktiv gespeichert wurde UND der Zeitstempel
    seiner letzten Auffrischung eine endliche Zahl ist und hoechstens
    `max_age_s` zurueckliegt. Alles andere -- nicht aktiv, fehlender/
    ungueltiger Zeitstempel (bool zaehlt nicht als Zahl), Zeitstempel in der
    Zukunft (Uhrsprung) oder zu alt -- ergibt konservativ False, also das
    bisherige Verhalten (Start bei "nicht aktiv")."""
    if persisted_active is not True:
        return False
    if isinstance(persisted_ts, bool) or not isinstance(persisted_ts, (int, float)):
        return False
    if not math.isfinite(persisted_ts):
        return False
    age = now_ts - float(persisted_ts)
    return 0.0 <= age <= max_age_s


def vehicle_discharge_update(
    reference_soc: Optional[float],
    new_soc: float,
    usable_kwh: float,
    noise_pct: float,
    ts: float,
    pending_soc: Optional[float],
    pending_since: Optional[float],
    confirm_seconds: float,
) -> tuple:
    """Ratchet-Verfolgung des GESAMTEN Netto-Verbrauchs aus dem Live-SoC-
    Verlauf -- Fahren UND Standby-/Vampire-Drain zaehlen gleichermassen mit,
    anders als die Fahrtenbuch-basierte weekday_usage_profile_from_totals()
    (dort NUR der wahrend einer erkannten Fahrt gemessene delta_soc, siehe
    dortigen Docstring). Grund: mehrere kurze Fahrten hintereinander zeigen
    bei nur grob/verzoegert meldendem SoC (z.B. 1%-Schritte) oft 0% Delta je
    einzelner Fahrt, waehrend der Rueckgang tatsaechlich zeitversetzt
    zwischen den Fahrten (im Stand) gemeldet wird -- dort landet er weder in
    einer Fahrt noch sonstwo, geht also komplett verloren. Fuers
    Nutzungsprofil/die evcc-Steuerung (siehe coordinator.py::
    _evcc_mode_targets()) zaehlt aber nur "wie viel wird die Batterie bis
    zur naechsten Ladung insgesamt verlieren", unabhaengig von der Ursache
    -- ein separater, direkt aus jedem SoC-Messwert gespeister Akkumulator
    erfasst das vollstaendig, ohne die einzelnen Fahrtenbuch-Eintraege (dort
    bewusst NUR Fahranteil, siehe deren eigene Verwendung z.B. fuer den
    Fahrverbrauchs-Schnitt) zu verfaelschen.

    Symmetrische Rauschtoleranz wie ChargeDetector._peak_soc-Tracking
    (bewusst derselbe `noise`-Wert, siehe CONF_NOISE): `reference_soc` ist
    der zuletzt BESTAETIGTE Pegel. Ein neuer Wert innerhalb `noise_pct`
    darum wird ignoriert (weder Verbrauch gebucht noch reference bewegt) --
    mehrere kleine Rauschschritte in dieselbe Richtung summieren sich daher
    trotzdem korrekt auf, sobald sie zusammen `noise_pct` uebersteigen,
    statt bei jedem einzelnen Tick einzeln verworfen zu werden. Ein
    bestaetigter ANSTIEG (> reference_soc + noise_pct, jede Ladung
    unabhaengig vom Ort) hebt die reference sofort an, ohne Verbrauch zu
    buchen und verwirft einen etwaig laufenden Rueckgangs-Kandidaten
    (siehe unten) -- ein Ausreisser, der sich nicht bestaetigt, hinterlaesst
    so keine Spur.

    `reference_soc=None` (allererster Aufruf, z.B. nach Einrichtung/Neustart
    ohne persistierten Zustand) initialisiert nur, ohne etwas zu buchen --
    ohne Referenzpunkt gibt es nichts zu vergleichen.

    Ein bestaetigter RUECKGANG (< reference_soc - noise_pct) wird NICHT
    mehr sofort gebucht, sondern erst als `pending_soc`/`pending_since`
    vorgemerkt -- gebucht wird erst, wenn ein SPAETERER Messwert nahe
    (innerhalb noise_pct) am Kandidaten liegt UND mindestens
    `confirm_seconds` seit dessen erstem Auftreten vergangen sind. Weicht
    ein Folgewert selbst wieder vom Kandidaten ab (aber immer noch ein
    Rueckgang), startet das Bestaetigungsfenster fuer DIESEN neuen
    Kandidaten neu.

    Grund: manche Fahrzeug-APIs liefern kurzzeitige (Sekundenbruchteile bis
    wenige Sekunden), stark abweichende SoC-Ausreisser (in der Praxis
    beobachtet: z.B. 68% -> 37% fuer 2 Sekunden, danach sofortige Rueckkehr
    auf den echten Wert). Die urspruengliche Annahme dieser Funktion (ein
    solcher Ausreisser wuerde sich beim naechsten normalen Messwert von
    selbst als gleich falscher ANSTIEG wieder ausgleichen, "kein
    dauerhafter Schaden") war FALSCH: ein Anstieg hebt nur die reference
    wieder an, bucht aber keine negative Korrektur -- der einmal gebuchte
    Fantasie-Verbrauch blieb in vehicle_discharge_kwh_total dauerhaft
    eingebrannt (siehe Produktionsvorfall 2026-09-02ff, dort teils Faktor
    10-20x des tatsaechlichen Fahrtenbuch-Verbrauchs an betroffenen Tagen).
    Das Bestaetigungsfenster verhindert das: ein isolierter Ausreisser, dem
    keine zweite, nahe Messung folgt, wird nie gebucht.

    Liefert (neue reference_soc, in diesem Schritt gebuchte kWh, neuer
    pending_soc, neues pending_since) -- die letzten beiden muss der
    Aufrufer bis zum naechsten Aufruf persistieren (siehe coordinator.py::
    _update_vehicle_discharge())."""
    if reference_soc is None:
        return new_soc, 0.0, None, None
    if new_soc > reference_soc + noise_pct:
        return new_soc, 0.0, None, None
    if new_soc >= reference_soc - noise_pct:
        return reference_soc, 0.0, None, None
    if pending_soc is None or abs(new_soc - pending_soc) > noise_pct:
        return reference_soc, 0.0, new_soc, ts
    if ts - pending_since >= confirm_seconds:
        drop = reference_soc - new_soc
        return new_soc, round(drop / 100.0 * usable_kwh, 4), None, None
    return reference_soc, 0.0, pending_soc, pending_since


def house_weekday_usage_profile(weekday_kwh_totals: dict, weekday_day_counts: dict) -> Optional[dict]:
    """Durchschnittlicher Haus-Verbrauch (inkl. optionaler Speicherladung, je
    nachdem was in weekday_kwh_totals einfliesst -- siehe coordinator.py::
    _update_house_usage_profile()) je Wochentag (0=Montag..6=Sonntag), aus
    den seit Aktivierung gesammelten Tages-Totalen. Deutlich einfacher als
    weekday_usage_profile_from_totals() (Fahrzeug): kein exact/estimate-
    Split, da ein einzelner kombinierter kumulativer Zaehler die einzige
    Quelle ist. Anders als beim Fahrzeug-Pendant wird ein noch nie
    beobachteter Wochentag NICHT als 0 kWh angenommen, sondern fehlt im
    Ergebnis-dict -- "noch keine Daten" ist etwas anderes als "kein
    Verbrauch". None, wenn ueberhaupt noch kein einziger Wochentag
    beobachtet wurde (z.B. am Tag der Aktivierung, vor dem ersten
    taeglichen Rollover)."""
    if not weekday_day_counts:
        return None
    result = {}
    for wd in range(7):
        key = str(wd)
        count = weekday_day_counts.get(key, 0)
        if count > 0:
            result[wd] = round(weekday_kwh_totals.get(key, 0.0) / count, 2)
    return result or None


# ----- Gleitendes Fenster der letzten N Tage je Wochentag ------------------
# Ersetzt fuer NEUE Buchungen den Lebenszeit-Durchschnitt oben (Nutzerwunsch
# 2026-09-23: "recency-gewichtung ... passt sich schneller an geaendertes
# fahrverhalten an" -- ein reiner Lebenszeit-Schnitt bewegt sich nach
# Monaten Laufzeit kaum noch). Datenmodell: {"0".."6": [{"date":
# "YYYY-MM-DD", "kwh": float}, ...]}, aufsteigend nach Datum, auf die
# letzten `window` Eintraege gekappt -- die Liste selbst ist gleichzeitig
# Summe UND Nenner (kein separater Tageszaehler mehr noetig), und macht die
# rueckwirkende Urlaubskorrektur trivial (siehe remove_weekday_day():
# einzelnen Eintrag per Datum entfernen statt eine Lebenszeit-Summe
# zurueckzurechnen).

def weekday_profile_from_recent_days(weekday_days: dict) -> Optional[dict]:
    """Durchschnitt je Wochentag aus dem gleitenden Fenster (siehe oben)
    statt eines Lebenszeit-Durchschnitts. Ein noch nie beobachteter
    Wochentag fehlt im Ergebnis (analog house_weekday_usage_profile()),
    statt 0 kWh anzunehmen. None, wenn ueberhaupt kein Wochentag
    Eintraege hat."""
    if not weekday_days:
        return None
    result = {}
    for wd in range(7):
        days = weekday_days.get(str(wd)) or []
        if days:
            result[wd] = round(sum(d["kwh"] for d in days) / len(days), 2)
    return result or None


def append_recent_weekday_day(
    weekday_days: dict, weekday: int, date_iso: str, kwh: float, window: int,
) -> dict:
    """Bucht `kwh` fuer `date_iso` in die Liste seines Wochentags --
    ADDIERT zu einem bereits vorhandenen Eintrag fuer DASSELBE Datum
    (statt ihn zu ersetzen oder zu duplizieren), damit mehrere Buchungen
    am selben Tag (z.B. mehrere bestaetigte Live-SoC-Abfaelle, siehe
    coordinator.py::_book_vehicle_discharge_weekday()) korrekt aufsummiert
    werden. Kappt danach auf die letzten `window` Eintraege (aelteste
    zuerst verworfen) -- das IST die Recency-Gewichtung. `kwh=0.0` fuer ein
    noch nicht vorhandenes Datum legt einen leeren Beobachtungstag an
    (siehe coordinator.py::_finalize_vehicle_discharge_days() -- ein Tag
    ohne jede Buchung zaehlt trotzdem als beobachteter "0 kWh"-Tag, sonst
    wuerde er im Fenster fehlen statt es korrekt nach unten zu ziehen)."""
    result = {k: list(v) for k, v in (weekday_days or {}).items()}
    key = str(weekday)
    days = list(result.get(key, []))
    for entry in days:
        if entry["date"] == date_iso:
            entry["kwh"] = round(entry["kwh"] + kwh, 2)
            break
    else:
        days.append({"date": date_iso, "kwh": round(kwh, 2)})
    days.sort(key=lambda d: d["date"])
    result[key] = days[-window:]
    return result


def drop_negative_weekday_days(weekday_days: dict) -> tuple[dict, int]:
    """Entfernt Tageseintraege mit negativem kWh-Wert aus allen Wochentags-
    Listen (ein Verbrauch kann nicht negativ sein -- Spuren eines Zaehler-
    Rueckgangs/einer Formelaenderung). Rueckgabe (neues Dict, Anzahl
    entfernter Eintraege); Wochentage ohne Rest-Eintraege bleiben als leere
    Liste stehen, damit weekday_profile_from_recent_days() sie auslaesst."""
    removed = 0
    result: dict = {}
    for key, days in (weekday_days or {}).items():
        kept = [d for d in (days or []) if not (isinstance(d.get("kwh"), (int, float)) and d["kwh"] < 0)]
        removed += len(days or []) - len(kept)
        result[key] = kept
    return result, removed


def remove_weekday_day(weekday_days: dict, date_iso: str) -> dict:
    """Entfernt (falls vorhanden) den Eintrag zu `date_iso` aus ALLEN
    Wochentags-Listen -- fuer die rueckwirkende Urlaubskorrektur (siehe
    coordinator.py::async_apply_vehicle_discharge_urlaub_since()): ein
    nachtraeglich als Urlaub erkannter Tag wird einfach aus seiner Liste
    entfernt, statt (wie beim Lebenszeit-Modell noetig) eine Betrags-
    Korrektur zu buchen. Es wird nicht geprueft, zu welchem Wochentag
    date_iso "eigentlich" gehoert -- ein Datum kann ohnehin nur in
    hoechstens einer der 7 Listen vorkommen, ein Scan aller (kurzen)
    Listen ist billig genug."""
    result = {}
    for key, days in (weekday_days or {}).items():
        filtered = [d for d in days if d["date"] != date_iso]
        if filtered:
            result[key] = filtered
    return result


# ----- Urlaubstage als Zeitraeume (Urlaubskalender) --------------------------
# Datenmodell: sortierte, ueberlappungsfreie Liste {"von": "YYYY-MM-DD",
# "bis": "YYYY-MM-DD"} (beide Tage eingeschlossen; ein einzelner Tag hat
# von == bis). Benachbarte Zeitraeume (bis + 1 Tag == von) werden
# zusammengefasst. Reine Funktionen auf ISO-Strings, ohne HA.

def normalize_vacation_ranges(ranges) -> list:
    """Bereinigt eine Zeitraum-Liste: ungueltige Eintraege fallen weg,
    vertauschte Grenzen werden gedreht, sortiert, ueberlappende und direkt
    aneinander anschliessende Zeitraeume zusammengefasst."""
    parsed = []
    for item in ranges or []:
        try:
            von = date.fromisoformat(str(item["von"]))
            bis = date.fromisoformat(str(item["bis"]))
        except (KeyError, TypeError, ValueError):
            continue
        if bis < von:
            von, bis = bis, von
        parsed.append((von, bis))
    parsed.sort()
    merged: list = []
    for von, bis in parsed:
        if merged and von <= merged[-1][1] + timedelta(days=1):
            if bis > merged[-1][1]:
                merged[-1] = (merged[-1][0], bis)
        else:
            merged.append((von, bis))
    return [{"von": v.isoformat(), "bis": b.isoformat()} for v, b in merged]


def vacation_ranges_add(ranges, von: str, bis: str) -> list:
    """Fuegt den Zeitraum von..bis (einschliesslich) hinzu."""
    return normalize_vacation_ranges(list(ranges or []) + [{"von": von, "bis": bis}])


def vacation_ranges_remove(ranges, von: str, bis: str) -> list:
    """Nimmt den Zeitraum von..bis (einschliesslich) heraus; ein Zeitraum, der
    ihn in der Mitte enthaelt, wird in zwei geteilt."""
    d_von, d_bis = date.fromisoformat(von), date.fromisoformat(bis)
    if d_bis < d_von:
        d_von, d_bis = d_bis, d_von
    result = []
    for item in normalize_vacation_ranges(ranges):
        r_von, r_bis = date.fromisoformat(item["von"]), date.fromisoformat(item["bis"])
        if r_bis < d_von or r_von > d_bis:
            result.append(item)
            continue
        if r_von < d_von:
            result.append({"von": r_von.isoformat(), "bis": (d_von - timedelta(days=1)).isoformat()})
        if r_bis > d_bis:
            result.append({"von": (d_bis + timedelta(days=1)).isoformat(), "bis": r_bis.isoformat()})
    return normalize_vacation_ranges(result)


def vacation_ranges_contains(ranges, day_iso: str) -> bool:
    """Ob der Tag (ISO-Datum) in einem der Zeitraeume liegt."""
    return any(
        isinstance(r, dict) and str(r.get("von", "")) <= day_iso <= str(r.get("bis", ""))
        for r in ranges or []
    )


# ----- Urlaubs-Kalender: Termine als Zeitfenster -----------------------------
# Ein Termin gilt von seiner Startzeit bis zu seinem Ende als Urlaub (Zeitfenster
# als Unix-Zeitstempel [start, end)). Ganztaegige Termine ("YYYY-MM-DD", Ende
# exklusiv, wie bei HA) decken ganze lokale Tage ab. Reine Funktionen ohne HA.

def calendar_events_to_intervals(events, tz) -> list:
    """Wandelt Termine (Dicts mit "start"/"end" als ISO-Datum oder -Datum/Uhrzeit,
    wie `calendar.get_events` sie liefert) in eine sortierte, zusammengefasste
    Liste [[start_ts, end_ts], ...]. Datum ohne Uhrzeit = lokaler Mitternachts-
    beginn des Tages; Zeiten ohne Zeitzone gelten als lokal. Eintraege ohne
    gueltigen Start/Ende oder mit Ende <= Start fallen weg."""
    def _ts(value):
        text = str(value or "").strip()
        if not text:
            return None
        try:
            if len(text) == 10:  # nur Datum
                return datetime.combine(date.fromisoformat(text), datetime.min.time(), tzinfo=tz).timestamp()
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=tz)
        return parsed.timestamp()

    raw = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        start, end = _ts(ev.get("start")), _ts(ev.get("end"))
        if start is None or end is None or end <= start:
            continue
        raw.append((start, end))
    raw.sort()
    merged: list = []
    for start, end in raw:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def intervals_contain(intervals, ts: float) -> bool:
    """Ob der Zeitstempel in einem Zeitfenster [start, end) liegt."""
    return any(float(i[0]) <= ts < float(i[1]) for i in intervals or [])


def intervals_coverage_s(intervals, window_start: float, window_end: float) -> float:
    """Wie viele Sekunden von [window_start, window_end) die Zeitfenster abdecken."""
    total = 0.0
    for i in intervals or []:
        lo, hi = max(float(i[0]), window_start), min(float(i[1]), window_end)
        if hi > lo:
            total += hi - lo
    return total


def deduct_weekday_day(weekday_days: dict, date_iso: str, kwh: float) -> tuple[dict, float]:
    """Zieht bis zu `kwh` vom Eintrag zu `date_iso` ab (nie unter 0) -- fuer
    eine Sonderfahrt (siehe coordinator.py::async_set_sonderfahrt()): im
    Gegensatz zu remove_weekday_day() bleibt der uebrige Verbrauch des Tages
    im Fenster. Der Eintrag bleibt auch bei 0 kWh stehen (der Tag wurde
    beobachtet). Rueckgabe (neues Dict, tatsaechlich abgezogene kWh); gibt es
    keinen Eintrag zu dem Datum, ist der Abzug 0 und das Dict unveraendert."""
    result = {k: [dict(d) for d in v] for k, v in (weekday_days or {}).items()}
    for days in result.values():
        for entry in days:
            if entry["date"] == date_iso:
                taken = round(min(max(float(kwh), 0.0), max(float(entry["kwh"]), 0.0)), 2)
                entry["kwh"] = round(entry["kwh"] - taken, 2)
                return result, taken
    return result, 0.0


# ----- Steck-Zeitfenster-Beobachtung (rein informativ) ---------------------
# Nutzerwunsch 2026-09-23: "wäre für das nutzungsprofil nicht auch die
# zeiten wann und wie lange am tag das auto angeschlossen ist an die
# wallbox sinnvoll ... um besser zu erkennen wie das auto zuhause ist und
# wie/wann fenster zum laden entstehen um die ladesteuerung zu verbessern".
# Bewusst "erstmal nur zur beobachtung" (Nutzerentscheidung) -- beeinflusst
# noch NICHT determine_evcc_mode()/_evcc_mode_targets(), nur ein neuer
# Diagnose-Sensor (siehe coordinator.py::_update_plug_window()). Eigenes,
# etwas reichhaltigeres Eintragsformat als das kWh-Sliding-Window oben
# ("stunden"/"erster_connect"/"letzter_disconnect" statt nur "kwh"), daher
# eigene (kleine) Funktionen statt Wiederverwendung von
# append_recent_weekday_day() -- gleiches Grundprinzip (gleitendes Fenster
# der letzten `window` Kalendertage je Wochentag).

def append_recent_weekday_plug_window(
    weekday_days: dict,
    weekday: int,
    date_iso: str,
    connected_hours: float,
    erster_connect: Optional[str],
    letzter_disconnect: Optional[str],
    window: int,
    erste_abfahrt: Optional[str] = None,
    abfahrt_unsicher: bool = False,
    urlaub: bool = False,
    abfahrten: Optional[list] = None,
) -> dict:
    """Bucht die Steck-Beobachtung eines Kalendertages (Gesamtdauer in
    Stunden, erste Connect-/letzte Disconnect-Uhrzeit als "HH:MM") in die
    Liste seines Wochentags -- ADDIERT die Stunden zu einem bereits
    vorhandenen Eintrag fuer DASSELBE Datum (falls der Tag zwischenzeitlich
    schon einmal, z.B. vor einem HA-Neustart, teilweise gebucht wurde),
    behaelt dabei aber die jeweils fruehere Connect- bzw. spaetere
    Disconnect-Uhrzeit. Die Felder der Morgen-Abfahrt (`erste_abfahrt`,
    `abfahrt_unsicher`, `urlaub`) werden beim Zusammenfuehren wie folgt
    behandelt: fruehere Abfahrt gewinnt, "unsicher"/"urlaub" gelten per ODER.
    Eintraege OHNE diese Felder (vor 0.99.48 gebucht) bleiben gueltig, liefern
    aber keine Abfahrtsmessung. `abfahrten` (seit 0.99.61): ALLE bestaetigten
    Abfahrten des Tages als Liste {"hhmm", "unsicher"}, aufsteigend sortiert,
    je Uhrzeit nur einmal, hoechstens PLUG_MAX_DEPARTURES_PER_DAY; beim
    Zusammenfuehren werden die Listen vereinigt. `connected_hours=0.0` fuer ein noch nicht
    vorhandenes Datum legt einen leeren "gar nicht angesteckt"-Beobachtungs-
    tag an, analog append_recent_weekday_day(). Kappt danach auf die
    letzten `window` Eintraege (aelteste zuerst verworfen)."""
    result = {k: list(v) for k, v in (weekday_days or {}).items()}
    key = str(weekday)
    days = list(result.get(key, []))
    for entry in days:
        if entry["date"] == date_iso:
            entry["stunden"] = round(entry["stunden"] + connected_hours, 2)
            if erster_connect and (entry.get("erster_connect") is None or erster_connect < entry["erster_connect"]):
                entry["erster_connect"] = erster_connect
            if letzter_disconnect and (
                entry.get("letzter_disconnect") is None or letzter_disconnect > entry["letzter_disconnect"]
            ):
                entry["letzter_disconnect"] = letzter_disconnect
            if erste_abfahrt and (entry.get("erste_abfahrt") is None or erste_abfahrt < entry["erste_abfahrt"]):
                entry["erste_abfahrt"] = erste_abfahrt
            entry.setdefault("erste_abfahrt", None)
            entry["abfahrt_unsicher"] = bool(entry.get("abfahrt_unsicher")) or bool(abfahrt_unsicher)
            entry["urlaub"] = bool(entry.get("urlaub")) or bool(urlaub)
            if abfahrten or entry.get("abfahrten"):
                entry["abfahrten"] = _merge_departures(entry.get("abfahrten"), abfahrten)
            break
    else:
        days.append({
            "date": date_iso,
            "stunden": round(connected_hours, 2),
            "erster_connect": erster_connect,
            "letzter_disconnect": letzter_disconnect,
            "erste_abfahrt": erste_abfahrt,
            "abfahrt_unsicher": bool(abfahrt_unsicher),
            "urlaub": bool(urlaub),
            **({"abfahrten": _merge_departures(None, abfahrten)} if abfahrten else {}),
        })
    days.sort(key=lambda d: d["date"])
    result[key] = days[-window:]
    return result


# Hoechstzahl gespeicherter Abfahrten je Kalendertag (Steckprofil).
PLUG_MAX_DEPARTURES_PER_DAY = 6
# Wie viele Abfahrten je Wochentag (1., 2., 3. des Tages) eine eigene Statistik bekommen.
PLUG_DEPARTURE_ORDINALS = 3


def _merge_departures(a: Optional[list], b: Optional[list]) -> list:
    """Vereinigt zwei Abfahrtslisten ({"hhmm", "unsicher"}) je Uhrzeit einmal
    (unsicher gilt per ODER), aufsteigend sortiert, auf die ersten
    PLUG_MAX_DEPARTURES_PER_DAY gekappt."""
    merged: dict = {}
    for item in list(a or []) + list(b or []):
        hhmm = item.get("hhmm")
        if parse_hhmm_minutes(hhmm) is None:
            continue
        merged[hhmm] = bool(merged.get(hhmm)) or bool(item.get("unsicher"))
    ordered = sorted(merged, key=lambda h: parse_hhmm_minutes(h))
    return [{"hhmm": h, "unsicher": merged[h]} for h in ordered[:PLUG_MAX_DEPARTURES_PER_DAY]]


def weekday_plug_window_profile_from_recent_days(weekday_days: dict) -> Optional[dict]:
    """Durchschnittliche Steckdauer (Stunden) je Wochentag aus dem
    gleitenden Fenster (siehe append_recent_weekday_plug_window()) -- reine
    Rundungs-/Mittelwert-Funktion fuer den Sensor-Zustand, analog
    weekday_profile_from_recent_days(). Die vollen Rohdaten (inkl. je Tag
    typischer Connect-/Disconnect-Uhrzeit) bleiben unveraendert ueber die
    Sensor-Attribute einsehbar -- HIER wird bewusst NICHT versucht, daraus
    eine "durchschnittliche Uhrzeit" zu errechnen (eine simple Mittelung
    von Uhrzeiten kaeme z.B. bei ueber Mitternacht verteilten Werten zu
    einem irrefuehrenden Ergebnis; fuer ein reines Beobachtungsfeature
    reicht die einsehbare Rohliste). None, wenn ueberhaupt kein Wochentag
    Eintraege hat."""
    if not weekday_days:
        return None
    result = {}
    for wd in range(7):
        # Aus dem Fahrtenbuch nachgerechnete Tage (quelle "fahrtenbuch") kennen
        # keine Steckdauer und zaehlen hier nicht mit.
        days = [d for d in (weekday_days.get(str(wd)) or []) if d.get("quelle") != "fahrtenbuch"]
        if days:
            result[wd] = round(sum(d["stunden"] for d in days) / len(days), 2)
    return result or None


def _round_half_up(value: float) -> int:
    return int(math.floor(value + 0.5))


def _median(values: list) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    return float(ordered[mid]) if n % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0


def _fmt_minutes(minutes: Optional[int]) -> Optional[str]:
    if minutes is None:
        return None
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_hhmm_minutes(value) -> Optional[int]:
    """"HH:MM" -> Minuten seit Mitternacht, None bei fehlendem/ungueltigem Wert."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", value.strip())
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        return None
    return hours * 60 + minutes


def plug_departure_stats(
    entries: list,
    window_start_min: int,
    window_end_min: int,
    outlier_k: float,
    min_dev_min: int,
    min_samples: int,
    consistency_min: float,
    p10_min_n: int,
    max_outlier_share: float,
) -> dict:
    """Statistik der Morgen-Abfahrt (Abstecken) EINES Wochentags aus den
    Steckeintraegen (siehe append_recent_weekday_plug_window()).

    Gueltige Messung = Eintrag mit `erste_abfahrt` im Morgenfenster, weder
    `abfahrt_unsicher` noch `urlaub`. Eintraege ohne Messung (Nacht ohne
    Anstecken, Tag ohne Morgen-Abstecken, Altdaten) zaehlen NICHT mit (kein
    0-Wert). Uhrzeiten werden bewusst nie gemittelt: Median, MAD und
    Perzentil arbeiten auf den Minuten seit Mitternacht (bei gerader Anzahl
    liegt der Median zwischen den mittleren Messungen, kaufmaennisch gerundet).

    - Ausreisser: |t - Median| > max(outlier_k * MAD, min_dev_min).
    - typisch: Median der Nicht-Ausreisser; frueh: fruehester Nicht-Ausreisser,
      ab `p10_min_n` Nicht-Ausreissern das 10. Perzentil (Nearest-Rank).
    - konfidenz: Anteil ALLER gueltigen Messungen innerhalb von min_dev_min um
      ihren Median.
    - frueh_roh: fruehester GUELTIGER Wert INKLUSIVE Ausreisser (ab `p10_min_n`
      Messungen ohne die fruehesten 10 %, soweit diese fruehe Ausreisser sind --
      ein einzelner Ausreisser setzt dann nicht die Frist, Issue #138), ab
      `min_samples` gueltigen Messungen gesetzt -- auch bei "uneinheitlich", wo
      der fruehe Rand am meisten zaehlt (`frueh` blendet Ausreisser aus: bei
      5 x 07:00 + 3 x 05:30 stuende `frueh` sonst bei 07:00, obwohl das Auto
      an 3 von 8 Tagen schon um 05:30 fuhr). Fuer eine spaetere Ladeplanung
      gilt frueh_roh, nicht frueh. n_ausreisser_frueh: Ausreisser mit t < Median
      (n_ausreisser bleibt die Gesamtzahl).
    - status: "keine_messung" (n=0), "nicht_belastbar" (n < min_samples),
      "uneinheitlich" (konfidenz < consistency_min ODER Ausreisseranteil >
      max_outlier_share), sonst "ok". Zwei getrennte Regeln: bei MAD <= 15 Min
      (Schwelle = 45 Min) ist der Ausreisseranteil gleich 1 - konfidenz, bei
      groesserem MAD nur noch <= 1 - konfidenz -- ein Zusammenlegen (Konfidenz
      >= 0,75) wuerde daher auch breit streuende Wochentage ohne Ausreisser
      verwerfen, die bisher "ok" sind. Die Konfidenzregel bleibt unveraendert.
    Rohdaten bleiben unveraendert; Ausreisser werden nur gezaehlt."""
    values = []
    for entry in entries or []:
        if entry.get("abfahrt_unsicher") or entry.get("urlaub"):
            continue
        minutes = parse_hhmm_minutes(entry.get("erste_abfahrt"))
        if minutes is None or not window_start_min <= minutes < window_end_min:
            continue
        values.append(minutes)
    n = len(values)
    result = {
        "typisch_min": None, "frueh_min": None, "typisch": None, "frueh": None,
        "frueh_roh_min": None, "frueh_roh": None,
        "n_gueltig": n, "n_ausreisser": 0, "n_ausreisser_frueh": 0, "konfidenz": None,
        "status": "keine_messung",
    }
    if n == 0:
        return result
    median = _median(values)
    mad = _median([abs(v - median) for v in values])
    threshold = max(outlier_k * mad, float(min_dev_min))
    kept = [v for v in values if abs(v - median) <= threshold]
    result["n_ausreisser"] = n - len(kept)
    result["n_ausreisser_frueh"] = sum(
        1 for v in values if abs(v - median) > threshold and v < median
    )
    result["konfidenz"] = round(sum(1 for v in values if abs(v - median) <= min_dev_min) / n, 2)
    if n < min_samples:
        result["status"] = "nicht_belastbar"
        return result
    # Ab p10_min_n Messungen bleiben die fruehesten 10 % der Messungen aussen vor,
    # soweit es FRUEHE AUSREISSER sind (Issue #138: ein einziger Ausreisser um
    # 00:06 unter 11 Messungen setzte die Frist, 9 Stunden vor allen anderen).
    # Mehrere fruehe Tage (mehr als 10 %) zaehlen weiter.
    ordered_all = sorted(values)
    skip = 0
    if n >= p10_min_n:
        skip = min(
            n // 10,
            sum(1 for v in values if abs(v - median) > threshold and v < median),
        )
    result["frueh_roh_min"] = ordered_all[skip]
    result["frueh_roh"] = _fmt_minutes(result["frueh_roh_min"])
    if result["konfidenz"] < consistency_min or result["n_ausreisser"] / n > max_outlier_share:
        result["status"] = "uneinheitlich"
        return result
    ordered = sorted(kept)
    if len(ordered) >= p10_min_n:
        frueh = ordered[max(math.ceil(0.1 * len(ordered)) - 1, 0)]
    else:
        frueh = ordered[0]
    result["typisch_min"] = _round_half_up(_median(kept))
    result["frueh_min"] = frueh
    result["typisch"] = _fmt_minutes(result["typisch_min"])
    result["frueh"] = _fmt_minutes(frueh)
    result["status"] = "ok"
    return result


def _ordinal_entries(entries: list, k: int) -> list:
    """Pseudo-Eintraege fuer plug_departure_stats(): die (k+1). Abfahrt jedes
    Tages (k=0: erste). Tage mit weniger Abfahrten liefern keine Messung."""
    out = []
    for entry in entries or []:
        departures = entry.get("abfahrten") or []
        if k < len(departures):
            item = departures[k]
            out.append({
                "erste_abfahrt": item.get("hhmm"),
                "abfahrt_unsicher": bool(item.get("unsicher")) or bool(entry.get("abfahrt_unsicher")) and k == 0,
                "urlaub": bool(entry.get("urlaub")),
            })
    return out


def plug_departure_profile(
    weekday_days: dict,
    window_start_min: int,
    window_end_min: int,
    outlier_k: float,
    min_dev_min: int,
    min_samples: int,
    consistency_min: float,
    p10_min_n: int,
    max_outlier_share: float,
) -> dict:
    """Abfahrtsstatistik je Wochentag (0=Montag..6=Sonntag) plus Zahl der
    wegen Urlaub nicht gewerteten Eintraege: {"wochentage": {wd: stats},
    "urlaub_nicht_gewertet": n}. Immer alle 7 Wochentage (leere = keine_messung)."""
    weekday_days = weekday_days or {}
    args = (window_start_min, window_end_min, outlier_k, min_dev_min, min_samples,
            consistency_min, p10_min_n, max_outlier_share)
    profile = {}
    for wd in range(7):
        entries = weekday_days.get(str(wd)) or []
        stats = plug_departure_stats(entries, *args)
        # Folge-Abfahrten (2., 3. des Tages) mit eigener Statistik, damit "die
        # naechste Abfahrt ab jetzt" auch bei mehreren Fahrten am Tag stimmt.
        stats["folge"] = [
            plug_departure_stats(_ordinal_entries(entries, k), *args)
            for k in range(1, PLUG_DEPARTURE_ORDINALS)
        ]
        profile[wd] = stats
    urlaub = sum(
        1 for entries in weekday_days.values() for entry in entries if entry.get("urlaub")
    )
    return {"wochentage": profile, "urlaub_nicht_gewertet": urlaub}


def departures_from_trips(
    trips: list,
    home_names: set,
    today_iso: str,
    tz=None,
    max_delay_min: float = 30.0,
    merge_min: int = 45,
    skip_dates: Optional[set] = None,
) -> dict:
    """Abfahrten von zu Hause aus dem Fahrtenbuch: {Datum "YYYY-MM-DD": ["HH:MM", ...]}.
    Gewertet werden Fahrten, die an einem Heim-Ort (`home_names`, kleingeschrieben)
    starten, nicht als Urlaub markiert sind und rechtzeitig erfasst wurden (liegt
    die Erfassung mehr als `max_delay_min` Minuten nach dem Fahrtende, z.B. nach
    einem Ausfall der Odometer-Quelle, ist der Startzeitpunkt unzuverlaessig).
    Tage ab `today_iso` und `skip_dates` (schon gemessene Tage) zaehlen nicht.
    Abfahrten unter `merge_min` Minuten Abstand gelten als eine (geteilte Fahrt).
    Der Startzeitpunkt einer Fahrt liegt wenige Minuten nach dem Abstecken."""
    skip_dates = skip_dates or set()
    per_day: dict = {}
    for trip in trips or []:
        if str(trip.get("start_ort") or "").strip().lower() not in home_names:
            continue
        if trip.get("urlaub") or trip.get("sonderfahrt") or not trip.get("start_ts"):
            continue
        end_ts, seen_ts = trip.get("end_ts"), trip.get("erfasst_ts")
        if end_ts and seen_ts and (seen_ts - end_ts) / 60.0 > max_delay_min:
            continue
        moment = datetime.fromtimestamp(trip["start_ts"], tz)
        day = moment.date().isoformat()
        if day >= today_iso or day in skip_dates:
            continue
        per_day.setdefault(day, []).append(moment.hour * 60 + moment.minute)
    result = {}
    for day, minutes in per_day.items():
        merged: list = []
        for m in sorted(minutes):
            if not merged or m - merged[-1] >= merge_min:
                merged.append(m)
        result[day] = [_fmt_minutes(m) for m in merged[:PLUG_MAX_DEPARTURES_PER_DAY]]
    return result


def departure_candidates_min(stats: Optional[dict]) -> list:
    """Belastbare Abfahrtszeiten (Minuten seit Mitternacht, aufsteigend) eines
    Wochentags fuer die Frist. 1. Abfahrt: der FRUEHESTE gueltige Wert
    (`frueh_roh`, auch bei "uneinheitlich" -- vorsichtig). Folge-Abfahrten
    (2./3. des Tages) nur bei Status "ok" und mit dem fruehesten
    Nicht-Ausreisser (`frueh_min`): eine seltene, uneinheitliche Zweitfahrt
    (Besorgung um 12:10) darf keine harte Frist setzen -- sonst laedt das
    sanfte Nachladen ploetzlich mit voller Leistung ("now"), weil die Frist
    in Minuten ablaeuft (Bericht nach 0.99.61)."""
    stats = stats or {}
    values = [stats.get("frueh_roh_min")]
    for follow in stats.get("folge") or []:
        if follow.get("status") == "ok":
            values.append(follow.get("frueh_min"))
    return sorted({int(v) for v in values if v is not None})


def departure_from_state(state, attributes: Optional[dict], now: datetime, horizon_h: float = 36.0) -> Optional[datetime]:
    """Naechste Abfahrt aus dem Zustand einer vom Nutzer gewaehlten Entitaet
    (input_datetime, Zeitstempel-Sensor, Kalender, "naechster Wecker" des
    Handys). Erkannt werden ein ISO-Datum/-Zeitstempel ("2026-10-21T06:30:00+02:00",
    "2026-10-21 06:30:00"), bei Kalendern das Attribut `start_time` und eine
    reine Uhrzeit ("06:30[:00]" = naechstes Auftreten). Liegt der Zeitpunkt nicht in der
    Zukunft oder weiter als `horizon_h` Stunden voraus (oder ist der Wert
    unbrauchbar, unknown/unavailable), kommt None -- dann gilt die naechste Quelle."""
    attributes = attributes or {}
    candidates = []
    start = attributes.get("start_time")
    if isinstance(start, str) and start.strip():
        candidates.append(start.strip())
    if isinstance(state, str) and state.strip() and state.strip().lower() not in ("unknown", "unavailable", "none", "on", "off"):
        candidates.append(state.strip())
    for raw in candidates:
        moment = None
        time_only = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", raw)
        minutes = None
        if time_only and int(time_only.group(1)) < 24 and int(time_only.group(2)) < 60:
            minutes = int(time_only.group(1)) * 60 + int(time_only.group(2))
        if minutes is not None:
            moment = now.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
            if moment <= now:
                moment += timedelta(days=1)
        else:
            try:
                moment = datetime.fromisoformat(raw)
            except ValueError:
                continue
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=now.tzinfo)
        if now < moment <= now + timedelta(hours=horizon_h):
            return moment
    return None


def next_departure_deadline(
    now: datetime,
    wochentage: dict,
    entity_deadline: Optional[datetime],
    fallback_min_by_weekday: list,
) -> tuple:
    """(Frist, Quelle) fuer das sanfte Nachladen. Reihenfolge:
    1. `entity_deadline` (vom Nutzer gewaehlte Entitaet/Kalender), Quelle "entitaet".
    2. Statistik: die erste Abfahrt (1., 2., 3. des Tages) des Wochentags, deren
       fruehester gueltiger Wert noch vor uns liegt (heute), sonst die erste von
       morgen; Quelle "profil".
    3. Rueckfallzeit je Wochentag (`fallback_min_by_weekday`, Index 0=Montag,
       None = keine), Quelle "fallback".
    4. Gibt es heute und morgen weder Statistik noch Rueckfall: (None, "keine")
       -- unbekannte Frist erzeugt keinen Fristdruck."""
    if entity_deadline is not None:
        return entity_deadline, "entitaet"
    now_min = now.hour * 60 + now.minute
    for offset in (0, 1):
        day = now + timedelta(days=offset)
        wd = day.weekday()
        times = departure_candidates_min((wochentage or {}).get(wd) or (wochentage or {}).get(str(wd)))
        quelle = "profil"
        if not times:
            fb = fallback_min_by_weekday[wd] if 0 <= wd < len(fallback_min_by_weekday) else None
            if fb is None:
                continue
            times, quelle = [fb], "fallback"
        for minutes in times:
            if offset == 1 or minutes > now_min:
                deadline = day.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)
                return deadline, quelle
    return None, "keine"


def clamp_weekday_contribution(
    kind: str,
    value: float,
    avg_kwh_for_weekday: Optional[float],
    factor: float,
    kwh_per_100km: Optional[float],
) -> float:
    """Automatische Ausreisser-Daempfung (siehe const.py::
    OUTLIER_DAMPING_FACTOR) fuer EINEN Beitrag zu einem Wochentags-Profil-
    Total -- daempft `value` auf hoechstens `factor * avg_kwh_for_weekday`
    kWh-Aequivalent, damit ein einzelner extremer Tag/einzelne extreme
    Fahrt den Wochentags-Schnitt nicht wochenlang verzerrt. Ohne
    bestehenden Schnitt (None oder 0 -- Anlaufphase oder dieser Wochentag
    noch nie beobachtet) KEIN Daempfen, `value` unveraendert -- es gibt
    noch nichts, wogegen "extrem" beurteilt werden koennte.

    `kind` ist "exact" (value bereits kWh) oder "est_km" (value roh km,
    siehe trip_weekday_kwh_parts()) -- fuer den Schwellenvergleich wird
    km ueber `kwh_per_100km` in ein kWh-Aequivalent umgerechnet;
    ueberschreitet dieses die Schwelle, wird NUR der zurueckgegebene,
    kind-native Wert proportional herunterskaliert -- die Einheit bleibt
    unveraendert, der Aufrufer schreibt ihn unveraendert in sein
    Total-Dict weiter. Ohne kwh_per_100km im "est_km"-Fall (noch keine
    Fahrt mit beiden Werten fuer eine Umrechnung) KEIN Daempfen moeglich."""
    # Nicht-positiver Schnitt (0 oder negativ): nichts, woran "extrem"
    # beurteilbar waere. Ein NEGATIVER Schnitt ergaebe sogar eine negative
    # Schwelle und damit fuer jeden neuen Tag genau diese Schwelle als Wert
    # (Vorfall 2026-10: ein einmalig negativer Montag aus einer Zaehler-
    # Formelaenderung vergiftete das Hausprofil -- jeder weitere Montag wurde
    # auf 3 x den negativen Schnitt gesetzt, -69 -> -70 -> -117 kWh).
    if not avg_kwh_for_weekday or avg_kwh_for_weekday < 0:
        return value
    if kind == "exact":
        equiv_kwh = value
    else:
        if not kwh_per_100km:
            return value
        equiv_kwh = value / 100.0 * kwh_per_100km
    threshold_kwh = factor * avg_kwh_for_weekday
    if equiv_kwh <= 0 or equiv_kwh <= threshold_kwh:
        return value
    scale = threshold_kwh / equiv_kwh
    return round(value * scale, 4)


def live_soc_consumption_kwh_100km(
    days: list,
    today: date,
    temp_now: Optional[float],
    *,
    window_days: int,
    min_day_km: float,
    min_total_km: float,
    plausible_min: float,
    plausible_max: float,
    temp_sigma_c: float,
    half_life_days: float,
    kernel_min_km: float,
) -> Optional[tuple]:
    """Realverbrauch (kWh/100km) fuer die Reichweite aus dem Live-SoC-Zaehler:
    je Tag die Entladung (vehicle_discharge_kwh_total) geteilt durch die
    gefahrenen km desselben Tages (Odometer). Das Fahrtenbuch spielt dafuer
    keine Rolle (siehe coordinator.py::_update_range_log()).

    `days`: [{"d": "YYYY-MM-DD", "kwh", "km", "tw", "tk"}, ...] -- "tw"/"tk" sind
    die mit der gebuchten Entladung gewichtete Aussentemperatur-Summe und die
    zugehoerige kWh (Tagesmitteltemperatur = tw / tk, fehlt ohne Temperatur).

    - Nur Tage der letzten `window_days` Tage mit mindestens `min_day_km` km:
      reine Kurzstreckentage (Heizen und Standby je Fahrt, grobe SoC-Rundung)
      wuerden den Schnitt je km nach oben ziehen und sind fuer "wie weit
      komme ich" nicht typisch. Tage mit unplausiblem Verbrauch
      (ausserhalb `plausible_min`..`plausible_max`) zaehlen nicht.
    - Gewichtung je Tag: Aktualitaet (Halbwertszeit `half_life_days`) mal ein
      glatter Temperatur-Kern (Gauss, Breite `temp_sigma_c`) um die aktuelle
      Aussentemperatur -- statt harter Temperaturbaender, damit die
      Reichweite beim Ueberschreiten einer Bandgrenze nicht springt. Gibt es
      bei der aktuellen Temperatur weniger als `kernel_min_km` gewichtete km
      (z.B. der erste kalte Tag), entfaellt der Temperaturkern und es gilt
      nur die Aktualitaet. Ohne Temperatur ebenso.
    - None, wenn insgesamt weniger als `min_total_km` zusammenkommen -- der
      Aufrufer faellt dann auf den Lebenszeit-Durchschnitt zurueck.

    Rueckgabe (kWh/100km, Zahl der verwendeten Tage)."""
    rows = []
    for rec in days or []:
        try:
            day = date.fromisoformat(str(rec["d"]))
            km, kwh = float(rec["km"]), float(rec["kwh"])
        except (KeyError, TypeError, ValueError):
            continue
        age = (today - day).days
        if age < 0 or age > window_days or km < min_day_km or kwh <= 0:
            continue
        per_100 = kwh / km * 100.0
        if not plausible_min <= per_100 <= plausible_max:
            continue
        tk = float(rec.get("tk") or 0.0)
        day_temp = float(rec.get("tw") or 0.0) / tk if tk > 0 else None
        rows.append((age, km, kwh, day_temp))
    if not rows or sum(r[1] for r in rows) < min_total_km:
        return None

    def _weights(use_kernel: bool) -> list:
        result = []
        for age, _km, _kwh, day_temp in rows:
            weight = 0.5 ** (age / half_life_days)
            if use_kernel:
                if day_temp is None:
                    weight *= 0.3
                else:
                    weight *= math.exp(-((day_temp - temp_now) ** 2) / (2.0 * temp_sigma_c ** 2))
            result.append(weight)
        return result

    weights = _weights(False)
    if temp_now is not None:
        kernel_km = sum(
            math.exp(-((r[3] - temp_now) ** 2) / (2.0 * temp_sigma_c ** 2)) * r[1]
            for r in rows if r[3] is not None
        )
        if kernel_km >= kernel_min_km:
            weights = _weights(True)
    num = sum(w * r[2] for w, r in zip(weights, rows, strict=True))
    den = sum(w * r[1] for w, r in zip(weights, rows, strict=True))
    if den <= 0:
        return None
    return round(num / den * 100.0, 2), len(rows)


def rolling_km_per_day(fahrten: list, now_ts: float, window_days: float) -> Optional[float]:
    """Rollierendes Fahrtempo (km/Tag) nur aus Fahrtenbuch-Eintraegen der
    letzten `window_days` Tage -- analog live_soc_consumption_kwh_100km(),
    fuer eine Leasing-Hochrechnung (siehe leasing_status()), die sich
    schneller an zuletzt geaendertes Fahrverhalten anpasst als die lineare
    Basis seit Vertragsbeginn. None ohne jede Fahrt im Fenster (der
    Aufrufer verzichtet dann auf die rollierende Hochrechnung und zeigt
    nur die lineare)."""
    cutoff = now_ts - window_days * 86400
    km_sum = 0.0
    for t in fahrten:
        ts = t.get("start_ts")
        km = t.get("km")
        if ts is None or km is None or ts < cutoff:
            continue
        km_sum += km
    if km_sum <= 0:
        return None
    return round(km_sum / window_days, 2)


def charge_ts(rec: dict) -> Optional[float]:
    """Zeitpunkt einer bestaetigten Fremdladung fuer Sortierung/Perioden-
    zuordnung: der tatsaechliche Ladestart "start_ts", sonst (manuelle
    Eintraege/Altbestand ohne start_ts) der Erfassungszeitpunkt "erfasst_ts".
    None, wenn beides fehlt/keine Zahl ist."""
    for key in ("start_ts", "erfasst_ts"):
        value = rec.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def latest_charge(history: list) -> Optional[dict]:
    """Zeitlich LETZTE Fremdladung der Historie (Issue #6): groesster
    charge_ts(), bei Gleichstand der spaeter erfasste Eintrag (groesseres
    "erfasst_ts"). NICHT history[0] -- die Liste ist nach Erfassungs-
    reihenfolge gefuehrt (neuester Eintrag zuerst, siehe coordinator.py::
    async_log_charge()), ein rueckwirkend nachgetragener Eintrag stuende
    sonst faelschlich ganz vorn. Eintraege ganz ohne Zeitangabe werden
    ignoriert; None bei leerer/unbrauchbarer Historie."""
    best = None
    best_key = None
    for rec in history:
        if not isinstance(rec, dict):
            continue
        ts = charge_ts(rec)
        if ts is None:
            continue
        erfasst = rec.get("erfasst_ts")
        erfasst = float(erfasst) if isinstance(erfasst, (int, float)) and not isinstance(erfasst, bool) else 0.0
        key = (ts, erfasst)
        if best_key is None or key >= best_key:
            best, best_key = rec, key
    return best


def period_key_for_date(period: str, day: date) -> str:
    """Perioden-Schluessel eines Datums -- IDENTISCHE Definition wie
    coordinator.py::_period_keys(): Tag = ISO-Datum, Woche = ISO-Kalenderwoche
    (Mo-So, "JJJJ-Www"), Monat "JJJJ-MM", Jahr "JJJJ"."""
    if period == "day":
        return str(day)
    if period == "week":
        iso = day.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if period == "month":
        return f"{day.year}-{day.month:02d}"
    return str(day.year)


def period_start_date(period: str, key: str) -> Optional[date]:
    """Erster Tag der durch `key` benannten Periode (Umkehrung von
    period_key_for_date()); None bei unlesbarem Schluessel."""
    try:
        if period == "day":
            return date.fromisoformat(key)
        if period == "week":
            year, week = key.split("-W")
            return date.fromisocalendar(int(year), int(week), 1)
        if period == "month":
            year, month = key.split("-")
            return date(int(year), int(month), 1)
        return date(int(key), 1, 1)
    except (ValueError, TypeError):
        return None


def previous_period_date(period: str, today: date) -> date:
    """Ein beliebiges Datum INNERHALB der Vorperiode zu `today` (Tag: gestern,
    Woche: vor 7 Tagen, Monat/Jahr: letzter Tag des Vormonats/Vorjahres)."""
    if period == "day":
        return today - timedelta(days=1)
    if period == "week":
        return today - timedelta(days=7)
    if period == "month":
        return today.replace(day=1) - timedelta(days=1)
    return date(today.year - 1, 12, 31)


def charges_sum_in_period(history: list, field: str, period: str, key: str, to_date) -> float:
    """Summe von `field` ("kosten"/"kwh") aller Fremdladungen, deren
    charge_ts() (Ladestart, sonst Erfassungszeitpunkt) in die Periode `key`
    faellt -- direkt aus der Historie statt ueber einen eingefrorenen
    Snapshot (Issue #6: ein rueckwirkend nachgetragener Eintrag landete
    sonst in der AKTUELLEN Periode). `to_date` wandelt einen Epoch-Wert in
    ein lokales Datum (siehe coordinator.py, Zeitzone gehoert nicht in die
    reine Logik). Eintraege ohne Zeit oder ohne Zahlenwert zaehlen nicht."""
    total = 0.0
    for rec in history:
        if not isinstance(rec, dict):
            continue
        ts = charge_ts(rec)
        value = rec.get(field)
        if ts is None or isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if period_key_for_date(period, to_date(ts)) == key:
            total += float(value)
    return round(total, 2)


def split_period_baseline_entry(
    entry: dict, field: str, hist_field: str, period: str, history: list, extern_total: float, start_ts_of,
) -> dict:
    """Einmalige Migration (0.99.30): zerlegt eine bisherige Perioden-Baseline
    (Snapshot der GESAMTsumme Heim + Fremd + Ladekarten) in die Baseline der
    Nicht-Fremd-Summe -- Fremdladungen werden seither live aus der Historie
    gefiltert (siehe charges_sum_in_period()). Naeherung:
      Fremd-Anteil im Snapshot ~ extern_total - (Summe der seit
      Periodenbeginn ERFASSTEN Eintraege),
    d.h. alles, was NACH Periodenbeginn hinzukam, steckte noch nicht in der
    Baseline. Ungenau nur, wenn die Baseline nicht zum Periodenbeginn,
    sondern spaeter gesetzt wurde (z.B. Selbstheilung mitten im Monat).
    "prev" (alter Wert enthielt die in der Vorperiode erfassten Fremd-
    ladungen) wird analog um die in der Vorperiode erfassten Eintraege
    bereinigt. `field` ist der Schluessel im Perioden-Eintrag ("cost"/"kwh"),
    `hist_field` der in der Historie ("kosten"/"kwh"). `start_ts_of(date)` liefert den Epoch-Beginn eines Tages
    (Zeitzone vom Aufrufer). Ergebnisse auf >= 0 begrenzt; Eingabe bleibt
    unveraendert."""
    result = dict(entry)
    start = period_start_date(period, entry.get("key", ""))
    if start is None:
        return result
    start_ts = start_ts_of(start)
    added_since = sum(
        float(r.get(hist_field, 0.0)) for r in history
        if isinstance(r, dict) and isinstance(r.get("erfasst_ts"), (int, float)) and r["erfasst_ts"] >= start_ts
        and isinstance(r.get(hist_field), (int, float)) and not isinstance(r.get(hist_field), bool)
    )
    extern_at_snapshot = max(0.0, extern_total - added_since)
    result[field] = round(max(0.0, entry.get(field, 0.0) - extern_at_snapshot), 2)
    if isinstance(entry.get("prev"), (int, float)):
        prev_start = start_ts_of(period_start_date(period, period_key_for_date(period, previous_period_date(period, start))))
        added_prev = sum(
            float(r.get(hist_field, 0.0)) for r in history
            if isinstance(r, dict) and isinstance(r.get("erfasst_ts"), (int, float))
            and prev_start <= r["erfasst_ts"] < start_ts
            and isinstance(r.get(hist_field), (int, float)) and not isinstance(r.get(hist_field), bool)
        )
        result["prev"] = round(max(0.0, entry["prev"] - added_prev), 2)
    return result


def update_period_baseline(periods: dict, period_keys: dict, value: float, field: str) -> dict:
    """Aktualisiert Perioden-Baselines (z.B. Tag/Woche/Monat/Jahr) fuer
    einen monoton beobachteten Gesamtwert (Kosten, kWh, ...) -- reine Logik
    fuer coordinator.py::_update_cost_periods()/_update_kwh_periods(), die
    beide nur noch `self.data["cost_periods"/"kwh_periods"]` fortschreiben.

    `periods` ist das bisherige Perioden-dict, keyed nach Periodenname
    (z.B. "day"/"week"/"month"/"year") auf je ein dict mit "key" (dem
    Perioden-Schluessel, siehe coordinator.py::_period_keys()) und `field`
    (dem gespeicherten Wert dieser Periode, Feldname vom Aufrufer gewaehlt
    -- "cost" bzw. "kwh" -- damit bestehende, bereits gespeicherte Eintraege
    unter ihrem angestammten Feldnamen lesbar bleiben). `period_keys` sind
    die AKTUELLEN Schluessel je Periode -- vom Aufrufer uebergeben statt
    hier live ermittelt, damit diese Funktion ohne echte Uhrzeit testbar
    ist (analog `heute` bei leasing_status()).

    Bei Periodenrollover (gespeicherter Schluessel weicht vom aktuellen ab,
    oder die Periode ist komplett neu) wird `value` zur neuen Baseline.
    Existierte zuvor bereits ein Eintrag fuer diese Periode (= ein ECHTER
    Rollover, nicht die allererste Baseline ueberhaupt), wird zusaetzlich
    die soeben abgeschlossene Periode (`value` minus ALTE Baseline) unter
    "prev" auf dem neuen Eintrag gesichert -- Grundlage fuer "vs.
    Vormonat"-artige Vergleiche. Beim allerersten Aufruf fuer eine Periode
    fehlt "prev" bewusst (kein Fantasiewert) -- der Aufrufer blendet die
    Differenz dann einfach aus.

    Reine Funktion: `periods` selbst bleibt unveraendert, ein NEUES dict
    wird zurueckgegeben -- der Aufrufer entscheidet ueber Zuweisung/
    Persistierung (siehe coordinator.py)."""
    result = dict(periods)
    for period, key in period_keys.items():
        entry = result.get(period)
        if entry is None or entry.get("key") != key:
            new_entry = {"key": key, field: value}
            if entry is not None:
                new_entry["prev"] = round(value - entry[field], 2)
            result[period] = new_entry
    return result


def calculate_range_km(
    soc_pct: Optional[float], usable_kwh: float, consumption_kwh_per_100km: Optional[float],
) -> Optional[float]:
    """Geschaetzte Restreichweite in km: aktueller Akkustand (SoC% * nutzbare
    kWh) ueber den tatsaechlichen Verbrauch statt eines werksseitig
    pauschalen Bordanzeige-Wertes. None ohne SoC oder ohne jeden
    Verbrauchswert (weder rollierend noch Lebenszeit-Fallback verfuegbar,
    siehe live_soc_consumption_kwh_100km())."""
    if soc_pct is None or consumption_kwh_per_100km is None or consumption_kwh_per_100km <= 0:
        return None
    battery_kwh = soc_pct / 100.0 * usable_kwh
    return round(battery_kwh / consumption_kwh_per_100km * 100.0, 1)


def soc_to_km(
    soc_pct: Optional[float], usable_kwh: Optional[float], consumption_kwh_100km: Optional[float],
) -> Optional[float]:
    """SoC% -> km ueber nutzbare kWh und Verbrauch (eine Quelle der Umrechnung
    fuer Karte, Popup, Text und Attribute). None bei unbekanntem oder nicht
    positivem Verbrauch/usable_kwh bzw. unbekanntem SoC; nie negativ."""
    if soc_pct is None or not usable_kwh or usable_kwh <= 0:
        return None
    return kwh_to_km(soc_pct / 100.0 * usable_kwh, consumption_kwh_100km)


def kwh_to_km(kwh: Optional[float], consumption_kwh_100km: Optional[float]) -> Optional[float]:
    """kWh -> km ueber den Verbrauch (kWh/100 km). None ohne positiven
    Verbrauch bzw. ohne kWh-Wert; negative kWh werden zu 0 geklemmt."""
    if kwh is None or consumption_kwh_100km is None or consumption_kwh_100km <= 0:
        return None
    return round(max(0.0, kwh) / consumption_kwh_100km * 100.0, 1)


def apply_usage_buffer(
    need_kwh: float,
    buffer_km: Optional[float],
    buffer_pct: float,
    consumption_kwh_100km: Optional[float],
) -> dict:
    """Puffer auf den Bedarf NACH dem PV-Abzug. Mit gesetztem km-Puffer
    (>= 0) und positivem Verbrauch ein FESTER Zuschlag in kWh
    (km * Verbrauch / 100, art "km") -- bleibt als Mindestreserve erhalten,
    wird nicht durch PV gekuerzt. Sonst der prozentuale Rueckfall (art
    "prozent"). Nie negativ, 2 Nachkommastellen."""
    need = max(0.0, float(need_kwh))
    if (
        buffer_km is not None and buffer_km >= 0
        and consumption_kwh_100km is not None and consumption_kwh_100km > 0
    ):
        puffer = float(buffer_km) * float(consumption_kwh_100km) / 100.0
        art = "km"
    else:
        puffer = need * max(0.0, float(buffer_pct)) / 100.0
        art = "prozent"
    return {"kwh": round(need + puffer, 2), "art": art, "puffer_kwh": round(puffer, 2)}


def zu_langsam(deficit_kwh: float, stunden: float, p_min_kw: float, reserve_h: float) -> bool:
    """True, wenn der Mindeststrom das Defizit nicht mehr rechtzeitig schafft:
    deficit / p_min + reserve_h >= stunden. Unbrauchbare Mindestleistung
    (<= 0) gilt vorsichtshalber als zu langsam."""
    if p_min_kw is None or p_min_kw <= 0:
        return True
    return max(0.0, deficit_kwh) / p_min_kw + reserve_h >= stunden


def halt_frist_gilt(halt_frist: Optional[datetime], deadline: Optional[datetime], now: datetime) -> bool:
    """Ob die Haltezeit "frist" (siehe evcc_now_entschaerfen()) noch zu EINER
    Frist gehoert, die weiter gilt: die beim Setzen gemerkte Frist liegt noch
    vor uns UND ist dieselbe Abfahrt wie die aktuelle (gleicher Kalendertag).
    Sonst haelt `now` einen Grund fest, der nicht mehr besteht (Fall 2026-11-13:
    Frist 07:34 war vorbei, die naechste lag 24 h entfernt, das Auto war nie
    angesteckt -- `now` blieb, weil verfuegbar den Bedarf nicht erreichte).
    Fehlt die gemerkte Frist (Haltezeit aus einer aelteren Version) oder die
    aktuelle Frist, gilt sie als erledigt: die Steuerung rechnet neu und setzt
    bei echtem Fristdruck `now` mit gemerkter Frist erneut."""
    if halt_frist is None or deadline is None:
        return False
    if halt_frist <= now:
        return False
    return halt_frist.date() == deadline.date()


def evcc_now_entschaerfen(
    basis_modus: str,
    available: float,
    sofort_kwh: float,
    min_kwh: float,
    sonne_unten: Optional[bool],
    stunden_bis_abfahrt: Optional[float],
    p_min_kw: float,
    reserve_h: float = 0.5,
    sofort_horizont_h: float = 2.0,
    halt: Optional[str] = None,
    sofort_horizont_max_h: float = 8.0,
    abfahrt_heute: bool = False,
    p_now_kw: Optional[float] = None,
    halt_frist_gueltig: bool = True,
    toleranz_kwh: float = 0.0,
) -> dict:
    """Entschaerft ein "now" aus determine_evcc_mode(): nur wenn das Ziel
    sonst nicht erreichbar waere, bleibt es "now". Jeder andere Basismodus
    kommt unveraendert zurueck (grund None, halt None).

    a) available < sofort_kwh (Rest heute + Puffer, ohne morgen): zu_langsam
       innerhalb des Horizonts -> "now" (sofort_zu_langsam), sonst "minpv"
       (sofort_sanft). Horizont = sofort_horizont_h; liegt die naechste
       Abfahrt noch HEUTE vor uns (`abfahrt_heute`) und weiter weg, gilt sie
       (hoechstens sofort_horizont_max_h): um 0:00 springt der Rest-Bedarf
       heute auf den vollen Tagesschnitt (remaining_today_kwh() faengt neu
       an), die Abfahrt liegt aber noch Stunden entfernt -- dann reicht
       sanftes Laden, "now" mit voller Leistung (z.B. 11 kW) waere unnoetig
       (Bericht nach 0.99.61). Tagsueber (Abfahrt erst morgen) bleibt es beim
       kurzen Horizont: das Auto kann heute noch gebraucht werden -- ausser der
       Tagesbedarf ist schon gefahren (Rest heute = 0): dann gilt wie am Abend
       die Zeit bis zur Abfahrt (der Aufrufer setzt `abfahrt_heute`, seit 1.1.2).
       `toleranz_kwh` (halber SoC-Schritt) gleicht die SoC-Rundung aus: ein Wert
       knapp unter dem Soll gilt als erreicht, auch fuer die Haltezeit.
    b) sonst (available < min_kwh): frist_druck = zu_langsam bis zur
       Abfahrt; seit 0.99.66 gemessen an der Leistung von "now" (`p_now_kw`,
       falls bekannt und groesser als die Mindestleistung), nicht mehr an der
       Mindestleistung: erst sanft mit minpv laden und erst GEGEN ENDE auf
       "now" gehen, wenn es sonst nicht mehr rechtzeitig reicht (spaetester
       sicherer Start), statt sofort auf "now", sobald minpv allein es nicht
       schaffen wuerde (Issue #65: 9,3 kWh Defizit, 5,9 h Zeit, 1,4 kW minpv ->
       frueher sofort mit 11 kW geladen); Tor offen = Sonne unten ODER unbekannt (None) ODER
       frist_druck. Tor zu -> "pv" (wartet_auf_sonnenuntergang); Tor offen
       und frist_druck -> "now" (frist); sonst "minpv" (nachladen_sanft).
       Unbekannte Frist (None) gibt keinen Fristdruck.

    halt (Haltezeit gegen Flattern): wurde "now" wegen "frist" oder
    "sofort_zu_langsam" gewaehlt, bleibt es, bis available die jeweilige
    Schwelle (min_kwh bzw. sofort_kwh) erreicht. Die Haltezeit "frist" gilt
    nur, solange ihre Frist gilt (`halt_frist_gueltig`, siehe
    halt_frist_gilt()): ist die Abfahrt vorbei oder rutscht die Frist auf einen
    anderen Tag, wird neu gerechnet statt `now` festzuhalten. Rueckgabe: {modus, grund,
    halt} mit dem neuen Halte-Grund (None = keiner)."""
    if basis_modus != "now":
        return {"modus": basis_modus, "grund": None, "halt": None}
    # SoC kommt in ganzen Prozent (bei 50 kWh in 0,5-kWh-Schritten), das Soll in kWh mit
    # Nachkommastellen: liegt der Wert innerhalb dieser Rundung unter dem Soll, gilt es als erreicht
    # (sonst loest die Haltezeit erst einen ganzen SoC-Schritt spaeter, Fall 2026-12-28: 14,0 von 14,04 kWh).
    available = available + max(0.0, toleranz_kwh)
    if halt == "frist" and not halt_frist_gueltig:
        halt = None  # die Frist, wegen der "now" gehalten wurde, gilt nicht mehr (siehe halt_frist_gilt())
    sofort = min(sofort_kwh, min_kwh)
    if halt == "sofort_zu_langsam" and available < sofort:
        return {"modus": "now", "grund": "sofort_zu_langsam", "halt": "sofort_zu_langsam"}
    if halt == "frist" and available < min_kwh:
        return {"modus": "now", "grund": "frist", "halt": "frist"}
    if available < sofort:
        horizont = sofort_horizont_h
        if abfahrt_heute and stunden_bis_abfahrt is not None:
            horizont = max(sofort_horizont_h, min(stunden_bis_abfahrt, sofort_horizont_max_h))
        if zu_langsam(sofort - available, horizont, p_min_kw, reserve_h):
            return {"modus": "now", "grund": "sofort_zu_langsam", "halt": "sofort_zu_langsam"}
        return {"modus": "minpv", "grund": "sofort_sanft", "halt": None}
    p_frist_kw = p_now_kw if p_now_kw is not None and p_now_kw > p_min_kw else p_min_kw
    frist_druck = (
        stunden_bis_abfahrt is not None
        and zu_langsam(min_kwh - available, stunden_bis_abfahrt, p_frist_kw, reserve_h)
    )
    if sonne_unten is False and not frist_druck:
        return {"modus": "pv", "grund": "wartet_auf_sonnenuntergang", "halt": None}
    if frist_druck:
        return {"modus": "now", "grund": "frist", "halt": "frist"}
    return {"modus": "minpv", "grund": "nachladen_sanft", "halt": None}


def round_km_display(km: Optional[float]) -> Optional[int]:
    """Anzeigerundung einer km-Schaetzung: auf 5 km unter 100, auf 10 km ab
    100 (kaufmaennisch, nicht Pythons Banker-Rundung). Haengt bewusst nicht
    an Nachkommastellen: eine Schaetzung ist keine Messung."""
    if km is None or km != km:
        return None
    km = max(0.0, float(km))
    if km < 100 and int(km / 5.0 + 0.5) * 5 < 100:
        return int(km / 5.0 + 0.5) * 5
    return int(km / 10.0 + 0.5) * 10


def range_km_to_soc_percent(
    target_range_km: float, usable_kwh: float, consumption_kwh_per_100km: Optional[float],
) -> Optional[int]:
    """Kehrfunktion zu calculate_range_km(): welcher SoC% noetig ist, um
    `target_range_km` mit demselben Verbrauchsschnitt zu erreichen -- fuer
    ein Ziel-Restreichweite-in-km-Eingabefeld (siehe coordinator.py::
    async_set_evcc_charge_plan_range_km()), das intern auf evccs
    SoC-basierten Ladeplan umrechnet. None bei denselben Vorbedingungen wie
    calculate_range_km() (kein Verbrauchswert) sowie bei usable_kwh <= 0
    (identisch zu kwh_to_soc_percent()'s Verhalten, hier zusaetzlich noetig
    da sonst durch 0 geteilt wuerde)."""
    if consumption_kwh_per_100km is None or consumption_kwh_per_100km <= 0 or usable_kwh <= 0:
        return None
    target_kwh = target_range_km / 100.0 * consumption_kwh_per_100km
    return kwh_to_soc_percent(target_kwh, usable_kwh)


def max_achievable_target_soc(
    available_kwh: float,
    usable_kwh: float,
    max_charge_power_kw: float,
    hours_available: float,
) -> Optional[int]:
    """Plausibilitaetspruefung fuer async_set_evcc_charge_plan(): welcher
    SoC% bis zur Zielzeit MAXIMAL erreichbar ist, gegeben die aktuell
    verfuegbare kWh, die maximale Ladeleistung des Loadpoints (siehe
    coordinator.py::_evcc_max_charge_power_kw()) und die verbleibende Zeit
    bis zur Zielzeit -- damit ein eingegebenes Ziel-SoC/eine Ziel-
    Restreichweite nicht kommentarlos an evcc weitergereicht wird, obwohl es
    in der verfuegbaren Zeit physikalisch gar nicht erreichbar waere
    (Nutzerwunsch 2026-09-22). Bewusst eine einfache lineare Abschaetzung
    (max_charge_power_kw * Stunden), keine Nachbildung von evccs eigener
    Ladekurven-/Tarif-Optimierung -- fuer eine Erreichbarkeits-VORWARNUNG
    reicht das, evcc selbst optimiert WANN innerhalb des Fensters geladen
    wird, das hier nicht.

    `hours_available` negativ (Zielzeit liegt in der Vergangenheit) wird wie
    0 behandelt -- dann ist nur der Status quo (available_kwh) erreichbar,
    kein Sonderfall noetig. None bei usable_kwh <= 0 (identisch zu
    kwh_to_soc_percent()'s Verhalten)."""
    if usable_kwh <= 0:
        return None
    hours = max(0.0, hours_available)
    achievable_kwh = available_kwh + max(0.0, max_charge_power_kw) * hours
    return kwh_to_soc_percent(achievable_kwh, usable_kwh)


def is_plausible_trip_consumption(
    verbrauch_kwh: Optional[float],
    km: Optional[float],
    min_kwh_per_100km: float = 8.0,
    max_kwh_per_100km: float = 40.0,
    min_km: float = 5.0,
) -> bool:
    """Grobe Plausibilitaetspruefung fuer einen aus SoC-Delta geschaetzten
    Fahrt-Verbrauch (siehe coordinator.py::_build_trip_record). Diese
    Schaetzung ist komplett von der Genauigkeit von start_soc/end_soc
    abhaengig -- faellt eine der beiden Ablesungen in eine WiCAN-
    Verbindungsluecke (siehe soc.yaml-Historie), liefert der eingefrorene
    SoC-Wert einen viel zu kleinen oder grossen delta_soc und damit einen
    physikalisch unplausiblen Verbrauch (beobachtet: 5,5 statt ~29 kWh auf
    derselben 147km-Fahrt). True ohne km/verbrauch_kwh (nichts zu pruefen,
    z.B. bei importierten Fahrten ohne SoC-Daten), km <= 0, oder km <
    min_km -- SoC wird nur in ganzen Prozent gemeldet, auf sehr kurzen
    Strecken verzerrt allein diese Quantisierung den kWh/100km-Wert massiv
    (1km/1% SoC ergibt rechnerisch 50 kWh/100km, voellig unabhaengig vom
    echten Verbrauch), ohne dass ein Sensor-Problem vorliegt."""
    if verbrauch_kwh is None or not km or km <= 0 or km < min_km:
        return True
    per_100km = verbrauch_kwh / km * 100.0
    return min_kwh_per_100km <= per_100km <= max_kwh_per_100km


def trip_end_soc_correction(
    last_trip_end_ts: Optional[float],
    last_trip_soc_end: Optional[float],
    new_soc: float,
    ts: float,
    max_delta: float,
    window_s: float,
) -> Optional[float]:
    """Entscheidet, ob ein neuer SoC-Messwert eine kurz zuvor abgeschlossene
    Fahrt nachtraeglich korrigieren soll (siehe coordinator.py::
    _maybe_correct_last_trip_end_soc()).

    Hintergrund, aus echten Produktionsdaten bestaetigt (siehe const.py::
    TRIP_END_SOC_CORRECTION_MAX_DELTA/_WINDOW_S): der SoC-Sensor meldet den
    finalen Wert am Fahrtende teils deutlich verzoegert -- "soc_end" der
    Fahrt friert lediglich den zu dem Zeitpunkt ZULETZT BEKANNTEN Wert ein
    (siehe coordinator.py::_run_trip_detection()). Ohne diese Korrektur
    verschwindet der nachtraegliche Rueckgang spurlos: er landet weder in
    der abgeschlossenen Fahrt (deren soc_end steht schon fest) noch in der
    naechsten (deren soc_start uebernimmt direkt den bereits korrigierten
    Wert).

    Liefert `new_soc` als korrigierten Wert, wenn ALLE zutreffen:
    - eine abgeschlossene Fahrt mit bekanntem soc_end existiert,
    - `new_soc` ist ein RUECKGANG (kein Anstieg -- das waere Ladung, ein
      eigenstaendiges Ereignis, hier nicht behandelt),
    - innerhalb `window_s` seit Fahrtende (reine Abdeckungs-Grenze, siehe
      const.py-Kommentar -- die eigentliche Sicherheit liefert `max_delta`),
    - die Differenz liegt innerhalb `max_delta` -- ein groesserer Sprung
      ist eher eine echte neue Fahrt/ein echter Standby-Ausreisser und
      bleibt bewusst unangetastet, UNABHAENGIG davon, wie viel Zeit
      vergangen ist (siehe const.py: Groesse, nicht Dauer, unterscheidet
      Nachzuegler von echten Ereignissen).

    Sonst None (keine Korrektur)."""
    if last_trip_end_ts is None or last_trip_soc_end is None:
        return None
    if ts - last_trip_end_ts > window_s:
        return None
    if new_soc >= last_trip_soc_end:
        return None
    if last_trip_soc_end - new_soc > max_delta:
        return None
    return new_soc


def trip_start_soc(
    history: list,
    now_ts: float,
    current_soc: Optional[float],
    last_trip_end_ts: Optional[float],
    last_trip_end_soc: Optional[float],
    lookback_s: float,
) -> Optional[float]:
    """SoC, mit dem eine soeben erkannte Fahrt beginnt (Issue #135).

    Der Fahrtdetektor erkennt eine Fahrt erst mit der ersten Aenderung des
    Kilometerstands. Bei Sensoren mit gebuendelten Meldungen (ganze Prozent,
    ~15 Minuten, SoC wenige ms VOR dem Kilometerstand) enthaelt der aktuelle SoC
    dann schon das erste Stueck der Fahrt -- eine kurze Fahrt begann und endete
    mit demselben Wert (0 kWh). Gesucht ist der SoC VOR der Fahrt:

    - Referenz ist der End-SoC der vorigen Fahrt (nach evtl. Korrektur), sonst der
      aelteste bekannte Wert im `history`.
    - `history`: Liste von (Zeit, SoC) in zeitlicher Reihenfolge; nur Eintraege
      nach dem Ende der vorigen Fahrt zaehlen.
    - Ein ANSTIEG im Stand ist Laden: die Referenz springt auf den neuen Wert.
    - Ein Rueckgang im Stand zaehlt zur neuen Fahrt (Vorkonditionierung, erstes
      Stueck der Fahrt), solange er juenger als `lookback_s` ist; ein aelterer ist
      Standby-Verlust und verschiebt die Referenz nach unten.
    - Liegt der aktuelle SoC ueber der Referenz (zwischenzeitlich geladen),
      gilt der aktuelle SoC.

    Ohne jede Information der aktuelle SoC (bisheriges Verhalten)."""
    cutoff = now_ts - lookback_s
    ref = last_trip_end_soc
    for entry in history or []:
        try:
            ts, soc = float(entry[0]), float(entry[1])
        except (TypeError, ValueError, IndexError):
            continue
        if last_trip_end_ts is not None and ts <= last_trip_end_ts:
            continue
        if ts > now_ts:
            continue
        if ref is None or soc > ref or ts <= cutoff:
            ref = soc
    if ref is None:
        return current_soc
    if current_soc is not None and current_soc > ref:
        return current_soc
    return ref


def battery_capacity_samples(history: list, min_soc_delta: float = 20.0) -> list[dict]:
    """Leitet aus abgeschlossenen Fremdladungen (coordinator.py "history")
    mit ausreichend grossem SoC-Hub eine implizite Akku-Gesamtkapazitaet ab:
    kwh / (|delta_soc| / 100). WICHTIG: "kwh" ist die vom Ladepunkt
    gemeldete/abgerechnete Energie, NICHT 1:1 die tatsaechlich in der
    Batterie gespeicherte -- auch DC-Schnellladung hat reale Ladeverluste
    (Innenwiderstand, BMS-Balancing, ueblich ~10-15%), die hier NICHT
    herausgerechnet werden (anders als bei Heim-Sessions, siehe
    home_capacity_sample(), gibt es fuer Fremdladungen keinen unabhaengigen
    zweiten Messwert, aus dem sich ein DC-Wirkungsgrad kalibrieren liesse).
    Das Ergebnis liegt deshalb typischerweise ueber der echten Kapazitaet --
    als Momentaufnahme unbrauchbar, aber als TREND ueber Monate/Jahre (faellt
    der Wert?) immer noch aussagekraeftig, da der unbekannte Verlustfaktor
    fuer ein bestimmtes Fahrzeug/Ladeverhalten ueber die Zeit ungefaehr
    konstant bleiben sollte. Ein zu kleiner Hub wird ausgeschlossen, weil die
    Ganzprozent-SoC-Quantisierung das Ergebnis sonst zusaetzlich dominiert.
    Rueckgabe: Liste von {"value": kWh, "ts": erfasst_ts} -- ungeordnet
    bezueglich Zeit sind nur Eintraege ohne erfasst_ts (uebersprungen);
    siehe estimate_battery_capacity_kwh() fuers zeitliche Zusammenfuehren
    mit anderen Quellen (z.B. Heim-Sessions)."""
    samples: list[dict] = []
    for rec in history:
        delta = rec.get("delta_soc")
        kwh = rec.get("kwh")
        ts = rec.get("erfasst_ts")
        if delta is None or kwh is None or ts is None or abs(delta) < min_soc_delta:
            continue
        samples.append({"value": round(kwh / (abs(delta) / 100.0), 2), "ts": ts})
    return samples


def home_capacity_sample(
    anchor_soc: Optional[float],
    anchor_wallbox_kwh: Optional[float],
    soc: Optional[float],
    wallbox_kwh: Optional[float],
    efficiency: Optional[float],
    min_soc_delta: float = 20.0,
) -> Optional[float]:
    """Analog battery_capacity_samples(), aber fuer eine einzelne
    abgeschlossene Heim-Ladesession: battery_kwh = wallbox_delta *
    efficiency (AC->Batterie-Wirkungsgrad, siehe EfficiencyCalibrator/
    measured_efficiency); implizite Kapazitaet = battery_kwh /
    (|delta_soc| / 100). Anders als bei Fremdladungen gibt es hier also
    tatsaechlich eine Wirkungsgradkorrektur -- der Ladepunkt (Wallbox)
    misst AC-Energie, nicht das, was am Ende in der Batterie ankommt.
    None ohne Anker/aktuelle Werte/Wirkungsgrad, oder wenn der SoC-Hub zu
    klein ist bzw. die Wallbox-Energie nicht gestiegen ist (z.B. Session
    zu kurz fuer eine belastbare Messung)."""
    if (
        anchor_soc is None or anchor_wallbox_kwh is None
        or soc is None or wallbox_kwh is None
        or efficiency is None or efficiency <= 0
    ):
        return None
    soc_delta = soc - anchor_soc
    wallbox_delta = wallbox_kwh - anchor_wallbox_kwh
    if abs(soc_delta) < min_soc_delta or wallbox_delta <= 0:
        return None
    battery_kwh = wallbox_delta * efficiency
    return round(battery_kwh / (abs(soc_delta) / 100.0), 2)


def estimate_battery_capacity_kwh(
    samples: list[dict], max_samples: int = 5, min_samples: int = 2
) -> Optional[float]:
    """Rollierender Schnitt der `max_samples` zeitlich neuesten Kapazitaets-
    Stichproben aus `samples` (Liste von {"value":..., "ts":...}, beliebige
    Quellen/Reihenfolge -- z.B. Fremdladungen aus battery_capacity_samples()
    gemischt mit Heim-Sessions aus home_capacity_sample(); wird hier explizit
    nach ts absteigend sortiert, damit die tatsaechlich neuesten Werte
    unabhaengig von der jeweiligen Quellen-Reihenfolge gewinnen). None unter
    `min_samples` -- eine einzelne Stichprobe kann ein Ausreisser sein, erst
    mehrere gemeinsam sind ein verlaessliches Signal fuer den tatsaechlichen
    Alterungstrend."""
    ordered = sorted(samples, key=lambda s: s["ts"], reverse=True)
    recent = ordered[:max_samples]
    if len(recent) < min_samples:
        return None
    values = [s["value"] for s in recent]
    return round(sum(values) / len(values), 2)


def temperature_bucket(temp_c: Optional[float], boundaries: tuple = (0.0, 10.0, 20.0)) -> Optional[str]:
    """Ordnet eine Aussentemperatur (°C) einem Band zu, z.B. fuer
    boundaries=(0, 10, 20): "<0°C", "0-10°C", "10-20°C", ">20°C" (untere
    Grenze eines Bands ist inklusiv). None ohne Temperatur."""
    if temp_c is None:
        return None
    sorted_b = sorted(boundaries)
    for i, b in enumerate(sorted_b):
        if temp_c < b:
            return f"<{b:g}°C" if i == 0 else f"{sorted_b[i - 1]:g}-{b:g}°C"
    return f">{sorted_b[-1]:g}°C"


def temperature_bucket_stable(
    temp_c: Optional[float],
    boundaries: tuple,
    last_bucket: Optional[str],
    margin: float = 1.0,
) -> Optional[str]:
    """temperature_bucket() mit Hysterese: liegt die Temperatur innerhalb von
    `margin` °C um eine Bandgrenze, bleibt das zuletzt gewaehlte Band erhalten,
    sofern es zu den beiden moeglichen Baendern an dieser Grenze gehoert. Ohne
    das schaltet eine um die Grenze schwankende Aussentemperatur (z.B. nachts
    um 10 °C) den Verbrauchsschnitt minuetlich zwischen zwei Baendern hin und
    her (29,9 <-> 20,3 kWh/100 km), und damit Puffer, Bedarf und Modus."""
    raw = temperature_bucket(temp_c, boundaries)
    if temp_c is None or last_bucket is None or last_bucket == raw:
        return raw
    low = temperature_bucket(temp_c - margin, boundaries)
    high = temperature_bucket(temp_c + margin, boundaries)
    if low != high and last_bucket in (low, high):
        return last_bucket
    return raw


def temp_bucket_contribution(
    rec: dict, boundaries: tuple = (0.0, 10.0, 20.0)
) -> Optional[tuple]:
    """Beitrag EINER Fahrt zu consumption_by_temp_bucket(): (Band, kWh, km)
    -- oder None, wenn Verbrauch/km/Start-Temperatur fehlen (siehe dort).
    Fuer eine laufend gepflegte Lebenszeit-Baseline je Band (siehe
    consumption_by_temp_bucket_from_totals(), coordinator.py::
    _apply_trip_baselines()).

    Liefert bewusst die ROHEN kWh/km statt schon das kWh/100km-Verhaeltnis
    dieser einen Fahrt -- der Aufrufer summiert kWh und km getrennt ueber
    alle Fahrten eines Bands und bildet das Verhaeltnis erst am Ende
    (Summe/Summe statt Mittelwert der Einzelverhaeltnisse). Sonst wuerde
    eine kurze Fahrt (wenige km, aber derselbe absolute SoC-Quantisierungs-
    fehler wie eine lange) mit demselben Gewicht eingehen wie eine lange,
    praezise Fahrt -- ihr relativer Fehler ist aber um ein Vielfaches
    groesser. Summe/Summe gewichtet automatisch nach Strecke und mittelt
    den Quantisierungsfehler kurzer Fahrten korrekt heraus."""
    verbrauch = rec.get("verbrauch_kwh")
    km = rec.get("km")
    temp = rec.get("temp_start")
    if verbrauch is None or not km or km <= 0 or temp is None:
        return None
    bucket = temperature_bucket(temp, boundaries)
    return bucket, verbrauch, km


def consumption_by_temp_bucket(
    fahrten: list, boundaries: tuple = (0.0, 10.0, 20.0), min_samples: int = 3
) -> dict:
    """Durchschnittlicher Verbrauch (kWh/100km) je Temperaturband, aus
    Fahrten mit bekanntem Verbrauch, km und Start-Temperatur (Feld
    "temp_start", siehe coordinator.py::_run_trip_detection()/
    _build_trip_record()). Baender mit weniger als `min_samples` Fahrten
    werden ausgelassen -- zu wenige Datenpunkte waeren kein verlaesslicher
    Schnitt und wuerden range_estimate_km() eher verschlechtern als
    verbessern. Summe kWh / Summe km je Band statt Mittelwert der
    Einzelfahrt-Verhaeltnisse -- siehe temp_bucket_contribution()."""
    buckets: dict[str, dict] = {}
    for rec in fahrten:
        contribution = temp_bucket_contribution(rec, boundaries)
        if contribution is None:
            continue
        bucket, kwh, km = contribution
        entry = buckets.setdefault(bucket, {"sum_kwh": 0.0, "sum_km": 0.0, "count": 0})
        entry["sum_kwh"] += kwh
        entry["sum_km"] += km
        entry["count"] += 1
    return {
        bucket: round(v["sum_kwh"] / v["sum_km"] * 100.0, 2)
        for bucket, v in buckets.items()
        if v["count"] >= min_samples
    }


def consumption_by_temp_bucket_from_totals(temp_bucket_totals: dict, min_samples: int = 3) -> dict:
    """Wie consumption_by_temp_bucket(), aber aus einer laufend gepflegten
    Summe/Anzahl je Band (siehe temp_bucket_contribution(), inkrementell
    gepflegt in coordinator.py::_apply_trip_baselines()) statt aus der
    vollen fahrten-Liste -- `temp_bucket_totals` je Band: {"sum_kwh":
    Summe kWh, "sum_km": Summe km, "count": Anzahl Fahrten}. Liefert
    IDENTISCHE Ergebnisse, unabhaengig davon, ob/wie weit die fahrten-
    Liste inzwischen archiviert/gekuerzt wurde."""
    return {
        bucket: round(v["sum_kwh"] / v["sum_km"] * 100.0, 2)
        for bucket, v in (temp_bucket_totals or {}).items()
        if v.get("count", 0) >= min_samples and v.get("sum_km", 0) > 0
    }


def trips_by_temp_bucket_from_totals(temp_bucket_totals: dict) -> dict:
    """Datenbasis hinter consumption_by_temp_bucket_from_totals(): je Band
    {"fahrten": Anzahl, "km": Summe km}, und zwar fuer ALLE Baender mit
    mindestens einer Fahrt, auch unter der Mindestanzahl (min_samples) --
    damit sichtbar ist, wie belastbar ein Schnitt ist und warum ein Band noch
    fehlt. Aendert nichts an der Berechnung des Verbrauchs."""
    result = {}
    for bucket, v in (temp_bucket_totals or {}).items():
        if not isinstance(v, dict):
            continue
        count = v.get("count", 0)
        if not isinstance(count, (int, float)) or isinstance(count, bool) or count <= 0:
            continue
        km = v.get("sum_km", 0.0)
        km = float(km) if isinstance(km, (int, float)) and not isinstance(km, bool) else 0.0
        result[bucket] = {"fahrten": int(count), "km": round(max(0.0, km), 1)}
    return result


def trip_discharge_pct(rec: dict) -> float:
    """Entlade-Beitrag (Prozentpunkte) EINER Fahrt zu equivalent_full_cycles()
    -- 0.0 ohne bekanntes delta_soc. Fuer eine laufend gepflegte Lebenszeit-
    Baseline (siehe equivalent_full_cycles_from_totals(), coordinator.py::
    _apply_trip_baselines()), damit die Vollzyklen-Zahl nicht mehr von der
    Laenge der fahrten-Liste abhaengt."""
    delta = rec.get("delta_soc")
    return abs(delta) if delta is not None else 0.0


def charge_pct_of_history_entry(rec: dict) -> float:
    """Lade-Beitrag (Prozentpunkte) EINER Fremdladung zu
    equivalent_full_cycles() -- auf >= 0 geklemmt (analog dort), 0.0 ohne
    bekanntes delta_soc. Gegenstueck zu trip_discharge_pct() fuer "history"."""
    delta = rec.get("delta_soc")
    return max(0.0, delta) if delta is not None else 0.0


def equivalent_full_cycles_from_totals(
    vehicle_discharge_kwh_total: float,
    history_charge_pct_total: float,
    home_charge_pct_total: float,
    usable_kwh: float,
) -> float:
    """Wie equivalent_full_cycles(), aber die Entladeseite kommt seit
    2026-09-22 aus dem Live-SoC-Ratchet (coordinator.py::self.data
    ["vehicle_discharge_kwh_total"], siehe engine.vehicle_discharge_update())
    statt aus der Fahrtenbuch-delta_soc-Summe -- Nutzerfeedback: Fahrten OHNE
    delta_soc (z.B. durch eine WiCAN-Verbindungsluecke am Start/Ende einer
    Fahrt, siehe is_plausible_trip_consumption()-Docstring) wurden bei der
    alten fahrten-basierten Summe komplett uebersprungen (siehe
    trip_discharge_pct()), obwohl real entladen wurde -- der Live-SoC-Ratchet
    erfasst JEDE SoC-Abnahme kontinuierlich, unabhaengig von einzelnen
    Fahrt-Grenzen, UND zusaetzlich Standby-Verluste zwischen Fahrten (die die
    Fahrtenbuch-Summe ohnehin nie erfasst hat) -- beides zusammen macht die
    Zyklenzaehlung vollstaendiger.

    Umrechnung kWh -> Prozentpunkte ueber `usable_kwh` -- bewusst der FESTE,
    konfigurierte Wert (CONF_USABLE_KWH), NICHT die geschaetzte tatsaechliche
    Kapazitaet (battery_capacity_kwh(), altert mit der Zeit): ein Vollzyklus
    soll ueber die Lebenszeit des Akkus konsistent gezaehlt werden, eine mit
    der Alterung schrumpfende Kapazitaet wuerde sonst dieselbe reale Nutzung
    im Lauf der Zeit als IMMER MEHR Zyklen zaehlen (Nutzerentscheidung
    2026-09-22: "festen wert aus configflow nutzen").

    Ladeseite unveraendert (Fremd-/Heim-Ladungen bleiben Session-basiert,
    haben nicht dasselbe Fahrtgrenzen-Luecken-Problem). Liefert bei
    unveraenderten Summen IDENTISCHE Ergebnisse, unabhaengig davon, ob/wie
    weit die history-Detail-Liste inzwischen archiviert/gekuerzt wurde --
    history_charge_pct_total wird nie rueckwirkend durch eine Kuerzung
    veraendert, nur durch echtes Hinzufuegen/Bearbeiten/Loeschen einzelner
    Eintraege. 0 Entladeanteil, wenn usable_kwh <= 0 (Konfigurationsfehler,
    identisch zu kwh_to_soc_percent()'s Verhalten)."""
    discharge_pct = max(0.0, vehicle_discharge_kwh_total) / usable_kwh * 100.0 if usable_kwh > 0 else 0.0
    charge_pct = max(0.0, history_charge_pct_total) + max(0.0, home_charge_pct_total)
    return round((discharge_pct + charge_pct) / 200.0, 2)


def equivalent_full_cycles(fahrten: list, history: list, home_charge_pct_total: float = 0.0) -> float:
    """Aequivalente Vollzyklen (0%->100%->0% waere 1 Zyklus) aus der SoC-
    Delta-Historie: Entladung aus `fahrten` (Fahrtenbuch, |delta_soc| je
    Fahrt) plus Ladung aus `history` (Fremdladungen, delta_soc je Ladung,
    auf >= 0 geklemmt) plus `home_charge_pct_total` (Summe der SoC-Zuwaechse
    aller Heim-Ladesessions, siehe coordinator.py::_set_home()/
    _record_home_charge_pct() -- anders als bei battery_capacity_kwh() zaehlt
    hier JEDE Heim-Session, unabhaengig von SoC-Hub-Schwelle oder kalibriertem
    Wirkungsgrad, da fuer die reine Prozentpunkt-Summe kein kWh-Wert noetig
    ist). Jeder volle Zyklus zeigt sich als je ein Lade- UND ein Entlade-
    Ereignis mit zusammen 200 Prozentpunkten, daher die Summe durch 200
    statt 100."""
    discharge_pct = sum(
        abs(rec["delta_soc"]) for rec in fahrten if rec.get("delta_soc") is not None
    )
    charge_pct = sum(
        max(0.0, rec["delta_soc"]) for rec in history if rec.get("delta_soc") is not None
    )
    charge_pct += max(0.0, home_charge_pct_total)
    return round((discharge_pct + charge_pct) / 200.0, 2)


def home_session_solar_and_cost(sessions: list) -> dict:
    """Wertet evcc-eigene Heim-Ladesessions aus (siehe coordinator.py::
    _set_home(), Feld "home_sessions" -- je Eintrag {"kwh", "solar_pct"?,
    "kosten"?}, "solar_pct"/"kosten" fehlen, wenn die jeweilige evcc-
    Session-Entity beim Session-Ende nicht konfiguriert/verfuegbar war).

    - "solar_pct": kWh-gewichteter Solaranteil (%) ueber alle Sessions mit
      bekanntem solar_pct -- eine 2-kWh-Session mit 100% Solar soll den
      Schnitt nicht genauso stark ziehen wie eine 20-kWh-Session mit 0%.
    - "kosten_gesamt": reine Summe aus "kosten" -- das ist bereits der
      evcc-Gesamtpreis der jeweiligen Session (siehe _set_home()-Kommentar:
      evccs "sessionPrice" ist Waehrung, nicht Waehrung/kWh), daher KEINE
      Multiplikation mit kWh, nur Aufsummieren.
    - "preis_je_kwh": aus kosten_gesamt / kwh-Summe der bepreisten Sessions
      abgeleitet (nicht direkt aus evcc) -- praktischer Vergleichswert,
      aber nur so genau wie das Sample.

    Fehlende Werte werden ausgelassen, nicht als 0 gewertet -- eine
    Session ohne solar_pct/kosten darf den jeweils anderen Schnitt nicht
    verzerren. Ein Schluessel fehlt in der Rueckgabe ganz, wenn keine
    einzige Session dafuer Daten hat (bzw. die kWh-Summe 0 waere)."""
    result: dict = {}

    solar_kwh_sum = 0.0
    solar_weighted_sum = 0.0
    for s in sessions:
        solar_pct = s.get("solar_pct")
        kwh = s.get("kwh")
        if solar_pct is None or kwh is None or kwh <= 0:
            continue
        solar_kwh_sum += kwh
        solar_weighted_sum += solar_pct * kwh
    if solar_kwh_sum > 0:
        result["solar_pct"] = round(solar_weighted_sum / solar_kwh_sum, 1)

    kosten_gesamt = 0.0
    priced_kwh_sum = 0.0
    has_kosten = False
    for s in sessions:
        kosten = s.get("kosten")
        kwh = s.get("kwh")
        if kosten is None or kwh is None or kwh <= 0:
            continue
        has_kosten = True
        kosten_gesamt += kosten
        priced_kwh_sum += kwh
    if has_kosten:
        result["kosten_gesamt"] = round(kosten_gesamt, 2)
        if priced_kwh_sum > 0:
            result["preis_je_kwh"] = round(kosten_gesamt / priced_kwh_sum, 4)

    return result


def aggregate_sessions_by_vehicle(sessions: list) -> dict:
    """Summiert evccs eigenes Ladelogbuch (`GET /api/sessions`, siehe
    evcc_client.py) je Fahrzeugname -- evcc selbst liefert diese Summen
    nicht fertig aggregiert, das musste bisher die evcc_intg-Integration
    client-seitig berechnen (siehe deren `calculate_session_sums()`); hier
    dieselbe Rechnung fuer den direkten evcc-Zugriff nachgebaut.

    Erwartete Felder je Session (fehlende/ungueltige werden als 0
    gewertet, wie bei evcc_intg): "vehicle" (Name, Gruppierungs-
    schluessel), "chargedEnergy" (kWh), "price" (Gesamtkosten in
    Waehrung, KEIN Preis/kWh), "chargeDuration" (Nanosekunden).

    Rueckgabe: {vehicle_name: {"chargedEnergy": kWh, "cost": Waehrung,
    "chargeDuration": Sekunden}}. Sessions ohne (oder mit leerem)
    "vehicle"-Feld werden ausgelassen -- ohne Fahrzeugnamen liesse sich
    kein Eintrag zuordnen."""
    sums: dict = {}
    for session in sessions:
        vehicle = session.get("vehicle")
        if not vehicle:
            continue
        energy = session.get("chargedEnergy", 0)
        if not isinstance(energy, (int, float)):
            energy = 0
        cost = session.get("price", 0)
        if not isinstance(cost, (int, float)):
            cost = 0
        duration_ns = session.get("chargeDuration", 0)
        duration_s = duration_ns / 1_000_000_000 if isinstance(duration_ns, (int, float)) and duration_ns > 0 else 0

        entry = sums.setdefault(vehicle, {"chargedEnergy": 0.0, "cost": 0.0, "chargeDuration": 0.0})
        entry["chargedEnergy"] += energy
        entry["cost"] += cost
        entry["chargeDuration"] += duration_s
    return sums


def parse_evcc_timestamp(value) -> Optional[float]:
    """evccs "created"/"finished" (RFC3339 MIT NANOSEKUNDEN und Zeitzone,
    z.B. "2026-10-03T10:45:57.530763933+02:00") -> UTC-Epoch. None bei
    fehlendem/ungueltigem Wert (kein Absturz). Ein noch LAUFENDE Session
    meldet evcc mit Go-Nullzeit ("0001-01-01T00:00:00Z") -- wird als
    regulaerer (stark negativer) Epoch zurueckgegeben, die Aufrufer
    (accumulate_new_sessions()) behandeln Werte <= 0 als "nicht beendet"."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


# Ein offener evcc-Session-Zwischenstand gehoert nur dann zur selben Session wie
# der vorige Eintrag, wenn nicht mehr als so viele Sekunden dazwischen liegen
# (Ladepause ueber Nacht bei angestecktem Auto ist moeglich).
HOME_SESSION_CONTINUE_MAX_GAP_S = 12 * 3600.0
# Toleranz beim Zuordnen eines Eintrags zum Zeitfenster einer evcc-Session.
HOME_SESSION_WINDOW_SLACK_S = 600.0


def _home_rec_number(rec: dict, key: str) -> Optional[float]:
    value = rec.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def home_session_continues(prev: Optional[dict], rec: dict, max_gap_s: float = HOME_SESSION_CONTINUE_MAX_GAP_S) -> bool:
    """True, wenn `rec` ein neuerer Zwischenstand DERSELBEN evcc-Session wie
    `prev` ist und `prev` darum ersetzt werden soll, statt als weiterer Eintrag
    zu zaehlen. Grund: evccs "sessionEnergy"/"sessionPrice" sind kumulativ ueber
    die ganze Session (sie endet erst beim Abstecken), _set_home() schreibt aber
    bei JEDEM Leistungsabfall unter die Schwelle einen Eintrag -- ein Auto, das
    beim sanften Laden mehrfach pausiert, ergab so mehrere Eintraege mit
    wachsenden Zwischenstaenden, die kosten_gesamt, Solaranteil und kWh-Summe
    der Heimladung mehrfach zaehlten.

    Gleiche Session, wenn: `prev` als offen markiert ist ("offen": das
    Fahrzeug war beim Schreiben noch angesteckt), `rec` an dem Stand
    weitermacht, an dem `prev` aufhoerte ("ab_kwh": sessionEnergy beim Start
    des Abschnitts, innerhalb 0,15 kWh von prev["kwh"]; beginnt evcc dagegen
    eine NEUE Session, steht dort ein Wert nahe 0, auch wenn die neue Session
    spaeter groesser wird als die vorige), kWh (und Kosten, wenn beide bekannt)
    nicht gesunken sind und hoechstens `max_gap_s` Sekunden dazwischen liegen.
    Fehlt "ab_kwh" oder die Marke (Altbestand, Abstecken, Neustart mitten in
    der Session), wird nichts ersetzt: lieber ein Duplikat als ein verlorener
    Eintrag."""
    if not isinstance(prev, dict) or not prev.get("offen"):
        return False
    prev_kwh, kwh = _home_rec_number(prev, "kwh"), _home_rec_number(rec, "kwh")
    if prev_kwh is None or kwh is None or kwh < prev_kwh - 0.005:
        return False
    start_kwh = _home_rec_number(rec, "ab_kwh")
    if start_kwh is None or abs(start_kwh - prev_kwh) > 0.15:
        return False
    prev_cost, cost = _home_rec_number(prev, "kosten"), _home_rec_number(rec, "kosten")
    if prev_cost is not None and cost is not None and cost < prev_cost - 0.005:
        return False
    prev_ts, ts = _home_rec_number(prev, "ts"), _home_rec_number(rec, "ts")
    if prev_ts is None or ts is None or ts < prev_ts or ts - prev_ts > max_gap_s:
        return False
    return True


def collapse_home_sessions_by_evcc(
    records: list,
    evcc_sessions: list,
    vehicle: Optional[str] = None,
    slack_s: float = HOME_SESSION_WINDOW_SLACK_S,
) -> tuple[list, int]:
    """Bereinigt den Bestand von "home_sessions" (siehe home_session_continues()):
    Eintraege, deren Zeitstempel in das Zeitfenster DERSELBEN evcc-Session
    fallen (aus evccs eigenem Ladelogbuch, `created` bis `finished`, eine noch
    laufende Session hat die Go-Nullzeit), sind Zwischenstaende dieser einen
    Session -- es bleibt je Session nur der juengste (hoechste kumulative Wert).
    Die Zuordnung ueber evccs echte Sessions statt ueber eine Groessen-Heuristik
    legt keine zwei verschiedenen Sessions zusammen. Eintraege ohne passende
    evcc-Session (z.B. aus der Schaetzung ohne evcc, oder aus einem gekuerzten
    Logbuch) bleiben unveraendert. `vehicle` beschraenkt auf die Sessions
    dieses Fahrzeugs (None: alle). Die Reihenfolge der Liste bleibt erhalten.
    Rueckgabe: (neue Liste, Zahl der entfernten Eintraege)."""
    windows = []
    for idx, session in enumerate(evcc_sessions or []):
        if not isinstance(session, dict):
            continue
        if vehicle and session.get("vehicle") != vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        if created is None or created <= 0:
            continue
        finished = parse_evcc_timestamp(session.get("finished"))
        end = float("inf") if finished is None or finished <= 0 else finished
        windows.append((created, end, idx))
    if not windows:
        return list(records or []), 0
    windows.sort()
    keep_ts: dict = {}   # evcc-Session-Index -> Index des juengsten Eintrags
    owner: dict = {}     # Eintrags-Index -> evcc-Session-Index
    for rec_idx, rec in enumerate(records or []):
        ts = _home_rec_number(rec, "ts") if isinstance(rec, dict) else None
        if ts is None:
            continue
        match = None
        for created, end, sess_idx in windows:
            if created - slack_s <= ts <= end + slack_s:
                match = sess_idx   # spaeteste passende Session (windows ist nach created sortiert)
        if match is None:
            continue
        owner[rec_idx] = match
        best = keep_ts.get(match)
        if best is None or ts >= (_home_rec_number(records[best], "ts") or 0.0):
            keep_ts[match] = rec_idx
    drop = {rec_idx for rec_idx, sess_idx in owner.items() if keep_ts.get(sess_idx) != rec_idx}
    result = [rec for rec_idx, rec in enumerate(records) if rec_idx not in drop]
    return result, len(drop)


def _session_number(session: dict, key: str) -> float:
    value = session.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    return float(value)


def accumulate_new_sessions(
    sessions: list,
    watermarks: dict,
    kwh_acc: dict,
    cost_acc: dict,
) -> tuple[dict, dict, dict]:
    """Wasserzeichen-Verfahren fuer evccs Ladelogbuch (siehe coordinator.py::
    _refresh_evcc_sessions()): addiert nur BEENDETE Sessions (evcc-Feld
    "finished" gesetzt, nicht die Go-Nullzeit), deren "created" strikt NEUER
    ist als das je Fahrzeug gespeicherte Wasserzeichen, zur persistierten
    Laufsumme (kWh aus "chargedEnergy", Kosten aus "price") und setzt das
    Wasserzeichen auf das neueste gezaehlte "created". Einmal gezaehlte
    Energie/Kosten bleiben damit bestehen, auch wenn die Session spaeter aus
    evccs Log herausfaellt (geloescht/rollierendes Fenster/DB-Reset) -- und
    ein Teilwert einer noch laufenden Session wird nie eingefroren.

    Rein funktional: die Eingabe-Dicts bleiben unveraendert, Rueckgabe ist
    (watermarks, kwh_acc, cost_acc) als NEUE Dicts. Sessions ohne
    "vehicle" oder ohne lesbares "created" werden ausgelassen. Idempotent --
    ein zweiter Lauf mit derselben Session-Liste aendert nichts."""
    wm = dict(watermarks)
    kwh = dict(kwh_acc)
    cost = dict(cost_acc)
    fresh = []
    for session in sessions:
        if not isinstance(session, dict):
            continue
        vehicle = session.get("vehicle")
        if not vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        finished = parse_evcc_timestamp(session.get("finished"))
        if created is None or finished is None or finished <= 0:
            continue
        if created <= wm.get(vehicle, float("-inf")):
            continue
        fresh.append((created, vehicle, _session_number(session, "chargedEnergy"), _session_number(session, "price")))
    for created, vehicle, energy, price in sorted(fresh, key=lambda x: x[0]):
        kwh[vehicle] = kwh.get(vehicle, 0.0) + energy
        cost[vehicle] = cost.get(vehicle, 0.0) + price
        wm[vehicle] = created
    return wm, kwh, cost


SESSION_LEDGER_MAX_ENTRIES = 3000


def _session_ledger_key(session: dict, created: float) -> str:
    """Schluessel einer evcc-Session im Session-Verzeichnis: evccs ID PLUS
    "created" (die ID beginnt nach einem DB-Reset von vorn)."""
    sid = session.get("id")
    sid_text = "" if isinstance(sid, bool) or sid is None else str(sid)
    return f"{sid_text}@{int(round(created))}"


def accumulate_sessions_ledger(
    sessions: list,
    watermarks: dict,
    kwh_acc: dict,
    cost_acc: dict,
    ledger: dict,
    seed: bool = False,
) -> dict:
    """Wie accumulate_new_sessions(), aber mit einem persistenten Session-
    Verzeichnis statt nur einem Wasserzeichen (Issue #126). Je beendeter evcc-
    Session MIT Fahrzeug steht im Verzeichnis, was bisher fuer sie gebucht
    wurde: `{schluessel: [fahrzeug, kwh, kosten, created]}`, Schluessel =
    evcc-ID plus created (siehe _session_ledger_key()).

    - Neue Session (nicht im Verzeichnis): wird voll gebucht, AUCH wenn sie
      aelter ist als das Wasserzeichen -- z. B. eine in evcc erst nachtraeglich
      dem Fahrzeug zugeordnete Session (vorher fiel sie dauerhaft durch).
    - Bekannte Session mit geaenderter Energie/Kosten: nur die Differenz wird
      nachgebucht (vorher blieb ein Zwischenwert festgeschrieben). Aendert sich
      das Fahrzeug, wandert der gebuchte Betrag vom alten zum neuen.
    - Verschwindet eine Session aus evccs Log (rollierendes Fenster, DB-Reset),
      bleibt ihre gebuchte Energie in der Laufsumme; ihr Verzeichniseintrag
      bleibt ebenfalls (sonst wuerde sie bei einem kurzzeitig gekuerzten Log
      doppelt gezaehlt). Nur ueber SESSION_LEDGER_MAX_ENTRIES hinaus fallen die
      aeltesten Eintraege weg.
    - `seed=True` (einmalige Migration von Bestandsinstallationen): Sessions mit
      Fahrzeug, deren created nicht ueber dem Wasserzeichen liegt, gelten als
      schon gezaehlt und kommen mit ihren aktuellen Werten ins Verzeichnis,
      ohne gebucht zu werden. Fruehere Fehlbuchungen lassen sich so nicht
      rekonstruieren.
    - Das Wasserzeichen (neuestes created je Fahrzeug) bleibt erhalten, es dient
      nur noch open_session_sums() fuer die laufende Session.

    Rein funktional. Rueckgabe: {"watermarks", "kwh", "cost", "ledger",
    "nachgebucht": Zahl der rueckwirkend gebuchten/aktualisierten Sessions,
    "nachgebucht_kwh", "nachgebucht_kosten"} -- die letzten drei nur fuer das
    Ereignisprotokoll (normale neue Sessions zaehlen nicht dazu); dazu
    "nachgebucht_posten": [(fahrzeug, created, d_kwh, d_kosten)] je rueckwirkend
    gebuchter Differenz (Grundlage der periodengerechten Zuordnung, siehe
    shift_period_baselines_for_retro())."""
    wm = dict(watermarks)
    kwh = dict(kwh_acc)
    cost = dict(cost_acc)
    book = {key: list(entry) for key, entry in (ledger or {}).items() if isinstance(entry, (list, tuple)) and len(entry) == 4}
    old_wm = dict(wm)
    retro_count = 0
    retro_kwh = 0.0
    retro_cost = 0.0
    retro_items: list = []
    items = []
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        vehicle = session.get("vehicle")
        if not vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        finished = parse_evcc_timestamp(session.get("finished"))
        if created is None or finished is None or finished <= 0:
            continue
        items.append(
            (created, vehicle, _session_ledger_key(session, created),
             _session_number(session, "chargedEnergy"), _session_number(session, "price"))
        )
    for created, vehicle, key, energy, price in sorted(items, key=lambda x: x[0]):
        entry = book.get(key)
        if entry is None:
            if seed and created <= old_wm.get(vehicle, float("-inf")):
                book[key] = [vehicle, energy, price, created]   # schon frueher gezaehlt, nicht buchen
            else:
                kwh[vehicle] = kwh.get(vehicle, 0.0) + energy
                cost[vehicle] = cost.get(vehicle, 0.0) + price
                book[key] = [vehicle, energy, price, created]
                if created <= old_wm.get(vehicle, float("-inf")):
                    retro_count += 1
                    retro_kwh += energy
                    retro_cost += price
                    retro_items.append((vehicle, created, energy, price))
        else:
            old_vehicle, old_energy, old_price = entry[0], float(entry[1]), float(entry[2])
            if old_vehicle == vehicle and abs(energy - old_energy) < 1e-6 and abs(price - old_price) < 1e-6:
                continue
            if old_vehicle != vehicle:
                retro_items.append((old_vehicle, created, -old_energy, -old_price))
                retro_items.append((vehicle, created, energy, price))
                kwh[old_vehicle] = max(0.0, kwh.get(old_vehicle, 0.0) - old_energy)
                cost[old_vehicle] = max(0.0, cost.get(old_vehicle, 0.0) - old_price)
                kwh[vehicle] = kwh.get(vehicle, 0.0) + energy
                cost[vehicle] = cost.get(vehicle, 0.0) + price
            else:
                retro_items.append((vehicle, created, energy - old_energy, price - old_price))
                kwh[vehicle] = max(0.0, kwh.get(vehicle, 0.0) + energy - old_energy)
                cost[vehicle] = max(0.0, cost.get(vehicle, 0.0) + price - old_price)
            book[key] = [vehicle, energy, price, created]
            retro_count += 1
            retro_kwh += energy - old_energy if old_vehicle == vehicle else energy
            retro_cost += price - old_price if old_vehicle == vehicle else price
        if created > wm.get(vehicle, float("-inf")):
            wm[vehicle] = created
    if len(book) > SESSION_LEDGER_MAX_ENTRIES:
        keep = sorted(book.items(), key=lambda kv: kv[1][3], reverse=True)[:SESSION_LEDGER_MAX_ENTRIES]
        book = dict(keep)
    return {
        "watermarks": wm, "kwh": kwh, "cost": cost, "ledger": book,
        "nachgebucht": retro_count, "nachgebucht_kwh": round(retro_kwh, 3), "nachgebucht_kosten": round(retro_cost, 3),
        "nachgebucht_posten": retro_items,
    }


def home_sessions_as_evcc_sessions(records: list) -> list:
    """Macht die eigenen Heim-Ladesessions ("home_sessions", Methode generisch,
    ohne evcc) fuer das Panel lesbar: dieselbe Form wie evccs Ladelogbuch
    (created/finished/chargedEnergy/solarPercentage/price), damit "Laden &
    Kosten" sie wie evcc-Sessions anzeigt und in Energie, Kosten, Ø Preis und
    Heim PV/Netz mitrechnet (Issue #127). "ts" ist der Zeitpunkt des Eintrags
    (Ende bzw. letzter Zwischenstand). Neuere Eintraege tragen zusaetzlich
    "start_ts", "soc_start" und "soc_end": daraus werden Beginn (created), Dauer
    und SoC-Hub; aeltere Eintraege kennen nur das Ende, das Panel zeigt dann
    weder Dauer noch SoC. Offene Sessions bekommen kein "finished".
    Neueste zuerst, wie die Eingabe; Eintraege ohne gueltigen Zeitstempel
    oder ohne Energie werden ausgelassen."""
    result = []
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        ts = rec.get("ts")
        kwh = rec.get("kwh")
        if not isinstance(ts, (int, float)) or isinstance(ts, bool) or ts <= 0:
            continue
        if not isinstance(kwh, (int, float)) or isinstance(kwh, bool) or kwh <= 0:
            continue
        iso = datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        start = rec.get("start_ts")
        if isinstance(start, (int, float)) and not isinstance(start, bool) and 0 < start < ts:
            created = datetime.fromtimestamp(start, tz=timezone.utc).isoformat()
        else:
            created = iso
        session = {"id": f"home-{int(ts)}", "created": created, "vehicle": "", "chargedEnergy": float(kwh)}
        if not rec.get("offen"):
            session["finished"] = iso
        for src, dst in (("soc_start", "socStart"), ("soc_end", "socEnd")):
            value = rec.get(src)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                session[dst] = float(value)
        if isinstance(rec.get("solar_pct"), (int, float)):
            session["solarPercentage"] = float(rec["solar_pct"])
        if isinstance(rec.get("kosten"), (int, float)):
            session["price"] = float(rec["kosten"])
        result.append(session)
    return result


def plan_home_period_catchup(sessions: list, vehicle: str, period_starts: dict, period_values: dict) -> list:
    """Periodengerechter Teil des Abgleichs (Issue #126): je laufender Periode
    (Tag/Woche/Monat/Jahr) die Mindest-Menge, die ihr Wert noch zu niedrig ist.

    Eine beendete evcc-Session, die in der Periode BEGONNEN hat (`created` ab
    Periodenbeginn), wird nach ihrem Ende gebucht und muss damit im Periodenwert
    stecken -- der Periodenwert kann also nie unter der Summe dieser Sessions
    liegen. Liegt er darunter, fehlt mindestens der Unterschied (z. B. weil die
    Session erst nachtraeglich zugeordnet wurde oder weil ein frueherer Abgleich
    die Korrektur aus allen Perioden herausgerechnet hat). Nur eine
    UNTERGRENZE: was nicht eindeutig einer Periode zuzuordnen ist, bleibt
    unberuehrt.

    `period_starts`: Periodenname -> Beginn als Unix-Zeit. `period_values`:
    Periodenname -> {"kwh": aktueller Periodenwert, "kosten": ...}; eine Periode
    ohne Wert (kein/veralteter Eintrag) wird ausgelassen. Rueckgabe je Periode
    {"periode", "sessions", "log_kwh", "log_kosten", "wert_kwh", "wert_kosten",
    "differenz_kwh", "differenz_kosten"} (Differenzen >= 0), in Reihenfolge von
    `period_starts`."""
    result = []
    for name, start in period_starts.items():
        value = period_values.get(name)
        if value is None:
            continue
        count, kwh, cost = 0, 0.0, 0.0
        for session in sessions or []:
            if not isinstance(session, dict) or session.get("vehicle") != vehicle:
                continue
            created = parse_evcc_timestamp(session.get("created"))
            finished = parse_evcc_timestamp(session.get("finished"))
            if created is None or finished is None or finished <= 0 or created < start:
                continue
            count += 1
            kwh += _session_number(session, "chargedEnergy")
            cost += _session_number(session, "price")
        result.append({
            "periode": name, "sessions": count,
            "log_kwh": round(kwh, 2), "log_kosten": round(cost, 2),
            "wert_kwh": round(value["kwh"], 2), "wert_kosten": round(value["kosten"], 2),
            "differenz_kwh": round(max(0.0, kwh - value["kwh"]), 2),
            "differenz_kosten": round(max(0.0, cost - value["kosten"]), 2),
        })
    return result


HOME_RECONCILE_MIN_KWH = 0.05


def plan_home_sessions_reconciliation(sessions: list, kwh_acc: dict, cost_acc: dict) -> list:
    """Vorschau der Reconciliation der Heimladen-Laufsummen (Issue #126, siehe
    coordinator.py::async_reconcile_home_sessions()): je Fahrzeug die Summe
    ALLER in evccs Log sichtbaren beendeten Sessions mit diesem Fahrzeug gegen
    die persistierte Laufsumme. Liegt die Laufsumme darunter, fehlt dort Energie
    (z. B. eine nachtraeglich zugeordnete oder spaeter gewachsene Session, die vor
    dem Session-Verzeichnis nicht gebucht wurde). Eine Laufsumme ueber der
    Log-Summe ist normal (Sessions, die aus evccs Log verschwunden sind, bleiben
    gezaehlt) und wird NIE gesenkt.

    Es ist deshalb eine MINDEST-Korrektur: Fehlte zugleich eine inzwischen aus
    dem Log verschwundene Session, wird sie nicht erkannt. Rueckgabe je Fahrzeug
    {"fahrzeug", "sessions", "aelteste" (ISO-Datum der aeltesten sichtbaren
    Session), "gebucht_kwh", "gebucht_kosten", "log_kwh", "log_kosten",
    "differenz_kwh", "differenz_kosten" (beide >= 0), "korrigierbar"}; sortiert
    nach Fahrzeug. "korrigierbar": die Energiedifferenz liegt ueber
    HOME_RECONCILE_MIN_KWH."""
    per: dict = {}
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        vehicle = session.get("vehicle")
        if not vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        finished = parse_evcc_timestamp(session.get("finished"))
        if created is None or finished is None or finished <= 0:
            continue
        entry = per.setdefault(vehicle, {"sessions": 0, "kwh": 0.0, "cost": 0.0, "oldest": created})
        entry["sessions"] += 1
        entry["kwh"] += _session_number(session, "chargedEnergy")
        entry["cost"] += _session_number(session, "price")
        entry["oldest"] = min(entry["oldest"], created)
    result = []
    for vehicle in sorted(per):
        entry = per[vehicle]
        booked_kwh = float((kwh_acc or {}).get(vehicle, 0.0) or 0.0)
        booked_cost = float((cost_acc or {}).get(vehicle, 0.0) or 0.0)
        diff_kwh = max(0.0, entry["kwh"] - booked_kwh)
        diff_cost = max(0.0, entry["cost"] - booked_cost)
        result.append({
            "fahrzeug": vehicle,
            "sessions": entry["sessions"],
            "aelteste": datetime.fromtimestamp(entry["oldest"], tz=timezone.utc).date().isoformat(),
            "gebucht_kwh": round(booked_kwh, 2), "gebucht_kosten": round(booked_cost, 2),
            "log_kwh": round(entry["kwh"], 2), "log_kosten": round(entry["cost"], 2),
            "differenz_kwh": round(diff_kwh, 2), "differenz_kosten": round(diff_cost, 2),
            "korrigierbar": diff_kwh > HOME_RECONCILE_MIN_KWH,
        })
    return result


def open_session_sums(sessions: list, watermarks: dict) -> dict:
    """Energie/Kosten der NOCH LAUFENDEN (noch nicht beendeten) Sessions je
    Fahrzeug, die neuer als das Wasserzeichen sind -- wird NUR fuer die
    Live-Anzeige temporaer auf die persistierte Laufsumme aufgeschlagen
    (nie persistiert, siehe accumulate_new_sessions()). Rueckgabe:
    {vehicle: {"chargedEnergy": kWh, "cost": Waehrung}}."""
    sums: dict = {}
    for session in sessions:
        if not isinstance(session, dict):
            continue
        vehicle = session.get("vehicle")
        if not vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        finished = parse_evcc_timestamp(session.get("finished"))
        if created is None or (finished is not None and finished > 0):
            continue
        if created <= watermarks.get(vehicle, float("-inf")):
            continue
        entry = sums.setdefault(vehicle, {"chargedEnergy": 0.0, "cost": 0.0})
        entry["chargedEnergy"] += _session_number(session, "chargedEnergy")
        entry["cost"] += _session_number(session, "price")
    return sums


def session_totals_since(sessions: list, vehicle: str, since_ts: Optional[float]) -> tuple[float, float]:
    """(kWh, Kosten) ALLER aktuell sichtbaren Sessions (beendet oder laufend)
    eines Fahrzeugs, mit "created" >= since_ts (None = ohne Zeitgrenze) --
    Grundlage der Baseline-Reparatur in coordinator.py::
    _accumulate_home_sessions()."""
    kwh = cost = 0.0
    for session in sessions:
        if not isinstance(session, dict) or session.get("vehicle") != vehicle:
            continue
        created = parse_evcc_timestamp(session.get("created"))
        if since_ts is not None and (created is None or created < since_ts):
            continue
        kwh += _session_number(session, "chargedEnergy")
        cost += _session_number(session, "price")
    return kwh, cost


def charging_location_breakdown(
    home_kwh: Optional[float],
    home_cost: Optional[float],
    extern_kwh: Optional[float],
    extern_cost: Optional[float],
    km_driven: Optional[float],
    home_solar_pct: Optional[float] = None,
    extra_cost: Optional[float] = None,
) -> dict:
    """"So verteilt sich deine Ladung" -- Heim vs. Fremd, aus bereits an
    anderer Stelle berechneten Aggregaten (siehe coordinator.py::
    charging_location_stats()): kein eigenes Preis-/PV-/Tarif-Wissen hier,
    nur Zusammenfuehren. Rueckgabe je Ladeort ("heim"/"fremd", nur wenn
    ueberhaupt etwas bekannt ist):
      - "kwh"/"kosten": die uebergebenen Werte, gerundet (2 Nachkommastellen).
      - "kwh_anteil_pct"/"kosten_anteil_pct": Anteil an der jeweiligen
        Gesamtsumme (nur ueber die tatsaechlich bekannten Werte gebildet,
        siehe unten) -- NUR wenn dieser Ladeort selbst > 0 ist. Ein Ladeort
        mit exakt 0 kWh/Kosten bekommt bewusst KEINEN Anteil (kein "0%"),
        da das nichts Neues gegenueber dem anderen Ladeort aussagt.
      - "preis_je_kwh": Kosten/kWh dieses Ladeorts, nur wenn beide bekannt
        UND kWh > 0.
      - "solar_pct" (nur "heim"): unveraendert uebernommen (siehe
        home_session_solar_and_cost()).
    Zusaetzlich top-level "eur_je_100km": Gesamtkosten (Heim+Fremd+`extra_cost`,
    nur die bekannten Anteile summiert -- analog calculate_savings(), das
    fehlende Heimladen-Daten genauso behandelt) durch gefahrene km * 100.
    WICHTIG: es gibt KEIN €/100km je Ladeort -- man faehrt mit gemischtem
    Strom, Kilometer lassen sich nicht ursaechlich einem Ladeort zuordnen,
    nur die Gesamtstrecke gegen die Gesamtkosten ist eine sinnvolle Zahl.

    Ebenfalls top-level "gesamt_autarkie_pct": welcher Anteil der GESAMTEN
    ins Fahrzeug geladenen Energie (Heim + Fremd) aus PV kam -- Fremdladung
    zaehlt dabei IMMER als 0% Solar (an einer fremden Ladesaeule ist der
    Strommix unbekannt/nicht PV-eigen, analog "solar_pct" oben, das
    ebenfalls nur fuer Heimladungen gilt). Nur vorhanden, wenn ueberhaupt
    etwas geladen wurde (total_kwh > 0); fehlender home_solar_pct bei
    bekanntem home_kwh zaehlt konservativ als 0% Solar-Anteil fuer diesen
    Teil (nicht als "unbekannt gesamt"), analog dazu, wie total_kwh selbst
    fehlende Werte bereits als nicht beitragend behandelt.

    `extra_cost` (z.B. monatliche Ladekarten-Grundgebuehren, siehe
    coordinator.py::_ladekarten_cost_total()) sind Kosten, die KEINEM
    Ladeort zuzuordnen sind -- fliessen bewusst NUR in eur_je_100km ein,
    NIE in die Heim-/Fremd-Anteile oder deren preis_je_kwh: eine reine
    Subskriptionsgebuehr wuerde sonst den effektiven Energiepreis und die
    Ladeort-Verteilung verzerren, obwohl sie mit der geladenen Energiemenge
    nichts zu tun hat.

    Fehlende Werte (None) werden konsequent ausgelassen, nie als 0
    gewertet -- ein Ladeort ganz ohne Daten fehlt komplett im Ergebnis,
    ein leeres/None-Eingabe-Set liefert ein leeres dict."""
    result: dict = {}

    kwh_by_loc = {"heim": home_kwh, "fremd": extern_kwh}
    cost_by_loc = {"heim": home_cost, "fremd": extern_cost}
    total_kwh = sum(v for v in kwh_by_loc.values() if v is not None)
    total_cost = sum(v for v in cost_by_loc.values() if v is not None)

    for key, kwh in kwh_by_loc.items():
        cost = cost_by_loc[key]
        loc: dict = {}
        if kwh is not None:
            loc["kwh"] = round(kwh, 2)
        if cost is not None:
            loc["kosten"] = round(cost, 2)
        if kwh is not None and kwh > 0:
            if total_kwh > 0:
                loc["kwh_anteil_pct"] = round(kwh / total_kwh * 100.0, 1)
            if cost is not None:
                loc["preis_je_kwh"] = round(cost / kwh, 4)
        if cost is not None and cost > 0 and total_cost > 0:
            loc["kosten_anteil_pct"] = round(cost / total_cost * 100.0, 1)
        if key == "heim" and home_solar_pct is not None:
            loc["solar_pct"] = round(home_solar_pct, 1)
        if loc:
            result[key] = loc

    if km_driven is not None and km_driven > 0 and (home_cost is not None or extern_cost is not None or extra_cost):
        result["eur_je_100km"] = round((total_cost + (extra_cost or 0.0)) / km_driven * 100.0, 2)

    if total_kwh > 0:
        solar_kwh = (home_kwh or 0.0) * (home_solar_pct or 0.0) / 100.0
        result["gesamt_autarkie_pct"] = round(min(100.0, solar_kwh / total_kwh * 100.0), 1)

    return result


def ladekarte_accrued_cost(
    start_datum: Optional[str],
    end_datum: Optional[str],
    gebuehren: list,
    heute: str,
    avg_days_per_month: float = 365.25 / 12,
) -> float:
    """Aufgelaufene Grundgebuehr EINER Ladekarte bis `heute` (ISO-Datum,
    vom Aufrufer uebergeben statt hier live ermittelt -- Testbarkeit, siehe
    leasing_status()). Reine Naeherung: eine echte Kartenabrechnung erfolgt
    in monatlichen Spruengen, nicht stetig -- hier bewusst als laufende
    Summe behandelt (aktive Tage / durchschnittliche Monatslaenge *
    jeweils gueltige Gebuehr, siehe const.py::LADEKARTE_AVG_DAYS_PER_MONTH),
    damit sie sich wie jede andere Kostensumme in dieser App
    kontinuierlich mitzieht statt in Spruengen.

    `gebuehren`: Liste von Gebuehrenstufen `{"ab_datum": ISO-Datum,
    "gebuehr": EUR/Monat}` -- deckt z.B. einen reduzierten Einfuehrungspreis
    fuer die ersten Monate ab, der danach auf den reguleren Preis steigt.
    Jede Stufe gilt ab ihrem ab_datum bis zum ab_datum der naechsten Stufe
    (exklusiv) bzw. bis end_datum/heute fuer die zeitlich letzte Stufe --
    Reihenfolge in der Liste ist egal, wird intern nach ab_datum sortiert.
    Tage vor der fruehesten Stufe zaehlen mit 0 (keine bekannte Gebuehr fuer
    diesen Zeitraum, kein Fantasiewert). Stufen mit nicht parsbarem
    ab_datum/gebuehr werden einzeln uebersprungen statt die ganze Karte auf
    0 zu setzen.

    0.0 vor Vertragsbeginn (start_datum liegt nach `heute`), bei nicht
    parsbarem start_datum/heute, bei leerer/komplett unbrauchbarer
    `gebuehren`-Liste, oder wenn end_datum vor start_datum liegt -- kein
    Fantasiewert, keine Exception. `end_datum` optional (Karte noch aktiv,
    laeuft bis `heute` weiter)."""
    try:
        start = date.fromisoformat(start_datum)
        heute_d = date.fromisoformat(heute)
    except (TypeError, ValueError):
        return 0.0
    ende = heute_d
    if end_datum:
        try:
            ende = min(date.fromisoformat(end_datum), heute_d)
        except (TypeError, ValueError):
            return 0.0
    if ende < start:
        return 0.0

    stufen = []
    for stufe in gebuehren or []:
        try:
            ab = date.fromisoformat(stufe.get("ab_datum"))
            gebuehr = float(stufe.get("gebuehr"))
        except (TypeError, ValueError, AttributeError):
            continue
        stufen.append((ab, gebuehr))
    if not stufen:
        return 0.0
    stufen.sort(key=lambda s: s[0])

    kosten = 0.0
    for i, (ab, gebuehr) in enumerate(stufen):
        segment_start = max(ab, start)
        naechste_stufe_ab = stufen[i + 1][0] if i + 1 < len(stufen) else None
        segment_end = (naechste_stufe_ab - timedelta(days=1)) if naechste_stufe_ab else ende
        segment_end = min(segment_end, ende)
        if segment_end < segment_start:
            continue
        tage = (segment_end - segment_start).days + 1
        kosten += gebuehr * tage / avg_days_per_month
    return round(kosten, 2)


def ladekarte_legacy_gebuehren(karte: dict) -> list:
    """Ruecklauf-Kompatibilitaet fuer Karten aus der Zeit vor Gebuehrenstufen
    (bis v0.67.0): eine einzelne monatliche_gebuehr wird als Einzelstufe ab
    start_datum behandelt, wenn die Karte noch kein "gebuehren"-Feld hat."""
    gebuehr = karte.get("monatliche_gebuehr")
    start = karte.get("start_datum")
    if gebuehr is None or start is None:
        return []
    return [{"ab_datum": start, "gebuehr": gebuehr}]


def ladekarte_current_fee(gebuehren: list, heute: str) -> Optional[float]:
    """Aktuell gueltige Gebuehr (die Stufe mit dem groessten ab_datum <=
    `heute`, sonst -- falls alle Stufen erst in der Zukunft beginnen -- die
    zeitlich fruehste) -- fuer die Anzeige "aktuelle monatliche Gebuehr"
    einer Karte, ohne dass der Aufrufer die Stufen-Logik selbst nachbauen
    muss. None bei leerer/komplett unbrauchbarer Liste."""
    try:
        heute_d = date.fromisoformat(heute)
    except (TypeError, ValueError):
        heute_d = None
    stufen = []
    for stufe in gebuehren or []:
        try:
            ab = date.fromisoformat(stufe.get("ab_datum"))
            gebuehr = float(stufe.get("gebuehr"))
        except (TypeError, ValueError, AttributeError):
            continue
        stufen.append((ab, gebuehr))
    if not stufen:
        return None
    stufen.sort(key=lambda s: s[0])
    if heute_d is not None:
        gueltige = [g for ab, g in stufen if ab <= heute_d]
        if gueltige:
            return gueltige[-1]
    return stufen[0][1]


def ladekarten_summary(
    karten: list, heute: str, avg_days_per_month: float = 365.25 / 12,
) -> dict:
    """Aufschluesselung aller Ladekarten (siehe ladekarte_accrued_cost()) --
    "karten" (jede Eingabekarte plus berechnetem "kosten"- und
    "aktuelle_gebuehr"-Feld, siehe ladekarte_current_fee()) und "gesamt"
    (Summe ueber alle). Leeres dict ohne jede Karte -- macht das Feature
    komplett inaktiv/unsichtbar, solange keine Karte angelegt ist (analog
    leasing_stats()). Eine Karte mit nicht parsbaren Daten wird mit 0 EUR
    gefuehrt statt die gesamte Berechnung abzubrechen. Karten ohne
    "gebuehren"-Feld (angelegt vor Einfuehrung der Gebuehrenstufen) fallen
    auf ladekarte_legacy_gebuehren() zurueck."""
    if not karten:
        return {}
    result_karten = []
    gesamt = 0.0
    for karte in karten:
        gebuehren = karte.get("gebuehren")
        if not gebuehren:
            gebuehren = ladekarte_legacy_gebuehren(karte)
        kosten = ladekarte_accrued_cost(
            karte.get("start_datum"), karte.get("end_datum"), gebuehren, heute, avg_days_per_month,
        )
        gesamt += kosten
        result_karten.append({
            **karte,
            "gebuehren": gebuehren,
            "kosten": kosten,
            "aktuelle_gebuehr": ladekarte_current_fee(gebuehren, heute),
        })
    return {"karten": result_karten, "gesamt": round(gesamt, 2)}


def ac_dc_breakdown(history: list, ac_max_kw: float = 22.0) -> dict:
    """Fremdladungen nach AC/DC aufschluesseln -- es gibt kein direktes
    AC/DC-Signal im Fahrtenbuch, daher abgeleitet aus der Durchschnitts-
    leistung je Ladung (kWh / Ladedauer): ueber `ac_max_kw` gilt eine
    Ladung als DC (Schnellladen), 3-phasiges AC-Laden erreicht das
    realistisch nicht (siehe const.py::AC_MAX_KW). Eintraege ohne bekannte
    kWh UND Ladedauer (z.B. rein manuell ohne Endzeit erfasst, siehe
    coordinator.py::async_log_charge()) lassen sich nicht einordnen und
    werden ausgelassen, nicht geraten. NUR Fremdladungen -- Heimladen ist
    baulich praktisch immer AC, eine Einordnung dafuer waere sinnlos.

    Das ist eine bewusst konservative SCHAETZUNG, keine Messung -- zwei
    bekannte Grenzen:
    - Durchschnittsleistung ist nicht Spitzenleistung: eine kurze DC-Ladung
      mit Ladekurven-Abregelung (z.B. nahe 100% SoC) kann im Schnitt unter
      `ac_max_kw` fallen und faelschlich als AC erscheinen. Grenzfaelle
      bleiben moeglich, unabhaengig von der Datenqualitaet.
    - `dauer_min` ist nur bei automatisch erkannten Ladungen garantiert die
      reine Ladefenster-Dauer (ChargeDetector._finalize() setzt end_ts auf
      den letzten bestaetigten Anstieg, NICHT auf den spaeteren
      Finalisierungs-Zeitpunkt -- Standzeit danach zaehlt nicht mit). Bei
      manuell erfassten/korrigierten Ladungen (coordinator.py::
      async_log_charge()/async_edit_charge() mit `end_ts`) kommt die Dauer
      dagegen direkt aus einem frei eingegebenen "Ende"-Zeitpunkt im Panel
      -- traegt jemand dort die Absteckzeit statt des tatsaechlichen
      Ladeendes ein, faellt die Durchschnittsleistung zu niedrig aus und
      eine echte DC-Ladung kann faelschlich als AC eingeordnet werden. Es
      gibt fuer diesen Fall keine genauere gespeicherte Groesse (kein
      Leistungsfenster, kein zweiter Zeitstempel) -- bewusst nicht geraten,
      stattdessen hier dokumentiert; die Klassifizierung ist entsprechend
      als Schaetzung zu verstehen, nicht als exakte Wahrheit (siehe auch
      die Kennzeichnung dazu im Panel).
    - Beide Grenzen wirken nur in eine Richtung (DC faelschlich als AC,
      nie umgekehrt) -- eine andere Schwelle wuerde daran nichts aendern,
      da die Verzerrung aus der Dateneingabe kommt, nicht aus der Position
      der Schwelle.

    Rueckgabe je Kategorie ("ac"/"dc", nur wenn mindestens eine Ladung
    einzuordnen war): "kwh"/"kosten" (Summe, gerundet), "anzahl" (Anzahl
    Ladungen), "kwh_anteil_pct"/"kosten_anteil_pct" (Anteil an der Summe
    ueber beide Kategorien, nur wenn die jeweilige Summe > 0 ist),
    "preis_je_kwh" (nur wenn kwh > 0). Leere/fehlende Historie liefert ein
    leeres dict."""
    buckets: dict = {}
    for rec in history or []:
        key = ac_dc_bucket_key(rec, ac_max_kw)
        if key is None:
            continue
        bucket = buckets.setdefault(key, {"kwh": 0.0, "kosten": 0.0, "anzahl": 0})
        bucket["kwh"] += rec.get("kwh") or 0.0
        bucket["kosten"] += rec.get("kosten") or 0.0
        bucket["anzahl"] += 1
    return _ac_dc_result_from_buckets(buckets)


def ac_dc_bucket_key(rec: dict, ac_max_kw: float = 22.0) -> Optional[str]:
    """"ac"/"dc"-Einordnung EINES Fremdladungs-Eintrags nach
    Durchschnittsleistung (siehe ac_dc_breakdown() fuer die volle
    Begruendung/Grenzen dieser Schaetzung). None, wenn kwh oder dauer_min
    fehlen -- dann laesst sich der Eintrag nicht einordnen. Fuer eine
    laufend gepflegte Lebenszeit-Baseline (siehe ac_dc_breakdown_from_totals(),
    coordinator.py::_apply_charge_baselines())."""
    kwh = rec.get("kwh")
    dauer_min = rec.get("dauer_min")
    if kwh is None or not dauer_min:
        return None
    avg_kw = kwh / (dauer_min / 60.0)
    return "dc" if avg_kw > ac_max_kw else "ac"


def _ac_dc_result_from_buckets(buckets: dict) -> dict:
    """Gemeinsame Aufbereitung (Anteile/Preis je kWh) fuer ac_dc_breakdown()
    und ac_dc_breakdown_from_totals() -- `buckets` je Kategorie ("ac"/"dc"):
    {"kwh", "kosten", "anzahl"}."""
    total_kwh = sum(b["kwh"] for b in buckets.values())
    total_cost = sum(b["kosten"] for b in buckets.values())
    result: dict = {}
    for key, bucket in buckets.items():
        entry = {
            "kwh": round(bucket["kwh"], 2),
            "kosten": round(bucket["kosten"], 2),
            "anzahl": bucket["anzahl"],
        }
        if total_kwh > 0:
            entry["kwh_anteil_pct"] = round(bucket["kwh"] / total_kwh * 100.0, 1)
        if bucket["kwh"] > 0:
            entry["preis_je_kwh"] = round(bucket["kosten"] / bucket["kwh"], 4)
        if total_cost > 0:
            entry["kosten_anteil_pct"] = round(bucket["kosten"] / total_cost * 100.0, 1)
        result[key] = entry
    return result


def ac_dc_breakdown_from_totals(ac_dc_totals: dict) -> dict:
    """Wie ac_dc_breakdown(), aber aus einer laufend gepflegten Summe je
    Kategorie (siehe ac_dc_bucket_key(), inkrementell gepflegt in
    coordinator.py::_apply_charge_baselines()) statt aus der vollen
    history-Liste -- `ac_dc_totals` je Kategorie: {"kwh", "kosten",
    "anzahl"}. Liefert IDENTISCHE Ergebnisse, unabhaengig davon, ob/wie
    weit die history-Liste inzwischen archiviert/gekuerzt wurde."""
    return _ac_dc_result_from_buckets(ac_dc_totals or {})


def apply_ac_dc_delta(totals: dict, rec: dict, sign: int, ac_max_kw: float = 22.0) -> dict:
    """Aktualisiert `totals` (siehe ac_dc_breakdown_from_totals()) um den
    Beitrag EINES Fremdladungs-Eintrags -- sign=+1 beim Hinzufuegen/
    Bestaetigen, -1 beim Entfernen; async_edit_charge() ruft dies zweimal
    auf (-1 fuer den alten, +1 fuer den neuen Stand, siehe coordinator.py),
    analog dem bestehenden Delta-Muster bei "totals"/"trip_totals". Ein
    Eintrag, der sich nicht einordnen laesst (siehe ac_dc_bucket_key()),
    aendert nichts. Eine Kategorie ohne verbleibende Ladung (anzahl <= 0,
    z.B. nach dem Loeschen der letzten Ladung dieser Kategorie) wird
    entfernt, nicht mit anzahl=0 aufbewahrt -- analog "kein Bucket ohne
    qualifizierende Eintraege" bei ac_dc_breakdown(). Reine Funktion:
    `totals` bleibt unveraendert, ein NEUES dict wird zurueckgegeben."""
    key = ac_dc_bucket_key(rec, ac_max_kw)
    if key is None:
        return totals or {}
    result = {k: dict(v) for k, v in (totals or {}).items()}
    bucket = result.setdefault(key, {"kwh": 0.0, "kosten": 0.0, "anzahl": 0})
    bucket["kwh"] = round(bucket.get("kwh", 0.0) + sign * (rec.get("kwh") or 0.0), 4)
    bucket["kosten"] = round(bucket.get("kosten", 0.0) + sign * (rec.get("kosten") or 0.0), 4)
    bucket["anzahl"] = max(0, bucket.get("anzahl", 0) + sign)
    if bucket["anzahl"] <= 0:
        result.pop(key, None)
    else:
        result[key] = bucket
    return result


# Sammelkategorie fuer Fremdladungen ohne erfassten Anbieter (siehe
# anbieter_breakdown()) -- werden dort gesammelt, nicht verworfen.
UNBEKANNTER_ANBIETER = "Unbekannt"


def normalize_anbieter(name: Optional[str]) -> Optional[str]:
    """Normalisierte Form eines Anbieter-Namens (WO geladen wurde, z.B.
    "EnBW"/"Ionity"/"Aral pulse" -- NICHT zu verwechseln mit der Ladekarte,
    WOMIT bezahlt wurde, siehe ladekarten_summary()) fuers Dedup-
    Vergleichen: getrimmt und kleingeschrieben, damit "EnBW" und "enbw"
    beim Zusammenfuehren nicht als zwei verschiedene Anbieter gezaehlt
    werden. Die ANZEIGE-Schreibweise (Original, nur getrimmt) liefern
    bekannte_anbieter()/anbieter_breakdown() separat -- diese Funktion ist
    nur fuer den Vergleich selbst. None/leer bleibt None (kein
    Fantasiewert, kein erfundener Anbietername)."""
    if not name:
        return None
    trimmed = name.strip()
    return trimmed.lower() or None


def bekannte_anbieter(history: list, limit: Optional[int] = None) -> list:
    """Bisher bei Fremdladungen erfasste Anbieter-Namen (Original-
    Schreibweise, case-insensitiv dedupliziert -- siehe
    normalize_anbieter()), fuer die Vorschlagsliste im Panel. `history`
    ist bereits neueste-zuerst sortiert (siehe coordinator.py::
    async_log_charge()), daher liefert einfaches Durchlaufen und den
    ERSTEN Treffer je normalisiertem Namen behalten automatisch "zuletzt
    verwendet zuerst" UND legt bei einem Gross-/Kleinschreibungs-Konflikt
    (z.B. "EnBW" vs. "enbw" in verschiedenen Ladungen) die Schreibweise
    der juengsten Verwendung fest. Ladungen ohne Anbieter werden
    ausgelassen. `limit` optional, um die Vorschlagsliste zu deckeln."""
    seen: set = set()
    result: list = []
    for rec in history or []:
        anbieter = rec.get("anbieter")
        norm = normalize_anbieter(anbieter)
        if norm is None or norm in seen:
            continue
        seen.add(norm)
        result.append(anbieter.strip())
        if limit is not None and len(result) >= limit:
            break
    return result


def anbieter_breakdown(history: list) -> dict:
    """Fremdladungen nach Anbieter aufgeschluesselt (WO geladen wurde --
    NICHT zu verwechseln mit der Ladekarte, WOMIT bezahlt wurde, siehe
    ladekarten_summary()). Rueckgabe je Anbieter (Original-Schreibweise
    der juengsten Verwendung als Schluessel, siehe bekannte_anbieter()):
    "kwh"/"kosten" (Summe, nur ueber tatsaechlich bekannte Werte -- eine
    Ladung mit fehlendem kwh/kosten traegt dort einfach nichts bei, wird
    aber trotzdem gezaehlt), "anzahl" (Ladungen), "kwh_anteil_pct"/
    "kosten_anteil_pct" (Anteil an der jeweiligen Gesamtsumme, nur wenn
    diese > 0), "preis_je_kwh" (nur wenn kwh > 0). Ladungen OHNE Anbieter
    werden unter UNBEKANNTER_ANBIETER gesammelt, NICHT verworfen --
    "keine Angabe" ist selbst eine aussagekraeftige Kategorie (z.B. "die
    Haelfte meiner Ladungen hat gar keinen Anbieter erfasst").

    Ladekarten-Grundgebuehren fliessen bewusst NICHT ein -- die gehoeren
    keinem einzelnen Ladevorgang/Anbieter zu (siehe coordinator.py::
    _ladekarten_cost_total()), nur die tatsaechlichen Ladungskosten je
    Anbieter werden hier aggregiert. Leere Historie liefert ein leeres
    dict."""
    buckets: dict = {}
    for rec in history or []:
        anbieter = rec.get("anbieter")
        norm = normalize_anbieter(anbieter) or UNBEKANNTER_ANBIETER.lower()
        label = anbieter.strip() if anbieter else UNBEKANNTER_ANBIETER
        bucket = buckets.setdefault(norm, {
            "label": label, "kwh": 0.0, "kosten": 0.0, "anzahl": 0,
            "has_kwh": False, "has_kosten": False,
        })
        kwh = rec.get("kwh")
        if kwh is not None:
            bucket["kwh"] += kwh
            bucket["has_kwh"] = True
        kosten = rec.get("kosten")
        if kosten is not None:
            bucket["kosten"] += kosten
            bucket["has_kosten"] = True
        bucket["anzahl"] += 1
    return _anbieter_result_from_buckets(buckets)


def _anbieter_result_from_buckets(buckets: dict) -> dict:
    """Gemeinsame Aufbereitung (Anteile/Preis je kWh) fuer anbieter_breakdown()
    und anbieter_breakdown_from_totals() -- `buckets` je normalisiertem
    Anbieternamen: {"label", "kwh", "has_kwh", "kosten", "has_kosten",
    "anzahl"}."""
    if not buckets:
        return {}
    total_kwh = sum(b["kwh"] for b in buckets.values() if b["has_kwh"])
    total_kosten = sum(b["kosten"] for b in buckets.values() if b["has_kosten"])
    result: dict = {}
    for bucket in buckets.values():
        entry: dict = {"anzahl": bucket["anzahl"]}
        if bucket["has_kwh"]:
            entry["kwh"] = round(bucket["kwh"], 2)
            if total_kwh > 0:
                entry["kwh_anteil_pct"] = round(bucket["kwh"] / total_kwh * 100.0, 1)
        if bucket["has_kosten"]:
            entry["kosten"] = round(bucket["kosten"], 2)
            if total_kosten > 0:
                entry["kosten_anteil_pct"] = round(bucket["kosten"] / total_kosten * 100.0, 1)
        if bucket["has_kwh"] and bucket["kwh"] > 0 and bucket["has_kosten"]:
            entry["preis_je_kwh"] = round(bucket["kosten"] / bucket["kwh"], 4)
        result[bucket["label"]] = entry
    return result


def anbieter_breakdown_from_totals(anbieter_totals: dict) -> dict:
    """Wie anbieter_breakdown(), aber aus einer laufend gepflegten Summe je
    Anbieter (siehe apply_anbieter_delta(), inkrementell gepflegt in
    coordinator.py::_apply_charge_baselines()) statt aus der vollen
    history-Liste. Liefert IDENTISCHE kwh-/kosten-/anzahl-Werte,
    unabhaengig davon, ob/wie weit die history-Liste inzwischen archiviert/
    gekuerzt wurde -- die Anzeige-Schreibweise (siehe apply_anbieter_delta())
    ist dabei bestmoeglich, aber nicht in jedem Randfall (Loeschen
    ausgerechnet der juengsten Ladung eines Anbieters) so exakt wie eine
    Neuberechnung ueber die volle Liste, siehe dort."""
    buckets = {
        key: {
            "label": b["label"],
            "anzahl": b["anzahl"],
            "kwh": b.get("kwh", 0.0),
            "has_kwh": b.get("kwh_count", 0) > 0,
            "kosten": b.get("kosten", 0.0),
            "has_kosten": b.get("kosten_count", 0) > 0,
        }
        for key, b in (anbieter_totals or {}).items()
    }
    return _anbieter_result_from_buckets(buckets)


def apply_anbieter_delta(totals: dict, rec: dict, sign: int) -> dict:
    """Aktualisiert `totals` (siehe anbieter_breakdown_from_totals()) um den
    Beitrag EINES Fremdladungs-Eintrags -- sign=+1 beim Hinzufuegen/
    Bestaetigen, -1 beim Entfernen; async_edit_charge() ruft dies zweimal
    auf (-1 fuer den alten, +1 fuer den neuen Stand, siehe coordinator.py).
    Haelt zusaetzlich in "label"/"label_ts" die Anzeige-Schreibweise der
    ZEITLICH JUENGSTEN Verwendung fest (rec["erfasst_ts"] als Vergleichswert)
    -- dieselbe Regel wie bekannte_anbieter()/anbieter_breakdown() auf der
    vollen (neueste-zuerst sortierten) Liste. Wird ausgerechnet die Ladung
    entfernt, die aktuell die Schreibweise vorgibt, faellt das Label NICHT
    automatisch auf die zweitjuengste zurueck (das wuerde eine erneute
    Vollsuche erfordern) -- bleibt bis zur naechsten Ladung mit diesem
    Anbieter auf dem bisherigen Stand. Rein kosmetisch (nur die
    Schreibweise, z.B. "EnBW" vs. "enbw"), betrifft NICHT kwh/kosten/anzahl.
    Eine Kategorie ohne verbleibende Ladung (anzahl <= 0) wird entfernt,
    nicht mit anzahl=0 aufbewahrt. Reine Funktion: `totals` bleibt
    unveraendert, ein NEUES dict wird zurueckgegeben."""
    anbieter = rec.get("anbieter")
    norm = normalize_anbieter(anbieter) or UNBEKANNTER_ANBIETER.lower()
    label = anbieter.strip() if anbieter else UNBEKANNTER_ANBIETER
    ts = rec.get("erfasst_ts") or 0
    result = {k: dict(v) for k, v in (totals or {}).items()}
    bucket = result.setdefault(norm, {
        "label": label, "label_ts": ts, "kwh": 0.0, "kwh_count": 0,
        "kosten": 0.0, "kosten_count": 0, "anzahl": 0,
    })
    kwh = rec.get("kwh")
    if kwh is not None:
        bucket["kwh"] = round(bucket.get("kwh", 0.0) + sign * kwh, 4)
        bucket["kwh_count"] = max(0, bucket.get("kwh_count", 0) + sign)
    kosten = rec.get("kosten")
    if kosten is not None:
        bucket["kosten"] = round(bucket.get("kosten", 0.0) + sign * kosten, 4)
        bucket["kosten_count"] = max(0, bucket.get("kosten_count", 0) + sign)
    bucket["anzahl"] = max(0, bucket.get("anzahl", 0) + sign)
    if sign > 0 and ts >= bucket.get("label_ts", 0):
        bucket["label"] = label
        bucket["label_ts"] = ts
    if bucket["anzahl"] <= 0:
        result.pop(norm, None)
    else:
        result[norm] = bucket
    return result


def _leasing_toleranz(wert: Optional[float]) -> float:
    """Vertragliche Toleranz (km) defensiv auf >= 0 klemmen: None, nicht
    numerisch oder negativ gilt als 0 (= keine Toleranz, bisheriges
    Verhalten)."""
    try:
        wert = float(wert)
    except (TypeError, ValueError):
        return 0.0
    return wert if wert > 0 else 0.0


def _leasing_projection(
    gefahrene_vertrags_km: float,
    tempo_km_pro_tag: Optional[float],
    verbleibende_tage: int,
    inkl_gesamt_km: float,
    preis_mehr_km: Optional[float],
    preis_minder_km: Optional[float],
    toleranz_mehr_km: float = 0.0,
    toleranz_minder_km: float = 0.0,
) -> Optional[dict]:
    """Eine einzelne Hochrechnung (linear ODER rollierend, siehe
    leasing_status()) aufs Vertragsende: bei unveraendertem `tempo_km_pro_tag`
    bis zum Vertragsende weitergefahren, ausgehend vom heutigen Stand. None
    ohne Tempo (z.B. linear an Tag 0 des Vertrags, oder kein rollierendes
    Tempo uebergeben).

    Toleranz als FREIBETRAG (Issue #9): die ersten `toleranz_mehr_km` bzw.
    `toleranz_minder_km` Abweichung sind kostenfrei, Mehrkosten/Gutschrift
    entstehen nur auf den Teil darueber. Mit Toleranz 0 (Default) ist das
    Ergebnis identisch zu vorher -- die neuen Felder `kostenpflichtige_km`
    und `innerhalb_toleranz` erscheinen nur, wenn die Toleranz der
    betroffenen Seite > 0 ist. Innerhalb der Toleranz und mit gesetztem Preis
    liefert die Funktion Mehrkosten/Gutschrift ausdruecklich 0.0 (statt den
    Schluessel wegzulassen), damit die Anzeige \"0,00 -- innerhalb Toleranz\"
    von \"kein Preis hinterlegt\" unterscheiden kann."""
    if tempo_km_pro_tag is None:
        return None
    erwartete_end_km = round(gefahrene_vertrags_km + tempo_km_pro_tag * verbleibende_tage, 1)
    mehr_bzw_minder_km = round(erwartete_end_km - inkl_gesamt_km, 1)
    projektion = {
        "tempo_km_pro_tag": round(tempo_km_pro_tag, 2),
        "erwartete_end_km": erwartete_end_km,
        "erwartete_mehr_bzw_minder_km": mehr_bzw_minder_km,
    }
    if mehr_bzw_minder_km > 0:
        kostenpflichtig = round(max(0.0, mehr_bzw_minder_km - toleranz_mehr_km), 1)
        if toleranz_mehr_km > 0:
            projektion["kostenpflichtige_km"] = kostenpflichtig
            projektion["innerhalb_toleranz"] = kostenpflichtig == 0
        if preis_mehr_km is not None:
            projektion["mehrkosten_eur"] = round(kostenpflichtig * preis_mehr_km, 2)
    elif mehr_bzw_minder_km < 0:
        kostenpflichtig = round(max(0.0, -mehr_bzw_minder_km - toleranz_minder_km), 1)
        if toleranz_minder_km > 0:
            projektion["kostenpflichtige_km"] = kostenpflichtig
            projektion["innerhalb_toleranz"] = kostenpflichtig == 0
        if preis_minder_km is not None:
            projektion["gutschrift_eur"] = round(kostenpflichtig * preis_minder_km, 2)
    return projektion


def leasing_status(
    aktueller_km: Optional[float],
    vertrag_start_km: Optional[float],
    vertrag_start_datum: Optional[str],
    vertrag_end_datum: Optional[str],
    inkl_gesamt_km: Optional[float],
    heute: str,
    preis_mehr_km: Optional[float] = None,
    preis_minder_km: Optional[float] = None,
    rollierendes_tempo_km_pro_tag: Optional[float] = None,
    knapp_schwelle_pct: float = 90.0,
    toleranz_pct: float = 2.0,
    toleranz_mehr_km: Optional[float] = None,
    toleranz_minder_km: Optional[float] = None,
) -> dict:
    """Leasing-Kilometerbudget: wo stehe ich gegenueber der linearen
    Soll-Linie, und wohin laeuft es hoch- bzw. rollierend gerechnet zum
    Vertragsende. Datumsfelder als ISO-String (wie CONF_ERSTZULASSUNG),
    `heute` wird vom Aufrufer uebergeben (Testbarkeit, siehe coordinator.py)
    statt hier live ermittelt.

    Pflichtfelder: aktueller_km, vertrag_start_km, vertrag_start_datum,
    vertrag_end_datum, inkl_gesamt_km (plus ein gueltiger Vertragszeitraum,
    Ende nach Start) -- fehlt eines oder ist ein Datum nicht parsbar, liefert
    diese Funktion ein leeres dict statt zu raten oder abzustuerzen.
    preis_mehr_km/preis_minder_km/rollierendes_tempo_km_pro_tag sind
    einzeln optional: fehlen sie, fehlen nur die davon abhaengigen Felder
    (Kosten/Gutschrift bzw. die rollierende Hochrechnung), der Rest wird
    trotzdem berechnet.

    Vor Vertragsbeginn/nach Vertragsende: vergangene_tage/verbleibende_tage
    werden auf [0, vertrag_tage] geklemmt (Soll-Linie ist dann 0 bzw. voll) --
    kein Sonderfall noetig, ergibt sich direkt aus der Klemmung.

    "km_vor_ruecklauf" = Ist - Soll (gefahrene_vertrags_km -
    soll_km_bis_heute): POSITIV = schon mehr gefahren als die lineare
    Soll-Linie erlaubt (Warnsignal), NEGATIV = im Polster.

    Zwei Hochrechnungen aufs Vertragsende (siehe _leasing_projection()):
    "linear" (Tempo seit Vertragsstart -- stabile Referenz, an Tag 0 ohne
    Aussage) und "rollierend" (das vom Aufrufer uebergebene aktuelle
    Fahrtempo -- reagiert schneller auf zuletzt geaendertes Fahrverhalten,
    nur vorhanden wenn rollierendes_tempo_km_pro_tag uebergeben wurde).

    "status" (im_budget/knapp/ueber) basiert auf der LINEAREN Hochrechnung
    gegen `inkl_gesamt_km`, mit `toleranz_pct` als Puffer um 100 % herum
    (verhindert Statuswechsel durch reines Rundungsrauschen). Ohne lineare
    Hochrechnung (Tag 0) gilt "im_budget" -- an Tag 0 ist noch nichts
    gefahren, wovor man warnen koennte.

    `toleranz_mehr_km`/`toleranz_minder_km` sind die VERTRAGLICHE Toleranz
    als Freibetrag (Issue #9, siehe _leasing_projection()) -- nicht zu
    verwechseln mit `toleranz_pct` (interner Rundungspuffer). "ueber" gilt
    nur noch, wenn die Projektion tatsaechlich kostenpflichtig wird, also
    ueber `inkl_gesamt_km + toleranz_mehr_km` (plus dem 2-%-Puffer) liegt;
    "knapp" bleibt die Vorwarnzone ab `knapp_schwelle_pct` des
    inkludierten Budgets (zwischen 100 % und Toleranz-Ende bedeutet das:
    Kontingent aufgebraucht, aber noch nichts zu zahlen). Die Toleranz
    wirkt NICHT auf "resterlaubte_km"/"verbleibendes_tagesbudget_km" -- die
    bleiben am Vertragswert `inkl_gesamt_km`. Ohne Toleranz (None/0)
    verhaelt sich alles wie vorher.

    "verbleibendes_tagesbudget_km": wie viele km/Tag fuer den Rest der
    Laufzeit noch drin sind, um exakt auf inkl_gesamt_km zu landen -- nur
    wenn noch Tage uebrig sind (kann negativ sein, wenn schon jetzt mehr
    verbraucht ist als insgesamt zusteht).

    Die Vertrags-Eingaben (vertrag_start_km/-_datum, vertrag_end_datum,
    inkl_gesamt_km, sowie preis_mehr_km/preis_minder_km und
    toleranz_mehr_km/toleranz_minder_km falls gesetzt/> 0) werden
    unveraendert ins Ergebnis gespiegelt -- macht das Ergebnis-Dict fuer die
    Anzeige (Panel) selbsterklaerend, ohne dass der Aufrufer die Rohwerte
    separat mitfuehren muss. "resterlaubte_km"
    (inkl_gesamt_km - gefahrene_vertrags_km) ist die insgesamt noch erlaubte
    Reststrecke bis Vertragsende, unabhaengig von den verbleibenden Tagen
    (kann wie verbleibendes_tagesbudget_km negativ sein)."""
    if (
        aktueller_km is None or vertrag_start_km is None
        or vertrag_start_datum is None or vertrag_end_datum is None
        or inkl_gesamt_km is None or not inkl_gesamt_km
    ):
        return {}
    try:
        start_date = date.fromisoformat(vertrag_start_datum)
        end_date = date.fromisoformat(vertrag_end_datum)
        heute_date = date.fromisoformat(heute)
    except (TypeError, ValueError):
        return {}

    vertrag_tage = (end_date - start_date).days
    if vertrag_tage <= 0:
        return {}

    vergangene_tage = max(0, min((heute_date - start_date).days, vertrag_tage))
    verbleibende_tage = vertrag_tage - vergangene_tage

    toleranz_mehr_km = _leasing_toleranz(toleranz_mehr_km)
    toleranz_minder_km = _leasing_toleranz(toleranz_minder_km)

    gefahrene_vertrags_km = round(aktueller_km - vertrag_start_km, 1)
    soll_km_bis_heute = round(inkl_gesamt_km * (vergangene_tage / vertrag_tage), 1)
    km_vor_ruecklauf = round(gefahrene_vertrags_km - soll_km_bis_heute, 1)

    linear_tempo = gefahrene_vertrags_km / vergangene_tage if vergangene_tage > 0 else None
    linear = _leasing_projection(
        gefahrene_vertrags_km, linear_tempo, verbleibende_tage,
        inkl_gesamt_km, preis_mehr_km, preis_minder_km,
        toleranz_mehr_km, toleranz_minder_km,
    )
    rollierend = _leasing_projection(
        gefahrene_vertrags_km, rollierendes_tempo_km_pro_tag, verbleibende_tage,
        inkl_gesamt_km, preis_mehr_km, preis_minder_km,
        toleranz_mehr_km, toleranz_minder_km,
    )

    if linear is None:
        status = "im_budget"
    else:
        ratio_pct = linear["erwartete_end_km"] / inkl_gesamt_km * 100.0
        ueber_ab_pct = 100.0 + toleranz_pct + toleranz_mehr_km / inkl_gesamt_km * 100.0
        if ratio_pct > ueber_ab_pct:
            status = "ueber"
        elif ratio_pct >= knapp_schwelle_pct:
            status = "knapp"
        else:
            status = "im_budget"

    resterlaubte_km = round(inkl_gesamt_km - gefahrene_vertrags_km, 1)

    result = {
        "vertrag_start_km": vertrag_start_km,
        "vertrag_start_datum": vertrag_start_datum,
        "vertrag_end_datum": vertrag_end_datum,
        "vertrag_inkl_km": inkl_gesamt_km,
        "preis_mehr_km": preis_mehr_km,
        "preis_minder_km": preis_minder_km,
        "toleranz_mehr_km": toleranz_mehr_km or None,
        "toleranz_minder_km": toleranz_minder_km or None,
        "gefahrene_vertrags_km": gefahrene_vertrags_km,
        "resterlaubte_km": resterlaubte_km,
        "vertrag_tage": vertrag_tage,
        "vergangene_tage": vergangene_tage,
        "verbleibende_tage": verbleibende_tage,
        "soll_km_bis_heute": soll_km_bis_heute,
        "km_vor_ruecklauf": km_vor_ruecklauf,
        "status": status,
        "linear": linear,
        "rollierend": rollierend,
    }
    if verbleibende_tage > 0:
        result["verbleibendes_tagesbudget_km"] = round(
            (inkl_gesamt_km - gefahrene_vertrags_km) / verbleibende_tage, 1
        )
    return {k: v for k, v in result.items() if v is not None}


def add_months(d: date, months: int) -> date:
    """Echter Kalendersprung um `months` Monate, kein +30-Tage-Naeherung --
    z.B. 31.01. + 1 Monat = 28.02. (oder 29.02. im Schaltjahr), 15.07.2029 +
    24 Monate = 15.07.2031. Der Tag wird auf die tatsaechliche Laenge des
    Zielmonats gekappt (monthrange), niemals in den uebernaechsten Monat
    ueberlaufen gelassen."""
    idx = d.month - 1 + months
    jahr = d.year + idx // 12
    monat = idx % 12 + 1
    tag = min(d.day, monthrange(jahr, monat)[1])
    return date(jahr, monat, tag)


def wartung_festes_datum_fortschreiben(
    festes_datum: Optional[str],
    zeit_intervall_monate: Optional[int],
    erledigt_datum: str,
) -> Optional[str]:
    """Naechstes festes Faelligkeitsdatum nach dem Markieren als erledigt
    (siehe coordinator.py::async_mark_maintenance_done()) -- nur wenn BEIDE,
    festes_datum UND zeit_intervall_monate, gesetzt sind (z.B. HU/TUEV: ein
    bekannter naechster Termin, der sich nach Erledigung um ein festes
    Monats-Intervall weiterschiebt). Der Takt verschiebt sich bewusst auf
    den TATSAECHLICHEN Erledigungszeitpunkt (add_months(erledigt_datum, ...)),
    nicht auf das alte festes_datum -- eine VERFRUEHTE Erledigung zieht die
    naechste Faelligkeit also nach vorne, statt den urspruenglichen Rhythmus
    beizubehalten. Ein reines Einmal-Datum ohne Intervall bleibt unveraendert
    (None) -- dafuer gibt es hier nichts fortzuschreiben."""
    if not festes_datum or not zeit_intervall_monate:
        return None
    return add_months(date.fromisoformat(erledigt_datum), int(zeit_intervall_monate)).isoformat()


def wartung_status(
    aktueller_km: Optional[float],
    km_pro_tag: Optional[float],
    last_done: Optional[dict],
    km_intervall: Optional[float],
    zeit_intervall_monate: Optional[float],
    festes_datum: Optional[str],
    heute: str,
    bald_faellig_tage: float = 30.0,
    bald_faellig_km: float = 1000.0,
    erst_km_intervall: Optional[float] = None,
    erst_zeit_intervall_monate: Optional[float] = None,
    erledigt_anzahl: int = 0,
) -> dict:
    """Faelligkeit EINES Wartungspunkts (siehe coordinator.py::
    async_add_maintenance()) aus bis zu drei unabhaengig optionalen
    Kriterien -- "je nachdem was zuerst kommt" (analog einer realen
    Inspektion "24 Monate oder 30.000 km"):

    - km-Kriterium: braucht km_intervall UND last_done["km"] UND
      aktueller_km. Restkilometer = last_done.km + km_intervall -
      aktueller_km. Nur wenn zusaetzlich km_pro_tag bekannt UND > 0 (Division
      durch 0 wird NICHT versucht) laesst sich daraus ein Prognosedatum
      ableiten -- erst dadurch wird diese Achse mit der Zeitachse
      vergleichbar (siehe rolling_km_per_day() fuers rollierende Tempo,
      analog leasing_status()).
    - Zeit-Kriterium: braucht zeit_intervall_monate UND last_done["datum"].
      Echte Kalendermonate (add_months()), keine 30-Tage-Naeherung.
    - Festes-Datum-Kriterium: braucht NUR festes_datum, kein last_done
      noetig -- deckt einen bereits bekannten naechsten Termin ab (z.B.
      ein online gebuchter TUEV-Termin), unabhaengig davon, ob/wann der
      letzte Termin erfasst wurde. Faehrt der Punkt zusaetzlich ein
      zeit_intervall_monate, schreibt async_mark_maintenance_done() dieses
      Datum beim Erledigen automatisch fort (siehe
      wartung_festes_datum_fortschreiben()) -- hier wird festes_datum aber
      immer nur als gegebener Wert genommen, nie selbst fortgeschrieben.

    Von allen Kriterien, die ein vergleichbares Datum liefern, gewinnt das
    FRUEHESTE -- das bestimmt "status" (ueberfaellig <= 0 Tage,
    bald_faellig <= bald_faellig_tage, sonst ok) und "rest_tage"/
    "faellig_datum"/"naechste_quelle". Liefert KEIN Kriterium ein Datum
    (z.B. km_pro_tag fehlt/ist 0, keine anderen Kriterien gesetzt), aber
    rest_km ist bekannt, faellt die Entscheidung ersatzweise ueber
    bald_faellig_km (dann ohne rest_tage/faellig_datum -- "dann nur
    Zeitachse" gilt hier umgekehrt: ohne Zeitachse bleibt nur die
    km-Aussage). Ist ueberhaupt nichts berechenbar (z.B. km_intervall
    gesetzt, aber last_done fehlt komplett und kein festes_datum vorhanden),
    lautet der Status "unbekannt" -- niemals ein fingierter 0-Wert.

    Abweichendes Erstintervall (Issue #48, z.B. erste Inspektion nach
    12.500 km / 12 Monaten, danach 25.000 km / 24 Monate): solange
    `erledigt_anzahl` 0 ist, ersetzen `erst_km_intervall`/`erst_zeit_
    intervall_monate` das jeweilige regulaere Intervall -- jedes Kriterium
    einzeln (fehlt der Erstwert, gilt das regulaere). Danach gelten die
    regulaeren Intervalle. Das Ergebnis nennt die wirksamen Werte
    ("km_intervall_wirksam"/"zeit_intervall_wirksam") und die Phase
    ("intervall_phase": "erst"/"regulaer"). Ohne Erstwerte unveraendert."""
    erst_phase = not erledigt_anzahl and bool(erst_km_intervall or erst_zeit_intervall_monate)
    if erst_phase:
        km_intervall = erst_km_intervall or km_intervall
        zeit_intervall_monate = erst_zeit_intervall_monate or zeit_intervall_monate
    # Zusatzfelder nur bei konfiguriertem Erstintervall -- ohne bleibt die
    # Rueckgabe exakt wie zuvor.
    extra = {
        "intervall_phase": "erst" if erst_phase else "regulaer",
        "km_intervall_wirksam": km_intervall,
        "zeit_intervall_wirksam": zeit_intervall_monate,
    } if (erst_km_intervall or erst_zeit_intervall_monate) else {}
    heute_date = date.fromisoformat(heute)
    last_done = last_done or {}
    last_done_km = last_done.get("km")
    last_done_datum = last_done.get("datum")

    rest_km = None
    faellig_datum_km = None
    if km_intervall and last_done_km is not None and aktueller_km is not None:
        rest_km = round(last_done_km + km_intervall - aktueller_km, 0)
        if km_pro_tag:
            try:
                faellig_datum_km = heute_date + timedelta(days=rest_km / km_pro_tag)
            except OverflowError:
                # Winzige Tagesfahrleistung (z.B. nach dem Urlaub) -> Datum jenseits
                # von date.max: kein Faelligkeitsdatum statt Absturz.
                faellig_datum_km = None

    faellig_datum_zeit = None
    if zeit_intervall_monate and last_done_datum is not None:
        try:
            faellig_datum_zeit = add_months(date.fromisoformat(last_done_datum), int(zeit_intervall_monate))
        except (TypeError, ValueError):
            faellig_datum_zeit = None

    faellig_datum_fest = None
    if festes_datum:
        try:
            faellig_datum_fest = date.fromisoformat(festes_datum)
        except (TypeError, ValueError):
            faellig_datum_fest = None

    kandidaten = [
        (quelle, datum) for quelle, datum in (
            ("km", faellig_datum_km), ("zeit", faellig_datum_zeit), ("fest", faellig_datum_fest),
        ) if datum is not None
    ]
    if kandidaten:
        naechste_quelle, faellig_datum = min(kandidaten, key=lambda k: k[1])
        rest_tage = (faellig_datum - heute_date).days
        if rest_tage <= 0:
            status = "ueberfaellig"
        elif rest_tage <= bald_faellig_tage:
            status = "bald_faellig"
        else:
            status = "ok"
        result = {
            "status": status, "naechste_quelle": naechste_quelle,
            "faellig_datum": faellig_datum.isoformat(), "rest_tage": rest_tage,
        }
        if rest_km is not None:
            result["rest_km"] = rest_km
        return {**result, **extra}

    if rest_km is not None:
        if rest_km <= 0:
            status = "ueberfaellig"
        elif rest_km <= bald_faellig_km:
            status = "bald_faellig"
        else:
            status = "ok"
        return {"status": status, "naechste_quelle": "km", "rest_km": rest_km, **extra}

    return {"status": "unbekannt", **extra}


def wartung_uebersicht(
    punkte: list,
    aktueller_km: Optional[float],
    km_pro_tag: Optional[float],
    heute: str,
    bald_faellig_tage: float = 30.0,
    bald_faellig_km: float = 1000.0,
) -> dict:
    """Faelligkeit ALLER Wartungspunkte (siehe wartung_status()), analog
    ladekarten_summary(): "punkte" (jeder Eingabepunkt plus den von
    wartung_status() berechneten Feldern), "anzahl_bald_faellig"/
    "anzahl_ueberfaellig" (nur ueber aktive Punkte, siehe "aktiv"-Flag) und
    "naechste" (der dringendste AKTIVE Punkt -- ueberfaellig vor
    bald_faellig vor ok, innerhalb einer Stufe der mit den wenigsten
    rest_tage/rest_km; None ohne einen einzigen aktiven, nicht-"unbekannt"-
    Punkt). Inaktive Punkte ("aktiv": False, z.B. pausiert) bekommen
    trotzdem einen berechneten Status (fuer die Anzeige), zaehlen aber
    nirgends mit. Leeres dict ohne jeden Punkt (analog leasing_stats()) --
    macht das Feature komplett inaktiv/unsichtbar, bis der erste
    Wartungspunkt angelegt ist.

    Ein Punkt kann ueber "reminder_tage"/"reminder_km" die globalen
    bald_faellig_tage/bald_faellig_km-Schwellen individuell ueberschreiben
    (z.B. bei HU/TUEV frueher vorwarnen als bei einer Inspektion) -- fehlt
    der Wert, gilt unveraendert der globale Standard. wartung_status()
    selbst bleibt dafuer unveraendert: die Aufloesung passiert HIER, bevor
    die (weiterhin einfachen) bald_faellig_tage/-_km-Parameter uebergeben
    werden."""
    if not punkte:
        return {}
    _RANG = {"ok": 0, "unbekannt": 0, "bald_faellig": 1, "ueberfaellig": 2}
    result_punkte = []
    anzahl_bald_faellig = 0
    anzahl_ueberfaellig = 0
    naechste = None
    naechste_rang = -1
    naechste_sort = None
    for punkt in punkte:
        effektiv_bald_faellig_tage = punkt.get("reminder_tage") or bald_faellig_tage
        effektiv_bald_faellig_km = punkt.get("reminder_km") or bald_faellig_km
        status = wartung_status(
            aktueller_km, km_pro_tag, punkt.get("last_done"),
            punkt.get("km_intervall"), punkt.get("zeit_intervall_monate"), punkt.get("festes_datum"),
            heute, effektiv_bald_faellig_tage, effektiv_bald_faellig_km,
            punkt.get("erst_km_intervall"), punkt.get("erst_zeit_intervall_monate"),
            punkt.get("erledigt_anzahl") or 0,
        )
        merged = {**punkt, **status}
        result_punkte.append(merged)
        aktiv = punkt.get("aktiv", True)
        if not aktiv:
            continue
        rang = _RANG.get(status["status"], 0)
        if status["status"] == "bald_faellig":
            anzahl_bald_faellig += 1
        elif status["status"] == "ueberfaellig":
            anzahl_ueberfaellig += 1
        if rang == 0:
            continue
        # Einheiten NICHT mischen: Tage und km sind nicht vergleichbar -- rest_km
        # ueber die Tagesfahrleistung in Tage umrechnen (ohne bekannte Leistung
        # grobe Annahme 40 km/Tag, nur fuer die Reihenfolge innerhalb einer Stufe).
        sort_key = status.get("rest_tage")
        if sort_key is None and status.get("rest_km") is not None:
            sort_key = status["rest_km"] / (km_pro_tag if km_pro_tag and km_pro_tag > 0 else 40.0)
        if rang > naechste_rang or (rang == naechste_rang and sort_key is not None and (
            naechste_sort is None or sort_key < naechste_sort
        )):
            naechste = merged
            naechste_rang = rang
            naechste_sort = sort_key
    return {
        "punkte": result_punkte,
        "anzahl_bald_faellig": anzahl_bald_faellig,
        "anzahl_ueberfaellig": anzahl_ueberfaellig,
        "naechste": naechste,
    }


def tankerkoenig_should_notify(has_price: bool, already_notified: bool, grace_expired: bool) -> bool:
    """Ob die "Tankerkoenig nicht verfuegbar"-Meldung jetzt ausgeloest wird
    (siehe coordinator.py::_wire_tankerkoenig_price()): nur ohne gueltigen
    Preis, nur einmal (nicht erneut solange die Meldung steht) und erst NACH
    der Karenzzeit -- beim HA-Start haben die Sensoren oft noch keinen State,
    das ist kein Ausfall."""
    return (not has_price) and (not already_notified) and grace_expired


def _scale_down_1000(value) -> Optional[float]:
    """Gemeinsame Grundlage fuer watt_to_kw()/wh_to_kwh(): Division durch
    1000 fuer evccs Rohwerte (W bzw. Wh). None bei fehlendem/nicht
    numerischem/nicht endlichem Wert (bool zaehlt bewusst NICHT als Zahl,
    obwohl es in Python ein int ist)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return float(value) / 1000.0


def watt_to_kw(value) -> Optional[float]:
    """evccs chargePower (Watt) -> kW fuers Panel (siehe coordinator.py::
    evcc_live_attrs()). Bugreport Issue #4: der Rohwert wurde bisher
    unveraendert mit kW-Label angezeigt (6100 W als "6100 kW"). Negative
    Werte (evcc-Rauschen / Rueckspeisung) werden auf 0 begrenzt -- eine
    Ladeleistung kann nicht negativ sein."""
    kw = _scale_down_1000(value)
    return None if kw is None else max(kw, 0.0)


def wh_to_kwh(value) -> Optional[float]:
    """evccs sessionEnergy (Wh, NICHT kWh wie der Name nahelegt) -> kWh.
    Gleiche Gueltigkeitspruefung wie watt_to_kw(), aber ohne Begrenzung
    nach unten (siehe coordinator.py::_set_home())."""
    return _scale_down_1000(value)


def shift_period_baselines_for_retro(
    periods: dict, period_keys: dict, period_starts: dict, items: list, vehicle: str, field: str, index: int
) -> dict:
    """Periodengerechte Zuordnung rueckwirkend gebuchter Sessions (Issue #126):
    Der Periodenwert ist Gesamtstand minus Baseline. Eine Nachbuchung erhoeht
    den Gesamtstand und damit jede laufende Periode. Gehoert die Session aber
    in eine fruehere Periode (`created` vor dem Periodenbeginn), wird die
    Baseline dieser Periode um dieselbe Differenz verschoben, sodass der
    Periodenwert unveraendert bleibt. Sessions, die in der Periode begonnen
    haben, erhoehen ihn wie bisher. `items`: Posten aus
    accumulate_sessions_ledger()["nachgebucht_posten"]; `index` 2 = kWh,
    3 = Kosten; `field` "kwh"/"cost". Nur Perioden mit aktuellem Schluessel;
    eine veraltete Baseline setzt der Rollover ohnehin neu. Rein funktional."""
    result = {}
    for name, entry in (periods or {}).items():
        if isinstance(entry, dict) and entry.get("key") == (period_keys or {}).get(name) and name in period_starts:
            shift = sum(
                float(item[index]) for item in items or []
                if item[0] == vehicle and item[1] < period_starts[name]
            )
            if shift:
                entry = {**entry, field: round(max(0.0, float(entry.get(field, 0.0)) + shift), 4)}
        result[name] = entry
    return result
