🇬🇧 English · [🇩🇪 Deutsch](How-It-Works-DE)

# How EV Assistant Works: the Diagrams

Seven diagrams explain how EV Assistant turns a few Home Assistant entities into charge detection, a trip log, cost figures and an evcc recommendation. Each diagram complements a text page, linked beneath it. For the charge-control logic over a day, see [Charge Control: a Day in Diagrams](Charge-Control-Day-Walkthrough).

All diagrams exist in a light and a dark variant, your GitHub theme picks one automatically. The logic is that of version 0.99.53.

## Overview

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-1-overview-en-dark.png">
  <img alt="Overview: what it reads, what happens inside and what you get" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-1-overview-en-light.png" width="760">
</picture>

Read it from top to bottom: what goes in, what happens inside, what comes out. More on the code layout: [Architecture & Contributing](Architecture-and-Contributing).

## External charge detection

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-2-external-charge-en-dark.png">
  <img alt="External charge detection as a flow of five states" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-2-external-charge-en-light.png" width="760">
</picture>

Every parameter is in the [External Charge Detection deep dive](External-Charge-Detection-Deep-Dive).

## Trip log

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-3-trip-log-en-dark.png">
  <img alt="Trip log detection: from standing through a trip to an entry" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-3-trip-log-en-light.png" width="760">
</picture>

The related sensors are listed under [Trip Log in Sensors & Entities](Sensors-and-Entities#trip-log).

## Usage profile

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-4-usage-profile-en-dark.png">
  <img alt="Usage profile: sources, live SoC tracking, sliding window and plug profile" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-4-usage-profile-en-light.png" width="760">
</picture>

The model is explained in the [Usage Profile deep dive](Usage-Profile-Deep-Dive), its use in the [Mode Control](Automatic-evcc-Mode-Control).

## From the measurements to the key figures

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-5-key-figures-en-dark.png">
  <img alt="From inputs through running totals to the key figures" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-5-key-figures-en-light.png" width="760">
</picture>

All key figures with their attributes are in [Sensors & Entities](Sensors-and-Entities#cost-comparison).

## Storage

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-6-storage-en-dark.png">
  <img alt="Storage: main store, archive, running totals, log, image and backup" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-6-storage-en-light.png" width="760">
</picture>

More on retention under [Data Retention](Sensors-and-Entities#data-retention), and on the backup at the `export_backup` service in [Services](Services).

## The panel

<img alt="The Glow panel: four pages (Overview, Profile & analysis, Charging & costs, Settings)" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/overview-en.png" width="760">

Every page in detail: [Panel Tour](Panel-Tour).
