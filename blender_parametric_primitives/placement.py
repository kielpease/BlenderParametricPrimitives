"""Draw a primitive footprint and height in the active 3D Viewport."""

from math import cos, sin, tau

import bpy
import gpu
from bpy.app.handlers import persistent
from bpy_extras.view3d_utils import (
    location_3d_to_region_2d, region_2d_to_location_3d,
    region_2d_to_origin_3d, region_2d_to_vector_3d,
)
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.geometry import intersect_line_line, intersect_line_plane

from .primitives import create_primitive


_placements = set()
_CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
_WORLD_Z = Vector((0, 0, 1))


@persistent
def close_placements(_unused=None):
    for placement in tuple(_placements):
        placement.finish()



class PARAMETRICPRIMITIVES_OT_draw(bpy.types.Operator):
    """Drag opposite corners along world X/Y at the 3D cursor height."""

    bl_idname = 'blender_parametric_primitives.draw'
    bl_label = 'Draw Parametric Primitive'
    bl_options = {'UNDO', 'INTERNAL'}

    shape: bpy.props.EnumProperty(items=(
        ('PLANE', 'Plane', ''),
        ('CUBE', 'Box', ''), ('UV_SPHERE', 'UV Sphere', ''),
        ('CYLINDER', 'Cylinder', ''), ('CONE', 'Cone', ''), ('TUBE', 'Tube', ''),
    ))

    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and context.area is not None
                and context.area.type == 'VIEW_3D' and context.region_data is not None
                and context.collection is not None and context.collection.is_editable)

    def invoke(self, context, event):
        for placement in tuple(_placements):
            if placement.window == context.window:
                placement.finish()
        self.window = context.window
        self.area = context.area
        self.region = context.region
        self.scene = context.scene
        self.start = None
        self.end = None
        self.height_origin = None
        self.height = 0.0
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_preview, (), 'WINDOW', 'POST_VIEW')
        _placements.add(self)
        context.window_manager.modal_handler_add(self)
        self.window.cursor_modal_set('CROSSHAIR')
        return {'RUNNING_MODAL'}

    def finish(self):
        if self.handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
            self.handle = None
            _placements.discard(self)
            try:
                self.window.cursor_modal_restore()
            except ReferenceError:
                pass
        try:
            if self.area in tuple(self.window.screen.areas):
                self.area.tag_redraw()
        except ReferenceError:
            pass

    def cancel(self, context):
        self.finish()

    def modal(self, context, event):
        if (self.handle is None or context.window != self.window or context.scene != self.scene
                or self.area not in tuple(self.window.screen.areas) or self.area.type != 'VIEW_3D'
                or not self.poll(context)):
            self.finish()
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self.finish()
            return {'CANCELLED'}
        if self.height_origin is not None:
            if event.type == 'MOUSEMOVE' or (event.type == 'LEFTMOUSE' and event.value == 'PRESS'):
                self.height = self.height_at_mouse(context.region_data, event)
                self.area.tag_redraw()
                if event.type == 'LEFTMOUSE':
                    return self.commit(context)
            return {'RUNNING_MODAL'}
        if event.type == 'MOUSEMOVE' and self.start is not None:
            self.update_corner(context.region_data, event)
            return {'RUNNING_MODAL'}
        if event.type != 'LEFTMOUSE':
            return {'PASS_THROUGH'} if self.start is None else {'RUNNING_MODAL'}
        if event.value == 'PRESS' and self.start is None:
            x, y = self.mouse(event)
            if not (0 <= x < self.region.width and 0 <= y < self.region.height):
                return {'PASS_THROUGH'}
            self.start = self.grid_point(context.region_data, event, self.scene.cursor.location)
            if self.start is None:
                self.report({'WARNING'}, 'Use Top view or tilt the viewport so you can see the X/Y grid')
                return {'RUNNING_MODAL'}
            self.end = self.start.copy()
            return {'RUNNING_MODAL'}
        if event.value == 'RELEASE' and self.start is not None:
            valid = self.update_corner(context.region_data, event)
            _, width, length = self.dimensions()
            radial = self.shape in {'UV_SPHERE', 'CYLINDER', 'CONE', 'TUBE'}
            size = max(width, length) if radial else min(width, length)
            if not valid or size < 1e-5:
                self.finish()
                return {'CANCELLED'}
            if self.shape in {'CUBE', 'CYLINDER', 'CONE', 'TUBE'}:
                self.begin_height(context.region_data, event)
                return {'RUNNING_MODAL'}
            return self.commit(context)
        return {'RUNNING_MODAL'}

    def begin_height(self, region_data, event):
        self.height_origin = Vector(self.mouse(event))
        self.height = 0.0
        self.height_base = location_3d_to_region_2d(self.region, region_data, self.end)
        top = location_3d_to_region_2d(self.region, region_data, self.end + _WORLD_Z)
        axis = top - self.height_base if top is not None and self.height_base is not None else Vector((0, 0))
        if axis.length < 1:
            # In top view Z projects to a point. Use one screen pixel of
            # vertical travel per pixel-sized world unit at the footprint.
            point = region_2d_to_location_3d(self.region, region_data, self.height_origin, self.end)
            offset = region_2d_to_location_3d(
                self.region, region_data, self.height_origin + Vector((0, 32)), self.end)
            axis = Vector((0, 32 / max((offset - point).length, 1e-5)))
            self.height_base = None
        self.height_scale, self.height_axis = axis.length, axis.normalized()
        self.area.tag_redraw()

    def height_at_mouse(self, region_data, event):
        change = Vector(self.mouse(event)) - self.height_origin
        pixels = change.dot(self.height_axis)
        height = pixels / self.height_scale
        if self.height_base is not None and pixels > 0:
            # Project the pointer onto the screen line of the Z axis and
            # recover real height from the view ray, including perspective.
            screen_point = self.height_base + self.height_axis * pixels
            origin = region_2d_to_origin_3d(self.region, region_data, screen_point)
            direction = region_2d_to_vector_3d(self.region, region_data, screen_point)
            pair = intersect_line_line(self.end, self.end + _WORLD_Z, origin, origin + direction)
            if pair is not None and (pair[1] - origin).dot(direction) >= 0:
                height = pair[0].z - self.end.z
        return max(0.0, min(height, 10000.0))

    def commit(self, context):
        self.finish()
        center, length, width = self.dimensions()
        radius = max(length, width) / 2
        height = max(0.001, self.height)
        values = {
            'PLANE': {'Length': length, 'Width': width},
            'CUBE': {'Length': length, 'Width': width, 'Height': height},
            'UV_SPHERE': {'Radius': radius},
            'CYLINDER': {'Radius': radius, 'Height': height},
            'CONE': {'Radius': radius, 'Height': height},
            'TUBE': {'Outer Radius': max(0.002, radius), 'Inner Radius': max(0.001, radius * 0.75),
                     'Height': height},
        }[self.shape]
        try:
            create_primitive(context, self.shape, center, values)
        except (RuntimeError, TypeError, ValueError, KeyError, AttributeError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}

    def mouse(self, event):
        return (event.mouse_x - self.region.x, event.mouse_y - self.region.y)

    def grid_point(self, region_data, event, plane_point):
        mouse = self.mouse(event)
        direction = region_2d_to_vector_3d(self.region, region_data, mouse)
        if abs(direction.z) < 1e-5:
            return None
        origin = region_2d_to_origin_3d(self.region, region_data, mouse)
        point = intersect_line_plane(origin, origin + direction, plane_point, _WORLD_Z)
        if point is None or (point - origin).dot(direction) < 0:
            return None
        point.z = plane_point.z
        return point

    def update_corner(self, region_data, event):
        point = self.grid_point(region_data, event, self.start)
        if point is None:
            return False
        delta = point - self.start
        if event.shift:
            size = max(abs(delta.x), abs(delta.y))
            delta.x = size if delta.x >= 0 else -size
            delta.y = size if delta.y >= 0 else -size
        self.end = self.start + delta
        self.area.tag_redraw()
        return True

    def dimensions(self):
        delta = self.end - self.start
        return (self.start + self.end) / 2, abs(delta.x), abs(delta.y)

    def draw_preview(self):
        context = bpy.context
        if context.window != self.window or context.area != self.area or self.start is None:
            return
        center, width, height = self.dimensions()
        if self.shape in {'UV_SPHERE', 'CYLINDER', 'CONE', 'TUBE'}:
            radius = max(width, height) / 2
            corners = [(cos(i * tau / 32) * radius, sin(i * tau / 32) * radius) for i in range(32)]
        else:
            corners = [(x * width / 2, y * height / 2) for x, y in _CORNERS]
        base = [center + Vector((x, y, 0)) for x, y in corners]
        lines = [point for index, point in enumerate(base) for point in (point, base[(index + 1) % len(base)])]
        if self.height_origin is not None:
            top = [point + self.height * _WORLD_Z for point in base]
            if self.shape == 'CONE':
                tip = center + self.height * _WORLD_Z
                lines.extend(point for point_at_base in base[::8] for point in (point_at_base, tip))
            else:
                lines.extend(point for index, point in enumerate(top)
                             for point in (point, top[(index + 1) % len(top)]))
                lines.extend(point for index in range(0, len(base), max(1, len(base) // 4))
                             for point in (base[index], top[index]))
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind()
        shader.uniform_float('color', (0.42, 1.0, 0.74, 1.0))
        batch_for_shader(shader, 'LINES', {'pos': lines}).draw(shader)
