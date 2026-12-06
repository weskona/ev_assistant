"""Die Listen offener Ladungen/Fahrten duerfen nicht in den Recorder: sie wachsen
unbegrenzt, sprengen die 16-KB-Grenze der Attribute und der Recorder warnt dann
bei jeder Aenderung (Beobachtung 2026-12-06, ~7000 Meldungen an Test-Eintraegen)."""


def test_offene_listen_sind_nicht_im_recorder():
    # Importe in der Funktion: custom_components liegt erst waehrend des Laufs
    # auf dem Pfad (wie in den uebrigen tests/ha-Dateien).
    from custom_components.ev_assistant.binary_sensor import PendingBinarySensor, TripPendingBinarySensor
    from custom_components.ev_assistant.sensor import PendingEstimateSensor, PendingTripSensor

    assert "offene_fahrten" in TripPendingBinarySensor._unrecorded_attributes
    assert "offene_fahrten" in PendingTripSensor._unrecorded_attributes
    assert "offene_ladungen" in PendingBinarySensor._unrecorded_attributes
    assert "offene_ladungen" in PendingEstimateSensor._unrecorded_attributes
