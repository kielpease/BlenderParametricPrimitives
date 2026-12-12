"""Draw and edit non-destructive mesh and curve primitives."""

bl_info = {
    'name': 'Parametric Primitives',
    'description': 'Draw primitives and edit their dimensions and bevel in Modifiers',
    'version': (0, 1, 18),
    'blender': (5, 2, 4),
    'category': 'Add Mesh',
}


def register():
    from . import registration
    registration.register()


def unregister():
    from . import registration
    registration.unregister()
