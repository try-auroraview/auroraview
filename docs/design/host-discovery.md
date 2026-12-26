# Inspect registered hosts

For external editors and DCC Buddy companions use the separate offline command
`vx python -m auroraview hosts --ecosystem [--host ID]`. Its report has
`source=dcc-buddy` and records with `id`, `display_name`, `aliases`, `surface`,
`dcc_repository`, nullable `view_repository` and `status=catalogued`.
It refuses both `--probe` and `--plugins`. It never changes the Python registry.
See [host coverage](../dcc/ecosystem.md) for the meaning of each route.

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
inventory, the Windows `auroraview hosts` entry point skips WebView2 startup
warmup. Standalone scripts can set AURORAVIEW_DISABLE_WARMUP=1 before import.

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
and existing slots retain their priority. Use `register_host_package` to activate a dispatcher-backed host.

Python 3.7 can use an already installed importlib_metadata backport. Without it
the registry reports metadata_unavailable and explicit registration still works.
No adapter is installed by discovery. The canonical inventory ID for 3ds Max is
3dsmax. The legacy max ID, Max dispatcher slot and Python imports still work.
The built-in dispatcher requires a live Qt application for owner-thread work.

## Register and inspect a host package

Install the adapter package first. In its startup function on the host thread,
pass the two concrete classes together. For example, a Nuke provider can use

~~~python
from auroraview.adapter import get_host_package, register_host_package
from auroraview_nuke import NukeDispatcherBackend, NukeHostAdapter

register_host_package(NukeHostAdapter, NukeDispatcherBackend)
pair = get_host_package("nuke")
assert pair.host.spec is NukeHostAdapter
assert pair.dispatcher.spec is NukeDispatcherBackend
~~~

`register_host_package(host, dispatcher, *, priority=None)` verifies that
`host.dispatcher_spec` resolves to the supplied class by its `module:ClassName`
without importing plugins. Existing DCCs keep their two names and priority.
New IDs use lowercase ASCII letters, digits, underscores and hyphens. Their
dispatcher name is the ID and the default priority is 150. A custom priority
must be an integer at least 150. The package owns its scheduling code.

A repeated registration leaves the current dispatcher intact. Changing the
registration invalidates cached selection. A conflicting owner, priority or
alias raises `RegistrationConflict` before either slot changes. An invalid
class or mismatched spec raises `TypeError` or `ValueError`. Register before
creating views. Existing objects retain their Python references.

`get_host_package(id)` returns an immutable `HostRegistration` with canonical
`id`, `host` and `dispatcher`. Missing sides are `None`. An unknown ID returns
`None`. Both `max` and `3dsmax` resolve to the same pair. For a single slot
use `get_host_registry()` or `get_dispatcher_registry()` from `auroraview.adapter`.
Both expose `entries()` and `get_entry(name)`. The returned records contain
`priority`, `spec` and `name`. A spec can be an unresolved string. Queries
never run availability checks or apply environment overrides.

Only use the separate registries for single-slot customizations. Replace
private registry inspection and calls to `list_dispatcher_backends()` for
metadata with `get_dispatcher_registry().entries()`. The listing API probes
every dispatcher. Use `get_host_registry().catalog(id, probe=True)` for an
explicit probe in the target process.
