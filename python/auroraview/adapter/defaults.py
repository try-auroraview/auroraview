"""One source for built-in DCC adapter and dispatcher names and priorities."""

from .hosts import (
    BlenderHostAdapter,
    HoudiniHostAdapter,
    MaxHostAdapter,
    MayaHostAdapter,
    NukeHostAdapter,
    UnrealHostAdapter,
)


class AdapterPriority(object):
    """Higher priority hosts are probed first."""

    MAYA = 200
    HOUDINI = 190
    NUKE = 180
    BLENDER = 170
    MAX = 160
    UNREAL = 150
    #: Adapters at or above this are considered DCC hosts.
    DCC_THRESHOLD = 150
    #: Hosts with no Python dispatch backend yet (PowerPoint, Unity).
    NON_PYTHON = 100
    STANDALONE = 0


DCC_HOSTS = (
    (MayaHostAdapter, "Maya", AdapterPriority.MAYA),
    (HoudiniHostAdapter, "Houdini", AdapterPriority.HOUDINI),
    (NukeHostAdapter, "Nuke", AdapterPriority.NUKE),
    (BlenderHostAdapter, "Blender", AdapterPriority.BLENDER),
    (MaxHostAdapter, "Max", AdapterPriority.MAX),
    (UnrealHostAdapter, "Unreal", AdapterPriority.UNREAL),
)
