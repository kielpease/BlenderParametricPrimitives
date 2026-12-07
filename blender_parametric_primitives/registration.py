"""Register standalone menu entries, operators and gesture cleanup."""

from contextlib import ExitStack

import bpy

from . import placement, preferences, primitives


_MENU_ITEMS = (
    ('CUBE', 'MESH_CUBE'), ('UV_SPHERE', 'MESH_UVSPHERE'), ('PLANE', 'MESH_PLANE'),
    ('CYLINDER', 'MESH_CYLINDER'), ('CONE', 'MESH_CONE'), ('TUBE', 'MESH_CYLINDER'), ('ICO_SPHERE', 'MESH_ICOSPHERE'),
    ('MESH_CIRCLE', 'MESH_CIRCLE'), ('RECTANGLE', 'CURVE_DATA'), ('CURVE_CIRCLE', 'CURVE_BEZCIRCLE'),
)
_DRAG_SHAPES = {'CUBE', 'UV_SPHERE', 'PLANE', 'CYLINDER', 'CONE', 'TUBE'}
_resources = None


class VIEW3D_MT_parametric_primitives(bpy.types.Menu):
    bl_idname = 'VIEW3D_MT_parametric_primitives'
    bl_label = 'Parametric Primitives'

    def draw(self, context):
        for shape, icon in _MENU_ITEMS:
            if shape == 'ICO_SPHERE':
                self.layout.separator()
            drag = shape in _DRAG_SHAPES
            row = self.layout.row()
            row.operator_context = 'INVOKE_REGION_WIN' if drag else 'EXEC_REGION_WIN'
            operator = placement.PARAMETRICPRIMITIVES_OT_draw if drag else primitives.PARAMETRICPRIMITIVES_OT_add
            label = primitives.PRIMITIVES[shape][0]
            row.operator(operator.bl_idname, text=f'Add Parametric {label}', icon=icon).shape = shape


def draw_add_menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.separator()
        self.layout.menu(VIEW3D_MT_parametric_primitives.bl_idname, icon='MOD_NODES')


def draw_object_menu(self, context):
    operator = primitives.PARAMETRICPRIMITIVES_OT_upgrade
    if operator.poll(context):
        self.layout.operator(operator.bl_idname, icon='MOD_NODES')


def register():
    global _resources
    if _resources is not None:
        return
    with ExitStack() as resources:
        for cls in (preferences.PARAMETRICPRIMITIVES_Preferences, *primitives.CLASSES,
                    placement.PARAMETRICPRIMITIVES_OT_draw, VIEW3D_MT_parametric_primitives):
            bpy.utils.register_class(cls)
            resources.callback(bpy.utils.unregister_class, cls)
        bpy.types.VIEW3D_MT_add.append(draw_add_menu)
        resources.callback(bpy.types.VIEW3D_MT_add.remove, draw_add_menu)
        bpy.types.VIEW3D_MT_object.append(draw_object_menu)
        resources.callback(bpy.types.VIEW3D_MT_object.remove, draw_object_menu)
        for handlers in (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre):
            handlers.append(placement.close_placements)
            resources.callback(handlers.remove, placement.close_placements)
        resources.callback(placement.close_placements)
        bpy.app.handlers.load_pre.append(primitives.clear_modifier_tabs)
        resources.callback(bpy.app.handlers.load_pre.remove, primitives.clear_modifier_tabs)
        resources.callback(primitives.clear_modifier_tabs)
        _resources = resources.pop_all()


def unregister():
    global _resources
    if _resources is not None:
        resources, _resources = _resources, None
        resources.close()
