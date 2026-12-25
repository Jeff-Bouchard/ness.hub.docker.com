//! Reads the link's lines from dpo:PrivateNESS.Network, the one name that says who NESS is, through this
//! machine's own Emercoin node. A part of its own, because Emercoin's password also opens its wallet:
//! the program that talks to the internet (run) never sees it, only the file written here.
use crate::{Res, settings::*, stop_signal};
use serde_json::{Value, json};
use std::{fs, path::Path, time::Duration};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::TcpStream,
    time::timeout,
};

const NAME: &str = "dpo:PrivateNESS.Network";
const EVERY: Duration = Duration::from_secs(1800);
const RETRY: Duration = Duration::from_secs(60);

/// Where Emercoin answers, and "user:password". NESS_LINK_EMERCOIN_DIR: the node's own directory
/// (emercoin.conf, .cookie), read anew each time because the cookie changes at every start.
fn access() -> Res<(u16, String)> {
    let port = env_port("EMERCOIN_PORT_RPC", 46662)?;
    let (user, pass) = (env("EMERCOIN_RPC_USER", ""), env("EMERCOIN_RPC_PASS", ""));
    if !pass.is_empty() {
        return Ok((port, format!("{user}:{pass}")));
    }
    let dir = env("NESS_LINK_EMERCOIN_DIR", "");
    let conf = fs::read_to_string(Path::new(&dir).join("emercoin.conf")).unwrap_or_default();
    let get = |k: &str| {
        conf.lines().filter_map(|l| l.split_once('=')).filter(|(n, _)| n.trim() == k).map(|(_, v)| v.trim().to_string()).last()
    };
    let port = get("rpcport").and_then(|p| p.parse().ok()).unwrap_or(port);
    if let (Some(u), Some(p)) = (get("rpcuser"), get("rpcpassword")) {
        return Ok((port, format!("{u}:{p}")));
    }
    let cookie = Path::new(&dir).join(".cookie");
    let c = fs::read_to_string(&cookie).map_err(|e| format!("no Emercoin access: {}: {e}", cookie.display()))?;
    Ok((port, c.trim().to_string()))
}

async fn call(method: &str, params: Value) -> Res<Value> {
    let (port, login) = access()?;
    let body = json!({"jsonrpc": "1.0", "id": "ness-link", "method": method, "params": params}).to_string();
    let head = format!(
        "POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Basic {}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        data_encoding::BASE64.encode(login.as_bytes()),
        body.len()
    );
    let mut raw = Vec::new();
    timeout(Duration::from_secs(20), async {
        let mut s = TcpStream::connect(("127.0.0.1", port)).await?;
        s.write_all(head.as_bytes()).await?;
        s.write_all(body.as_bytes()).await?;
        s.take(1 << 20).read_to_end(&mut raw).await
    })
    .await
    .map_err(|_| "Emercoin did not answer in 20 s")?
    .map_err(|e| format!("Emercoin on 127.0.0.1:{port}: {e}"))?;
    let text = String::from_utf8_lossy(&raw);
    let (status, reply) = (text.lines().next().unwrap_or(""), text.split_once("\r\n\r\n").map_or("", |x| x.1));
    let v: Value = serde_json::from_str(reply).map_err(|_| format!("Emercoin answered \"{status}\""))?;
    match &v["error"] {
        Value::Null => Ok(v["result"].clone()),
        e => Err(format!("{method}: {}", e["message"].as_str().unwrap_or("error")).into()),
    }
}

/// The file `run` reads: only the link's two lines, and where they come from.
pub fn extract(value: &str, block: u64) -> String {
    let mut out = format!("# {NAME}, read from this machine's Emercoin node at block {block}\n");
    for k in [RELAYS_KEY, NODES_KEY] {
        let v = line(value, k);
        if !v.is_empty() {
            out += &format!("{k}={v}\n");
        }
    }
    out
}

async fn fetch() -> Res<String> {
    let chain = call("getblockchaininfo", json!([])).await?;
    if chain["initialblockdownload"].as_bool() != Some(false) {
        return Err("Emercoin is still catching up: the record is read when it is done".into());
    }
    let r = call("name_show", json!([NAME])).await?;
    // an expired name can be taken by anyone: it is nobody's word
    let gone = ["expired", "deleted"].iter().any(|k| r[k].as_bool() == Some(true));
    if gone || r["expires_in"].as_i64().is_none_or(|n| n <= 0) {
        return Err(format!("{NAME} has expired or is deleted: not used").into());
    }
    let value = r["value"].as_str().ok_or("the record has no text value")?;
    Ok(extract(value, chain["blocks"].as_u64().unwrap_or(0)))
}

pub async fn run(again: bool) -> Res<()> {
    let path = env("NESS_LINK_RECORD", "/var/lib/ness-link-record/record");
    let once = async || -> Res<()> {
        let text = fetch().await?;
        let tmp = format!("{path}.new");
        fs::write(&tmp, &text).and_then(|_| fs::rename(&tmp, &path)).map_err(|e| format!("{path}: {e}"))?;
        print!("{text}");
        Ok(())
    };
    if !again {
        return once().await;
    }
    let stop = stop_signal();
    tokio::pin!(stop);
    loop {
        // a failure keeps the file of the last good reading
        let wait = match once().await {
            Ok(()) => EVERY,
            Err(e) => {
                eprintln!("ness-link: {e}");
                RETRY
            }
        };
        tokio::select! { _ = tokio::time::sleep(wait) => {}, _ = &mut stop => return Ok(()) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_the_two_link_lines_reach_the_file() {
        let v = "admin_mail=x\nNESS-link-nodes=abc\nNESS-link-relays=1.2.3.4:5/ff\nmobile_wallet_nodes=y\n";
        let t = extract(v, 7);
        assert_eq!(t.lines().skip(1).collect::<Vec<_>>(), ["NESS-link-relays=1.2.3.4:5/ff", "NESS-link-nodes=abc"]);
        assert!(t.starts_with("# dpo:PrivateNESS.Network, read from this machine's Emercoin node at block 7\n"));
    }
}
