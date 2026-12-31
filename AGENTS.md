# Parametric Primitives agent guide

This repository owns the standalone Blender add-on for drawing and adding mesh and curve primitives. Edit their dimensions, segments, and shape options through Geometry Nodes modifiers. Node groups and settings are saved in the blend file. See [the README](README.md) for usage and [the project agenda](docs/agents/project-status.md) for current status and priorities. When available, read the local Toolbar handoff in docs/agents/CHAT-HISTORY.md for recovered product requirements. Use the source and focused Blender checks to establish current behavior.

## Where to work

- `blender_parametric_primitives/__init__.py` contains the add-on version, Blender version metadata, and registration entry points.
- `registration.py` registers operators and the Object Mode Add and Object menus. Meshes and curves each have Draw and Add entries.
- `placement.py` handles interactive drawing, footprint and height stages, cursor-plane projection, and viewport feedback.
- `primitives.py` contains the shape definitions, Geometry Nodes builders, creation and upgrade operators, modifier controls, and Convert to Editable Mesh.
- `preferences.py` owns creation defaults and viewport preferences. `curve_display.py` draws viewport curve strokes. Curve weight affects viewport display only.
- `scripts/build_addon.py` builds the installable ZIP and checks Python syntax while packaging.

## Compatibility and validation

- Preserve the `blender_parametric_primitives.add` and `blender_parametric_primitives.draw` operator IDs and their shape arguments. The README documents BlenderToolbar 1.0.3 or later as an optional launcher. Audit Toolbar separately when changing that interface. Before changing rectangle behavior for a saved Toolbar button, identify which operator the button actually calls.
- When changing a node group or its inputs, account for primitives already saved in blend files. Review the Upgrade Parametric Primitive operator and check that saved values and object transforms survive where applicable.
- For code changes, use the smallest check that covers the behavior. Run `python scripts/build_addon.py` for syntax and packaging. When validating Blender behavior, install the ZIP in the supported Blender version and exercise the affected Add, Draw, modifier, or upgrade path. Record the Blender version, checks performed, and checks still needed in the handoff.
- Local builds go to ignored `dist/`. The tracked `stable/` directory holds the installer, release notes, and checksum. Keep release metadata and artifacts aligned when preparing an authorized release.
