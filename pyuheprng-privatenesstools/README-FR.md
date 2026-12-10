# pyuheprng-privatenesstools — le plancher d'entropie

[English](README.md)

UHE-PRNG (générateur pseudo-aléatoire à ultra-haute entropie, Steve Gibson / GRC) et
RC4OK (la variante RC4 d'Emercoin, Khovayko/Schelkunov) tournent côte à côte sur un
accumulateur SHA3-512 (Secure Hash Algorithm 3, 512 bits). Le résultat est mélangé au
réservoir du noyau par `/dev/random`. **Rien n'est injecté tant qu'Emercoin Core ne
répond pas en RPC (appel de procédure à distance).**

## Fonctionnement

1. `entrypoint.sh` exécute `ness_entropy.py check` et refuse de démarrer si un test
   échoue : KAT (test à réponse connue) RC4OK 64/64 contre `emercoin/rc4ok`, les deux
   vecteurs de clés de sauvegarde héritées, 48/48 cases UHE-PRNG, la liaison de la
   graine et quatre contrôles négatifs qui doivent rejeter.
2. `entropy-feed.py` boucle toutes les `ENTROPY_INTERVAL` secondes :
   * `getblockcount` sur Emercoin Core, authentification par cookie (`/data/.cookie`, lecture seule) ;
   * `nessentropy.generate_seed()` → `verify()` doit atteindre le niveau `seed-bound` ;
   * la graine est écrite dans `/dev/random` (mélangée, non créditée — aucune capacité requise) ;
   * `/tmp/nessentropy/status.json` reçoit le reçu et le verdict. Jamais la graine ni le témoin.
3. `healthcheck.sh` n'est vert que si l'état est récent, qu'Emercoin a répondu, que le
   verdict est `seed-bound` et que la graine a atteint `/dev/random`.

PrivatenessTools est installé comme l'outil en ligne de commande qu'il est :

```bash
docker exec -it pyuheprng-privatenesstools python3 /app/privatenesstools/ness_entropy.py check
```

## Sources

PyUHEPRNG `9039965a29f505383a1eb3b9ce274c3a3375c718`, PrivatenessTools
`66ded9e3069fdeb7824ecfe27ae97b68b177aa64`. La construction intègre `nessentropy/`
(une seule copie) dans les deux, applique `privatenesstools-entropy.patch`, remplace
`lib/prng.py` de PyUHEPRNG par le module `NessKeys/Prng.py` corrigé et exécute
`ness_entropy.py check` ; un échec fait échouer la construction. Détails :
[ENTROPY-FIX.md](ENTROPY-FIX.md) (en anglais).

## Ce qui a changé

L'ancienne image ne pouvait pas devenir saine : `server.py` écrit des fichiers et ne
sert aucun HTTP, `privatenesstools.server` n'existe pas, le réensemenceur appelait un
`/reseed` inexistant, supervisord écrivait ses journaux sur un système de fichiers en
lecture seule, et `EMERCOIN_PASS=rpcpassword` était un mot de passe par défaut intégré.
Tout cela est retiré. Les ports 5000/8888 ne sont plus exposés.

## Vérifié (2026-12-03)

Contre un vrai Emercoin Core 0.8.5 (l'archive de `emercoin-core/` de ce dépôt), racine
en lecture seule : cinq cycles `seed-bound`, 64 octets injectés chacun, santé Docker
`healthy`. Emercoin Core arrêté : rien d'injecté, santé en échec.
Non vérifié ici : arm64/armv7, nœud Emercoin avec de vrais pairs.
