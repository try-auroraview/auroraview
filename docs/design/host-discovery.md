# Inspect registered hosts

Use the Python entry point in the environment that owns the adapter.

~~~sh
vx python -m auroraview hosts
vx python -m auroraview hosts --host 3dsmax
vx python -m auroraview hosts --plugins --host example --probe
~~~

The command prints a JSON object with schema_version 1, platform (sys.platform),
python (major, minor, micro), hosts and warnings. Each row has id, aliases,
priority and status. Class metadata may include display_name, ui_framework,
thread_model and embed_mode. A lazy factory or plugin may omit these fields.

| Status | Meaning |
| --- | --- |
| registered | Metadata only. No adapter was constructed or probed. |
| detected | The adapter returned true in this Python process. |
| unavailable | Detection returned false. |
| error | Loading, construction or detection failed. |

Exit 0 means the requested inventory or probe completed. A filtered probe exits
1 for an unavailable host. Any probe error also exits 1. An unknown ID produces
an empty hosts array, error "unknown_host" and exit 2. Invalid command syntax
uses argparse diagnostics on stderr. A filtered request never falls through to
standalone or follows AURORAVIEW_HOST. For Python automation in an existing DCC,
use the same registry directly.

~~~python
from auroraview.adapter import get_host_registry

registry = get_host_registry()
rows = registry.catalog("blender", probe=True)
~~~

An external interpreter cannot detect another process this way. Check the
actual renderer, parent, SDK version and owner thread before UI work. For an
inventory from an installed Windows wheel, set AURORAVIEW_DISABLE_WARMUP=1
before importing AuroraView to suppress normal WebView2 startup warmup.

## External adapters

Advertise an adapter class in a trusted installed package.

~~~toml
[project.entry-points."auroraview.hosts"]
example = "auroraview_example.host:ExampleHost"
~~~

The class implements HostAdapter and declares the same ID. Use lowercase ASCII
IDs with digits, underscores or hyphens. Opt in with --plugins or call
registry.load_entry_points() after registering explicit overrides. The method
returns warnings and stores lazy module:ClassName specifications. Only probing
or normal detection imports a candidate. Conflicting declarations are skipped,
and existing slots retain their priority. Use register_host_adapter explicitly
to replace a built-in, and register its matching dispatcher independently.

Python 3.7 can use an already installed importlib_metadata backport. Without it
the registry reports metadata_unavailable and explicit registration still works.
No adapter is installed by discovery. The canonical inventory ID for 3ds Max is
3dsmax. The legacy max ID, Max dispatcher slot and Python imports still work.
The built-in dispatcher requires a live Qt application for owner-thread work.
