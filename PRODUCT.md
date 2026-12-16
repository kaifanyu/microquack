# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Visitors to Kai Yu's personal robotics project site on GitHub Pages: people curious about the duck, fellow robotics and RL students, and makers who might print one. They arrive from a link, look around for a minute or two, and leave knowing what Microquack is and what Kai is building next.

## Product Purpose

Microquack is a small 3D-printed walking duck robot (14 Feetech STS3215 servos, Raspberry Pi Zero 2 W in the head, 2S 18650 pack in the back). The website is its home: an interactive 3D assembly workbench, a roadmap from a RealSense D455 room scan to a MuJoCo copy of the room, trained policies, duck variants and an agent that navigates. The home page introduces the project and sends visitors to the workbench, the roadmap and the code.

## Positioning

A personal project, told by its maker, with the real robot model at its centre. The long-term showpiece is the duck walking around a simulated copy of Kai's own room in 3D.

## Operating Context

Static site on GitHub Pages (`https://kaifanyu.github.io/microquack/`), built from `frontend/` by `tools/site.py`. Visitors read on laptops and phones. The workbench and roadmap pages already exist.

## Capabilities and Constraints

- The 3D model `frontend/models/microquack.glb` (21 MB) and its walk cycle are real and already load in the workbench.
- The robot is designed but not yet built or tested on hardware; policies are not yet trained.
- Sim and robot videos and build photos will be added by Kai; until then the page holds clearly marked placeholders for them and for the room scene.
- Author line: Kai Yu, no affiliation.

## Brand Commitments

- Name: Microquack. Favicon `frontend/assets/favicon.svg`.
- Tone: cute, creative, personal project, not a formal paper page (requested by Kai).

## Evidence on Hand

- Real: the 3D assembly, walk cycle, parts manifest, wiring diagram, MuJoCo model, Isaac Lab tasks, roadmap (`frontend/data/roadmap.json`).
- Not yet: paper, results, hardware runs, videos, photos, room scan. Do not invent results, benchmarks or affiliations.

## Product Principles

- Show the duck itself before describing it.
- Be honest about stage: designed, simulated, not yet walking for real.
- Every placeholder says what will go there, so the page grows into its real content.
- Keep visitors one click from the workbench, roadmap and code.
