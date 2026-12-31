"""Create reusable, scene-local Geometry Nodes primitive generators."""

from math import pi, tau

import bpy
from bpy.app.handlers import persistent

from .preferences import (DEFAULT_CURVE_WEIGHT, center_origin, default_color, default_curve_weight,
                          should_open_modifiers)



# Keep the generated node tree contract independent of its editable display name.
_GROUP_MARKER = "blender_toolbar_parametric_primitive"
_OBJECT_MARKER = "blender_parametric_primitive_shape"
_CURVE_WEIGHT = "parametric_curve_weight"
_modifier_tabs = {}
# Label, generator node, and editable inputs (name, initial value, minimum, maximum).
PRIMITIVES = {
    'CUBE': ('Box', 'MeshCube', (
        ('Length', 2.0, 0.001, 10000), ('Width', 2.0, 0.001, 10000),
        ('Height', 2.0, 0.001, 10000), ('Length Segments', 1, 1, 255),
        ('Width Segments', 1, 1, 255), ('Height Segments', 1, 1, 255))),
    'UV_SPHERE': ('UV Sphere', 'MeshUVSphere', (
        ('Segments', 32, 3, 256), ('Rings', 16, 2, 256), ('Radius', 1.0, 0.001, 10000))),
    'ICO_SPHERE': ('Icosphere', 'MeshIcoSphere', (
        ('Radius', 1.0, 0.001, 10000), ('Subdivisions', 2, 1, 7))),
    'CYLINDER': ('Cylinder', 'MeshCylinder', (
        ('Radius', 1.0, 0.001, 10000), ('Height', 2.0, 0.001, 10000),
        ('Cylinder Segments', 32, 3, 256), ('Height Segments', 1, 1, 128),
        ('End Cap Segments', 1, 1, 128))),
    'TUBE': ('Tube', 'MeshCylinder', (
        ('Outer Radius', 1.0, 0.002, 10000), ('Inner Radius', 0.75, 0.001, 10000),
        ('Height', 2.0, 0.001, 10000), ('Tube Segments', 32, 3, 256),
        ('Height Segments', 1, 1, 128), ('End Cap Segments', 1, 1, 128), ('Z Roll', 0.0, -tau, tau))),
    'CONE': ('Cone', 'MeshCone', (
        ('Radius', 1.0, 0.001, 10000), ('Height', 2.0, 0.001, 10000),
        ('Cone Segments', 32, 3, 256), ('Height Segments', 1, 1, 128),
        ('End Cap Segments', 1, 1, 128), ('Top Radius', 0.0, 0, 10000))),
    'PLANE': ('Plane', 'MeshGrid', (
        ('Length', 2.0, 0.001, 10000), ('Width', 2.0, 0.001, 10000),
        ('Length Segments', 1, 1, 255), ('Width Segments', 1, 1, 255))),
    'MESH_CIRCLE': ('Mesh Circle', 'MeshCircle', (
        ('Vertices', 32, 3, 256), ('Radius', 1.0, 0.001, 10000))),
    'RECTANGLE': ('Rectangle Curve', 'CurvePrimitiveQuadrilateral', (
        ('Width', 2.0, 0.001, 10000), ('Height', 1.0, 0.001, 10000))),
    'TORUS': ('Torus', None, (
        ('Major Radius', 1.0, 0.002, 10000), ('Tube Radius', 0.25, 0.001, 10000),
        ('Major Segments', 48, 3, 256), ('Tube Segments', 16, 3, 128), ('Tube Roll', 0.0, -tau, tau))),
    'CAPSULE': ('Capsule', None, (
        ('Radius', 0.5, 0.001, 10000), ('Straight Length', 1.0, 0.0, 10000),
        ('Sides', 32, 3, 256), ('Height Segments', 1, 1, 128), ('Cap Segments', 8, 2, 128))),
    'ROUNDED_RECTANGLE': ('Rounded Rectangle Curve', None, (
        ('Length', 2.0, 0.001, 10000), ('Width', 1.0, 0.001, 10000),
        ('Corner Radius', 0.2, 0.0, 10000), ('Corner Segments', 6, 1, 128))),
    'WEDGE': ('Wedge', None, (
        ('Length', 2.0, 0.001, 10000), ('Width', 2.0, 0.001, 10000),
        ('Height', 1.0, 0.001, 10000))),
    'POLYGON': ('Regular Polygon', None, (
        ('Sides', 6, 3, 256), ('Radius', 1.0, 0.001, 10000), ('Z Roll', 0.0, -tau, tau),
        ('Extrusion Depth', 0.0, 0.0, 10000), ('Height Segments', 1, 1, 128))),
    'CURVE_CIRCLE': ('Curve Circle', 'CurvePrimitiveCircle', (
        ('Resolution', 32, 3, 256), ('Radius', 1.0, 0.001, 10000))),
}
_SHAPES = tuple((key, values[0], '') for key, values in PRIMITIVES.items())


_BEVELED_SHAPES = {'CUBE', 'CYLINDER', 'CONE', 'TUBE'}
_REVISED_SHAPES = {'CAPSULE', 'POLYGON', 'WEDGE', 'TORUS'}
_ROLL_NAMES = {'Z Roll', 'Tube Roll'}
_CURVE_SHAPES = {'RECTANGLE', 'CURVE_CIRCLE', 'ROUNDED_RECTANGLE'}
WEDGE_TIP_EDGES = {
    '-X': (1, 0, 0), '+X': (-1, 0, 0), '-Y': (0, 1, 0), '+Y': (0, -1, 0),
}
_ROUND_SOCKETS = {
    'Cylinder Segments': 'Vertices', 'Cone Segments': 'Vertices', 'Tube Segments': 'Vertices',
    'Height Segments': 'Side Segments', 'End Cap Segments': 'Fill Segments',
    'Height': 'Depth', 'Top Radius': 'Radius Top',
}


def _math(group, operation, position, first, second=None):
    node = group.nodes.new('ShaderNodeMath')
    node.operation, node.location = operation, position
    for index, value in enumerate((first, second)):
        if isinstance(value, (float, int)):
            node.inputs[index].default_value = value
        elif value is not None:
            group.links.new(value, node.inputs[index])
    return node


def _geometry_switch(group, condition, off, on, position):
    switch = group.nodes.new('GeometryNodeSwitch')
    switch.input_type, switch.location = 'GEOMETRY', position
    for socket, output in (('Switch', condition), ('False', off), ('True', on)):
        group.links.new(output, switch.inputs[socket])
    return switch.outputs['Output']


def _bevel_node(group, geometry, selection, settings, position, *, vertex=False):
    node = group.nodes.new('GeometryNodeMeshBevel')
    node.location = position
    if vertex:
        node.inputs['Affect Kind'].default_value = 'Vertices'
    width, segments, profile = settings
    offsets = ('Offset',) if vertex else ('Start Left Offset', 'Start Right Offset',
                                          'End Left Offset', 'End Right Offset')
    for name in offsets:
        group.links.new(width, node.inputs[name])
    for name, output in (('Mesh', geometry), ('Selection', selection),
                         ('Segments', segments), ('Shape', profile)):
        group.links.new(output, node.inputs[name])
    return node.outputs['Mesh']


