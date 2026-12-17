"""Open semantic scene graph for entities built from arbitrary Blender objects.

This is metadata and hierarchy assistance, not a closed geometry DSL. Sources
remain free to create any Blender object, then register the meaningful pieces.
"""
import json
import re
import bpy
from assembly import parent_keep_world


class EntityGraph:
    """Register semantically named components below an optional entity root."""

    def __init__(self, name, root=None):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name debe ser texto no vacío")
        self.name = name
        self.root = root or bpy.data.objects.new(name + "_root", None)
        if self.root.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(self.root)
        self.components = {}

    def add(self, component_id, obj, role, strategy="freeform", parent_id=None):
        """Attach any Blender object; no anatomical categories are imposed."""
        if not isinstance(component_id, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,63}", component_id):
            raise ValueError("component_id debe ser estable y contener solo letras, números, _ . : -")
        if component_id in self.components:
            raise ValueError("component_id duplicado: " + component_id)
        if not isinstance(obj, bpy.types.Object) or obj.name not in bpy.context.scene.objects:
            raise ValueError("obj debe estar enlazado a la escena Blender")
        if not isinstance(role, str) or not role.strip() or not isinstance(strategy, str) or not strategy.strip():
            raise ValueError("role y strategy deben ser texto no vacío")
        parent = self.root
        if parent_id is not None:
            if parent_id not in self.components:
                raise ValueError("parent_id debe referirse a un componente registrado anteriormente")
            parent = self.components[parent_id]["object"]
        if obj != parent and obj.parent != parent:
            parent_keep_world(obj, parent)
        obj["entity_component_id"] = component_id
        obj["entity_component_role"] = role.strip()
        obj["entity_component_strategy"] = strategy.strip()
        self.components[component_id] = {"id": component_id, "role": role.strip(),
                                         "strategy": strategy.strip(), "parent": parent_id,
                                         "object": obj}
        self._save_manifest()
        return obj

    def manifest(self):
        return [{key: value for key, value in item.items() if key != "object"}
                for item in self.components.values()]

    def _save_manifest(self):
        self.root["entity_id"] = self.name
        self.root["entity_components"] = json.dumps(self.manifest(), sort_keys=True)


def create_entity_graph(name, root=None):
    """Create an open semantic graph rooted at an arbitrary Blender object."""
    return EntityGraph(name, root)


__all__=["EntityGraph", "create_entity_graph"]
