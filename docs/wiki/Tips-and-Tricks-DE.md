[🇬🇧 English](Tips-and-Tricks) · 🇩🇪 Deutsch

# Tipps und Tricks

Praktische Home-Assistant-Kniffe, die eine echte Grenze von EV Assistant allein mit HA-Bordmitteln lösen — keine Code-Änderung an der Integration selbst nötig.

## Mehrere mögliche Fahrer und Fahrt-Ortsangaben

EV Assistant kann nicht erkennen, WER fährt — die `gps_entity`-Option (Schritt "Fahrtenbuch", siehe [Konfiguration](Configuration-DE)) meldet nur, wo sich eine konfigurierte Entität gerade befindet, im Moment von Fahrtbeginn/-ende. Teilt sich ein Haushalt ein Auto zwischen zwei Personen und `gps_entity` zeigt auf das Smartphone der einen Person, wird eine tatsächlich von der anderen Person gefahrene Fahrt trotzdem mit dem Standort der ersten Person geloggt.

**Bevorzuge eine fahrzeugeigene Standort-Entität, falls vorhanden.** Viele Fahrzeug-Cloud-Integrationen (VW We Connect, MySkoda und ähnliche) oder nachgerüstete GPS-/OBD-Module (z.B. WiCAN) stellen die eigene GPS-Position des Autos als `device_tracker`- oder `sensor`-Entität bereit — `gps_entity` darauf statt auf eine Personen-Entität zeigen lassen, und die Mehrdeutigkeit verschwindet komplett, weil damit das Auto selbst verfolgt wird, keine Person.

**Kein fahrzeugeigenes GPS, aber mehrere mögliche Fahrer?** Ein manueller Schalter plus ein Template-Sensor lösen das: ein `input_boolean` (oder ein `input_select` bei mehr als zwei Fahrern) hält fest, wer gerade fährt, und ein Template-Sensor reicht den `device_tracker` der jeweils passenden Person durch, je nach Schalterstellung. `gps_entity` auf diesen Template-Sensor zeigen lassen, statt direkt auf eine Personen-Entität.

```yaml
input_boolean:
  fahrer_ist_partner:
    name: "Aktueller Fahrer: Partner"
    icon: mdi:account-switch

template:
  - sensor:
      - name: "Vehicle Current Driver Location"
        state: >
          {% if is_state('input_boolean.fahrer_ist_partner', 'on') %}
            {{ states('device_tracker.partner_phone') }}
          {% else %}
            {{ states('device_tracker.my_phone') }}
          {% endif %}
```

Das `input_boolean` vor einer Fahrt umlegen — per Dashboard-Schalter, Sprachbefehl, einer Automatisierung beim Bluetooth-Verbinden im Auto, was auch immer zum eigenen Haushalt passt — und `gps_entity` (jetzt auf `sensor.vehicle_current_driver_location` zeigend) folgt der Person, die tatsächlich fährt.

**So oder so ist es ohnehin nur ein Vorschlag.** `start_ort`/`end_ort` sind ein Ausgangspunkt für eine erkannte Fahrt, keine feste Tatsache — jederzeit über den `edit_trip`-Service (siehe [Dienste](Services-DE)) korrigierbar, oder `trip_auto_confirm` einfach ausgeschaltet lassen und direkt beim Bestätigen der Fahrt richtigstellen.
