<div align="center">

# PowerScope

**Draws your chip core by core, lit by live load, and measures how fast it is.**

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) ![WebGPU](https://img.shields.io/badge/WebGPU-555555?style=flat-square)

<img src="docs/screenshot.jpg" width="860" alt="PowerScope">

</div>

See what your Mac is made of, how fast it is, and what every core is doing right now.

## Quick start
```bash
git clone https://github.com/jkernel2711/powerscope.git
cd powerscope
python3 server.py
```
It opens http://127.0.0.1:7980. The first run needs internet for about a minute.

On a Mac you can double-click **`OPEN.command`** instead. Needs macOS and Python 3.

## Pages

| Page | What it does |
|---|---|
| Overview | Your chip drawn core by core and lit by live load, last score, health |
| Live | Three minutes of processor, graphics, memory, power, drive and network, plus the busiest apps |
| Test | Quick, Full, Extreme, Torture, or your own mix |
| Results | Full report, comparison with an older run, a page to share, PDF |
| This Mac | Searchable details. Private ones stay hidden until you ask |
| Code | Race programs in Python, JavaScript, C, C++ and Java |
| Hardware check | Screen, speakers, microphone, camera, keyboard, trackpad |

## Good to know
- 1,000 points is PowerScope's own reference for a mid-range laptop. Do not compare scores with other benchmarks.
- macOS keeps the temperature behind the administrator password, so PowerScope shows macOS's heat state. A test stops if it stays critical.
- Power use is worked out from the battery's meter. macOS refreshes it slowly, so treat it as rough.
- Graphics is measured in the browser with WebGPU (Chrome, Edge, Safari 26). Keep the tab in front.
- For an extra graphics number measured outside the browser, run `.venv/bin/pip install mlx` in this folder.
- Shared pages and PDFs leave out serial numbers, addresses, device names and app lists.

## Code
`server.py` answers the page, `lab/` holds the tests, sensors, scoring and reports, `web/` the page, `programs/` the heavy C++ set, `results/` your saved runs.
