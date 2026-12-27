# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Visitors to Kai Yu's personal robotics project site on GitHub Pages: people curious about the duck, fellow robotics and RL students, and makers who might print one. They arrive from a link, look around for a minute or two, and leave knowing what Microquack is and what Kai is building next.

## Product Purpose

Microquack is a small 3D-printed walking duck robot (14 Feetech STS3215 servos, Raspberry Pi Zero 2 W in the head, 2 × 18650 holder in the back). The website presents the assembly workbench and two project tracks. The current goal is to talk directly to Skydive and have it control the simulated duck through Astra using existing PPO policies. SuperMimic is a candidate for later evaluation. The real2sim2real track covers D455 scanning, MuJoCo reconstruction, navigation training and trials in the original room. The home page introduces the project and sends visitors to the workbench, the roadmap and the code.

## Positioning

A personal project, told by its maker, with the real robot model at its centre. The first planned demo is a conversation in which Kai gives a goal, changes it mid-task and hears what the duck actually did.

## Operating Context

Static site on GitHub Pages (`https://kaifanyu.github.io/microquack/`), built from `frontend/` by `tools/site.py`. Visitors read on laptops and phones. The workbench and roadmap pages already exist.

## Capabilities and Constraints

- The 3D models `frontend/models/microquack-e5.glb` (E5, the workbench, the home page preview and the source of the simulation, 32 MB) and `microquack.glb` (V5, only read by the E5 scripts, 22 MB) and the walk cycle are real.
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
