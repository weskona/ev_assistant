🇬🇧 English · [🇩🇪 Deutsch](Charge-Control-Day-Walkthrough-DE)

# Charge Control: a Day in Diagrams

This page shows in diagrams how [Automatic evcc Mode Control](Automatic-evcc-Mode-Control) decides over a day. It complements the text of the deep dive: the diagrams show *when* the mode changes and *why*.

## How to read the diagrams

- The vertical bar is the time axis. Its colour is the mode evcc is told to use: green `pv` (the sun charges, no grid power), amber `minpv` (minimum current plus PV), red `now` (full power from the grid).
- A circle on the bar marks a mode change, the grey box next to it names the trigger. A chip such as `nachladen_status: sanft` shows the matching attribute value of `sensor.*evcc_mode_control`.
- All numbers are example values and the timelines are schematic. The logic is that of version 0.99.53.
- Every diagram exists in a light and a dark variant. Your GitHub theme picks one automatically.

## The order of the decisions

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0-pipeline-en-dark.png">
  <img alt="The sequence of decisions in seven steps" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0-pipeline-en-light.png" width="760">
</picture>

The steps run from top to bottom in every cycle. Only step 3 decides whether a `now` from the base mode stays `now`.

## All mode changes at a glance

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0b-mode-changes-en-dark.png">
  <img alt="Table of all mode changes with trigger, hold time and version" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0b-mode-changes-en-light.png" width="760">
</picture>

If you want to know why the mode changed at a certain time, find the matching row here.

## 1 · Normal day

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-1-normal-day-en-dark.png">
  <img alt="Normal day: PV day, sunset, gentle top-up, quiet night" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-1-normal-day-en-light.png" width="760">
</picture>

With a real deficit the car is topped up gently after sunset. During the day the sun comes first.

## 2 · Sunny day

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-2-sunny-day-en-dark.png">
  <img alt="Sunny day: the mode stays pv, only the target changes" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-2-sunny-day-en-light.png" width="760">
</picture>

When the need is covered the mode never changes. Only the target moves.

## 3 · Changeable day

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-3-changeable-day-en-dark.png">
  <img alt="Changeable day: real-time override between pv and minpv with a dead band" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-3-changeable-day-en-light.png" width="760">
</picture>

The real-time override bridges small surplus with minimum current and uses a dead band against flapping.

## 4 · Deficit too big: deadline pressure

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-4-deadline-now-en-dark.png">
  <img alt="Deadline pressure: now only if the target would otherwise be unreachable" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-4-deadline-now-en-light.png" width="760">
</picture>

`now` appears only when the minimum current cannot reach the deadline. The hold time then keeps it until the target is reached.

## 5 · Immediate need

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-5-immediate-need-en-dark.png">
  <img alt="Immediate need: gentle first, now only when the backlog is too big" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-5-immediate-need-en-light.png" width="760">
</picture>

A short horizon applies to the part of the need that is due today, so a shortfall is first topped up gently.

## 6 · Weekly full charge

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-6-weekly-full-charge-en-dark.png">
  <img alt="Weekly full charge: target 100 %, minpv in the evening, end at 98 %" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-6-weekly-full-charge-en-light.png" width="760">
</picture>

The weekly full charge sets target and mode. It never uses `now`.

## 7 · When the control does not intervene

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-7-pauses-en-dark.png">
  <img alt="When the control does not intervene: vacation, manual mode, unplugged, off, evcc unreachable" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-7-pauses-en-light.png" width="760">
</picture>

Pauses and manual interventions are respected.

## See also

- [Automatic evcc Mode Control](Automatic-evcc-Mode-Control), in particular [Buffer in km](Automatic-evcc-Mode-Control#buffer-in-km) and [Gentle top-up](Automatic-evcc-Mode-Control#gentle-top-up)
- [Sensors & Entities](Sensors-and-Entities) for the attributes shown in the chips
- [Usage Profile & Recency-Weighting](Usage-Profile-Deep-Dive)
