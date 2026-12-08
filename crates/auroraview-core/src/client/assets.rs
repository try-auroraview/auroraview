//! Confined filesystem loading for built frontend assets.

use std::borrow::Cow;
use std::path::{Component, Path, PathBuf};

use http::{Request, Response, StatusCode};

use super::{Error, Result};

/// A canonical frontend root, confined to existing files beneath that root.
pub struct FrontendAssets {
    root: PathBuf,
    entry_url: String,
}

impl FrontendAssets {
    /// Open an HTML file or a directory containing `index.html`.
    pub fn open(source: &Path) -> Result<Self> {
        let source =
            dunce::canonicalize(source).map_err(|error| Error::Surface(error.to_string()))?;
        let entry = if source.is_dir() {
            source.join("index.html")
        } else {
            source
        };
        if !entry.is_file()
            || !entry
                .extension()
                .and_then(|value| value.to_str())
                .is_some_and(|value| {
                    value.eq_ignore_ascii_case("html") || value.eq_ignore_ascii_case("htm")
                })
        {
            return Err(Error::InvalidInput("frontend HTML entry"));
        }
        let root = entry
            .parent()
            .ok_or(Error::InvalidInput("asset root"))?
            .to_path_buf();
        if !dunce::canonicalize(&entry)
            .map_err(|error| Error::Surface(error.to_string()))?
            .starts_with(&root)
        {
            return Err(Error::InvalidInput("entry escapes asset root"));
        }
        let name = entry
            .file_name()
            .and_then(|name| name.to_str())
            .ok_or(Error::InvalidInput("entry filename"))?;
        let mut url = url::Url::parse("auroraview://localhost/")
            .map_err(|_| Error::InvalidInput("asset URL"))?;
        url.path_segments_mut()
            .map_err(|_| Error::InvalidInput("asset URL"))?
            .clear()
            .push(name);
        Ok(Self {
            root,
            entry_url: url.to_string(),
        })
    }

    /// Custom-protocol URL of the entry document.
    pub fn entry_url(&self) -> &str {
        &self.entry_url
    }

    /// Serve a GET request without allowing lexical or symlink escapes.
    pub fn response(&self, request: Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
        if request.method() != http::Method::GET {
            return response(
                StatusCode::METHOD_NOT_ALLOWED,
                b"Method not allowed".to_vec(),
                "text/plain",
            );
        }
        let Ok(path) = percent_encoding::percent_decode_str(request.uri().path()).decode_utf8()
        else {
            return response(
                StatusCode::BAD_REQUEST,
                b"Invalid path".to_vec(),
                "text/plain",
            );
        };
        let relative = Path::new(path.trim_start_matches('/'));
        if relative
            .components()
            .any(|part| !matches!(part, Component::Normal(_)))
        {
            return response(StatusCode::FORBIDDEN, b"Forbidden".to_vec(), "text/plain");
        }
        let Ok(path) = dunce::canonicalize(self.root.join(relative)) else {
            return response(StatusCode::NOT_FOUND, b"Not found".to_vec(), "text/plain");
        };
        if !path.starts_with(&self.root) {
            return response(StatusCode::FORBIDDEN, b"Forbidden".to_vec(), "text/plain");
        }
        match std::fs::read(&path) {
            Ok(data) => response(
                StatusCode::OK,
                data,
                &crate::protocol::guess_mime_type(&path),
            ),
            Err(_) => response(StatusCode::NOT_FOUND, b"Not found".to_vec(), "text/plain"),
        }
    }
}

fn response(status: StatusCode, data: Vec<u8>, mime: &str) -> Response<Cow<'static, [u8]>> {
    let mut response = Response::new(Cow::Owned(data));
    *response.status_mut() = status;
    if let Ok(value) = http::HeaderValue::from_str(mime) {
        response
            .headers_mut()
            .insert(http::header::CONTENT_TYPE, value);
    }
    response
}
