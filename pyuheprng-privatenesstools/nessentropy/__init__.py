"""
nessentropy — the PrivateNess entropy suite.

    from nessentropy import generate_seed, verify, format_indicator

Vendored identically into github.com/ness-network/pyuheprng and
github.com/NESS-Network/PrivatenessTools so there is ONE implementation and
one set of known-answer tests, not two drifting copies.

    prng.py         UHE-PRNG (GRC), port defects corrected
    rc4ok.py        RC4OK (Khovayko/Schelkunov), ported from emercoin/rc4ok
    entropy.py      the suite: both generators over a SHA3-512 accumulator,
                    plus the attestation and its verifier
    legacy_prng.py  FROZEN pre-fix copy, for restoring old backups only
"""

from .entropy import (                      # noqa: F401
    EntropySuite, generate_seed, verify, format_indicator,
    DOMAIN, RECEIPT_VERSION,
)
from .prng import UhePrng                   # noqa: F401
from .rc4ok import Rc4Ok                    # noqa: F401
from .legacy_prng import LegacyUhePrng, key_from_seed_legacy   # noqa: F401

__version__ = "1.0.0"
__all__ = [
    "EntropySuite", "generate_seed", "verify", "format_indicator",
    "UhePrng", "Rc4Ok", "LegacyUhePrng", "key_from_seed_legacy",
    "DOMAIN", "RECEIPT_VERSION", "__version__",
]