def _bevel_controls(group, source, title, prefix='Bevel'):
    panel = group.interface.new_panel(title, default_closed=True)
    enable = group.interface.new_socket(name=title, in_out='INPUT',
                                        socket_type='NodeSocketBool', parent=panel)
    enable.default_value = False
    enable.is_panel_toggle = True
    controls = (
        ('Width', 'Float', 0.02, 0.0, 100.0),
        ('Segments', 'Int', 3, 1, 32),
        ('Profile', 'Float', 0.5, 0.0, 1.0),
    )
    settings = []
    for name, kind, default, minimum, maximum in controls:
        socket = group.interface.new_socket(name=f'{prefix} {name}', in_out='INPUT',
                                            socket_type='NodeSocket' + kind, parent=panel)
        socket.min_value, socket.max_value, socket.default_value = minimum, maximum, default
        if name == 'Width':
            socket.subtype = 'DISTANCE'
        settings.append(source.outputs[socket.identifier])
    return source.outputs[enable.identifier], settings


def _end_geometry(group, height, shape):
    position = group.nodes.new('GeometryNodeInputPosition')
    xyz = group.nodes.new('ShaderNodeSeparateXYZ')
    position.location, xyz.location = (80, -450), (260, -450)
    group.links.new(position.outputs['Position'], xyz.inputs[0])
    z = xyz.outputs['Z']
    if shape in {'CYLINDER', 'TUBE'}:
        half = _math(group, 'MULTIPLY', (460, -630), height, 0.5).outputs[0]
        z = _math(group, 'ABSOLUTE', (465, -450), z).outputs[0]
        cap = _math(group, 'COMPARE', (660, -420), z, half)
        cap.inputs[2].default_value = 0.000001
        return cap.outputs[0], None
    base = _math(group, 'COMPARE', (850, -420), z, 0)
    tip = _math(group, 'COMPARE', (850, -660), z, height)
    base.inputs[2].default_value = tip.inputs[2].default_value = 0.000001
    return base.outputs[0], tip.outputs[0]


def _set_position(group, geometry, coordinates, location):
    vector = group.nodes.new('ShaderNodeCombineXYZ')
    vector.location = location
    for axis, coordinate in zip('XYZ', coordinates):
        group.links.new(coordinate, vector.inputs[axis])
    node = group.nodes.new('GeometryNodeSetPosition')
    node.location = (location[0] + 220, location[1])
    group.links.new(geometry, node.inputs['Geometry'])
    group.links.new(vector.outputs[0], node.inputs['Position'])
    return node.outputs['Geometry']


def _position_axes(group):
    position = group.nodes.new('GeometryNodeInputPosition')
    position.location = (80, -1500)
    xyz = group.nodes.new('ShaderNodeSeparateXYZ')
    xyz.location = (280, -1500)
    group.links.new(position.outputs['Position'], xyz.inputs[0])
    return tuple(xyz.outputs[axis] for axis in 'XYZ')


def _fit_between_rims(math, value, lower, upper, lower_margin, upper_margin):
    """Remap interior loops into the flat span, keeping the rim vertices fixed."""
    span = math('SUBTRACT', upper, lower)
    offset = math('SUBTRACT', value, lower)
    fraction = math('DIVIDE', offset, span)
    length = math('SUBTRACT', math('SUBTRACT', span, lower_margin), upper_margin)
    fitted = math('ADD', math('ADD', lower, lower_margin), math('MULTIPLY', fraction, length))
    interior = math('MULTIPLY', math('GREATER_THAN', offset, math('MULTIPLY', span, 0.00001)),
                    math('LESS_THAN', fraction, 0.99999))
    return math('ADD', value, math('MULTIPLY', interior, math('SUBTRACT', fitted, value)))


