# end-to-end-software-engineering

# TransitOpt

TransitOpt is a Python / Streamlit application that analyses Berlin's public
transportation network using VBB Static GTFS data, graph theory, and
hypothetical-scenario simulation. It identifies network hubs and connectivity
weaknesses, plans modelled journeys, and lets you test a hypothetical new
connection against the real network.

> This is a university Software Engineering project. It is **not** an official
> VBB product and does **not** modify real schedules.

## 1. Installation

Requires Python 3.10+ on Windows (or any OS).

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
