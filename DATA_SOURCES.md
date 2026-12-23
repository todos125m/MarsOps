# Data sources and notices

These notices cover the archived measurements and derived data. The [MIT License](LICENSE) covers original MarsOps code and documentation. It does not relicense third-party data or external software. The dataset-specific terms below continue to apply.

## Lithium-ion discharge

Chang-Hui Chen, Ferran Brosa Planella, Kieran O’Regan, Dominika Gastol, W. Dhammika Widanage and Emma Kendrick (2020). *Experimental data for “Development of Experimental Techniques for Parameterization of Multi-scale Lithium-ion Battery Models”*. Zenodo. [Dataset DOI](https://doi.org/10.5281/zenodo.4032561) · [Related paper](https://doi.org/10.1149/1945-7111/ab9050) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The raw CSVs for LG M50 cells 02–04 are unchanged. The derived summary selects four discharge steps per cell, checks the protocol, extracts endpoint energy and temperature, fits a current-dependent model and reports its errors. See the [attribution notice](evidence/physics17/battery/LICENSE.md), [source metadata](evidence/physics17/battery/record.json) and [file hashes](evidence/physics17/battery/summary.json).

## Opportunity atmospheric opacity

M. Lemmon and the MER Pancam team. *MER1 Pancam tau data*, 880 nm, version 1.0. [Planetary Data System collection](https://doi.org/10.17189/1518992). The original PDS table and XML label are included unmodified. The [source manifest](evidence/physics17/dust/source.json) records the product identifier, URLs and SHA-256 hashes. Derived data aggregate observations by sol and include held-out forecasts. The original archive header contains source contact information retained as part of the scientific record.

## Viking meteorology

NASA Planetary Data System, Atmospheres Node. *Viking Lander 1 and 2 binned pressure, temperature and wind*, dataset `VL1/VL2-M-MET-4-BINNED-P-T-V-V1.0`. The [PDS label](evidence/physics17/weather/raw/vl_tbin.lbl) describes the fixed-width archive table and its 25,750 rows. The original files are preserved byte-for-byte. [Archive table](https://pds-atmospheres.nmsu.edu/PDS/data/vl_1001/data/vl_tbin.dat) · [Archive label](https://pds-atmospheres.nmsu.edu/PDS/data/vl_1001/data/vl_tbin.lbl).

| File | SHA-256 |
|---|---|
| vl_tbin.dat | `0b284e951d0a195e93999bdc81538399b2800593cfcb820f88f2ba37a126f9ff` |
| vl_tbin.lbl | `78e0915d296900a19b80c6f3f01aa3f2910b29462d84924ab93826b0f55cf208` |

The M17 weather analysis selects valid Viking 2 records, converts temperature to Celsius and pressure to pascals, then fits a site-specific climatology and computes held-out errors. The derived model and scores are MarsOps outputs.

The PDS Geosciences Node describes PDS archive datasets as public domain. For the two PDS holdings see the [PDS Geosciences Node data-use guidance](https://pds-geosciences.wustl.edu/faq.html). Retain the archive credits and distinguish MarsOps processing from the original measurements. No NASA affiliation or endorsement is claimed.

## Optional simulation context

The Python package includes client and integration code for [BioSim](https://github.com/scottbell/biosim/tree/9a45d55be7e6efedc2985729933e515f042dd625). The upstream checkout identifies GPL v3. Its source, JVM artifacts, local Java overlays and application dependencies are excluded. The measurement checks run independently of BioSim.

## 3D mission console

The viewer bundles [Three.js](https://threejs.org/) under its [MIT license](docs/console/THREE-LICENSE.txt). The habitat geometry and fallback image come from the earlier MarsOps console. The displayed hourly data are regenerated from the M20 simulations. No earlier mission telemetry is used.
