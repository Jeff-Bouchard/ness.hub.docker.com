//! ness-link: carries this hub's NESS peer port to other hubs, also when both sit behind home
//! routers, over relays that are ours. Settings come from the environment (see ness-link-setup.sh).
mod link;
mod pin;
mod record;
mod relay;
mod settings;

use std::process::ExitCode;

pub type Res<T> = Result<T, Box<dyn std::error::Error + Send + Sync>>;

const USAGE: &str = "usage: ness-link run | relay | record [--loop] | id | relay-id | status
  run       link the NESS node of this machine to the hubs in the record and in NESS_LINK_NODES
  relay     be a relay other hubs meet at (needs an address the internet can reach)
  record    read the link's two lines of dpo:PrivateNESS.Network from this machine's Emercoin node
  id        this hub's link id: what others put in NESS_LINK_NODES
  relay-id  this relay's certificate checksum: the part after / in NESS_LINK_RELAYS
  status    what the link on this machine is doing";

#[tokio::main]
async fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let r = match args.iter().map(String::as_str).collect::<Vec<_>>()[..] {
        ["run"] => link::run().await,
        ["relay"] => relay::run().await,
        ["record"] => record::run(false).await,
        ["record", "--loop"] => record::run(true).await,
        ["id"] => settings::link_key().map(|k| println!("{}", k.public())),
        ["relay-id"] => relay::certificate().map(|(cert, _)| println!("{}", pin::of(&cert))),
        ["status"] => link::status(),
        _ => {
            eprintln!("{USAGE}");
            return ExitCode::from(2);
        }
    };
    match r {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("ness-link: {e}");
            ExitCode::FAILURE
        }
    }
}

/// Runs until the service manager or Ctrl-C asks us to stop.
pub async fn stop_signal() {
    use tokio::signal::unix::{SignalKind, signal};
    let mut term = signal(SignalKind::terminate()).expect("SIGTERM handler");
    tokio::select! { _ = term.recv() => {}, _ = tokio::signal::ctrl_c() => {} }
}
