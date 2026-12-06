"""Die Listen offener Ladungen/Fahrten duerfen nicht in den Recorder: sie wachsen
unbegrenzt, sprengen die 16-KB-Grenze der Attribute und der Recorder warnt dann
bei jeder Aenderung (Beobachtung 2026-12-06, ~7000 Meldungen an Test-Eintraegen)."""


from custom_components.ev_assistant.binary_sensor import PendingBinarySensor, TripPendingBinarySensor  # noqa: E402
from custom_components.ev_assistant.sensor import PendingEstimateSensor, PendingTripSensor  # noqa: E402


def test_offene_listen_sind_nicht_im_recorder():
    assert "offene_fahrten" in TripPendingBinarySensor._unrecorded_attributes
    assert "offene_fahrten" in PendingTripSensor._unrecorded_attributes
    assert "offene_ladungen" in PendingBinarySensor._unrecorded_attributes
    assert "offene_ladungen" in PendingEstimateSensor._unrecorded_attributes
