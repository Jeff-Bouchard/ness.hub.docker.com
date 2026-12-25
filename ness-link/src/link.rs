//! The link itself. Each side dials only its own NESS node and joins that connection to the other side's:
//! nothing but the NESS peer port of this machine can be reached through it.
use crate::{Res, pin, relay::TOKEN, settings::*, stop_signal};
use iroh::{
    Endpoint, EndpointAddr, EndpointId, RelayMap, RelayMode, RelayUrl, TransportAddr,
    endpoint::{BindOpts, Connection, NetReportConfig, presets},
};
use iroh_relay::{RelayConfig, RelayQuicConfig};
use serde_json::{Value, json};
use std::{
    collections::HashMap,
    fs,
    net::{Ipv4Addr, Ipv6Addr, SocketAddr},
    sync::{
        Arc, Mutex,
        atomic::{AtomicU64, Ordering},
    },
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::{TcpSocket, TcpStream},
    time::{sleep, timeout},
};

const ALPN: &[u8] = b"ness/p2p/1";
const HELLO: u8 = 1;
/// Links that others may open. The hubs we dial ourselves come on top.
const ROOM: usize = 100;
/// The NESS node refuses peers from 127.x and takes three per address. So every linked hub gets an address
/// of its own in this range, which exists on this machine only (a route the service adds, see the unit).
const NET: [u8; 3] = [198, 19, 66];

struct Link {
    conn: Connection,
    since: Instant,
    ours: bool,
    slot: u8,
}
struct Hub {
    target: SocketAddr,
    links: Mutex<HashMap<EndpointId, Link>>,
    passed: AtomicU64,
    /// Why the last link ended or did not come about.
    trouble: Mutex<String>,
}

impl Hub {
    fn has(&self, id: &EndpointId) -> bool {
        self.links.lock().unwrap().contains_key(id)
    }

    fn say(&self, who: impl std::fmt::Display, why: impl std::fmt::Display) {
        eprintln!("ness-link: {who}: {why}");
        *self.trouble.lock().unwrap() = format!("{who}: {why}");
    }

    /// Notes the link and gives it an address. One link per hub: a newer one replaces the older.
    fn enter(&self, conn: &Connection, ours: bool) -> Res<u8> {
        let mut l = self.links.lock().unwrap();
        let id = conn.remote_id();
        if !ours && !l.contains_key(&id) && l.values().filter(|x| !x.ours).count() >= ROOM {
            return Err("full".into());
        }
        let slot = (1..=254).find(|s| l.values().all(|x| x.slot != *s)).ok_or("full")?;
        if let Some(old) = l.insert(id, Link { conn: conn.clone(), since: Instant::now(), ours, slot }) {
            old.conn.close(1u8.into(), b"replaced by a newer link");
        }
        Ok(slot)
    }
    fn leave(&self, conn: &Connection) {
        let mut l = self.links.lock().unwrap();
        if l.get(&conn.remote_id()).is_some_and(|x| x.conn.stable_id() == conn.stable_id()) {
            l.remove(&conn.remote_id());
        }
    }

    async fn node(&self, slot: u8) -> Res<TcpStream> {
        let from = Ipv4Addr::new(NET[0], NET[1], NET[2], slot);
        let s = TcpSocket::new_v4()?;
        s.bind((from, 0).into()).map_err(|e| format!("this machine has no route for {from}: {e} (ness-link-setup.sh start adds it)"))?;
        Ok(s.connect(self.target).await.map_err(|e| format!("the NESS node on {} does not answer: {e}", self.target))?)
    }

    /// Joins one link to the local node until either side ends.
    async fn carry(&self, conn: &Connection, ours: bool) -> Res<()> {
        let slot = self.enter(conn, ours)?;
        let r = async {
            let (mut tx, mut rx) = timeout(Duration::from_secs(20), async {
                Ok::<_, Box<dyn std::error::Error + Send + Sync>>(if ours {
                    let (mut tx, rx) = conn.open_bi().await?;
                    tx.write_all(&[HELLO]).await?;
                    (tx, rx)
                } else {
                    let (tx, mut rx) = conn.accept_bi().await?;
                    if rx.read_u8().await? != HELLO {
                        return Err("speaks another version".into());
                    }
                    (tx, rx)
                })
            })
            .await
            .map_err(|_| "no answer in 20 s")??;
            let mut node = self.node(slot).await?;
            node.set_nodelay(true)?;
            let (mut from, mut to) = node.split();
            // when one direction ends the link is over: a NESS peer never half-closes
            tokio::select! {
                r = self.copy(&mut from, &mut tx) => r.map_err(|e| format!("this node closed it: {e}")),
                r = self.copy(&mut rx, &mut to) => r.map_err(|e| format!("the other side closed it: {e}")),
            }?;
            Ok(())
        }
        .await;
        self.leave(conn);
        conn.close(0u8.into(), b"bye");
        r
    }
    async fn copy(&self, from: &mut (impl AsyncReadExt + Unpin), to: &mut (impl AsyncWriteExt + Unpin)) -> std::io::Result<()> {
        let mut b = vec![0u8; 32 * 1024];
        loop {
            let n = from.read(&mut b).await?;
            if n == 0 {
                return Err(std::io::Error::other("end"));
            }
            to.write_all(&b[..n]).await?;
            to.flush().await?;
            self.passed.fetch_add(n as u64, Ordering::Relaxed);
        }
    }

