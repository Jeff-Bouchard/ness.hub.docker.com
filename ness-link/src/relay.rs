//! The relay: where two hubs that cannot reach each other meet. It passes on sealed packets; it cannot
//! read them, and it cannot forge a NESS block. It does see which ids talk, from where and how much.
use crate::{Res, pin, settings::*, stop_signal};
use iroh_relay::server::{
    Access, AccessControl, CertConfig, ClientRateLimit, ClientRequest, ConnectionId, QuicConfig, RelayConfig, Server,
    ServerConfig, TlsConfig,
};
use rustls::pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer};
use std::{
    net::{Ipv4Addr, SocketAddr},
    num::NonZeroU32,
    sync::{
        Arc,
        atomic::{AtomicUsize, Ordering},
    },
};

/// Sent by every ness-link. Not a secret: it keeps programs that are not ness-link from settling here.
pub const TOKEN: &str = "privateness.network";
const BYTES_PER_SECOND: u32 = 512 * 1024; // of one hub; a NESS block is a few hundred bytes
const BURST: u32 = 4 * 1024 * 1024;

#[derive(Debug)]
struct Door {
    inside: AtomicUsize,
    room: usize,
}
impl AccessControl for Door {
    async fn on_connect(&self, r: &ClientRequest) -> Access {
        let no = |why: &str| Access::Deny { reason: Some(why.into()) };
        if r.auth_token().as_deref() != Some(TOKEN) {
            return no("this relay serves NESS hubs only");
        }
        if self.inside.fetch_add(1, Ordering::SeqCst) >= self.room {
            self.inside.fetch_sub(1, Ordering::SeqCst);
            return no("this relay is full");
        }
        Access::Allow
    }
    fn on_disconnect(&self, _id: iroh::EndpointId, _c: ConnectionId) {
        self.inside.fetch_sub(1, Ordering::SeqCst);
    }
}

/// The relay's certificate and key, made on this machine once. Its checksum is what hubs pin.
pub fn certificate() -> Res<(Vec<u8>, Vec<u8>)> {
    let key = once(&state("relay.key"), || rcgen::KeyPair::generate().expect("a new key").serialize_der())?;
    let made = || -> Res<Vec<u8>> {
        let pair = rcgen::KeyPair::try_from(key.as_slice())?;
        let mut p = rcgen::CertificateParams::new(vec!["ness-relay".to_string()])?;
        p.not_before = rcgen::date_time_ymd(2025, 1, 1);
        p.not_after = rcgen::date_time_ymd(2099, 1, 1);
        Ok(p.self_signed(&pair)?.der().to_vec())
    };
    let path = state("relay.crt");
    let cert = if path.exists() { std::fs::read(&path)? } else { let c = made()?; once(&path, || c)? };
    Ok((cert, key))
}

pub async fn run() -> Res<()> {
    let port = env_port("NESS_RELAY_PORT", 46670)?;
    let room = env("NESS_RELAY_ROOM", "500").parse().map_err(|_| "NESS_RELAY_ROOM is not a number")?;
    let (cert, key) = certificate()?;
    let id = pin::of(&cert);
    let tls = rustls::ServerConfig::builder_with_provider(iroh_relay::tls::default_provider())
        .with_safe_default_protocol_versions()?
        .with_no_client_auth()
        .with_single_cert(vec![CertificateDer::from(cert)], PrivateKeyDer::from(PrivatePkcs8KeyDer::from(key)))?;
    // one number: TCP for the relay itself, UDP to tell a hub which address its router gives it
    let here = SocketAddr::from((Ipv4Addr::UNSPECIFIED, port));
    let mut r = RelayConfig::new((Ipv4Addr::LOCALHOST, 0));
    r.tls = Some(TlsConfig::new(here, CertConfig::Manual { server_config: tls }));
    let mut limit = ClientRateLimit::new(NonZeroU32::new(BYTES_PER_SECOND).unwrap());
    limit.max_burst_bytes = NonZeroU32::new(BURST);
    r.limits.client_rx = Some(limit);
    r.access = Arc::new(Door { inside: AtomicUsize::new(0), room });
    let mut c = ServerConfig::default();
    c.relay = Some(r);
    c.quic = Some(QuicConfig::new(here));
    let server = Server::spawn(c).await.map_err(|e| format!("the relay could not start on port {port}: {e:#}"))?;
    println!("ness-link: relay on port {port} (TCP and UDP), for up to {room} hubs; hubs reach it as");
    println!("ness-link:   NESS_LINK_RELAYS=<this machine's public address>:{port}/{id}");
    stop_signal().await;
    server.shutdown().await.map_err(|e| format!("{e:#}").into())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn knock(token: Option<&str>) -> ClientRequest {
        let mut r = http::Request::builder().uri("/relay");
        if let Some(t) = token {
            r = r.header("Authorization", format!("Bearer {t}"));
        }
        let id = iroh::SecretKey::generate().public();
        ClientRequest::new(id, Default::default(), r.body(()).unwrap().into_parts().0)
    }

    #[tokio::test]
    async fn only_ness_hubs_and_only_as_many_as_there_is_room_for() {
        let door = Door { inside: AtomicUsize::new(0), room: 1 };
        assert!(matches!(door.on_connect(&knock(None)).await, Access::Deny { .. }));
        assert!(matches!(door.on_connect(&knock(Some("else"))).await, Access::Deny { .. }));
        let first = knock(Some(TOKEN));
        assert!(matches!(door.on_connect(&first).await, Access::Allow));
        assert!(matches!(door.on_connect(&knock(Some(TOKEN))).await, Access::Deny { .. }));
        door.on_disconnect(first.endpoint_id(), first.connection_id());
        assert!(matches!(door.on_connect(&knock(Some(TOKEN))).await, Access::Allow));
    }
}
