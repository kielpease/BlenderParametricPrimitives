# Parametric Primitives

Install [Parametric Primitives 0.1.26](stable/blender_parametric_primitives-0.1.26.zip) through Blender Preferences > Add-ons > Install from Disk.
Enable Parametric Primitives. In a 3D Viewport in Object Mode, open
**Add > Parametric Primitives**.

Box, Plane, UV Sphere, Cylinder, Cone, and Tube use click-and-drag placement on world
X/Y at the 3D cursor height. Box, Cylinder, Cone, and Tube take a second click to
confirm height. Hold Shift during the footprint drag to constrain proportions.
Rectangle Curve also uses click-and-drag placement. Icosphere, Mesh Circle, and
Curve Circle place at the cursor.

The add-on opens Modifiers by default. Disable **Open Modifiers After Creation**
in the Parametric Primitives add-on preferences to leave Properties alone.
Use the Geometry Nodes modifier to adjust size
and segments, or enable **Beveled Edges** for Box, Cylinder, and Cone. The node
groups and settings are saved in the blend file. BlenderToolbar 1.0.3 or later
can launch the same commands when this add-on is enabled.

New mesh primitives use a light gray viewport color and new curve primitives use
the mint green color `#01EF8CFF`. Change the defaults in the add-on preferences
or edit an individual object's color in **Object Properties > Viewport Display**.
These are object display colors; no material is created. Add and Draw respect the
viewport's current Solid surface and wireframe color settings.

Parametric curves have a viewport-only **Curve Weight** setting from 1 to 3 px,
defaulting to 1 px for new curves. Saved weights are retained. To change only
one curve's stroke color, enable **Use Custom Color** in its modifier panel
under **Viewport Display** and choose a color. The override starts off and
affects only that curve's stroke in the viewport. Curve weight does not add
thickness to renders.

New boxes, cylinders, cones and UV spheres grow upward as Height or Radius
changes. Cone has independent base and tip bevels. Tube has editable outer and inner radii. For a primitive made with an
earlier version, select it and choose **Object > Upgrade Parametric Primitive**,
or search for that command with F3. The upgrade keeps the object transform and
uses its current base height for later changes.

For a parametric curve, **Convert to Editable Spline** appears beneath
**Convert to Editable Mesh** in Modifiers. Confirm to bake the current outline
into a Blender B?zier curve. Edit its points and handles in Edit Mode or use
**Edit Spline** in the Spline tool. Conversion replaces the parametric modifier
stack on the selected curve.

## 0.1.6 test build

Drag on the world X/Y plane to place a primitive. The readout by the pointer shows
Length and Width or Radius in the scene's units. Box, Cylinder, Cone and Tube show
Height during the second placement step.

- Hold Ctrl while dragging to anchor the footprint at its center.
- Hold Shift while dragging for a square footprint. Height starts freehand.
  For Box, Cylinder, Cone and Tube, press Shift separately during the height step
  to match the footprint width or diameter, and click while holding it to confirm.
- Hold Ctrl and Shift together to combine both behaviors.

In Object Mode, **Convert to Editable Mesh** appears below the modifier stack of
a parametric primitive. Confirm to bake the evaluated geometry and modifier stack
into a regular mesh. Use Tab to edit its vertices, edges and faces.

## 0.1.7 test build

Alt mouse gestures pass through to the viewport while placement is armed.
Rectangle Curve supports Ctrl-centered dragging, Shift symmetry, and live Length
and Width.

After confirming Height for Tube or Cone, move right to increase the Inner Radius
or Top Radius, or left to decrease it. Click to finish. Tube maintains a positive
inner radius and wall thickness. Cone allows a point at zero or a top radius up to
the base radius.

## 0.1.8 test build

Tube end caps use evenly spaced radial rings across the flat wall. **Fit Segments
Inside Bevels** is enabled by default on Box, Cylinder, Cone, and Tube. It keeps
surface segments inside the area available after beveling. Cone uses separate
clearance at the base and tip, while Tube reserves room at both cap rims. The
option also limits overly wide bevels to the available space. Turn it off to keep
segment spacing based on the full dimensions.

To update a previously created Box, Cylinder, Cone, or Tube, select it and run
**Object > Upgrade Parametric Primitive**. New primitives already use the updated
node groups.

## 0.1.10 test build

For drag-to-create shapes, a translucent grid follows the pointer and fades
toward the edges. It shows where placement begins on the world XY plane at the
3D cursor's height.

In Object Mode, use **Add > Parametric Primitives** or find the same submenu at the
bottom of **Add > Mesh**. Each shape has an icon.

## 0.1.14 test build

**Primitive Origin** in the add-on preferences defaults to Bottom Center. Choose
Center for a pivot halfway between the bottom and top of the geometry. Draw keeps
the base on the placement plane with either setting. Add places the chosen origin
at the 3D cursor. The modifier's **Center Origin** switch controls where its output
sits relative to the object's origin.

The Draw and Add menus include Torus, Capsule, Rounded Rectangle Curve, Wedge, and
Regular Polygon. After drawing the footprint, click to set Torus tube thickness,
Capsule straight length, Wedge height, or Polygon extrusion depth. Rounded
Rectangle Curve finishes at footprint release. Radius, segment, bevel and depth
controls remain editable in the modifier where applicable.

## 0.1.15 test build

Use **Add > Parametric Primitives** for meshes or **Add > Parametric Curves** for
curves. Both menus place Draw above Add. The same submenus are available inside
**Add > Mesh** and **Add > Curve**, respectively.

- Capsule **Height Segments** subdivides only the straight section.
- Extruded Regular Polygon supports **Height Segments**, **Beveled Caps**, and
  **Beveled Sides**. The widths are independent and the bevels share the segment
  count and profile so their corners are resolved in one pass.
- While drawing a Wedge, press **R** in the height step to cycle the low **Tip Edge**
  through local X and Y directions. The same setting is editable in the modifier.
- Torus **Roll Turns** twists the tube edge loops around the ring. Use negative
  values to reverse the direction. A whole number of turns keeps the seam closed.

For a Capsule, Regular Polygon, Wedge, or Torus created in 0.1.14, use
**Object > Upgrade Parametric Primitive** to add the new controls.

## 0.1.16 test build

Regular Polygon has separate width, segments, and profile controls for side and
cap bevels. Side bevels set the corner shape first, and the cap inset is limited
to the space available inside those corners. **Z Roll** rotates the entire
polygon around its local Z axis. Blender displays the angle in degrees.

Torus **Tube Roll** rotates every tube cross-section by the same angle in
degrees, keeping the ring's centerline fixed. It replaces the spiral Roll Turns
control in the new node group. Existing 0.1.15 objects keep their saved node group
until you run **Object > Upgrade Parametric Primitive**.

## 0.1.17 test build

Wedge has an independent **Beveled Tip** section with width, segment count, and
profile. It follows the selected low Tip Edge. The main **Beveled Edges** panel
controls the remaining edges.

Tube now has **Z Roll**, like Regular Polygon. The Roll sliders for Tube, Regular
Polygon, and Torus sit at the top of the Modifiers tab and cover a full signed
degree range for faster dragging.

Use **Object > Upgrade Parametric Primitive** on earlier versions of these
shapes to expose the new controls.

## 0.1.18 stable

Tube and Regular Polygon show **Z Roll** inside the modifier. Torus shows
**Tube Roll**. All three also have a Quick Adjust slider in the Modifiers tab.
Upgrading a 0.1.17 primitive restores its in-modifier angle field and preserves
its saved angle.
