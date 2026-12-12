"""Control what Blender displays after creating a parametric object."""

import bpy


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

    def draw(self, context):
        self.layout.prop(self, 'open_modifiers_after_creation')
        self.layout.prop(self, 'origin_position')


def should_open_modifiers(context):
    addon = context.preferences.addons.get(__package__)
    return addon is None or addon.preferences.open_modifiers_after_creation


def center_origin(context):
    addon = context.preferences.addons.get(__package__)
    return addon is not None and addon.preferences.origin_position == 'CENTER'
