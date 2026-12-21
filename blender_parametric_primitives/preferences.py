"""Control what Blender displays after creating a parametric object."""

import bpy

DEFAULT_OBJECT_COLOR = (0.78, 0.78, 0.78, 1.0)
# Linear RGB equivalent of sRGB #01EF8CFF.
DEFAULT_CURVE_COLOR = (0.0003035, 0.863157, 0.262251, 1.0)
_PREVIOUS_OBJECT_COLOR = (0.42, 0.68, 0.96, 1.0)
_PREVIOUS_CURVE_COLOR = (0.48, 0.86, 0.62, 1.0)


class PARAMETRICPRIMITIVES_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    open_modifiers_after_creation: bpy.props.BoolProperty(
        name='Open Modifiers After Creation',
        description='Show the new modifier in Properties after creating a parametric primitive',
        default=True,
    )

    origin_position: bpy.props.EnumProperty(
        name='Primitive Origin',
        items=(
            ('BOTTOM', 'Bottom Center', 'Place the origin at the center of the base'),
            ('CENTER', 'Center', 'Place the origin at the center of the geometry bounds'),
        ),
        default='BOTTOM',
    )

    default_object_color: bpy.props.FloatVectorProperty(
        name='Default Object Color',
        description='Solid viewport color for newly created parametric mesh objects',
        subtype='COLOR', size=4, min=0.0, max=1.0,
        default=DEFAULT_OBJECT_COLOR,
    )

    default_curve_color: bpy.props.FloatVectorProperty(
        name='Default Curve Color',
        description='Solid viewport color for newly created parametric curve objects',
        subtype='COLOR', size=4, min=0.0, max=1.0,
        default=DEFAULT_CURVE_COLOR,
    )

    default_curve_weight: bpy.props.IntProperty(
        name='Default Curve Weight',
        description='Viewport-only stroke width for newly created parametric curves',
        default=2, min=1, max=3,
    )

    use_object_colors_in_solid_viewport: bpy.props.BoolProperty(
        name='Show Object Colors in Solid Viewport',
        description='Set Solid shading and wireframe overlays to use Object colors',
        default=True,
    )

    def draw(self, context):
        self.layout.prop(self, 'open_modifiers_after_creation')
        self.layout.prop(self, 'origin_position')
        self.layout.prop(self, 'default_object_color')
        self.layout.prop(self, 'default_curve_color')
        self.layout.prop(self, 'default_curve_weight')
        self.layout.prop(self, 'use_object_colors_in_solid_viewport')


def should_open_modifiers(context):
    addon = context.preferences.addons.get(__package__)
    return addon is None or addon.preferences.open_modifiers_after_creation


def center_origin(context):
    addon = context.preferences.addons.get(__package__)
    return addon is not None and addon.preferences.origin_position == 'CENTER'


def migrate_default_colors(context):
    """Replace untouched prototype defaults while preserving custom colors."""
    addon = context.preferences.addons.get(__package__)
    if addon is None:
        return
    prefs = addon.preferences
    if all(abs(a - b) < 1e-6 for a, b in zip(prefs.default_object_color, _PREVIOUS_OBJECT_COLOR)):
        prefs.default_object_color = DEFAULT_OBJECT_COLOR
    if all(abs(a - b) < 1e-6 for a, b in zip(prefs.default_curve_color, _PREVIOUS_CURVE_COLOR)):
        prefs.default_curve_color = DEFAULT_CURVE_COLOR


def default_color(context, *, curve=False):
    """Return the configured per-object viewport color for a new primitive."""
    addon = context.preferences.addons.get(__package__)
    if addon is None:
        return DEFAULT_CURVE_COLOR if curve else DEFAULT_OBJECT_COLOR
    name = 'default_curve_color' if curve else 'default_object_color'
    return tuple(getattr(addon.preferences, name))


def default_curve_weight(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences.default_curve_weight if addon is not None else 2


def show_object_colors(context):
    """Make the current Solid viewport display per-object viewport colors."""
    addon = context.preferences.addons.get(__package__)
    if addon is not None and not addon.preferences.use_object_colors_in_solid_viewport:
        return
    area = context.area
    if area is None or area.type != 'VIEW_3D':
        area = next((item for item in context.screen.areas if item.type == 'VIEW_3D'), None)
    if area is None:
        return
    space = area.spaces.active
    if space.shading.type == 'SOLID':
        space.shading.color_type = 'OBJECT'
        space.shading.wireframe_color_type = 'OBJECT'
        area.tag_redraw()
