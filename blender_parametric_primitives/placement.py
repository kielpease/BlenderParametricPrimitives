"""Draw a primitive footprint and height in the active 3D Viewport."""

from math import ceil, cos, floor, log10, pi, sin, sqrt, tau

import blf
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

from .primitives import WEDGE_TIP_EDGES, create_primitive


_placements = set()
_CORNERS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
_RADIAL = {'UV_SPHERE', 'ICO_SPHERE', 'CURVE_CIRCLE', 'CYLINDER', 'CONE', 'TUBE',
           'TORUS', 'CAPSULE', 'POLYGON'}
_HEIGHT = {'CUBE', 'CYLINDER', 'CONE', 'TUBE', 'CAPSULE', 'WEDGE', 'POLYGON'}
_SECOND_RADIUS = {'CONE': 'Top Radius', 'TUBE': 'Inner Radius', 'TORUS': 'Tube Radius'}
_SHIFT_KEYS = {'LEFT_SHIFT', 'RIGHT_SHIFT'}
_MODIFIER_KEYS = _SHIFT_KEYS | {'LEFT_CTRL', 'RIGHT_CTRL'}
_MIN_HEIGHT = 0.001
_FIXED_LENGTH_UNITS = {
    'KILOMETERS': 'km', 'METERS': 'm', 'CENTIMETERS': 'cm', 'MILLIMETERS': 'mm',
    'MICROMETERS': 'um', 'MILES': 'mi', 'FEET': 'ft', 'INCHES': 'in', 'THOU': 'thou',
}
_WORLD_Z = Vector((0, 0, 1))


@persistent
def close_placements(_unused=None):
    for placement in tuple(_placements):
        placement.finish()



def footprint(start, end, *, centered, symmetric):
    """Return the footprint center, X length and Y width in Blender units."""
    delta = end - start
    length, width = abs(delta.x), abs(delta.y)
    if symmetric:
        size = max(length, width)
        delta.x = -size if delta.x < 0 else size
        delta.y = -size if delta.y < 0 else size
        length = width = size
    if centered:
        return start.copy(), 2 * length, 2 * width
    return start + delta / 2, length, width


def format_dimension(value, units):
    """Format a viewport distance using the scene's length units."""
    if units.system == 'NONE':
        return f'{value:.5g}'
    unit = _FIXED_LENGTH_UNITS.get(units.length_unit)
    if unit and not units.use_separate:
        meters_per_unit = bpy.utils.units.to_value(units.system, 'LENGTH', f'1 {unit}')
        return f'{value * units.scale_length / meters_per_unit:.5g} {unit}'
    return bpy.utils.units.to_string(
        units.system, 'LENGTH', value * units.scale_length, precision=4,
        split_unit=units.use_separate, compatible=False)