def _math_layout(group, x, y):
    index = 0

    def math(operation, first, second=None):
        nonlocal index
        location = (x + 190 * (index % 10), y - 160 * (index // 10))
        index += 1
        return _math(group, operation, location, first, second).outputs[0]
    return math


def _tube_inner_radius(math, dimensions):
    return math('MINIMUM', dimensions['Inner Radius'], math('SUBTRACT', dimensions['Outer Radius'], 0.001))


def _fit_bevel_segments(group, geometry, shape, dimensions, fit, enabled, controls, tip_enabled, tip_controls):
    math = _math_layout(group, 500, -1750)
    x, y, z = _position_axes(group)
    width, segments, profile = controls
    height = dimensions['Height']
    limit = height
    tip_radius = dimensions.get('Top Radius')
    if shape == 'CUBE':
        limit = math('MINIMUM', height, math('MINIMUM', dimensions['Length'], dimensions['Width']))
    elif shape == 'TUBE':
        inner = _tube_inner_radius(math, dimensions)
        outer = dimensions['Outer Radius']
        limit = math('MINIMUM', height, math('SUBTRACT', outer, inner))
    else:
        outer = dimensions['Radius']
        limit = math('MINIMUM', height, math('MULTIPLY', outer, 2))
    if shape != 'CUBE':
        sides = dimensions[{'TUBE': 'Tube Segments', 'CONE': 'Cone Segments',
                            'CYLINDER': 'Cylinder Segments'}[shape]]
        cos_half_edge = math('COSINE', math('DIVIDE', 3.141592653589793, sides))
        limit = math('MULTIPLY', limit, cos_half_edge)
    reserved = math('MINIMUM', width, math('MULTIPLY', limit, 0.45))
    # Leave clearance between newly cut bevel edges and the first surface loop.
    base_margin = math('MULTIPLY', math('MULTIPLY', reserved, enabled), 1.06)
    tip_margin = base_margin
    fitted_tip_width = None
    if tip_controls is not None:
        tip_width = tip_controls[0]
        flat_limit = math('MULTIPLY', math('MULTIPLY', tip_radius, cos_half_edge), 0.8)
        pointed_limit = math('MULTIPLY', height, 0.45)
        flat = math('GREATER_THAN', tip_radius, 0)
        limit = math('ADD', pointed_limit,
                     math('MULTIPLY', flat, math('SUBTRACT', math('MINIMUM', flat_limit, pointed_limit),
                                                  pointed_limit)))
        fitted_tip_width = math('MINIMUM', tip_width, limit)
        tip_margin = math('MULTIPLY', math('MULTIPLY', fitted_tip_width, tip_enabled), 1.06)

    if shape == 'CUBE':
        coordinates = []
        for name, coordinate in zip(('Length', 'Width', 'Height'), (x, y, z)):
            half = math('MULTIPLY', dimensions[name], 0.5)
            coordinates.append(_fit_between_rims(math, coordinate, math('MULTIPLY', half, -1),
                                                 half, base_margin, base_margin))
    else:
        if shape == 'CONE':
            bottom, top = 0, height
        else:
            bottom, top = math('MULTIPLY', height, -0.5), math('MULTIPLY', height, 0.5)
        new_z = _fit_between_rims(math, z, bottom, top, base_margin, tip_margin)
        radius = math('SQRT', math('ADD', math('MULTIPLY', x, x), math('MULTIPLY', y, y)))
        if shape == 'CONE':
            taper = math('SUBTRACT', tip_radius, outer)
            outer = math('ADD', outer, math('MULTIPLY', taper, math('DIVIDE', z, height)))
            new_outer = math('ADD', outer, math('MULTIPLY', taper,
                                                               math('DIVIDE', math('SUBTRACT', new_z, z), height)))
            margin = math('ADD', base_margin,
                          math('MULTIPLY', math('DIVIDE', z, height), math('SUBTRACT', tip_margin, base_margin)))
        else:
            new_outer = outer
            margin = base_margin
        lower_radius = inner if shape == 'TUBE' else 0
        # At coarse angular resolutions a bevel offset is measured from the
        # polygon edge, so reserve its equivalent distance along a vertex ray.
        radial_margin = math('DIVIDE', margin, cos_half_edge)
        # Avoid reversing the interior rings, even on very coarse polygons.
        radial_margin = math('MINIMUM', radial_margin,
                             math('MULTIPLY', math('SUBTRACT', outer, lower_radius), 0.49 if shape == 'TUBE' else 0.9))
        new_radius = _fit_between_rims(math, radius, lower_radius, outer,
                                       radial_margin if shape == 'TUBE' else 0, radial_margin)
        if shape == 'CONE':
            new_radius = math('MULTIPLY', new_radius, math('DIVIDE', new_outer, outer))
        ratio = math('DIVIDE', new_radius, radius)
        coordinates = (math('MULTIPLY', x, ratio), math('MULTIPLY', y, ratio), new_z)

    fitted_geometry = _set_position(group, geometry, coordinates, (2460, -1540))
    geometry = _geometry_switch(group, fit, geometry, fitted_geometry, (2900, -720))
    width = math('ADD', width, math('MULTIPLY', fit, math('SUBTRACT', reserved, width)))
    if fitted_tip_width is not None:
        tip_width, tip_segments, tip_profile = tip_controls
        tip_width = math('ADD', tip_width, math('MULTIPLY', fit,
                                                               math('SUBTRACT', fitted_tip_width, tip_width)))
        tip_controls = (tip_width, tip_segments, tip_profile)
    return geometry, (width, segments, profile), tip_controls


def _beveled_geometry(group, source, geometry, shape, dimensions):
    height = dimensions['Height']
    top_radius = dimensions.get('Top Radius')
    angle = group.nodes.new('GeometryNodeInputMeshEdgeAngle')
    angle.location = (650, -1000)
    sharp = _math(group, 'GREATER_THAN', (850, -1000), angle.outputs['Unsigned Angle'],
                  0.5 if shape == 'CUBE' else 0.0001).outputs[0]
    if shape == 'CUBE':
        selection, tip = sharp, None
    else:
        rim, tip = _end_geometry(group, height, shape)
        selection = _math(group, 'MULTIPLY', (1050, -410), rim, sharp).outputs[0]
    fit = group.interface.new_socket(name='Fit Segments Inside Bevels', in_out='INPUT',
                                     socket_type='NodeSocketBool')
    fit.default_value = True
    fit.description = 'Keep flat surface segments inside the bevels and limit bevel widths to the available space'
    title = 'Beveled Base Edge' if shape == 'CONE' else 'Beveled Edges'
    enabled, controls = _bevel_controls(group, source, title)
    tip_enabled, tip_controls = (None, None) if tip is None else _bevel_controls(
        group, source, 'Beveled Tip', 'Tip Bevel')
    geometry, controls, tip_controls = _fit_bevel_segments(
        group, geometry, shape, dimensions, source.outputs[fit.identifier],
        enabled, controls, tip_enabled, tip_controls)
    beveled = _bevel_node(group, geometry, selection, controls, (3120, 0))
    result = _geometry_switch(group, enabled, geometry, beveled, (3340, 0))
    if tip is None:
        return result
    top_is_flat = _math(group, 'GREATER_THAN', (3340, -880), top_radius, 0).outputs[0]
    edge_selection = _math(group, 'MULTIPLY', (3340, -420), tip, sharp).outputs[0]
    pointed = _bevel_node(group, result, tip, tip_controls, (3560, -540), vertex=True)
    width, segments, profile = tip_controls
    limited = _math(group, 'MINIMUM', (3340, -220), width, top_radius).outputs[0]
    flat = _bevel_node(group, result, edge_selection, (limited, segments, profile), (3560, 0))
    beveled_tip = _geometry_switch(group, top_is_flat, pointed, flat, (3780, -300))
    return _geometry_switch(group, tip_enabled, result, beveled_tip, (4000, 0))


def _origin_geometry(group, source, geometry, z_bounds=None):
    """Normalize the generated Z bounds to the requested local origin."""
    origin = group.interface.new_socket(name='Center Origin', in_out='INPUT', socket_type='NodeSocketBool')
    origin.description = 'Place the local origin at the vertical center of the bounds instead of the base'
    legacy = group.interface.new_socket(name='Legacy Base Offset', in_out='INPUT', socket_type='NodeSocketFloat')
    legacy.hide_in_modifier = True
    if z_bounds is None:
        bounds = group.nodes.new('GeometryNodeBoundBox')
        bounds.location = (4180, 0)
        group.links.new(geometry, bounds.inputs['Geometry'])
        z_bounds = []
        for index, name in enumerate(('Min', 'Max')):
            xyz = group.nodes.new('ShaderNodeSeparateXYZ')
            xyz.location = (4360, -180 * index)
            group.links.new(bounds.outputs[name], xyz.inputs[0])
            z_bounds.append(xyz.outputs['Z'])
    math = _math_layout(group, 4520, -200)
    half_height = math('MULTIPLY', math('SUBTRACT', z_bounds[1], z_bounds[0]), 0.5)
    shift = math('SUBTRACT', source.outputs[legacy.identifier],
                 math('ADD', z_bounds[0], math('MULTIPLY', half_height, source.outputs[origin.identifier])))
    vector = group.nodes.new('ShaderNodeCombineXYZ')
    vector.location = (5360, 0)
    group.links.new(shift, vector.inputs['Z'])
    transform = group.nodes.new('GeometryNodeTransform')
    transform.location = (5540, 0)
    group.links.new(geometry, transform.inputs['Geometry'])
    group.links.new(vector.outputs[0], transform.inputs['Translation'])
    return transform.outputs['Geometry']


def _wrapped_grid(group, math, sides, profile_segments):
    width = math('ADD', sides, 1)
    rows = math('ADD', profile_segments, 1)
    grid = group.nodes.new('GeometryNodeMeshGrid')
    grid.location = (-460, 240)
    group.links.new(width, grid.inputs['Vertices X'])
    group.links.new(rows, grid.inputs['Vertices Y'])
    index = group.nodes.new('GeometryNodeInputIndex').outputs['Index']
    column = math('FLOOR', math('DIVIDE', index, rows))
    row = math('MODULO', index, rows)
    angle = math('MULTIPLY', math('DIVIDE', math('MODULO', column, sides), sides), tau)
    return grid.outputs['Mesh'], row, angle


def _merge_vertices(group, geometry):
    merge = group.nodes.new('GeometryNodeMergeByDistance')
    merge.location = (180, 240)
    merge.inputs['Distance'].default_value = 0.0000001
    group.links.new(geometry, merge.inputs['Geometry'])
    return merge.outputs['Geometry']


def _revolved_surface(group, math, grid, angle, radius, z):
    coordinates = (math('MULTIPLY', radius, math('COSINE', angle)),
                   math('MULTIPLY', radius, math('SINE', angle)), z)
    return _merge_vertices(group, _set_position(group, grid, coordinates, (-240, 240)))


def _tube_geometry(group, dimensions):
    """Build a closed annulus with independent radial and vertical segments."""
    math = _math_layout(group, -1800, -620)
    sides = dimensions['Tube Segments']
    caps = dimensions['End Cap Segments']
    walls = dimensions['Height Segments']
    height = dimensions['Height']
    outer = dimensions['Outer Radius']
    inner = _tube_inner_radius(math, dimensions)
    half_profile = math('ADD', walls, caps)
    grid, row, angle = _wrapped_grid(group, math, sides, math('MULTIPLY', half_profile, 2))

    def progress(start, segments):
        return math('MINIMUM', math('MAXIMUM', math('DIVIDE', math('SUBTRACT', row, start), segments), 0), 1)

    rise, inset = progress(0, walls), progress(walls, caps)
    drop, outset = progress(half_profile, walls), progress(math('ADD', half_profile, walls), caps)
    radius = math('SUBTRACT', outer, math('MULTIPLY', math('SUBTRACT', outer, inner),
                                         math('SUBTRACT', inset, outset)))
    z = math('MULTIPLY', math('SUBTRACT', math('SUBTRACT', rise, drop), 0.5), height)
    return _revolved_surface(group, math, grid, angle, radius, z)


def _torus_minor_radius(math, dimensions):
    return math('MINIMUM', dimensions['Tube Radius'], math('SUBTRACT', dimensions['Major Radius'], 0.001))


def _torus_geometry(group, dimensions):
    math = _math_layout(group, -1800, -620)
    major = dimensions['Major Radius']
    minor = _torus_minor_radius(math, dimensions)
    segments = dimensions['Tube Segments']
    grid, row, angle = _wrapped_grid(group, math, dimensions['Major Segments'], segments)
    profile = math('MULTIPLY', math('DIVIDE', math('MODULO', row, segments), segments), tau)
    profile = math('ADD', profile, dimensions['Tube Roll'])
    radius = math('ADD', major, math('MULTIPLY', minor, math('COSINE', profile)))
    z = math('MULTIPLY', minor, math('SINE', profile))
    return _revolved_surface(group, math, grid, angle, radius, z)


def _capsule_geometry(group, dimensions):
    math = _math_layout(group, -1800, -620)
    steps = dimensions['Cap Segments']
    straight = dimensions['Straight Length']
    radius = dimensions['Radius']
    has_straight = math('GREATER_THAN', straight, 0.0000001)
    body_steps = math('MULTIPLY', has_straight, dimensions['Height Segments'])
    grid, row, angle = _wrapped_grid(group, math, dimensions['Sides'],
                                     math('ADD', math('MULTIPLY', steps, 2), body_steps))
    body_row = math('MINIMUM', body_steps, math('MAXIMUM', 0, math('SUBTRACT', row, steps)))
    profile_row = math('SUBTRACT', row, body_row)
    profile = math('MULTIPLY', math('DIVIDE', profile_row, steps), pi / 2)
    radial = math('MULTIPLY', radius, math('SINE', profile))
    # Weld exact zeros at the poles.
    radial = math('MULTIPLY', radial, math('MULTIPLY', math('GREATER_THAN', profile_row, 0),
                                                          math('LESS_THAN', profile_row, math('MULTIPLY', steps, 2))))
    body_fraction = math('DIVIDE', body_row, body_steps)
    body_z = math('MULTIPLY', math('SUBTRACT', body_fraction, 0.5), straight)
    z = math('ADD', math('MULTIPLY', radius, math('MULTIPLY', math('COSINE', profile), -1)), body_z)
    return _revolved_surface(group, math, grid, angle, radial, z)


def _rounded_rectangle_geometry(group, dimensions):
    rectangle = group.nodes.new('GeometryNodeCurvePrimitiveQuadrilateral')
    group.links.new(dimensions['Length'], rectangle.inputs['Width'])
    group.links.new(dimensions['Width'], rectangle.inputs['Height'])
    fillet = group.nodes.new('GeometryNodeFilletCurve')
    fillet.location = (220, 0)
    fillet.inputs['Mode'].default_value = 'Poly'
    fillet.inputs['Limit Radius'].default_value = True
    group.links.new(rectangle.outputs['Curve'], fillet.inputs['Curve'])
    group.links.new(dimensions['Corner Radius'], fillet.inputs['Radius'])
    group.links.new(dimensions['Corner Segments'], fillet.inputs['Count'])
    return fillet.outputs['Curve']


def _wedge_geometry(group, source, dimensions):
    cube = group.nodes.new('GeometryNodeMeshCube')
    size = group.nodes.new('ShaderNodeCombineXYZ')
    for axis, name in zip('XYZ', ('Length', 'Width', 'Height')):
        group.links.new(dimensions[name], size.inputs[axis])
    group.links.new(size.outputs[0], cube.inputs['Size'])
    x, y, z = _position_axes(group)
    math = _math_layout(group, 500, -1750)
    tip = group.interface.new_socket(name='Tip Edge', in_out='INPUT', socket_type='NodeSocketMenu')
    tip.description = 'Choose the low edge of the wedge in local X/Y'
    direction = group.nodes.new('GeometryNodeMenuSwitch')
    direction.data_type = 'VECTOR'
    direction.enum_items.clear()
    for label, axis in WEDGE_TIP_EDGES.items():
        direction.enum_items.new(label)
        direction.inputs[label].default_value = axis
    group.links.new(source.outputs[tip.identifier], direction.inputs['Menu'])
    tip.default_value = '-X'
    position = group.nodes.new('GeometryNodeInputPosition')
    dot = group.nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    group.links.new(position.outputs['Position'], dot.inputs[0])
    group.links.new(direction.outputs[0], dot.inputs[1])
    high_end = math('GREATER_THAN', dot.outputs['Value'], 0)
    base = math('MULTIPLY', dimensions['Height'], -0.5)
    new_z = math('ADD', base, math('MULTIPLY', high_end, math('SUBTRACT', z, base)))
    geometry = _merge_vertices(group, _set_position(group, cube.outputs['Mesh'], (x, y, new_z), (-240, 240)))
    enabled, (width, segments, profile) = _bevel_controls(group, source, 'Beveled Edges')
    tip_enabled, (tip_width, tip_segments, tip_profile) = _bevel_controls(
        group, source, 'Beveled Tip', 'Tip Bevel')
    axis = group.nodes.new('ShaderNodeSeparateXYZ')
    group.links.new(direction.outputs[0], axis.inputs[0])
    x_weight = math('ABSOLUTE', axis.outputs['X'])
    span = math('ADD', dimensions['Width'],
                math('MULTIPLY', x_weight, math('SUBTRACT', dimensions['Length'], dimensions['Width'])))
    low_end = math('MULTIPLY', span, -0.5)
    tolerance = math('MULTIPLY', span, 0.00001)
    tip_distance = math('ABSOLUTE', math('SUBTRACT', dot.outputs['Value'], low_end))
    at_tip = math('LESS_THAN', tip_distance, tolerance)

    # A shallow wedge has little room at its thin end. Limit the bevel by
    # the slope height as well as the two footprint dimensions.
    clearance = math('MULTIPLY', math('MINIMUM', dimensions['Width'],
                           math('MINIMUM', dimensions['Length'], dimensions['Height'])), 0.25)
    width = math('MINIMUM', width, clearance)
    tip_width = math('MINIMUM', tip_width, clearance)
    edge_angle = group.nodes.new('GeometryNodeInputMeshEdgeAngle')
    sharp = math('GREATER_THAN', edge_angle.outputs['Unsigned Angle'], 0.0001)
    other_edges = math('MULTIPLY', sharp, math('SUBTRACT', 1, at_tip))
    # Keep the thin edge independent of the rest of the wedge.
    sides = _bevel_node(group, geometry, other_edges, (width, segments, profile), (1300, 0))
    beveled = _geometry_switch(group, enabled, geometry, sides, (1720, 0))
    rounded_tip = _bevel_node(group, beveled, math('MULTIPLY', sharp, at_tip),
                              (tip_width, tip_segments, tip_profile), (1930, 0))
    return _geometry_switch(group, tip_enabled, beveled, rounded_tip, (2140, 0))


def _polygon_solid(group, source, dimensions):
    """Build connected vertical corner arcs and cap rolls with independent resolution."""
    math = _math_layout(group, 500, -1750)
    side_enabled, (side_width, side_segments, side_profile) = _bevel_controls(
        group, source, 'Beveled Sides', 'Side Bevel')
    cap_enabled, (cap_width, cap_segments, cap_profile) = _bevel_controls(
        group, source, 'Beveled Caps', 'Cap Bevel')
    sides, radius, depth = (dimensions[name] for name in ('Sides', 'Radius', 'Extrusion Depth'))
    half_angle = math('DIVIDE', pi, sides)
    sine, cosine = math('SINE', half_angle), math('COSINE', half_angle)
    half_edge = math('MULTIPLY', radius, sine)
    apothem = math('MULTIPLY', radius, cosine)
    half_depth = math('MULTIPLY', depth, 0.5)
    side_width = math('MULTIPLY', math('MINIMUM', side_width, math('MULTIPLY', half_edge, 0.85)),
                      side_enabled)
    has_sides = math('GREATER_THAN', side_width, 0)
    corner = math('MULTIPLY', side_width, math('DIVIDE', cosine, sine))

    # Preserve the side bevel, then inset the cap inside that same corner arc.
    cap_limit = math('MULTIPLY', math('MINIMUM', half_depth, apothem), 0.85)
    corner_limit = math('MULTIPLY', corner, 0.85)
    restricted = math('MINIMUM', cap_limit, corner_limit)
    cap_limit = math('ADD', cap_limit, math('MULTIPLY', has_sides, math('SUBTRACT', restricted, cap_limit)))
    cap_width = math('MULTIPLY', math('MINIMUM', cap_width, cap_limit), cap_enabled)

    side_steps = math('MULTIPLY', side_segments, has_sides)
    cap_steps = math('MULTIPLY', cap_segments, math('GREATER_THAN', cap_width, 0))
    wall_steps = dimensions['Height Segments']
    samples_per_side = math('ADD', side_steps, 1)
    columns = math('MULTIPLY', sides, samples_per_side)
    # The first and last rows collapse to cap centers. The other rows form the
    # bottom bevel, straight wall, and top bevel, with a welded circumferential seam.
    profile_steps = math('ADD', math('ADD', wall_steps, math('MULTIPLY', cap_steps, 2)), 2)
    column, row, angle, grid = _polygon_grid(group, math, columns, samples_per_side, sides, profile_steps)
    along_corner = math('DIVIDE', math('MODULO', column, samples_per_side), side_steps)
    corner_angle = math('MULTIPLY', math('SUBTRACT', math('MULTIPLY', along_corner, 2), 1), half_angle)
    arc = math('COSINE', corner_angle)
    # Blend toward a chamfer at low profiles and bow the arc out at high profiles.
    roundness = math('MULTIPLY', side_profile, 2)
    radial_component = math('ADD', cosine, math('MULTIPLY', roundness, math('SUBTRACT', arc, cosine)))
    tangent_component = math('SINE', corner_angle)

    band = math('SUBTRACT', row, 1)

    def progress(start, count):
        return math('MINIMUM', 1, math('MAXIMUM', 0, math('DIVIDE', math('SUBTRACT', band, start), count)))

    lower = math('MULTIPLY', progress(0, cap_steps), pi / 2)
    middle = progress(cap_steps, wall_steps)
    upper = math('MULTIPLY', progress(math('ADD', cap_steps, wall_steps), cap_steps), pi / 2)
    exponent = math('POWER', 2, math('SUBTRACT', 1, math('MULTIPLY', cap_profile, 2)))

    def rounded(operation, position):
        return math('POWER', math('MAXIMUM', 0, math(operation, position)), exponent)

    inset = math('MULTIPLY', cap_width, math('ADD',
        math('SUBTRACT', 1, rounded('SINE', lower)), math('SUBTRACT', 1, rounded('COSINE', upper))))
    wall_height = math('SUBTRACT', depth, math('MULTIPLY', cap_width, 2))
    z = math('ADD', math('MULTIPLY', middle, wall_height), math('MULTIPLY', cap_width,
        math('ADD', math('SUBTRACT', 1, rounded('COSINE', lower)), rounded('SINE', upper))))
    z = math('SUBTRACT', z, half_depth)
    is_bottom_center = math('LESS_THAN', row, 1)
    is_top_center = math('GREATER_THAN', row, math('SUBTRACT', profile_steps, 1))
    z = math('ADD', z, math('MULTIPLY', is_top_center, math('SUBTRACT', half_depth, z)))
    interior = math('SUBTRACT', 1, math('ADD', is_bottom_center, is_top_center))

    radius_at_corner = math('SUBTRACT', radius, math('DIVIDE', corner, cosine))
    # With no side bevel, offset each sharp polygon vertex along its angle bisector.
    inset_vertex = math('DIVIDE', math('MULTIPLY', inset, math('SUBTRACT', 1, has_sides)), cosine)
    arc_radius = math('SUBTRACT', corner, math('MULTIPLY', inset, has_sides))
    radial = math('SUBTRACT', math('ADD', radius_at_corner, math('MULTIPLY', arc_radius, radial_component)), inset_vertex)
    tangent = math('MULTIPLY', arc_radius, tangent_component)
    cos_side, sin_side = math('COSINE', angle), math('SINE', angle)
    x = math('MULTIPLY', interior, math('SUBTRACT', math('MULTIPLY', radial, cos_side),
                                                       math('MULTIPLY', tangent, sin_side)))
    y = math('MULTIPLY', interior, math('ADD', math('MULTIPLY', radial, sin_side),
                                                  math('MULTIPLY', tangent, cos_side)))
    return _merge_vertices(group, _set_position(group, grid, (x, y, z), (2460, -1540)))


def _polygon_grid(group, math, columns, samples_per_side, sides, profile_steps):
    rows = math('ADD', profile_steps, 1)
    grid = group.nodes.new('GeometryNodeMeshGrid')
    group.links.new(math('ADD', columns, 1), grid.inputs['Vertices X'])
    group.links.new(rows, grid.inputs['Vertices Y'])
    index = group.nodes.new('GeometryNodeInputIndex').outputs['Index']
    column = math('MODULO', math('FLOOR', math('DIVIDE', index, rows)), columns)
    row = math('MODULO', index, rows)
    side = math('FLOOR', math('DIVIDE', column, samples_per_side))
    angle = math('MULTIPLY', math('DIVIDE', side, sides), tau)
    return column, row, angle, grid.outputs['Mesh']


def _polygon_geometry(group, source, dimensions):
    flat = group.nodes.new('GeometryNodeMeshCircle')
    flat.fill_type = 'NGON'
    group.links.new(dimensions['Sides'], flat.inputs['Vertices'])
    group.links.new(dimensions['Radius'], flat.inputs['Radius'])
    extrude = _math(group, 'GREATER_THAN', (3770, 240), dimensions['Extrusion Depth'], 0).outputs[0]
    geometry = _geometry_switch(group, extrude, flat.outputs['Mesh'],
                                _polygon_solid(group, source, dimensions), (3950, 0))
    return geometry


def _rotate_z(group, geometry, angle):
    rotation = group.nodes.new('ShaderNodeCombineXYZ')
    rotation.location = (3970, 220)
    group.links.new(angle, rotation.inputs['Z'])
    transform = group.nodes.new('GeometryNodeTransform')
    transform.location = (4150, 220)
    group.links.new(geometry, transform.inputs['Geometry'])
    group.links.new(rotation.outputs[0], transform.inputs['Rotation'])
    return transform.outputs['Geometry']


def _group_for(shape):
    if shape in {'TUBE', 'POLYGON', 'TORUS'}:
        version = 11
    elif shape == 'WEDGE':
        version = 10
    else:
        version = 8 if shape in _REVISED_SHAPES else 7
    marker = f'{version}:{shape}'
    group = next((tree for tree in bpy.data.node_groups
                  if tree.bl_idname == 'GeometryNodeTree' and tree.get(_GROUP_MARKER) == marker), None)
    if group is not None:
        return group
    label, node_type, inputs = PRIMITIVES[shape]
    group = bpy.data.node_groups.new(f'Parametric {label}', 'GeometryNodeTree')
    try:
        group.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
        source = group.nodes.new('NodeGroupInput')
        generator = group.nodes.new('GeometryNode' + node_type) if node_type else None
        output = group.nodes.new('NodeGroupOutput')
        source.location, output.location = (-240, 0), (5760, 0)
        cube_size = None
        dimensions = {}
        if shape == 'CUBE':
            cube_size = group.nodes.new('ShaderNodeCombineXYZ')
            cube_size.location = (-35, 170)
            group.links.new(cube_size.outputs[0], generator.inputs['Size'])
        for name, default, minimum, maximum in inputs:
            socket_type = 'NodeSocketInt' if type(default) is int else 'NodeSocketFloat'
            socket = group.interface.new_socket(name=name, in_out='INPUT', socket_type=socket_type)
            socket.min_value, socket.max_value = minimum, maximum
            socket.default_value = default
            if type(default) is float:
                socket.subtype = 'ANGLE' if name in _ROLL_NAMES else 'DISTANCE'
            value = source.outputs[socket.identifier]
            dimensions[name] = value
            if generator is None:
                continue
            if shape in {'CUBE', 'PLANE'}:
                dimension, _, suffix = name.partition(' ')
                axis = {'Length': 'X', 'Width': 'Y', 'Height': 'Z'}[dimension]
                if suffix == 'Segments':
                    count = group.nodes.new('ShaderNodeMath')
                    count.operation = 'ADD'
                    count.inputs[1].default_value = 1
                    count.location = (-35, -120 - 'XYZ'.index(axis) * 160)
                    group.links.new(value, count.inputs[0])
                    group.links.new(count.outputs[0], generator.inputs[f'Vertices {axis}'])
                elif cube_size:
                    group.links.new(value, cube_size.inputs[axis])
                else:
                    group.links.new(value, generator.inputs[f'Size {axis}'])
            else:
                target = _ROUND_SOCKETS.get(name, name) if shape in {'CYLINDER', 'CONE', 'TUBE'} else name
                if shape == 'CONE' and name == 'Radius':
                    target = 'Radius Bottom'
                elif shape == 'TUBE' and name == 'Outer Radius':
                    target = 'Radius'
                if shape != 'TUBE':
                    group.links.new(value, generator.inputs[target])

        builders = {'TUBE': _tube_geometry, 'TORUS': _torus_geometry, 'CAPSULE': _capsule_geometry,
                    'ROUNDED_RECTANGLE': _rounded_rectangle_geometry}
        if shape == 'WEDGE':
            geometry = _wedge_geometry(group, source, dimensions)
        elif shape == 'POLYGON':
            geometry = _polygon_geometry(group, source, dimensions)
        elif shape in builders:
            geometry = builders[shape](group, dimensions)
        else:
            geometry = generator.outputs[0]
        uv = generator.outputs.get('UV Map') if generator is not None and shape != 'TUBE' else None
        if uv is not None:
            enabled = group.interface.new_socket(name='Generate UVs', in_out='INPUT', socket_type='NodeSocketBool')
            enabled.default_value = True
            store = group.nodes.new('GeometryNodeStoreNamedAttribute')
            store.data_type, store.domain = 'FLOAT2', 'CORNER'
            store.inputs['Name'].default_value = 'UVMap'
            switch = group.nodes.new('GeometryNodeSwitch')
            switch.input_type = 'GEOMETRY'
            store.location, switch.location = (220, -130), (440, 0)
            group.links.new(geometry, store.inputs['Geometry'])
            group.links.new(uv, store.inputs['Value'])
            group.links.new(source.outputs[enabled.identifier], switch.inputs['Switch'])
            group.links.new(geometry, switch.inputs['False'])
            group.links.new(store.outputs['Geometry'], switch.inputs['True'])
            geometry = switch.outputs['Output']
        if shape in {'UV_SPHERE', 'CYLINDER', 'CONE', 'TUBE', 'TORUS', 'CAPSULE'}:
            smooth = group.nodes.new('GeometryNodeSetShadeSmooth')
            smooth.domain = 'FACE'
            smooth.location = (650, 0)
            group.links.new(geometry, smooth.inputs['Geometry'])
            if shape in {'CYLINDER', 'CONE'}:
                group.links.new(generator.outputs['Side'], smooth.inputs['Selection'])
            elif shape == 'TUBE':
                normal = group.nodes.new('GeometryNodeInputNormal')
                normal.location = (90, 260)
                separate = group.nodes.new('ShaderNodeSeparateXYZ')
                separate.location = (290, 260)
                group.links.new(normal.outputs['Normal'], separate.inputs[0])
                vertical = _math(group, 'ABSOLUTE', (450, 260), separate.outputs['Z']).outputs[0]
                side = _math(group, 'LESS_THAN', (620, 260), vertical, 0.5).outputs[0]
                group.links.new(side, smooth.inputs['Selection'])
            geometry = smooth.outputs['Geometry']
        if shape in _BEVELED_SHAPES:
            geometry = _beveled_geometry(group, source, geometry, shape, dimensions)
        if 'Z Roll' in dimensions:
            geometry = _rotate_z(group, geometry, dimensions['Z Roll'])
        z_bounds = None
        if shape == 'TORUS':
            math = _math_layout(group, 4180, -720)
            minor = _torus_minor_radius(math, dimensions)
            z_bounds = (math('MULTIPLY', minor, -1), minor)
        group.links.new(_origin_geometry(group, source, geometry, z_bounds), output.inputs['Geometry'])
        group[_GROUP_MARKER] = marker
        return group
    except (RuntimeError, TypeError, ValueError, KeyError, AttributeError):
        bpy.data.node_groups.remove(group)
        raise


def _link_selected(context, name, data, location):
    obj = bpy.data.objects.new(name, data)
    context.collection.objects.link(obj)
    obj.location = location
    for previous in context.selected_objects:
        previous.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj


def create_primitive(context, shape, location, values=None, *, drawn=False):
    group = _group_for(shape)
    label = PRIMITIVES[shape][0]
    if shape in _CURVE_SHAPES:
        data = bpy.data.curves.new(label, 'CURVE')
        data.dimensions, data.fill_mode = '2D', 'NONE'
    else:
        data = bpy.data.meshes.new(label)
    obj = _link_selected(context, label, data, location)
    obj.color = default_color(context, curve=shape in _CURVE_SHAPES)
    obj[_OBJECT_MARKER] = shape
    if shape in _CURVE_SHAPES:
        obj[_CURVE_WEIGHT] = default_curve_weight(context)
        obj.id_properties_ui(_CURVE_WEIGHT).update(
            min=1, max=3, default=DEFAULT_CURVE_WEIGHT, description='Viewport-only curve stroke weight in pixels')
    modifier = obj.modifiers.new(f'Parametric {label}', 'NODES')
    modifier.node_group = group
    centered = center_origin(context)
    _set_values(modifier, {**(values or {}), 'Center Origin': centered})
    if drawn and centered:
        if shape == 'TORUS':
            inputs = _modifier_inputs(modifier)
            obj.location.z += min(inputs['Tube Radius'].value, inputs['Major Radius'].value - 0.001)
        else:
            context.view_layer.update()
            evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
            obj.location.z -= min(point[2] for point in evaluated.bound_box)
    obj.modifiers.active = modifier
    if should_open_modifiers(context):
        _show_modifier(context, obj, modifier)


def _modifier_inputs(modifier):
    return {item.name: getattr(modifier.properties.inputs, item.identifier)
            for item in modifier.node_group.interface.items_tree
            if item.item_type == 'SOCKET' and item.in_out == 'INPUT'}


def _set_values(modifier, values):
    for name, prop in _modifier_inputs(modifier).items():
        if name in values:
            prop.value = values[name]


def _show_modifier(context, obj, modifier):
    obj.modifiers.active = modifier
    modifier.show_expanded = True
    if bpy.app.background:
        return
    window = context.window
    if window is None:
        return
    area = next((area for area in window.screen.areas if area.type == 'PROPERTIES'
                 and area.spaces.active.pin_id in (None, obj)), None)
    if area is None:
        source = context.area or next((a for a in context.screen.areas if a.type == 'VIEW_3D'), None)
        region = next((r for r in source.regions if r.type == 'WINDOW'), None) if source else None
        if region is None:
            return
        previous = {w.as_pointer() for w in context.window_manager.windows}
        with context.temp_override(area=source, region=region):
            if not bpy.ops.screen.area_dupli.poll() or 'FINISHED' not in bpy.ops.screen.area_dupli('INVOKE_DEFAULT'):
                return
        window = next((w for w in context.window_manager.windows if w.as_pointer() not in previous), None)
        if window is None:
            return
        area = window.screen.areas[0]
        area.type = 'PROPERTIES'
    key = window.as_pointer()
    try:
        area.spaces.active.context = 'MODIFIER'
    except TypeError:
        # Properties may still be drawing the scene-only context until its
        # next redraw, particularly when this is the scene's first object.
        _modifier_tabs[key] = (area.as_pointer(), obj.as_pointer(), 5)
        if not bpy.app.timers.is_registered(_retry_modifier_tabs):
            bpy.app.timers.register(_retry_modifier_tabs, first_interval=0.05)
    else:
        _modifier_tabs.pop(key, None)
    area.tag_redraw()


def _retry_modifier_tabs():
    for key, (area_id, object_id, attempts) in tuple(_modifier_tabs.items()):
        _modifier_tabs.pop(key, None)
        window = next((w for w in bpy.context.window_manager.windows if w.as_pointer() == key), None)
        if window is None:
            continue
        obj = window.view_layer.objects.active
        if obj is None or obj.as_pointer() != object_id or not obj.select_get(view_layer=window.view_layer):
            continue
        area = next((a for a in window.screen.areas if a.as_pointer() == area_id and a.type == 'PROPERTIES'), None)
        if area is None or area.spaces.active.pin_id not in (None, obj):
            continue
        try:
            area.spaces.active.context = 'MODIFIER'
        except TypeError:
            if attempts > 1:
                _modifier_tabs[key] = (area_id, object_id, attempts - 1)
        area.tag_redraw()
    return 0.05 if _modifier_tabs else None


@persistent
def clear_modifier_tabs(_unused=None):
    if bpy.app.timers.is_registered(_retry_modifier_tabs):
        bpy.app.timers.unregister(_retry_modifier_tabs)
    _modifier_tabs.clear()


class PARAMETRICPRIMITIVES_OT_add(bpy.types.Operator):
    bl_idname = 'blender_parametric_primitives.add'
    bl_label = 'Add Parametric Primitive'
    bl_options = {'REGISTER', 'UNDO'}

    shape: bpy.props.EnumProperty(items=_SHAPES)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.collection is not None and context.collection.is_editable

    def execute(self, context):
        try:
            create_primitive(context, self.shape, context.scene.cursor.location)
        except (RuntimeError, TypeError, ValueError, KeyError, AttributeError) as error:
            self.report({'ERROR'}, f'Unable to construct primitive generator: {error}')
            return {'CANCELLED'}
        return {'FINISHED'}


def _older_primitive(obj):
    if obj is None or not obj.is_editable:
        return None, None
    for modifier in obj.modifiers:
        if modifier.type != 'NODES' or modifier.node_group is None:
            continue
        marker = modifier.node_group.get(_GROUP_MARKER, '')
        if isinstance(marker, str):
            version, _, shape = marker.partition(':')
            if (version in {'1', '2', '3'} and shape in _BEVELED_SHAPES | {'UV_SPHERE'}
                    or version in {'4', '5'} and shape in _BEVELED_SHAPES
                    or version == '6' and shape == 'TUBE'
                    or version == '7' and shape in _REVISED_SHAPES | {'TUBE'}
                    or version == '8' and shape in {'POLYGON', 'TORUS', 'WEDGE'}
                    or version == '9' and shape in {'POLYGON', 'TORUS'}
                    or version == '10' and shape in {'TUBE', 'POLYGON', 'TORUS'}):
                return modifier, shape
    return None, None


class PARAMETRICPRIMITIVES_OT_upgrade(bpy.types.Operator):
    bl_idname = 'blender_parametric_primitives.upgrade'
    bl_label = 'Upgrade Parametric Primitive'
    bl_description = 'Update the active primitive to the current node group while retaining its settings'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _older_primitive(context.active_object)[0] is not None

    def execute(self, context):
        obj = context.active_object
        modifier, shape = _older_primitive(obj)
        old_group = modifier.node_group
        version = old_group[_GROUP_MARKER].split(':', 1)[0]
        previous = {name: prop.value for name, prop in _modifier_inputs(modifier).items()}
        values = dict(previous)
        if 'Size' in values and shape == 'CUBE':
            values.update(zip(('Length', 'Width', 'Height'), values['Size']))
            for axis, label in zip('XYZ', ('Length', 'Width', 'Height')):
                if 'Vertices ' + axis in values:
                    values[label + ' Segments'] = values['Vertices ' + axis] - 1
        if shape in {'CYLINDER', 'CONE'}:
            rename = {'Depth': 'Height', 'Side Segments': 'Height Segments',
                      'Fill Segments': 'End Cap Segments', 'Vertices': 'Cylinder Segments'}
            if shape == 'CONE':
                rename.update({'Vertices': 'Cone Segments', 'Radius Bottom': 'Radius',
                               'Radius Top': 'Top Radius', 'Beveled Edges': 'Beveled Base Edge'})
            values.update({new: values[old] for old, new in rename.items() if old in values})
        if shape == 'WEDGE' and values.get('Beveled Edges'):
            values['Beveled Tip'] = True
            for suffix in ('Width', 'Segments', 'Profile'):
                values[f'Tip Bevel {suffix}'] = values[f'Bevel {suffix}']
        if shape == 'POLYGON' and 'Bevel Segments' in values:
            for prefix in ('Side Bevel', 'Cap Bevel'):
                values[f'{prefix} Segments'] = values['Bevel Segments']
                values[f'{prefix} Profile'] = values['Bevel Profile']
        if version in {'1', '2', '3'}:
            if shape == 'UV_SPHERE':
                values['Legacy Base Offset'] = -values['Radius']
            elif shape != 'CONE':
                values['Legacy Base Offset'] = -values['Height'] / 2
        try:
            modifier.node_group = _group_for(shape)
            _set_values(modifier, values)
        except (RuntimeError, TypeError, ValueError, KeyError, AttributeError) as error:
            modifier.node_group = old_group
            _set_values(modifier, previous)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        _show_modifier(context, obj, modifier)
        return {'FINISHED'}


def _can_convert(context):
    obj = context.object
    return (context.mode == 'OBJECT' and obj is not None and obj.is_editable
            and obj.type in {'MESH', 'CURVE'} and context.view_layer.objects.get(obj.name) == obj
            and any(modifier.type == 'NODES' and modifier.node_group is not None
                    and _GROUP_MARKER in modifier.node_group for modifier in obj.modifiers))


class PARAMETRICPRIMITIVES_OT_convert_mesh(bpy.types.Operator):
    bl_idname = 'blender_parametric_primitives.convert_mesh'
    bl_label = 'Convert to Editable Mesh'
    bl_description = 'Bake the displayed geometry and modifier stack into an editable mesh'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _can_convert(context)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        obj = context.object
        try:
            with context.temp_override(active_object=obj, object=obj, selected_objects=[obj],
                                       selected_editable_objects=[obj]):
                return bpy.ops.object.convert('EXEC_DEFAULT', target='MESH')
        except RuntimeError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}


def _evaluated_spline_paths(context, obj):
    evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
    geometry = evaluated.evaluated_geometry()
    curves = geometry.curves
    if curves is None or not curves.curves or geometry.mesh is not None:
        raise ValueError('The evaluated object must contain curve paths without mesh geometry')

    # The primitive generators emit poly splines (Blender Curves type 1).
    types = curves.attributes.get('curve_type')
    if types is None or any(item.value != 1 for item in types.data):
        raise ValueError('The evaluated curve must contain only poly splines')
    cyclic = curves.attributes.get('cyclic')
    positions = curves.attributes['position'].data
    paths = []
    for curve in curves.curves:
        start = curve.first_point_index
        points = [positions[index].vector.copy() for index in range(start, start + curve.points_length)]
        if len(points) < 2:
            raise ValueError('Each curve path must contain at least two points')
        paths.append((points, cyclic is not None and cyclic.data[curve.index].value))
    return paths


def _add_bezier_path(data, points, cyclic):
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(len(points) - 1)
    spline.use_cyclic_u = cyclic
    for index, point in enumerate(spline.bezier_points):
        co = points[index]
        previous = points[index - 1] if cyclic or index > 0 else 2 * co - points[1]
        following = points[(index + 1) % len(points)] if cyclic or index + 1 < len(points) else 2 * co - points[index - 1]
        point.co = co
        point.handle_left_type = point.handle_right_type = 'FREE'
        # Collinear handles preserve every segment while making both handles editable.
        point.handle_left = co.lerp(previous, 1.0 / 3.0)
        point.handle_right = co.lerp(following, 1.0 / 3.0)


class PARAMETRICPRIMITIVES_OT_convert_spline(bpy.types.Operator):
    bl_idname = 'blender_parametric_primitives.convert_spline'
    bl_label = 'Convert to Editable Spline'
    bl_description = 'Bake the evaluated curve into B?zier splines with editable handles'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _can_convert(context) and context.object.type == 'CURVE'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        obj = context.object
        data = None
        try:
            paths = _evaluated_spline_paths(context, obj)
            data = obj.data.copy()
            # The evaluated outline can sit above the local XY plane.
            data.dimensions = '3D'
            data.splines.clear()
            for points, cyclic in paths:
                _add_bezier_path(data, points, cyclic)
            obj.data = data
        except (RuntimeError, ValueError) as error:
            if data is not None:
                bpy.data.curves.remove(data)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}

        obj.modifiers.clear()
        if _OBJECT_MARKER in obj:
            del obj[_OBJECT_MARKER]
        return {'FINISHED'}


