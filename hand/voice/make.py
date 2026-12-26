"""Makes the spoken sentences of the install page from hand/words.*: hand/voice/<language>/<key>.mp3
Offline: the Kokoro voice (Apache 2.0) on this machine, no text goes anywhere. Only sentences that changed
are made again. Needs ffmpeg, and: pip install kokoro-onnx soundfile

    python3 hand/voice/make.py <folder with kokoro-v1.0.onnx and voices-v1.0.bin> [--check]"""
import hashlib, json, pathlib, re, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
VOICE = {"en": ("af_heart", "en-us"), "fr": ("ff_siwis", "fr-fr")}
SPOKEN = r"setup\.(now|do)|rest|chain|password|press|\d(\.5)?(\.now|\.what)?|skip|later|wait|busy|proven|stop(\.do|\.log)?|done(\.do|\.open|\.again)?|part|lost(\.do)?"


def sentences(lang):
    for l in (HERE.parent / ("words." + lang)).read_text("utf-8").splitlines():
        k, _, v = l.partition("=")
        if re.fullmatch(SPOKEN, k):
            yield k, v.rstrip(" :") + ("" if v[-1:] in ".?!" else ".")


def stamp(lang):
    return {k: hashlib.sha256(("2" + VOICE[lang][0] + v).encode()).hexdigest()[:16] for k, v in sentences(lang)}


if "--check" in sys.argv:
    bad = [l for l in VOICE if json.loads((HERE / l / "made.json").read_text()) != stamp(l) or any(not (HERE / l / (k + ".mp3")).is_file() for k in stamp(l))]
    sys.exit("hand/voice: run make.py again for " + ", ".join(bad) if bad else 0)

import soundfile
from kokoro_onnx import Kokoro
M = pathlib.Path(sys.argv[1]); K = Kokoro(str(M / "kokoro-v1.0.onnx"), str(M / "voices-v1.0.bin"))


def speak(lang, text, out, speed=0.95):
    sounds = re.sub(r"\([a-z-]+\)", "", K.tokenizer.phonemize(text.replace("Git ", "Guite ") if lang == "fr" else text, VOICE[lang][1]))     # "(en)", "(fr)": marks around foreign words, not to be said
    a, r = K.create(sounds, voice=VOICE[lang][0], speed=speed, lang=VOICE[lang][1], is_phonemes=True)
    with tempfile.NamedTemporaryFile(suffix=".wav") as w:
        soundfile.write(w.name, a, r)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", w.name, "-af", "loudnorm=I=-18:TP=-2", "-ar", "24000", "-ac", "1", "-b:a", "40k",
                        "-map_metadata", "-1", str(out)], check=True)


if __name__ == "__main__":
    for lang in VOICE:
        d = HERE / lang; d.mkdir(exist_ok=True); made = d / "made.json"
        old = json.loads(made.read_text()) if made.exists() else {}
        new = stamp(lang)
        for k, v in sentences(lang):
            if old.get(k) != new[k] or not (d / (k + ".mp3")).exists():
                speak(lang, v, d / (k + ".mp3")); print(lang, k)
        for f in d.glob("*.mp3"):
            if f.name[:-4] not in new: f.unlink()
        made.write_text(json.dumps(new, indent=0, sort_keys=True) + "\n")
