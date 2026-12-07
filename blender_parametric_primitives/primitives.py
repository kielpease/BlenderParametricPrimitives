"""Create reusable, scene-local Geometry Nodes primitive generators."""

import bpy
from bpy.app.handlers import persistent

from .preferences import should_open_modifiers



# Keep the generated node tree contract independent of its editable display name.
_GROUP_MARKER = "blender_toolbar_parametric_primitive"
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
        ('Height Segments', 1, 1, 128), ('End Cap Segments', 1, 1, 128))),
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
    'CURVE_CIRCLE': ('Curve Circle', 'CurvePrimitiveCircle', (
        ('Resolution', 32, 3, 256), ('Radius', 1.0, 0.001, 10000))),
}
_SHAPES = tuple((key, values[0], '') for key, values in PRIMITIVES.items())


_BEVELED_SHAPES = {'CUBE', 'CYLINDER', 'CONE', 'TUBE'}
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
    settings = []
    for name, kind, default, minimum, maximum in (
        ('Width', 'Float', 0.02, 0.0, 100.0),
        ('Segments', 'Int', 3, 1, 32),
        ('Profile', 'Float', 0.5, 0.0, 1.0),
    ):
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


def _beveled_geometry(group, source, geometry, shape, height, top_radius):
    angle = group.nodes.new('GeometryNodeInputMeshEdgeAngle')
    angle.location = (650, -1000)
    sharp = _math(group, 'GREATER_THAN', (850, -1000), angle.outputs['Unsigned Angle'],
                  0.5 if shape == 'CUBE' else 0.0001).outputs[0]
    if shape == 'CUBE':
        selection, tip = sharp, None
    else:
        rim, tip = _end_geometry(group, height, shape)
        selection = _math(group, 'MULTIPLY', (1050, -410), rim, sharp).outputs[0]
    title = 'Beveled Base Edge' if shape == 'CONE' else 'Beveled Edges'
    enabled, controls = _bevel_controls(group, source, title)
    beveled = _bevel_node(group, geometry, selection, controls, (1240, 0))
    result = _geometry_switch(group, enabled, geometry, beveled, (1460, 0))
    if tip is None:
        return result
    tip_enabled, tip_controls = _bevel_controls(group, source, 'Beveled Tip', 'Tip Bevel')
    top_is_flat = _math(group, 'GREATER_THAN', (1460, -880), top_radius, 0).outputs[0]
    edge_selection = _math(group, 'MULTIPLY', (1460, -420), tip, sharp).outputs[0]
    pointed = _bevel_node(group, result, tip, tip_controls, (1680, -540), vertex=True)
    # A flat top cannot accept an offset larger than its radius.
    width, segments, profile = tip_controls
    limited = _math(group, 'MINIMUM', (1460, -220), width, top_radius).outputs[0]
    flat = _bevel_node(group, result, edge_selection, (limited, segments, profile), (1680, 0))
    beveled_tip = _geometry_switch(group, top_is_flat, pointed, flat, (1900, -300))
    return _geometry_switch(group, tip_enabled, result, beveled_tip, (2110, 0))


def _ground_geometry(group, source, geometry, dimension, factor):
    anchor = group.interface.new_socket(name='Legacy Base Offset', in_out='INPUT', socket_type='NodeSocketFloat')
    anchor.hide_in_modifier = True
    z = _math(group, 'MULTIPLY_ADD', (1760, 220), dimension, factor)
    group.links.new(source.outputs[anchor.identifier], z.inputs[2])
    translation = group.nodes.new('ShaderNodeCombineXYZ')
    translation.location = (2000, 220)
    group.links.new(z.outputs[0], translation.inputs['Z'])
    transform = group.nodes.new('GeometryNodeTransform')
    transform.location = (2340, 0)
    group.links.new(geometry, transform.inputs['Geometry'])
    group.links.new(translation.outputs[0], transform.inputs['Translation'])
    return transform.outputs['Geometry']