def draw_primitive_controls(self, context):
    if _can_convert(context):
        for modifier in context.object.modifiers:
            tree = modifier.node_group if modifier.type == 'NODES' else None
            if tree is None or _GROUP_MARKER not in tree:
                continue
            for item in tree.interface.items_tree:
                if (item.item_type == 'SOCKET' and item.in_out == 'INPUT'
                        and item.name in _ROLL_NAMES):
                    prop = getattr(modifier.properties.inputs, item.identifier)
                    self.layout.prop(prop, 'value', text=f'{item.name} (Quick Adjust)', slider=True)
        self.layout.separator()
        if context.object.type == 'CURVE' and context.object.get(_OBJECT_MARKER) in _CURVE_SHAPES:
            self.layout.label(text='Viewport Display')
            self.layout.prop(context.object, f'["{_CURVE_WEIGHT}"]', text='Curve Weight', slider=True)
            self.layout.prop(context.object, 'parametric_curve_use_custom_color')
            if context.object.parametric_curve_use_custom_color:
                self.layout.prop(context.object, 'parametric_curve_custom_color')
        row = self.layout.row()
        row.operator_context = 'INVOKE_DEFAULT'
        row.operator(PARAMETRICPRIMITIVES_OT_convert_mesh.bl_idname, icon='OUTLINER_OB_MESH')
        if context.object.type == 'CURVE':
            row = self.layout.row()
            row.operator_context = 'INVOKE_DEFAULT'
            row.operator(PARAMETRICPRIMITIVES_OT_convert_spline.bl_idname, icon='CURVE_BEZCURVE')


CLASSES = (PARAMETRICPRIMITIVES_OT_add, PARAMETRICPRIMITIVES_OT_upgrade,
           PARAMETRICPRIMITIVES_OT_convert_mesh, PARAMETRICPRIMITIVES_OT_convert_spline)
