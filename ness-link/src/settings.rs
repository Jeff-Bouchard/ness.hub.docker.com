//! Settings, the key file, and the two lists: relays and nodes.
use crate::{Res, pin};
use iroh::{EndpointId, SecretKey};
use std::{
    collections::BTreeMap,
    fs,
    io::Write,
    net::SocketAddr,
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
};

pub const RELAYS_KEY: &str = "NESS-link-relays";
pub const NODES_KEY: &str = "NESS-link-nodes";

pub fn env(name: &str, default: &str) -> String {
    match std::env::var(name) {
        Ok(v) if !v.trim().is_empty() => v.trim().to_string(),
        _ => default.to_string(),
    }
}
pub fn env_port(name: &str, default: u16) -> Res<u16> {
    env(name, &default.to_string()).parse().map_err(|_| format!("{name} is not a port number").into())
}
pub fn state(file: &str) -> PathBuf {
    Path::new(&env("NESS_LINK_STATE", "/var/lib/ness-link")).join(file)
}

/// Reads a file, or makes it once with `make`, readable by its owner only.
pub fn once(path: &Path, make: impl FnOnce() -> Vec<u8>) -> Res<Vec<u8>> {
    match fs::read(path) {
        Ok(b) => Ok(b),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            let b = make();
            let tmp = path.with_extension("new");
            let _ = fs::remove_file(&tmp);
            fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .open(&tmp)
                .and_then(|mut f| f.write_all(&b).and_then(|_| f.sync_all()))
                .and_then(|_| fs::rename(&tmp, path))
                .map_err(|e| format!("cannot write {}: {e}", path.display()))?;
            Ok(b)
        }
        Err(e) => Err(format!("cannot read {}: {e}", path.display()).into()),
    }
}

/// This hub's link key. Its public half is the id other hubs use.
pub fn link_key() -> Res<SecretKey> {
    let path = state("link.key");
    let b = once(&path, || SecretKey::generate().to_bytes().to_vec())?;
    let b: [u8; 32] = b.try_into().map_err(|_| format!("{} is damaged (not 32 bytes)", path.display()))?;
    Ok(SecretKey::from_bytes(&b))
}

/// Who to meet, and where. Equal plans mean there is nothing to restart.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Plan {
    /// relay address -> checksum of its certificate
    pub relays: BTreeMap<SocketAddr, pin::Pin>,
    /// hub id -> its own address, when it has one the internet can reach
    pub nodes: BTreeMap<EndpointId, Option<SocketAddr>>,
    /// this hub is on the list itself: others will knock, so it must listen
    pub named: bool,
}

impl Plan {
    /// Adds "ip:port/checksum, ..." and "id, id@ip:port, ...". A bad entry is reported and left out:
    /// one typing error must not cut every link.
    pub fn add(&mut self, from: &str, relays: &str, nodes: &str) {
        let items = |s: &str| s.split([',', ' ']).filter(|x| !x.is_empty()).map(String::from).collect::<Vec<_>>();
        for r in items(relays) {
            match r.split_once('/').and_then(|(a, p)| Some((a.parse().ok()?, pin::parse(p)?))) {
                Some((a, p)) => drop(self.relays.insert(a, p)),
                None => eprintln!("ness-link: {from}: relay \"{r}\" left out: it must be ip:port/checksum"),
            }
        }
        for n in items(nodes) {
            let (id, addr) = match n.split_once('@') {
                Some((id, a)) => (id, a.parse().ok().map(Some)),
                None => (n.as_str(), Some(None)),
            };
            match (id.parse(), addr) {
                (Ok(id), Some(a)) => drop(self.nodes.insert(id, a)),
                _ => eprintln!("ness-link: {from}: node \"{n}\" left out: it must be an id, or id@ip:port"),
            }
        }
    }

    /// The record first, then this hub's own settings, which win for the same relay or node.
    /// The record is the same for every hub, so this hub may find itself in it.
    pub fn load(record: &str, me: &EndpointId) -> Plan {
        let mut p = Plan::default();
        p.add("record", &line(record, RELAYS_KEY), &line(record, NODES_KEY));
        p.add("settings", &env("NESS_LINK_RELAYS", ""), &env("NESS_LINK_NODES", ""));
        p.named = p.nodes.remove(me).is_some();
        p
    }
}

/// The value of a `Key=value` line, the form dpo:PrivateNESS.Network uses. Several lines add up.
pub fn line(text: &str, key: &str) -> String {
    text.lines()
        .filter_map(|l| l.trim().split_once('='))
        .filter(|(k, _)| k.trim() == key)
        .map(|(_, v)| v.trim())
        .collect::<Vec<_>>()
        .join(",")
}

#[cfg(test)]
mod tests {
    use super::*;
    const ID: &str = "ae58ff8833241ac82d6ff7611046ed67b5072d142c588d0063e942d9a75502b6";
    const PIN: &str = "7892817e1fae6c720155c3d4327899fa349ac51224fc239e819798d1b8f7d351";

    #[test]
    fn reads_the_record_and_leaves_out_what_is_wrong() {
        let rec = format!(
            "peer_list_url=https://x\n NESS-link-relays=5.5.5.10:46670/{PIN}, relay.example:46670/{PIN},5.5.5.11:46670\r\n\
             NESS-link-nodes={ID}@5.5.5.10:46671 , nonsense\n--->Anything-else-must-be-considered-invalid=<---\n"
        );
        let mut p = Plan::default();
        p.add("t", &line(&rec, RELAYS_KEY), &line(&rec, NODES_KEY));
        assert_eq!(p.relays.keys().map(|a| a.to_string()).collect::<Vec<_>>(), ["5.5.5.10:46670"]);
        assert_eq!(p.nodes.values().collect::<Vec<_>>(), [&Some("5.5.5.10:46671".parse().unwrap())]);
    }

    #[test]
    fn a_record_without_link_lines_is_an_empty_plan() {
        let mut p = Plan::default();
        p.add("t", &line("NessDNS-Hybrid-DNS=198.245.62.172", RELAYS_KEY), "");
        assert_eq!(p, Plan::default());
    }

    #[test]
    fn a_hub_that_finds_only_itself_still_has_a_reason_to_run() {
        let p = Plan::load(&format!("NESS-link-nodes={ID}@5.5.5.10:46671"), &ID.parse().unwrap());
        assert!(p.nodes.is_empty() && p.named && p != Plan::default());
    }

    #[test]
    fn a_node_with_a_bad_address_is_left_out_not_half_taken() {
        let mut p = Plan::default();
        p.add("t", "", &format!("{ID}@5.5.5.10"));
        assert!(p.nodes.is_empty());
    }
}
