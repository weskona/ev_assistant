🇬🇧 English · [🇩🇪 Deutsch](Tips-and-Tricks-DE)

# Tips and Tricks

Practical Home Assistant tricks that solve a real EV Assistant limitation using only built-in HA features — no code change to the integration itself needed.

## Multiple possible drivers and trip location

EV Assistant can't tell *who* is driving — the `gps_entity` option (Trip Log step, see [Configuration](Configuration)) only reports where a configured entity currently is, at the moment a trip starts/ends. If your household shares one car between two people, and `gps_entity` points at one person's phone, a trip actually driven by the other person still gets logged with the first person's location.

**Prefer a vehicle-side location entity if you have one.** Many vehicle cloud integrations (VW We Connect, MySkoda, and similar) or aftermarket GPS/OBD modules (e.g. WiCAN) expose the car's own GPS position as a `device_tracker` or `sensor` entity — point `gps_entity` at that instead of a person entity, and the ambiguity disappears entirely, since it tracks the car itself, not a person.

**No vehicle-side GPS, but multiple possible drivers?** A manual switch plus a template sensor solves it: an `input_boolean` (or an `input_select` if there are more than two drivers) records who's currently driving, and a template sensor mirrors whichever person's `device_tracker` matches the current switch position. Point `gps_entity` at that template sensor instead of at a person entity directly.

```yaml
input_boolean:
  fahrer_ist_partner:
    name: "Current driver: partner"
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

Flip the `input_boolean` before a trip — a dashboard toggle, a voice command, an automation on Bluetooth car-connect, whatever fits your household — and `gps_entity` (now pointed at `sensor.vehicle_current_driver_location`) follows whoever's actually driving.

**Either way, it's just a suggestion.** `start_ort`/`end_ort` are a starting point for a detected trip, not a hard fact — correct them any time via the `edit_trip` service (see [Services](Services)), or leave `trip_auto_confirm` off and fix them right when confirming the trip.
