# Shared ABI/owner contracts are independent of a renderer or Python.
test-client-bindings:
    vx cargo test --locked -p auroraview-ffi

test-fixed-assets:
    vx cargo test --locked -p auroraview-core --features wry-builder --lib client::fixed
    vx cargo test --locked -p auroraview-core --features wry-builder --test client_assets_tests
    vx cargo test --locked -p auroraview-ffi --test host_tests

build-client-runtime:
    vx cargo build --locked -p auroraview-ffi --features native

# Keep distributable binaries separate from renderer-free test builds.
build-client-runtime-release:
    vx cargo build --locked --release -p auroraview-ffi --features native

test-client-cpp runtime_dir:
    vx cmake -S bindings/cpp -B .build/cpp -DAURORAVIEW_BUILD_TESTS=ON -DAURORAVIEW_RUNTIME_DIR="{{runtime_dir}}"
    vx cmake --build .build/cpp --config Release
    vx cmake -E chdir .build/cpp ctest -C Release --output-on-failure

[working-directory: 'packages/auroraview-node']
build-client-node runtime_dir:
    vx node@22 ../../scripts/ci/node-package.mjs ci --ignore-scripts --no-audit --no-fund
    vx node@22 node_modules/cmake-js/bin/cmake-js compile --CDAURORAVIEW_RUNTIME_DIR="{{runtime_dir}}"

[working-directory: 'packages/auroraview-node']
test-client-node:
    vx node@22 --test test/client.test.js

test-client-package:
    vx node@22 scripts/ci/test-node-package.mjs
