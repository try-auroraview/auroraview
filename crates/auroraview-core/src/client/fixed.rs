//! A single local document with a closed, in-memory resource set.
//! The caller authenticates the bundle and supplies the exact file list.

use std::borrow::Cow;
use std::collections::HashMap;
use std::io::Read;
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

use http::{header, HeaderValue, Method, Request, Response, StatusCode};

use super::{Error, Result};

const MAX_BYTES: usize = 32 * 1024 * 1024;
const CSP: &str = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; object-src 'none'; frame-src 'none'; frame-ancestors 'none'; worker-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'";
static NEXT: AtomicU64 = AtomicU64::new(0);

/// An immutable bundle. Each instance has a different browser origin so that
/// unrelated windows cannot share cookies, storage, workers or cached modules.
pub struct FixedAssets {
    origin: String,
    entry: String,
    files: HashMap<String, Vec<u8>>,
}

impl FixedAssets {
    /// Read one trusted entry and its relative resources while the caller
    /// holds its verification locks. The entry is included automatically.
    pub fn open(entry: &Path, resources: &[String]) -> Result<Self> {
        if resources.len() > 512 {
            return Err(Error::InvalidInput("too many assets"));
        }
        let entry_name = entry
            .file_name()
            .and_then(|s| s.to_str())
            .filter(|name| name.ends_with(".html"))
            .ok_or(Error::InvalidInput("fixed HTML entry"))?;
        let root = entry
            .parent()
            .filter(|dir| dir.is_absolute())
            .ok_or(Error::InvalidInput("absolute asset directory"))?;
        let root = dunce::canonicalize(root).map_err(|_| Error::InvalidInput("asset directory"))?;
        let mut files = HashMap::new();
        let mut remaining = MAX_BYTES;
        for name in std::iter::once(entry_name).chain(resources.iter().map(String::as_str)) {
            if name.len() > 240
                || name.split('/').any(|part| {
                    part.is_empty()
                        || part.starts_with('.')
                        || part.ends_with('.')
                        || !part
                            .bytes()
                            .all(|b| b.is_ascii_alphanumeric() || b"_-.".contains(&b))
                })
            {
                return Err(Error::InvalidInput("fixed asset name"));
            }
            let path = root.join(name);
            if dunce::canonicalize(&path).ok().as_deref() != Some(path.as_path()) || !path.is_file()
            {
                return Err(Error::InvalidInput("unexpected asset path"));
            }
            let mut bytes = Vec::new();
            std::fs::File::open(&path)
                .and_then(|file| file.take(remaining as u64 + 1).read_to_end(&mut bytes))
                .map_err(|_| Error::InvalidInput("unreadable fixed asset"))?;
            remaining = remaining
                .checked_sub(bytes.len())
                .ok_or(Error::InvalidInput("fixed asset budget"))?;
            if files.insert(format!("/{name}"), bytes).is_some() {
                return Err(Error::InvalidInput("duplicate fixed asset"));
            }
        }
        // This is an isolation label, never an authentication secret.
        let tick = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        let origin = format!(
            "av{:x}-{:x}-{:x}.localhost",
            std::process::id(),
            tick,
            NEXT.fetch_add(1, Ordering::Relaxed)
        );
        Ok(Self {
            origin,
            entry: format!("/{entry_name}"),
            files,
        })
    }

    /// Exact native custom-protocol location for the initial load.
    pub fn entry_url(&self) -> String {
        format!("auroraview://{}{}", self.origin, self.entry)
    }

    /// WebView2 translates this custom scheme to an HTTPS origin.
    pub fn document_url(&self) -> String {
        format!("https://auroraview.{}{}", self.origin, self.entry)
    }

    /// Only the current entry and frozen resources can be served. Never
    /// consult the filesystem again once the browser has been created.
    pub fn response(&self, request: Request<Vec<u8>>) -> Response<Cow<'static, [u8]>> {
        let uri = request.uri();
        let mut response = Response::new(Cow::Owned(Vec::<u8>::new()));
        *response.status_mut() = StatusCode::NOT_FOUND;
        if request.method() != Method::GET
            || uri.scheme_str() != Some("auroraview")
            || uri.authority().map(|a| a.as_str()) != Some(self.origin.as_str())
            || uri.query().is_some()
        {
            return response;
        }
        let Some(bytes) = self.files.get(uri.path()) else {
            return response;
        };
        let mime = crate::protocol::guess_mime_type(Path::new(uri.path()));
        let Ok(kind) = HeaderValue::from_str(&mime) else {
            return response;
        };
        *response.status_mut() = StatusCode::OK;
        *response.body_mut() = Cow::Owned(bytes.clone());
        let headers = response.headers_mut();
        headers.insert(header::CONTENT_TYPE, kind);
        headers.insert(
            header::CONTENT_SECURITY_POLICY,
            HeaderValue::from_static(CSP),
        );
        headers.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
        headers.insert(
            header::X_CONTENT_TYPE_OPTIONS,
            HeaderValue::from_static("nosniff"),
        );
        response
    }
}

/// One navigation per view. A new document always requires a new client.
/// These transitions run on the UI owner thread.
#[cfg(windows)]
pub(super) struct Document {
    url: String,
    phase: std::cell::Cell<Phase>,
}

#[cfg(windows)]
#[derive(Clone, Copy, PartialEq, Eq)]
enum Phase {
    Fresh,
    Admitted,
    Active,
    Retired,
}

#[cfg(windows)]
impl Document {
    pub fn new(url: String) -> Self {
        Self {
            url,
            phase: std::cell::Cell::new(Phase::Fresh),
        }
    }

    pub fn admit(&self, uri: &str) -> bool {
        if self.phase.get() != Phase::Fresh || uri != self.url {
            return false;
        }
        self.phase.set(Phase::Admitted);
        true
    }

    pub fn started(&self, uri: &str) -> bool {
        if self.phase.get() == Phase::Admitted && uri == self.url {
            self.phase.set(Phase::Active);
            return true;
        }
        self.phase.set(Phase::Retired);
        false
    }

    pub fn accepts(&self, uri: &str) -> bool {
        self.phase.get() == Phase::Active && uri == self.url
    }
}

#[cfg(all(windows, test))]
mod tests {
    use super::Document;

    #[test]
    fn fixed_document_requires_the_one_admitted_navigation_and_exact_ipc_source() {
        let entry = "https://auroraview.av1.localhost/entry.html";
        let document = Document::new(entry.into());
        assert!(!document.accepts(entry));
        assert!(!document.admit("about:blank"));
        assert!(document.admit(entry));
        assert!(!document.accepts(entry));
        assert!(document.started(entry));
        assert!(document.accepts(entry));
        assert!(!document.accepts("https://auroraview.av2.localhost/entry.html"));
        assert!(!document.accepts("https://auroraview.av1.localhost/secondary.html"));
        assert!(!document.admit(entry));
        assert!(!document.started(entry));
        assert!(!document.accepts(entry));
        assert!(!document.admit(entry));
    }
}
