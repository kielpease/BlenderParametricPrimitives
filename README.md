# Parametric Primitives

Install [Parametric Primitives 0.1.5](stable/blender_parametric_primitives-0.1.5.zip) through Blender Preferences > Add-ons > Install from Disk.
Enable Parametric Primitives. In a 3D Viewport in Object Mode, open
**Add > Parametric Primitives**.

Box, Plane, UV Sphere, Cylinder, Cone, and Tube use click-and-drag placement on world
X/Y at the 3D cursor height. Box, Cylinder, Cone, and Tube take a second click to
confirm height. Hold Shift during the footprint drag to constrain proportions.
Icosphere, Mesh Circle, Rectangle Curve, and Curve Circle place at the cursor.

The add-on opens Modifiers by default. Disable **Open Modifiers After Creation**
in the Parametric Primitives add-on preferences to leave Properties alone.
Use the Geometry Nodes modifier to adjust size
and segments, or enable **Beveled Edges** for Box, Cylinder, and Cone. The node
groups and settings are saved in the blend file. BlenderToolbar 1.0.3 or later
can launch the same commands when this add-on is enabled.

New boxes, cylinders, cones and UV spheres grow upward as Height or Radius
changes. Cone has independent base and tip bevels. Tube has editable outer and inner radii. For a primitive made with an
earlier version, select it and choose **Object > Upgrade Parametric Primitive**,
or search for that command with F3. The upgrade keeps the object transform and
uses its current base height for later changes.
