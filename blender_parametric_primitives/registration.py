"""Register standalone menu entries, operators and gesture cleanup."""

from contextlib import ExitStack

import bpy

from . import curve_display, placement, preferences, primitives


_MENU_ITEMS = (
    ('CUBE', 'MESH_CUBE'), ('UV_SPHERE', 'MESH_UVSPHERE'), ('PLANE', 'MESH_PLANE'),
    ('CYLINDER', 'MESH_CYLINDER'), ('CONE', 'MESH_CONE'), ('TUBE', 'MESH_CYLINDER'), ('ICO_SPHERE', 'MESH_ICOSPHERE'),
    ('TORUS', 'MESH_TORUS'), ('CAPSULE', 'MESH_UVSPHERE'), ('WEDGE', 'MESH_CUBE'),
    ('ROUNDED_RECTANGLE', 'CURVE_DATA'), ('POLYGON', 'MESH_CIRCLE'),
    ('MESH_CIRCLE', 'MESH_CIRCLE'), ('RECTANGLE', 'CURVE_DATA'), ('CURVE_CIRCLE', 'CURVE_BEZCIRCLE'),
)
_DRAG_SHAPES = set(primitives.PRIMITIVES) - {'MESH_CIRCLE'}
_resources = None


def _draw_shape_menu(layout, *, curves):
    commands = (
        ('Draw', 'INVOKE_REGION_WIN', placement.PARAMETRICPRIMITIVES_OT_draw),
        ('Add', 'EXEC_REGION_WIN', primitives.PARAMETRICPRIMITIVES_OT_add),
    )
    for verb, operator_context, operator in commands:
        if verb == 'Add':
            layout.separator()
        section = layout.column(align=True)
        section.operator_context = operator_context
        section.label(text=verb)
        for shape, icon in _MENU_ITEMS:
            if (shape in primitives._CURVE_SHAPES) != curves:
                continue
            if verb == 'Draw' and shape not in _DRAG_SHAPES:
                continue
            label = primitives.PRIMITIVES[shape][0]
            section.operator(operator.bl_idname, text=f'{verb} Parametric {label}', icon=icon).shape = shape


class VIEW3D_MT_parametric_primitives(bpy.types.Menu):
    bl_idname = 'VIEW3D_MT_parametric_primitives'
    bl_label = 'Parametric Primitives'

    def draw(self, context):
        _draw_shape_menu(self.layout, curves=False)


class VIEW3D_MT_parametric_curves(bpy.types.Menu):
    bl_idname = 'VIEW3D_MT_parametric_curves'
    bl_label = 'Parametric Curves'

    def draw(self, context):
        _draw_shape_menu(self.layout, curves=True)


def draw_mesh_menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.separator()
        self.layout.menu(VIEW3D_MT_parametric_primitives.bl_idname, icon='GEOMETRY_NODES')


def draw_curve_menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.separator()
        self.layout.menu(VIEW3D_MT_parametric_curves.bl_idname, icon='CURVE_DATA')


def draw_add_menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.separator()
        self.layout.menu(VIEW3D_MT_parametric_primitives.bl_idname, icon='GEOMETRY_NODES')
        self.layout.menu(VIEW3D_MT_parametric_curves.bl_idname, icon='CURVE_DATA')


def draw_object_menu(self, context):
    operator = primitives.PARAMETRICPRIMITIVES_OT_upgrade
    if operator.poll(context):
        self.layout.operator(operator.bl_idname, icon='GEOMETRY_NODES')


def register():
    global _resources
    if _resources is not None:
        return
    with ExitStack() as resources:
        for cls in (preferences.PARAMETRICPRIMITIVES_Preferences, *primitives.CLASSES,
                    placement.PARAMETRICPRIMITIVES_OT_draw, VIEW3D_MT_parametric_primitives,
                    VIEW3D_MT_parametric_curves):
            bpy.utils.register_class(cls)
            resources.callback(bpy.utils.unregister_class, cls)
        preferences.migrate_default_colors(bpy.context)
        bpy.types.Object.parametric_curve_use_custom_color = bpy.props.BoolProperty(
            name='Use Custom Color',
            description='Override the viewport stroke color for this curve',
            default=False,
            update=curve_display.refresh_curve_strokes,
        )
        resources.callback(delattr, bpy.types.Object, 'parametric_curve_use_custom_color')
        bpy.types.Object.parametric_curve_custom_color = bpy.props.FloatVectorProperty(
            name='Custom Color',
            description='Viewport stroke color for this curve',
            subtype='COLOR', size=4, min=0.0, max=1.0,
            default=preferences.DEFAULT_CURVE_COLOR,
            update=curve_display.refresh_curve_strokes,
        )
        resources.callback(delattr, bpy.types.Object, 'parametric_curve_custom_color')
        curve_display.register()
        resources.callback(curve_display.unregister)
        bpy.types.VIEW3D_MT_add.append(draw_add_menu)
        resources.callback(bpy.types.VIEW3D_MT_add.remove, draw_add_menu)
        bpy.types.VIEW3D_MT_mesh_add.append(draw_mesh_menu)
        resources.callback(bpy.types.VIEW3D_MT_mesh_add.remove, draw_mesh_menu)
        bpy.types.VIEW3D_MT_curve_add.append(draw_curve_menu)
        resources.callback(bpy.types.VIEW3D_MT_curve_add.remove, draw_curve_menu)
        bpy.types.VIEW3D_MT_object.append(draw_object_menu)
        resources.callback(bpy.types.VIEW3D_MT_object.remove, draw_object_menu)
        bpy.types.DATA_PT_modifiers.append(primitives.draw_primitive_controls)
        resources.callback(bpy.types.DATA_PT_modifiers.remove, primitives.draw_primitive_controls)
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
