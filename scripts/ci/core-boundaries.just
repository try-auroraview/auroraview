# Verify optional features independently: feature unification in workspace-wide
# tests can hide dependencies that leak into the default Python/Core builds.
test-core-features:
    vx cargo test --locked -p auroraview-assets --no-default-features
    vx cargo test --locked -p auroraview-assets --no-default-features --features browser-pages
    vx just test-parent-handle-contract
    vx cargo check --locked -p auroraview --no-default-features
    vx cargo check --locked -p auroraview --no-default-features --features desktop-shell
    vx cargo check --locked -p auroraview --no-default-features --features python-bindings
    vx cargo check --locked -p auroraview --no-default-features --features python-bindings,telemetry-python,sentry-python

test-core-python-boundaries:
    vx uv run python tests/python/run_retained_tests.py tests/python/unit/test_cargo_features.py tests/python/unit/test_desktop_shell_feature.py tests/python/unit/test_lazy_exports.py tests/python/unit/test_retained_host.py tests/python/unit/test_retained_window.py
