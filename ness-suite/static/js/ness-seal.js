/* NESS sealing: what leaves this device is sealed here first (see sealed.py for the format).
 *
 *   ns1.  AES-256-GCM under a key that stays on this device or in a link's # part
 *   nm1.  mail, sealed by the server to this mailbox's public key; only this browser opens it
 */
(function (global) {
  "use strict";
  var enc = new TextEncoder(), dec = new TextDecoder();

  function need() {
    if (!global.crypto || !crypto.subtle || !crypto.getRandomValues) {
      throw new Error("Nothing can be sealed on this page. Open it over https, or on the machine itself.");
    }
  }
  function b64u(buf) {
    var u = new Uint8Array(buf), s = "";
    for (var i = 0; i < u.length; i += 8192) s += String.fromCharCode.apply(null, u.subarray(i, i + 8192));
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  function unb64u(text) {
    var bin = atob(String(text).replace(/-/g, "+").replace(/_/g, "/"));
    var u = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }
  function join() {
    var n = 0, at = 0, i;
    for (i = 0; i < arguments.length; i++) n += arguments[i].byteLength;
    var out = new Uint8Array(n);
    for (i = 0; i < arguments.length; i++) { out.set(new Uint8Array(arguments[i]), at); at += arguments[i].byteLength; }
    return out;
  }
  async function aes(key, uses) {
    if (typeof key === "string") key = unb64u(key);
    if (key instanceof Uint8Array || key instanceof ArrayBuffer) {
      return crypto.subtle.importKey("raw", key, { name: "AES-GCM" }, false, uses);
    }
    return key;
  }
  function newKey() { need(); return b64u(crypto.getRandomValues(new Uint8Array(32))); }

  /* Bytes in, nonce and ciphertext out. `label` ties the text to its place, so it can't be moved. */
  async function sealBytes(key, bytes, label) {
    need();
    var iv = crypto.getRandomValues(new Uint8Array(12));
    var ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv: iv, additionalData: enc.encode(label || "") },
      await aes(key, ["encrypt"]), bytes);
    return join(iv, ct);
  }
  async function openBytes(key, sealed, label) {
    need();
    var u = new Uint8Array(sealed);
    return crypto.subtle.decrypt({ name: "AES-GCM", iv: u.slice(0, 12), additionalData: enc.encode(label || "") },
      await aes(key, ["decrypt"]), u.slice(12));
  }
  async function seal(key, value, label) {
    return "ns1." + b64u(await sealBytes(key, enc.encode(JSON.stringify(value)), label));
  }
  async function open(key, sealed, label) {
    if (typeof sealed !== "string" || sealed.indexOf("ns1.") !== 0) throw new Error("Not sealed");
    return JSON.parse(dec.decode(await openBytes(key, unb64u(sealed.slice(4)), label)));
  }

  /* One key pair per mailbox, or per call. The private half is kept as PKCS#8, base64url. */
  async function newPair() {
    need();
    var pair = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
    return {
      publicKey: b64u(await crypto.subtle.exportKey("raw", pair.publicKey)),
      privateKey: b64u(await crypto.subtle.exportKey("pkcs8", pair.privateKey))
    };
  }
  async function sharedKey(privateKey, theirPublic, salt, info) {
    need();
    var curve = { name: "ECDH", namedCurve: "P-256" };
    var mine = await crypto.subtle.importKey("pkcs8", unb64u(privateKey), curve, false, ["deriveBits"]);
    var theirs = await crypto.subtle.importKey("raw", typeof theirPublic === "string" ? unb64u(theirPublic) : theirPublic, curve, false, []);
    var bits = await crypto.subtle.deriveBits({ name: "ECDH", public: theirs }, mine, 256);
    var base = await crypto.subtle.importKey("raw", bits, "HKDF", false, ["deriveKey"]);
    return crypto.subtle.deriveKey({ name: "HKDF", hash: "SHA-256", salt: salt, info: enc.encode(info) },
      base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  }
  async function openMail(pair, sealed) {
    if (typeof sealed !== "string" || sealed.indexOf("nm1.") !== 0) throw new Error("Not sealed");
    var raw = unb64u(sealed.slice(4)), point = raw.slice(0, 65);
    var key = await sharedKey(pair.privateKey, point, join(point, unb64u(pair.publicKey)), "ness-mail-v1");
    return JSON.parse(dec.decode(await openBytes(key, raw.slice(65), "ness-mail-v1")));
  }

  /* Last look before anything leaves: the same coarse test the server makes. */
  function looksClear(bytes) {
    var u = new Uint8Array(bytes).subarray(0, 65536), text = 0, seen = new Uint8Array(256), kinds = 0;
    if (u.length < 28) return true;
    for (var i = 0; i < u.length; i++) {
      if ((u[i] >= 32 && u[i] < 127) || u[i] === 9 || u[i] === 10 || u[i] === 13) text++;
      if (!seen[u[i]]) { seen[u[i]] = 1; kinds++; }
    }
    return text > 0.8 * u.length || (u.length >= 256 && kinds < 100);
  }
  function mustBeSealed(bytes) {
    if (looksClear(bytes)) throw new Error("Stopped: this was about to leave the device unsealed. Nothing was sent.");
    return bytes;
  }

  global.NessSeal = {
    newKey: newKey, seal: seal, open: open, sealBytes: sealBytes, openBytes: openBytes,
    newPair: newPair, sharedKey: sharedKey, openMail: openMail,
    looksClear: looksClear, mustBeSealed: mustBeSealed, b64u: b64u, unb64u: unb64u, join: join
  };
})(typeof window !== "undefined" ? window : globalThis);
