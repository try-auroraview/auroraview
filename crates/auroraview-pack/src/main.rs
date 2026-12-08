//! Standalone packaging frontend. The client runtime is supplied explicitly.

use auroraview_pack::cli::{run_pack, PackArgs};
use clap::{CommandFactory, FromArgMatches};

fn main() -> anyhow::Result<()> {
    let matches = PackArgs::command()
        .name("auroraview-pack")
        .version(env!("CARGO_PKG_VERSION"))
        .about("Package an AuroraView client using a separate runtime executable")
        .mut_arg("runtime", |arg| arg.required(true))
        .get_matches();
    run_pack(PackArgs::from_arg_matches(&matches)?)
}
