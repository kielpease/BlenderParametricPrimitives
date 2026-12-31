"""Draw screen-space viewport strokes for generated parametric curves."""

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from .preferences import DEFAULT_CURVE_WEIGHT
from .primitives import _CURVE_SHAPES, _CURVE_WEIGHT, _OBJECT_MARKER

_handle = None
_shader = None


def refresh_curve_strokes(_obj, context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


def _draw_curve_strokes():
    context = bpy.context
    area = context.area
    if area is None or area.type != 'VIEW_3D':
        return
    space = area.spaces.active
    if space.shading.type not in {'SOLID', 'WIREFRAME'}:
        return
    visible = [obj for obj in context.visible_objects
               if obj.type == 'CURVE' and obj.get(_OBJECT_MARKER) in _CURVE_SHAPES]
    if not visible:
        return

    global _shader
    if _shader is None:
        _shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    viewport = gpu.state.viewport_get()
    size = (viewport[2], viewport[3])
    depsgraph = context.evaluated_depsgraph_get()
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.depth_mask_set(False)
    gpu.state.blend_set('ALPHA')
    try:
        for obj in visible:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = None
            try:
                mesh = evaluated.to_mesh()
                if mesh is None or not mesh.edges:
                    continue
                positions = []
                for edge in mesh.edges:
                    positions.append(evaluated.matrix_world @ mesh.vertices[edge.vertices[0]].co)
                    positions.append(evaluated.matrix_world @ mesh.vertices[edge.vertices[1]].co)
                weight = int(obj.get(_CURVE_WEIGHT, DEFAULT_CURVE_WEIGHT))
                color = obj.parametric_curve_custom_color if obj.parametric_curve_use_custom_color else obj.color
                batch = batch_for_shader(_shader, 'LINES', {'pos': positions})
                _shader.uniform_float('viewportSize', size)
                _shader.uniform_float('lineWidth', min(3, max(1, weight)))
                _shader.uniform_float('color', tuple(color))
                batch.draw(_shader)
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                continue
            finally:
                if mesh is not None:
                    evaluated.to_mesh_clear()
    finally:
        gpu.state.blend_set('NONE')
        gpu.state.depth_mask_set(True)
        gpu.state.depth_test_set('NONE')


def register():
    global _handle
    if _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_curve_strokes, (), 'WINDOW', 'POST_VIEW')


def unregister():
    global _handle, _shader
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _shader = None
