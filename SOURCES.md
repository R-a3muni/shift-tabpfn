# Where the numbers and the film come from

## Wholesale prices included with SHIFT

[Bundesnetzagentur | SMARD.de](https://www.smard.de/home/datennutzung) licenses its market charts and downloadable market data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the credit, source, license and description of changes when reusing the prices. The publisher notes that wholesale price licensing has been under review in its HEDWIG proceedings. This credit concerns the SMARD selections only. It does not grant redistribution rights over other databases.

| What the reader sees | Direct source and processing |
|---|---|
| 54 Polish hours in the demo, including the example used in the film and briefs | [Poland, series 257](https://www.smard.de/app/chart_data/257/DE/257_DE_hour_1752444000000.json). July 20, 2025 at 05:00 UTC is €107.65/MWh. Each displayed bill assumes 1 MWh. |
| The French example | [France, series 254](https://www.smard.de/app/chart_data/254/DE/254_DE_hour_1478473200000.json). November 7, 2016 at 17:00 UTC is €874.01/MWh. The benchmark labels this hour 18:00. |
| [Two reference series](shift/reference.csv) | Germany–Luxembourg (4169) and eastern Denmark (253), 16,032 observations each. The study first acquired these through Energy-Charts. |

We independently retrieved these 32,119 prices from SMARD, converted Unix milliseconds to UTC, selected the study hours and matched each amount to the archived calculation on 29 December 2026. All agreed. The [source list](shift/data/smard.csv) gives each weekly URL, the number of selected observations and the digest of the downloaded response. A provider can update metadata even when the prices remain the same.

The original [experiment sources](shift/README.md#sources-and-scope-of-reproduction) include the EPF benchmark, ENTSO-E and Elering. Their full tables are not distributed here. Links let readers obtain the original inputs under the respective terms. The comparisons, adjustments, hypothetical contracts and calculations are ours. The time and token prices are assumptions.

## Forecasts, software and media

The 51,744 hourly predictions and the 26,208 added for the time arms are outputs of the hosted TabPFN-4 service. [Prior Labs, section 8](https://priorlabs.ai/general-terms-and-conditions) covers use of service results. The model weights, client package, credentials and service receipts are not included. Running the optional live procedure requires separate authorized service access.

The opening eight seconds depict a fictional factory press. We used an AI-generated project illustration and Google's video and speech tools for the opening and English voice. The operating controls, charts and calculations come from SHIFT. The film is a demonstration of historical results. It shows no real factory or customer.

The [Apache 2.0 license](LICENSE) applies to the original project code. It does not replace the terms of third-party data or services. No endorsement by a data provider is implied.
