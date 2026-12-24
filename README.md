# Knjaževac voting map

[![Netlify Status](https://api.netlify.com/api/v1/badges/38977f4a-9cc7-4cea-88c9-58610ef02709/deploy-status)](https://app.netlify.com/projects/knjazevac-biracka-mesta-teritorije/deploys)

**English** | [Српски](README.sr.md)

**[Open the map](https://knjazevac-biracka-mesta-teritorije.netlify.app/)**

An interactive map showing which streets, houses and villages in the municipality of Knjaževac, Serbia, belong to which of its 65 polling stations.

![Demo: zooming to the town, searching for a house, then a village](docs/demo.gif)

## What you can do

- Search for a street and number, a village or a station number, in Cyrillic or Latin
- Click any house, street or village to see its polling station
- Show or hide individual stations
- Home visits: add addresses to a list and see them as yellow pins. The list is kept only in the user's own browser, never in the site or this repository
- Switch between Serbian Cyrillic (the default), Serbian Latin and English

## Screenshots

**Whole municipality**

![Map of the whole municipality with each village coloured by polling station](docs/overview.png)

**Town**

![Map of the town with streets and houses coloured by polling station](docs/town.png)

**A single house**

![Karađorđeva 60 selected, showing polling station 2](docs/house.png)

## Run it

Open `index.html` in a browser. There is nothing to install or build. To put it online, upload the folder to any static host, such as Netlify.

## Make one for another municipality

1. Fork this repository and open it in Claude Code.
2. Provide your municipality's decision on polling stations (a PDF, a scan or photos of every page).
3. Write: "Build the map for this municipality, following SKILL.md".

The whole process is described in [SKILL.md](SKILL.md). Always compare the result with the decision before publishing.

## What it is based on

- **Polling stations:** the [Knjaževac Municipal Election Commission's decision of 4 December 2026 (PDF, in Serbian)](Odluka%20o%20BM%20dec2026.pdf) (no. 005322343 2026 05261 001 000 013 005) for the presidential election on 27 December 2026. Commission decisions are listed on the [Republic Electoral Commission's documents page](https://www.rik.parlament.gov.rs/dokumenta/41985): filter by "Председнички 2026" and Књажевац.
- **Streets, houses and boundaries:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the [Open Database License](https://opendatacommons.org/licenses/odbl/). Data taken on 24 December 2026.
- **Map library:** [Leaflet](https://leafletjs.com/)
- **Font:** [Onest](https://fonts.google.com/specimen/Onest)

## Please note

This map is unofficial and may contain mistakes. Some houses have no address in OpenStreetMap, and the shaded areas in the town, Trgovište and Vasilj are estimates. If the map disagrees with the official decision or the voter register, they are right.

## Author

Nenad Ilić: [GitHub](https://github.com/ilic5000) · [LinkedIn](https://www.linkedin.com/in/ilic5000) · [Instagram](https://www.instagram.com/ilic5000)

## Licence

The code is under the [MIT licence](LICENSE). The map data (`map-data.js`) comes from OpenStreetMap and is under the [ODbL](https://opendatacommons.org/licenses/odbl/). Leaflet and the Onest font have their own licences in `assets`.
