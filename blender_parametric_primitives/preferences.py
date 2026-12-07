"""Control what Blender displays after creating a parametric object."""

import bpy


class PARAMETRICPRIMITIVES_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    open_modifiers_after_creation: bpy.props.BoolProperty(
        name='Open Modifiers After Creation',
        description='Show the new modifier in Properties after creating a parametric primitive',
        default=True,
    )

    def draw(self, context):
        self.layout.prop(self, 'open_modifiers_after_creation')


def should_open_modifiers(context):
    addon = context.preferences.addons.get(__package__)
    return addon is None or addon.preferences.open_modifiers_after_creation
