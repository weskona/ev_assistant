"""Start-SoC einer Fahrt (engine.trip_start_soc, Issue #135)."""
from engine import trip_end_soc_correction, trip_start_soc

LOOKBACK = 7200.0
NOW = 100_000.0


def start(history, soc, end_ts=90_000.0, end_soc=63.0):
    return trip_start_soc(history, NOW, soc, end_ts, end_soc, LOOKBACK)


def test_issue_135_beispiel_vorkonditionierung_und_erstes_stueck_zaehlen_zur_fahrt():
    # Fahrt endete bei 63; 62 vor 14 Minuten (Vorkonditionierung/Fahrt), jetzt 59.
    history = [[NOW - 840, 62.0], [NOW - 0.4, 59.0]]
    assert start(history, 59.0) == 63.0


def test_standby_verlust_vor_der_rueckschau_zaehlt_nicht():
    # 62 liegt 3 Stunden zurueck (Standby), danach 61 vor 10 min -> Start 62.
    history = [[NOW - 3 * 3600, 62.0], [NOW - 600, 61.0], [NOW - 0.4, 59.0]]
    assert start(history, 59.0, end_ts=80_000.0) == 62.0


def test_ladung_zwischen_den_fahrten_setzt_die_referenz_neu():
    history = [[NOW - 5000, 90.0], [NOW - 600, 89.0], [NOW - 0.4, 87.0]]
    assert start(history, 87.0, end_soc=40.0) == 90.0


def test_aktueller_soc_ueber_referenz_gilt():
    assert start([], 70.0, end_soc=63.0) == 70.0


def test_ohne_vorgaenger_und_ohne_verlauf_bisheriges_verhalten():
    assert trip_start_soc([], NOW, 59.0, None, None, LOOKBACK) == 59.0
    assert trip_start_soc([], NOW, None, None, None, LOOKBACK) is None


def test_ohne_vorherige_fahrt_zaehlt_der_aelteste_wert_im_verlauf():
    assert trip_start_soc([[NOW - 600, 80.0], [NOW - 1, 78.0]], NOW, 78.0, None, None, LOOKBACK) == 80.0


def test_eintraege_vor_dem_ende_der_vorigen_fahrt_werden_ignoriert():
    history = [[80_000.0, 99.0], [NOW - 1, 59.0]]
    assert start(history, 59.0) == 63.0


def test_korrekturfenster_45_minuten():
    # Rueckgang 1h45 nach Fahrtende wird nicht mehr der vorigen Fahrt zugeschlagen.
    assert trip_end_soc_correction(0.0, 63.0, 62.0, 6300.0, 1.5, 2700.0) is None
    assert trip_end_soc_correction(0.0, 63.0, 62.0, 1200.0, 1.5, 2700.0) == 62.0
