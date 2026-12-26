"""UHE-PRNG gives what GRC's own https://www.grc.com/js/uheprng.js gives (run in Node: initState, hashString, 48 x random(256)),
and never leaves its range. python3 -I uheprng_test.py"""
import importlib.util, os

s = importlib.util.spec_from_file_location("prng", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nessentropy", "prng.py"))
prng = importlib.util.module_from_spec(s); s.loader.exec_module(prng)
GRC = {
    'NESS':
        'e537b0fff3412da7760f122ce7cabf3c172979b5b30ac6e346f296f5425983aa2216fe7f80e684ab39b29e682b5e22f4',
    'privateness is a human right':
        '017c7e5a3d8e65bb954b92e06304135910e1fafec88b7de08aff84e3928ad23308f0ff51c1aaa729eace737d76de362e',
    '  Emercoin 455669 é ':
        '7d7c68f54b89e8a8ec668dc8dafd4eddc742147740dadd55087949a80c31d0e932a1bff4e374f17e583c5e4d265d4ca9',
}
for seed, want in GRC.items():
    g = prng.UhePrng(); g.seed = seed
    assert bytes(g.generate(256, 48)).hex() == want, seed
print("ok   the same as GRC's own program")
for _ in range(400):
    g = prng.UhePrng()
    for _ in range(3):
        g.add_entropy(os.urandom(8).hex()); g.bytes(256)            # raises when a value is out of range
        assert all(33 <= ord(c) <= 126 for c in g.string(64))
print("ok   1200 rounds, every value in its range")
g.mash(0); assert all(0 <= g.mash("x%d" % i) < 1 for i in range(300000))
print("ok   300000 mixing steps, all below 1")
