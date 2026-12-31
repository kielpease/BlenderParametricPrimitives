# Project status and agenda

## Stable 0.1.26

- The owner tested and approved the exact 0.1.26 ZIP for stable release. The tracked installer lives in [stable/](../../stable/), with 0.1.23 available for rollback.
- 0.1.26 adds editable spline conversion, 1 px defaults and per-curve stroke overrides. Add and Draw preserve Solid viewport color settings.
- Blender 5.2.5 LTS background checks on the packaged add-on verified all three curve shapes, outline and handles, transforms, and Edit Mode entry. Blender 5.2.4 is the declared minimum.
- The public distribution channel is the [BlenderStudioSetup catalog](https://github.com/kielpease/BlenderStudioSetup/blob/main/manifest.json). BlenderToolbar can launch the add-on and uses that catalog for update checks.

## Suggested agenda

1. When placement is next in scope, smoke test one drawn mesh and one added curve. Check the Ctrl, Shift, and Alt workflows, then edit modifier inputs and save and reopen the blend file.
2. During the next node group change, exercise Upgrade Parametric Primitive on a representative older object and check its transform and saved controls. Check Convert to Editable Mesh when work touches conversion or the evaluated modifier stack.
3. Before changing Toolbar integration, confirm the saved button operator IDs against the current Add and Draw interface, especially for the separate rectangle action. Check the affected launch paths in Blender.
