//! Install dependencies against the interpreter that will ship in the client.

use flate2::read::GzDecoder;
use tempfile::TempDir;
use walkdir::WalkDir;

use crate::{
    BundleStrategy, DepsCollector, OverlayData, PackError, PackResult, PythonBundleConfig,
    PythonTarget,
};

pub(super) fn bundle(overlay: &mut OverlayData, python: &PythonBundleConfig) -> PackResult<()> {
    let packages = TempDir::new()?;
    let runtime = TempDir::new()?;
    let mut collector = DepsCollector::new();

    if python.strategy == BundleStrategy::Standalone {
        let archive = overlay
            .assets
            .iter()
            .find(|(path, _)| path == "python_runtime.tar.gz")
            .map(|(_, bytes)| bytes)
            .ok_or_else(|| PackError::Config("Standalone Python runtime is missing".into()))?;
        tar::Archive::new(GzDecoder::new(archive.as_slice())).unpack(runtime.path())?;
        let interpreter = runtime.path().join(PythonTarget::current()?.python_path());
        if !interpreter.is_file() {
            return Err(PackError::Config(
                "Bundled Python interpreter is missing".into(),
            ));
        }
        collector = collector.python_exe(interpreter);
    }

    collector.collect_with_pip(&python.packages, packages.path(), python.pip_via_vx_only)?;
    for entry in WalkDir::new(packages.path()) {
        let entry = entry.map_err(|err| PackError::Build(err.to_string()))?;
        if !entry.file_type().is_file() {
            continue;
        }
        let relative = entry
            .path()
            .strip_prefix(packages.path())
            .map_err(|err| PackError::Build(err.to_string()))?;
        let path = format!(
            "python/site-packages/{}",
            relative.to_string_lossy().replace('\\', "/")
        );
        overlay.add_asset(path, std::fs::read(entry.path())?);
    }
    Ok(())
}
