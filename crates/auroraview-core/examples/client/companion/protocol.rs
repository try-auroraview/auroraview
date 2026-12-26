//! One bounded JSON line per request and response. No listener, retry or eval.

use serde_json::{json, Value};
use std::io::{self, BufRead, Read, Write};

pub fn exchange(
    input: &mut impl BufRead,
    output: &mut impl Write,
    id: usize,
    method: &str,
) -> io::Result<Option<Value>> {
    const LIMIT: u64 = 256 * 1024;
    writeln!(output, "{}", json!({"id":id,"method":method}))?;
    output.flush()?;
    let mut line = Vec::new();
    input.take(LIMIT + 1).read_until(b'\n', &mut line)?;
    if line.len() as u64 > LIMIT || line.last() != Some(&b'\n') {
        return Err(io::ErrorKind::InvalidData.into());
    }
    let mut response: Value = serde_json::from_slice(&line)?;
    if response["id"] != id {
        return Err(io::ErrorKind::InvalidData.into());
    }
    match response["ok"].as_bool() {
        Some(true) if response["result"].is_object() => Ok(Some(response["result"].take())),
        Some(false) => Ok(None),
        _ => Err(io::ErrorKind::InvalidData.into()),
    }
}
