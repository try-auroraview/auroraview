"""Offline integration routes for DCC Buddy. These are never auto-detected hosts.

Keep these records separate from both the dispatcher registry and release
popularity. An external editor or a companion does not run in this interpreter.
"""

from typing import NamedTuple, Optional, Tuple


class HostRoute(NamedTuple):
    """One DCC Buddy identity and the owner of its AuroraView integration."""

    id: str
    display_name: str
    surface: str
    aliases: Tuple[str, ...] = ()

    def metadata(self):
        """Return serializable metadata without importing or probing a host SDK."""
        slug = self.id.replace("_", "-")
        return {
            "id": self.id,
            "display_name": self.display_name,
            "aliases": list(self.aliases),
            "status": "catalogued",
            "surface": self.surface,
            "dcc_repository": "dcc-mcp/dcc-mcp-" + slug,
            "view_repository": (
                None if self.surface == "companion" else "try-auroraview/auroraview-" + slug
            ),
        }


# A companion uses a separately hosted AuroraView with an explicit DCC Buddy
# session. It makes no claim about embedding, installation or current readiness.
ROUTES = (
    HostRoute("3dsmax", "Autodesk 3ds Max", "qt", ("max", "3ds max", "3ds-max")),
    HostRoute("blender", "Blender", "floating"),
    HostRoute("godot", "Godot Engine", "companion"),
    HostRoute("houdini", "SideFX Houdini", "qt"),
    HostRoute("maya", "Autodesk Maya", "qt"),
    HostRoute("mobu", "Autodesk MotionBuilder", "companion", ("motionbuilder",)),
    HostRoute("nuke", "Foundry Nuke", "qt"),
    HostRoute("photoshop", "Adobe Photoshop", "companion"),
    HostRoute("speedtree", "SpeedTree Modeler", "companion"),
    HostRoute(
        "substance3d_designer",
        "Adobe Substance 3D Designer",
        "companion",
        ("substance3d-designer",),
    ),
    HostRoute("unity", "Unity Editor", "webview2"),
    HostRoute("unreal", "Unreal Engine", "cef"),
    HostRoute("zbrush", "Maxon ZBrush", "companion"),
)


def routes(host: Optional[str] = None) -> Tuple[HostRoute, ...]:
    """Look up a canonical ID or alias, without falling through to standalone."""
    if host is None:
        return ROUTES
    key = host.strip().lower()
    return tuple(route for route in ROUTES if key == route.id or key in route.aliases)