class PARAMETRICPRIMITIVES_OT_draw(bpy.types.Operator):
    """Drag opposite corners along world X/Y at the 3D cursor height."""

    bl_idname = 'blender_parametric_primitives.draw'
    bl_label = 'Draw Parametric Primitive'
    bl_options = {'UNDO', 'INTERNAL'}

    shape: bpy.props.EnumProperty(items=(
        ('PLANE', 'Plane', ''), ('RECTANGLE', 'Rectangle Curve', ''),
        ('CUBE', 'Box', ''), ('UV_SPHERE', 'UV Sphere', ''),
        ('ICO_SPHERE', 'Icosphere', ''), ('CURVE_CIRCLE', 'Curve Circle', ''),
        ('CYLINDER', 'Cylinder', ''), ('CONE', 'Cone', ''), ('TUBE', 'Tube', ''),
        ('TORUS', 'Torus', ''), ('CAPSULE', 'Capsule', ''), ('WEDGE', 'Wedge', ''),
        ('ROUNDED_RECTANGLE', 'Rounded Rectangle Curve', ''), ('POLYGON', 'Regular Polygon', ''),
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
        self.radius_origin = None
        self.secondary_radius = 0.0
        self.wedge_tip_index = 0
        self.height = 0.0
        self.centered = self.symmetric = False
        self.pointer = self.mouse(event)
        self.handle = bpy.types.SpaceView3D.draw_handler_add(self.draw_preview, (), 'WINDOW', 'POST_VIEW')
        self.dimensions_handle = bpy.types.SpaceView3D.draw_handler_add(
            self.draw_dimensions, (), 'WINDOW', 'POST_PIXEL')
        _placements.add(self)
        context.window_manager.modal_handler_add(self)
        self.window.cursor_modal_set('CROSSHAIR')
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def finish(self):
        if self.handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle, 'WINDOW')
            bpy.types.SpaceView3D.draw_handler_remove(self.dimensions_handle, 'WINDOW')
            self.handle = None
            self.dimensions_handle = None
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
        if self.start is None and event.type == 'MOUSEMOVE':
            self.pointer = self.mouse(event)
            self.area.tag_redraw()
        if event.alt and (self.start is None or event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE', 'MOUSEMOVE'}):
            return {'PASS_THROUGH'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            self.finish()
            return {'CANCELLED'}
        if self.radius_origin is not None:
            if event.type == 'MOUSEMOVE' or (event.type == 'LEFTMOUSE' and event.value == 'PRESS'):
                self.pointer = self.mouse(event)
                minimum, maximum = self.secondary_radius_limits()
                radius = self.initial_radius + (self.pointer[0] - self.radius_origin) * self.radius_per_pixel
                self.secondary_radius = max(minimum, min(maximum, radius))
                self.area.tag_redraw()
                if event.type == 'LEFTMOUSE':
                    return self.commit(context)
            return {'RUNNING_MODAL'}
        if self.height_origin is not None:
            if self.shape == 'WEDGE' and event.type == 'R' and event.value == 'PRESS':
                self.wedge_tip_index = (self.wedge_tip_index + 1) % len(WEDGE_TIP_EDGES)
                self.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type in _SHIFT_KEYS and event.value == 'RELEASE':
                self.height_shift_armed = True
            if not event.shift and event.type not in _SHIFT_KEYS:
                self.height_shift_armed = True
            if (event.type == 'MOUSEMOVE' or event.type in _SHIFT_KEYS
                    or (event.type == 'LEFTMOUSE' and event.value == 'PRESS')):
                self.pointer = self.mouse(event)
                snapping = (self.height_shift_armed and
                            (event.value == 'PRESS' if event.type in _SHIFT_KEYS else event.shift))
                if snapping:
                    _, length, width = self.dimensions()
                    self.height = max(length, width)
                else:
                    self.height = self.height_at_mouse(context.region_data, event)
                self.area.tag_redraw()
                if event.type == 'LEFTMOUSE':
                    if self.shape in _SECOND_RADIUS:
                        self.begin_radius(context.region_data)
                    else:
                        return self.commit(context)
            return {'RUNNING_MODAL'}
        if (event.type == 'MOUSEMOVE' or event.type in _MODIFIER_KEYS) and self.start is not None:
            self.update_corner(context.region_data, event)
            return {'RUNNING_MODAL'}
        if event.type != 'LEFTMOUSE':
            return {'PASS_THROUGH'} if self.start is None else {'RUNNING_MODAL'}
        if event.value == 'PRESS' and self.start is None:
            x, y = self.mouse(event)
            if not (0 <= x < self.region.width and 0 <= y < self.region.height):
                return {'PASS_THROUGH'}
            self.start = self.grid_point(context.region_data, self.mouse(event), self.scene.cursor.location)
            if self.start is None:
                self.report({'WARNING'}, 'Use Top view or tilt the viewport so you can see the X/Y grid')
                return {'RUNNING_MODAL'}
            self.end = self.start.copy()
            self.centered, self.symmetric = event.ctrl, event.shift
            self.pointer = self.mouse(event)
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.value == 'RELEASE' and self.start is not None:
            valid = self.update_corner(context.region_data, event)
            _, width, length = self.dimensions()
            radial = self.shape in _RADIAL
            size = max(width, length) if radial else min(width, length)
            if not valid or size < 1e-5:
                self.finish()
                return {'CANCELLED'}
            if self.shape == 'TORUS':
                self.begin_radius(context.region_data)
                return {'RUNNING_MODAL'}
            if self.shape in _HEIGHT:
                self.begin_height(context.region_data, event)
                return {'RUNNING_MODAL'}
            return self.commit(context)
        return {'RUNNING_MODAL'}

    def begin_height(self, region_data, event):
        self.height_origin = Vector(self.mouse(event))
        self.height_shift_armed = not event.shift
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

    def base_radius(self):
        _, length, width = self.dimensions()
        minimum = {'TUBE': 0.002, 'TORUS': 0.003}.get(self.shape, 0.001)
        return max(minimum, min(10000.0, max(length, width) / 2))

    def secondary_radius_limits(self):
        outer = self.base_radius()
        if self.shape == 'TORUS':
            return 0.001, (outer - 0.001) / 2
        if self.shape == 'TUBE':
            return 0.001, outer - 0.001
        return 0.0, outer

    def begin_radius(self, region_data):
        self.radius_origin = self.pointer[0]
        center, _, _ = self.dimensions()
        top = center + max(_MIN_HEIGHT, self.height) * _WORLD_Z
        mouse = Vector(self.pointer)
        start = region_2d_to_location_3d(self.region, region_data, mouse, top)
        end = region_2d_to_location_3d(self.region, region_data, mouse + Vector((32, 0)), top)
        self.radius_per_pixel = max((end - start).length / 32, 1e-8)
        if self.shape in {'TUBE', 'TORUS'}:
            minimum, maximum = self.secondary_radius_limits()
            fraction = 0.75 if self.shape == 'TUBE' else 0.2
            self.secondary_radius = max(minimum, min(maximum, self.base_radius() * fraction))
        self.initial_radius = self.secondary_radius

    def commit(self, context):
        self.finish()
        center, length, width = self.dimensions()
        radius = self.base_radius()
        height = max(_MIN_HEIGHT, self.height)
        values = {
            'PLANE': {'Length': length, 'Width': width},
            'RECTANGLE': {'Width': length, 'Height': width},
            'ROUNDED_RECTANGLE': {'Length': length, 'Width': width, 'Corner Radius': min(length, width) * 0.15},
            'TORUS': {'Major Radius': radius - self.secondary_radius, 'Tube Radius': self.secondary_radius},
            'CAPSULE': {'Radius': radius, 'Straight Length': self.height},
            'WEDGE': {'Length': length, 'Width': width, 'Height': height, 'Tip Edge': self.wedge_tip()},
            'POLYGON': {'Radius': radius, 'Extrusion Depth': self.height},
            'CUBE': {'Length': length, 'Width': width, 'Height': height},
            'UV_SPHERE': {'Radius': radius},
            'ICO_SPHERE': {'Radius': radius},
            'CURVE_CIRCLE': {'Radius': radius},
            'CYLINDER': {'Radius': radius, 'Height': height},
            'CONE': {'Radius': radius, 'Height': height, 'Top Radius': self.secondary_radius},
            'TUBE': {'Outer Radius': radius, 'Inner Radius': self.secondary_radius,
                     'Height': height},
        }[self.shape]
        try:
            create_primitive(context, self.shape, center, values, drawn=True)
        except (RuntimeError, TypeError, ValueError, KeyError, AttributeError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}

    def mouse(self, event):
        return (event.mouse_x - self.region.x, event.mouse_y - self.region.y)

    def grid_point(self, region_data, mouse, plane_point):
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
        point = self.grid_point(region_data, self.mouse(event), self.start)
        if point is None:
            return False
        self.end = point
        self.centered, self.symmetric = event.ctrl, event.shift
        self.pointer = self.mouse(event)
        self.area.tag_redraw()
        return True

    def dimensions(self):
        return footprint(self.start, self.end, centered=self.centered, symmetric=self.symmetric)

    def wedge_tip(self):
        return tuple(WEDGE_TIP_EDGES)[self.wedge_tip_index]

    def draw_dimensions(self):
        context = bpy.context
        if (context.window != self.window or context.area != self.area
                or context.region != self.region or self.start is None):
            return
        _, length, width = self.dimensions()
        if self.shape in _RADIAL:
            label = 'Outer Radius' if self.shape in {'TUBE', 'TORUS'} else 'Radius'
            values = [(label, self.base_radius())]
        else:
            values = [('Length', length), ('Width', width)]
        if self.height_origin is not None:
            label = {'CAPSULE': 'Straight Length', 'POLYGON': 'Extrusion Depth'}.get(self.shape, 'Height')
            value = self.height if self.shape in {'CAPSULE', 'POLYGON'} else max(_MIN_HEIGHT, self.height)
            values.append((label, value))
        if self.radius_origin is not None:
            values.append((_SECOND_RADIUS[self.shape], self.secondary_radius))

        units = self.scene.unit_settings
        lines = [f'{label}: {format_dimension(value, units)}' for label, value in values]
        if self.shape == 'WEDGE' and self.height_origin is not None:
            lines.append(f'Tip Edge: {self.wedge_tip()} (R to cycle)')
        scale = context.preferences.system.ui_scale
        font = 0
        blf.size(font, 13 * scale)
        padding, line_height = 8 * scale, 19 * scale
        box_width = max(blf.dimensions(font, line)[0] for line in lines) + 2 * padding
        box_height = line_height * len(lines) + padding
        x, y = self.pointer
        left = max(0, min(x + 16 * scale, self.region.width - box_width))
        bottom = min(max(0, y + 18 * scale), max(0, self.region.height - box_height))
        right, top = left + box_width, bottom + box_height

        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind()
        shader.uniform_float('color', (0.06, 0.06, 0.06, 1.0))
        batch_for_shader(shader, 'TRI_FAN', {
            'pos': ((left, bottom), (right, bottom), (right, top), (left, top)),
        }).draw(shader)
        blf.color(font, 0.95, 0.95, 0.95, 1.0)
        for index, line in enumerate(lines, 1):
            blf.position(font, left + padding, top - index * line_height + padding / 2, 0)
            blf.draw(font, line)

    def draw_plane_guide(self, region_data):
        """Highlight the point where a drag would meet the cursor-height XY plane."""
        x, y = self.pointer
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return
        center = self.grid_point(region_data, self.pointer, self.scene.cursor.location)
        if center is None:
            return
        # Size the patch in the view, then align its lines to the world XY grid.
        reference = region_2d_to_location_3d(self.region, region_data, (x + 40, y), center)
        radius = (reference - center).length
        if radius <= 0:
            return
        target_step = radius / 7
        magnitude = 10 ** floor(log10(target_step))
        step = next((factor for factor in (1, 2, 5) if factor * magnitude >= target_step), 10) * magnitude
        points, colors = [], []
        for axis in (0, 1):
            along = 1 - axis
            first = ceil((center[axis] - radius) / step)
            last = floor((center[axis] + radius) / step)
            for index in range(first, last + 1):
                fixed = index * step
                offset = fixed - center[axis]
                half_span = sqrt(max(0, radius * radius - offset * offset))
                line_points, line_colors = [], []
                for sample in range(9):
                    travel = half_span * (sample / 4 - 1)
                    point = center.copy()
                    point[axis] = fixed
                    point[along] += travel
                    distance = sqrt(offset * offset + travel * travel) / radius
                    opacity = 0.36 * max(0, 1 - distance) ** 1.35
                    line_points.append(point)
                    line_colors.append((0.86, 0.88, 0.90, opacity))
                for sample in range(8):
                    points.extend(line_points[sample:sample + 2])
                    colors.extend(line_colors[sample:sample + 2])
        if not points:
            return
        shader = gpu.shader.from_builtin('SMOOTH_COLOR')
        previous_blend = gpu.state.blend_get()
        gpu.state.blend_set('ALPHA')
        try:
            batch_for_shader(shader, 'LINES', {'pos': points, 'color': colors}).draw(shader)
        finally:
            gpu.state.blend_set(previous_blend)

    def draw_preview(self):
        context = bpy.context
        if context.window != self.window or context.area != self.area or context.region != self.region:
            return
        if self.start is None:
            if context.region_data is not None:
                self.draw_plane_guide(context.region_data)
            return
        center, width, height = self.dimensions()
        if self.shape in _RADIAL:
            radius = self.base_radius()
            sides = 6 if self.shape == 'POLYGON' else 32
            corners = [(cos(i * tau / sides) * radius, sin(i * tau / sides) * radius) for i in range(sides)]
        elif self.shape == 'ROUNDED_RECTANGLE':
            corner_radius = min(width, height) * 0.15
            corners = [
                (x * (width / 2 - corner_radius) + cos((index + 2) * pi / 2 + step * pi / 12) * corner_radius,
                 y * (height / 2 - corner_radius) + sin((index + 2) * pi / 2 + step * pi / 12) * corner_radius)
                for index, (x, y) in enumerate(_CORNERS) for step in range(7)
            ]
        else:
            corners = [(x * width / 2, y * height / 2) for x, y in _CORNERS]
        base = [center + Vector((x, y, 0)) for x, y in corners]
        if self.shape == 'CAPSULE' and self.height_origin is not None:
            base = [point + radius * _WORLD_Z for point in base]
        lines = [point for index, point in enumerate(base) for point in (point, base[(index + 1) % len(base)])]
        if self.height_origin is not None:
            height_value = self.height if self.shape in {'CAPSULE', 'POLYGON'} else max(_MIN_HEIGHT, self.height)
            rise = height_value * _WORLD_Z
            factor = self.secondary_radius / radius if self.shape == 'CONE' else 1.0
            top = [center + (point - center) * factor + rise for point in base]
            if self.shape == 'WEDGE':
                high_end = Vector(WEDGE_TIP_EDGES[self.wedge_tip()])
                top = [point + rise if (point - center).dot(high_end) > 0 else point for point in base]
            if factor:
                lines.extend(point for index, point in enumerate(top)
                             for point in (point, top[(index + 1) % len(top)]))
            lines.extend(point for index in range(0, len(base), max(1, len(base) // 4))
                         for point in (base[index], top[index]))
            if self.shape == 'CAPSULE':
                for equator, direction in ((center + radius * _WORLD_Z, -1),
                                           (center + (radius + height_value) * _WORLD_Z, 1)):
                    for axis in (Vector((1, 0, 0)), Vector((0, 1, 0))):
                        arc = [equator + radius * (cos(step * pi / 16) * axis
                               + direction * sin(step * pi / 16) * _WORLD_Z) for step in range(17)]
                        lines.extend(point for pair in zip(arc, arc[1:]) for point in pair)
            if self.shape == 'TUBE' and self.radius_origin is not None:
                inner = [center + (point - center) * (self.secondary_radius / radius) for point in base]
                for offset in (Vector((0, 0, 0)), rise):
                    lines.extend(point for i, point_at_radius in enumerate(inner)
                                 for point in (point_at_radius + offset, inner[(i + 1) % len(inner)] + offset))
        if self.shape == 'TORUS' and self.radius_origin is not None:
            factor = (radius - 2 * self.secondary_radius) / radius
            inner = [center + (point - center) * factor for point in base]
            lines.extend(point for i, point_at_radius in enumerate(inner)
                         for point in (point_at_radius, inner[(i + 1) % len(inner)]))
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind()
        shader.uniform_float('color', (0.42, 1.0, 0.74, 1.0))
        batch_for_shader(shader, 'LINES', {'pos': lines}).draw(shader)