    /// Keeps a link to one hub: dials, carries, waits, dials again.
    async fn keep(self: Arc<Self>, ep: Endpoint, addr: EndpointAddr) {
        let id = addr.id;
        // two hubs that name each other: the one with the greater id lets the other dial first
        if ep.id() > id {
            sleep(Duration::from_secs(3)).await;
        }
        let mut wait = 5;
        loop {
            if !self.has(&id) {
                let start = Instant::now();
                let r = match timeout(Duration::from_secs(40), ep.connect(addr.clone(), ALPN)).await {
                    Ok(Ok(conn)) => {
                        println!("ness-link: linked to {}", id.fmt_short());
                        self.carry(&conn, true).await.map_err(|e| e.to_string())
                    }
                    Ok(Err(e)) => Err(format!("{e:#}")),
                    Err(_) => Err("not reachable".into()),
                };
                self.say(id.fmt_short(), r.err().unwrap_or("ended".into()));
                wait = if start.elapsed() > Duration::from_secs(60) { 5 } else { (wait * 2).min(60) };
            }
            sleep(Duration::from_secs(wait)).await;
        }
    }

    fn report(&self, ep: Option<&Endpoint>, plan: &Plan, record: &str) -> Value {
        use iroh::Watcher;
        let home: Vec<_> = ep.map(|e| e.home_relay_status().get()).unwrap_or_default();
        let home: Vec<_> = home.iter().filter(|r| r.is_connected()).filter_map(|r| at(r.url())).collect();
        let links: Vec<_> = self
            .links
            .lock()
            .unwrap()
            .iter()
            .map(|(id, l)| {
                let via = l.conn.paths().iter().find(|p| p.is_selected()).map(|p| match p.remote_addr() {
                    TransportAddr::Relay(u) => format!("relay {}", at(u).unwrap_or_default()),
                    TransportAddr::Ip(a) => format!("direct {a}"),
                    _ => "?".into(),
                });
                json!({"id": id.to_string(), "via": via, "seconds": l.since.elapsed().as_secs(), "named_by_us": l.ours})
            })
            .collect();
        json!({
            "time": now(), "record": record.lines().next().unwrap_or("not read yet").trim_start_matches("# "),
            "relays": plan.relays.keys().map(|a| a.to_string()).collect::<Vec<_>>(), "relay_in_use": home,
            "nodes": plan.nodes.len(), "open": ep.is_some(), "links": links, "bytes": self.passed.load(Ordering::Relaxed),
            "trouble": *self.trouble.lock().unwrap(),
        })
    }
}

fn at(u: &RelayUrl) -> Option<String> {
    Some(format!("{}:{}", u.host_str()?, u.port_or_known_default()?))
}
fn url(a: &SocketAddr) -> RelayUrl {
    format!("https://{a}").parse().expect("an address makes a valid URL")
}
fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_secs())
}

async fn endpoint(plan: &Plan, port: u16) -> Res<Endpoint> {
    let map = RelayMap::from_iter(plan.relays.keys().map(|a| {
        RelayConfig::new(url(a), Some(RelayQuicConfig::new(a.port()))).with_auth_token(TOKEN)
    }));
    // Minimal: no relay, no name service and no discovery but what is set here
    let ep = Endpoint::builder(presets::Minimal)
        .secret_key(link_key()?)
        .alpns(vec![ALPN.to_vec()])
        .relay_mode(if plan.relays.is_empty() { RelayMode::Disabled } else { RelayMode::Custom(map) })
        .ca_tls_config(pin::only(&plan.relays))
        .net_report_config({
            let mut c = NetReportConfig::default();
            c.captive_portal_check = false;
            c
        })
        .bind_addr((Ipv4Addr::UNSPECIFIED, port))?
        .bind_addr_with_opts((Ipv6Addr::UNSPECIFIED, port), BindOpts::default().set_is_required(false))?
        .bind()
        .await;
    ep.map_err(|e| format!("the link could not start on UDP port {port}: {e:#}").into())
}

