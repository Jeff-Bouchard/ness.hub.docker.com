//! A relay is known by the checksum of its own certificate, not by a name or a certificate authority:
//! no DNS and nobody else's signature is involved, and the certificate has no end date that matters.
use iroh_relay::tls::CaTlsConfig;
use rustls::{
    CertificateError, DigitallySignedStruct, Error, SignatureScheme,
    client::danger::{HandshakeSignatureValid, ServerCertVerified, ServerCertVerifier},
    crypto::{CryptoProvider, verify_tls12_signature, verify_tls13_signature},
    pki_types::{CertificateDer, ServerName, UnixTime},
};
use sha2::{Digest, Sha256};
use std::{collections::BTreeMap, net::IpAddr, net::SocketAddr, sync::Arc};

pub type Pin = [u8; 32];

pub fn of(cert: &[u8]) -> String {
    data_encoding::HEXLOWER.encode(&Sha256::digest(cert))
}
pub fn parse(s: &str) -> Option<Pin> {
    data_encoding::HEXLOWER_PERMISSIVE.decode(s.as_bytes()).ok()?.try_into().ok()
}

#[derive(Debug)]
struct Pinned {
    relays: Vec<(IpAddr, Pin)>,
    provider: Arc<CryptoProvider>,
}

/// Accepts exactly the certificates in `relays`, each only at its own address.
pub fn only(relays: &BTreeMap<SocketAddr, Pin>) -> CaTlsConfig {
    let relays: Vec<_> = relays.iter().map(|(a, p)| (a.ip(), *p)).collect();
    CaTlsConfig::custom_server_cert_verifier(Arc::new(move |provider| {
        Ok(Arc::new(Pinned { relays: relays.clone(), provider }))
    }))
}

impl ServerCertVerifier for Pinned {
    fn verify_server_cert(
        &self,
        cert: &CertificateDer<'_>,
        _chain: &[CertificateDer<'_>],
        name: &ServerName<'_>,
        _ocsp: &[u8],
        _now: UnixTime,
    ) -> Result<ServerCertVerified, Error> {
        let seen: Pin = Sha256::digest(cert).into();
        let here = match name {
            ServerName::IpAddress(ip) => IpAddr::from(*ip),
            _ => return Err(Error::InvalidCertificate(CertificateError::NotValidForName)),
        };
        if self.relays.contains(&(here, seen)) {
            return Ok(ServerCertVerified::assertion());
        }
        eprintln!("ness-link: refused the relay at {here}: its certificate is {}, not the expected one", of(cert));
        Err(Error::InvalidCertificate(CertificateError::ApplicationVerificationFailure))
    }
    // the relay must also prove that it holds the certificate's key
    fn verify_tls12_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, Error> {
        verify_tls12_signature(message, cert, dss, &self.provider.signature_verification_algorithms)
    }
    fn verify_tls13_signature(
        &self,
        message: &[u8],
        cert: &CertificateDer<'_>,
        dss: &DigitallySignedStruct,
    ) -> Result<HandshakeSignatureValid, Error> {
        verify_tls13_signature(message, cert, dss, &self.provider.signature_verification_algorithms)
    }
    fn supported_verify_schemes(&self) -> Vec<SignatureScheme> {
        self.provider.signature_verification_algorithms.supported_schemes()
    }
}