def _tube_geometry(group, outer, dimensions):
    links = group.links
    cutter = group.nodes.new('GeometryNodeMeshCylinder')
    cutter.location = (200, -300)
    outer_radius = dimensions['Outer Radius']
    wall_limit = _math(group, 'SUBTRACT', (-35, -380), outer_radius, 0.001).outputs[0]
    inner = _math(group, 'MINIMUM', (-35, -560), dimensions['Inner Radius'], wall_limit).outputs[0]
    depth = _math(group, 'MULTIPLY', (-35, -750), dimensions['Height'], 1.02).outputs[0]
    for name, output in (('Radius', inner), ('Depth', depth), ('Vertices', dimensions['Tube Segments']),
                         ('Side Segments', dimensions['Height Segments'])):
        links.new(output, cutter.inputs[name])
    difference = group.nodes.new('GeometryNodeMeshBoolean')
    difference.operation, difference.solver = 'DIFFERENCE', 'EXACT'
    difference.location = (450, 0)
    links.new(outer, difference.inputs['Mesh 1'])
    links.new(cutter.outputs['Mesh'], difference.inputs['Mesh 2'])
    return difference.outputs['Mesh']


def _group_for(shape):
    if shape in {'CONE', 'TUBE'}:
        version = 5
    else:
        version = 4 if shape in _BEVELED_SHAPES or shape == 'UV_SPHERE' else 2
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
        generator = group.nodes.new('GeometryNode' + node_type)
        output = group.nodes.new('NodeGroupOutput')
        source.location, generator.location, output.location = (-240, 0), (0, 0), (650, 0)
        cube_size = height = radius = top_radius = None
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
                socket.subtype = 'DISTANCE'
            value = source.outputs[socket.identifier]
            dimensions[name] = value
            if name == 'Height':
                height = value
            elif name == 'Radius':
                radius = value
            elif name == 'Top Radius':
                top_radius = value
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
                target = _ROUND_SOCKETS.get(name, name)
                if shape == 'CONE' and name == 'Radius':
                    target = 'Radius Bottom'
                elif shape == 'TUBE' and name == 'Outer Radius':
                    target = 'Radius'
                if shape != 'TUBE' or name != 'Inner Radius':
                    group.links.new(value, generator.inputs[target])

        geometry = generator.outputs[0]
        if shape == 'TUBE':
            geometry = _tube_geometry(group, geometry, dimensions)
        uv = generator.outputs.get('UV Map') if shape != 'TUBE' else None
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
        if shape in {'UV_SPHERE', 'CYLINDER', 'CONE', 'TUBE'}:
            smooth = group.nodes.new('GeometryNodeSetShadeSmooth')
            smooth.domain = 'FACE'
            smooth.location = (650, 0)
            output.location.x = 870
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
            geometry = _beveled_geometry(group, source, geometry, shape, height, top_radius)
            if shape != 'CONE':
                geometry = _ground_geometry(group, source, geometry, height, 0.5)
            output.location.x = 2560
        elif shape == 'UV_SPHERE':
            geometry = _ground_geometry(group, source, geometry, radius, 1.0)
            output.location.x = 2560
        group.links.new(geometry, output.inputs['Geometry'])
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


def create_primitive(context, shape, location, values=None):
    group = _group_for(shape)
    label = PRIMITIVES[shape][0]
    if shape in {'RECTANGLE', 'CURVE_CIRCLE'}:
        data = bpy.data.curves.new(label, 'CURVE')
        data.dimensions, data.fill_mode = '2D', 'NONE'
    else:
        data = bpy.data.meshes.new(label)
    obj = _link_selected(context, label, data, location)
    modifier = obj.modifiers.new(f'Parametric {label}', 'NODES')
    modifier.node_group = group
    if values:
        _set_values(modifier, values)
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
                    or version == '4' and shape == 'CONE'):
                return modifier, shape
    return None, None


class PARAMETRICPRIMITIVES_OT_upgrade(bpy.types.Operator):
    bl_idname = 'blender_parametric_primitives.upgrade'
    bl_label = 'Upgrade Parametric Primitive'
    bl_description = 'Give the active older primitive the current bevel and grounding controls'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _older_primitive(context.active_object)[0] is not None

    def execute(self, context):
        obj = context.active_object
        modifier, shape = _older_primitive(obj)
        old_group = modifier.node_group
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


CLASSES = (PARAMETRICPRIMITIVES_OT_add, PARAMETRICPRIMITIVES_OT_upgrade)
