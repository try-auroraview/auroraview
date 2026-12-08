//! Validation and copying of the native client runtime used as the overlay base.

use std::fs;
use std::path::{Path, PathBuf};

use crate::{OverlayReader, PackError, PackResult};

pub(crate) fn validate(path: &Path) -> PackResult<PathBuf> {
    let path = path.canonicalize().map_err(|err| {
        PackError::Config(format!(
            "Cannot open client runtime {}: {}",
            path.display(),
            err
        ))
    })?;
    if !path.is_file() {
        return Err(PackError::Config(format!(
            "Client runtime is not a file: {}",
            path.display()
        )));
    }
    if OverlayReader::has_overlay(&path)? {
        return Err(PackError::Config(format!(
            "Client runtime already contains an application overlay: {}",
            path.display()
        )));
    }
    Ok(path)
}

pub(crate) fn stage(source: &Path, destination: &Path) -> PackResult<tempfile::TempPath> {
    let source = validate(source)?;
    if destination.exists() && destination.canonicalize()? == source {
        return Err(PackError::Config(
            "Output executable must differ from the client runtime".into(),
        ));
    }
    if let Some(parent) = destination.parent() {
        fs::create_dir_all(parent)?;
    }
    let staged = tempfile::Builder::new()
        .prefix(".auroraview-")
        .suffix(".exe")
        .tempfile_in(destination.parent().unwrap_or_else(|| Path::new(".")))?
        .into_temp_path();
    fs::copy(source, &staged)?;
    Ok(staged)
}