pub async fn run() -> Res<()> {
    let port = env_port("NESS_LINK_PORT", 46671)?;
    let target = SocketAddr::from((Ipv4Addr::LOCALHOST, env_port("PRIVATENESS_PORT_P2P", 46606)?));
    let record = env("NESS_LINK_RECORD", "/var/lib/ness-link-record/record");
    let status = state("status.json");
    let me = link_key()?.public();
    println!("ness-link: this hub is {me}, NESS node on {target}");
    let stop = stop_signal();
    tokio::pin!(stop);
    loop {
        let text = fs::read_to_string(&record).unwrap_or_default();
        let plan = Plan::load(&text, &me);
        let ep = if plan == Plan::default() { None } else { Some(endpoint(&plan, port).await?) };
        println!("ness-link: {} relay(s), {} hub(s) to link to", plan.relays.len(), plan.nodes.len());
        let hub = Arc::new(Hub { target, links: Mutex::default(), passed: AtomicU64::new(0), trouble: Mutex::default() });
        let mut tasks = tokio::task::JoinSet::new();
        if let Some(ep) = &ep {
            for (id, own) in &plan.nodes {
                let relays = plan.relays.keys().map(|a| TransportAddr::Relay(url(a)));
                let addr = EndpointAddr::from_parts(*id, relays.chain(own.map(TransportAddr::Ip)));
                tasks.spawn(hub.clone().keep(ep.clone(), addr));
            }
            let (ep, hub) = (ep.clone(), hub.clone());
            tasks.spawn(async move {
                while let Some(incoming) = ep.accept().await {
                    let hub = hub.clone();
                    tokio::spawn(async move {
                        let Ok(conn) = incoming.await else { return };
                        let who = conn.remote_id().fmt_short();
                        println!("ness-link: {who} linked to us");
                        if let Err(e) = hub.carry(&conn, false).await {
                            hub.say(who, e);
                        }
                    });
                }
            });
        }
        let stopping = loop {
            let s = hub.report(ep.as_ref(), &plan, &text).to_string();
            let tmp = status.with_extension("new");
            fs::write(&tmp, s).and_then(|_| fs::rename(&tmp, &status)).map_err(|e| format!("{}: {e}", status.display()))?;
            tokio::select! { _ = sleep(Duration::from_secs(5)) => {}, _ = &mut stop => break true }
            let new = fs::read_to_string(&record).unwrap_or_default();
            if new != text && Plan::load(&new, &me) != plan {
                println!("ness-link: the record changed");
                break false;
            }
        };
        tasks.shutdown().await;
        if let Some(ep) = ep {
            let _ = timeout(Duration::from_secs(5), ep.close()).await;
        }
        if stopping {
            let _ = fs::remove_file(&status);
            return Ok(());
        }
    }
}

/// One line for people, exit code 0 when the link is running (also when it has nobody to link to).
pub fn status() -> Res<()> {
    let s: Value = fs::read(state("status.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).ok_or("not running")?;
    if now().saturating_sub(s["time"].as_u64().unwrap_or(0)) > 60 {
        return Err("not running (its last sign of life is older than a minute)".into());
    }
    let list = |k: &str| s[k].as_array().cloned().unwrap_or_default();
    let (relays, links, nodes) = (list("relays"), list("links"), s["nodes"].as_u64().unwrap_or(0));
    if s["open"] != true {
        println!("NESS link: idle, nobody to link to (the record: {}; none in .env)", s["record"].as_str().unwrap_or("?"));
        return Ok(());
    }
    let home = list("relay_in_use").iter().filter_map(|x| x.as_str().map(String::from)).collect::<Vec<_>>().join(", ");
    let home = match (relays.is_empty(), home.is_empty()) {
        (true, _) => "no relay set".to_string(),
        (_, true) => "no relay reached".to_string(),
        _ => format!("relay {home}"),
    };
    println!("NESS link: {} linked hub(s), {home}, {} relay(s) and {nodes} hub(s) known", links.len(), relays.len());
    if let (true, Some(t)) = (links.is_empty(), s["trouble"].as_str().filter(|t| !t.is_empty())) {
        println!("  last: {t}");
    }
    for l in links {
        let id: String = l["id"].as_str().unwrap_or("?").chars().take(10).collect();
        println!("  {id}  {}  {} s", l["via"].as_str().unwrap_or("connecting"), l["seconds"]);
    }
    Ok(())
}
