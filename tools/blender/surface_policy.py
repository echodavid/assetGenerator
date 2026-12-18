"""Pure diagnostics for explicit surface classification in target packages."""


def missing_surface_policy_diagnostic(target, mesh_name, surface_policy, part_ids):
    """Return the structured diagnostic for an unclassified target mesh."""
    if target != 'roblox' or surface_policy != 'unclassified':
        return None
    mapped = mesh_name in part_ids
    return {
        'code': 'MESH_SURFACE_POLICY_REQUIRED',
        'severity': 'error' if mapped else 'warning',
        'object': mesh_name,
        'policy': 'unclassified_surface',
        'suggestion': 'Declara topology_validation.surface_policy solid/open y mapea cada malla en parts.',
    }
