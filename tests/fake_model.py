"""Fabrique une minuscule archive Marian/OPUS factice (poids aléatoires) pour tester
la chaîne décompression -> conversion -> traduction, sans le vrai modèle."""
import io, os, sys, zipfile
import numpy as np
import sentencepiece as spm

out_zip = sys.argv[1]
tmp = "/tmp/fakemarian"; os.makedirs(tmp, exist_ok=True)
corpus = os.path.join(tmp, "c.txt")
with open(corpus, "w") as f:
    for i in range(300):
        f.write("le témoin a été entendu par la police le 12 novembre 2026 à Charleroi\n")
        f.write("de getuige werd door de politie verhoord op 12 november in Gent\n")
spm.SentencePieceTrainer.train(input=corpus, model_prefix=os.path.join(tmp, "m"), vocab_size=40,
                               character_coverage=1.0, model_type="unigram")
sp = spm.SentencePieceProcessor(model_file=os.path.join(tmp, "m.model"))
pieces = ["</s>", "<unk>"] + [sp.id_to_piece(i) for i in range(sp.get_piece_size())
                              if sp.id_to_piece(i) not in ("<unk>", "<s>", "</s>")]
V, D, F = len(pieces), 16, 32
rng = np.random.default_rng(0)
W = {}
def lin(name, i, o):
    W[name.replace("#", "W")] = rng.normal(0, .2, (i, o)).astype(np.float32)
    W[name.replace("#", "b")] = np.zeros((1, o), np.float32)
def ln(name):
    W[name + "_ln_scale"] = np.ones((1, D), np.float32); W[name + "_ln_bias"] = np.zeros((1, D), np.float32)
W["Wemb"] = rng.normal(0, .2, (V, D)).astype(np.float32)
for side in ("encoder", "decoder"):
    s = f"{side}_l1"
    atts = ["self"] + (["context"] if side == "decoder" else [])
    for a in atts:
        for x in "qkvo":
            lin(f"{s}_{a}_#{x}", D, D)
        ln(f"{s}_{a}_Wo")
    lin(f"{s}_ffn_#1", D, F); lin(f"{s}_ffn_#2", F, D); ln(f"{s}_ffn_ffn")
W["decoder_ff_logit_out_b"] = np.zeros((1, V), np.float32)
cfg = """type: transformer
enc-depth: 1
dec-depth: 1
transformer-heads: 2
transformer-ffn-activation: relu
transformer-preprocess: ""
transformer-postprocess: dan
transformer-postprocess-emb: d
transformer-decoder-autoreg: self-attention
transformer-no-projection: false
transformer-guided-alignment-layer: last
"""
W["special:model.yml"] = np.frombuffer(cfg.encode() + b"\0", dtype=np.int8)
buf = io.BytesIO(); np.savez(buf, **W)
vocab = "".join(f'"{p}": {i}\n' if not p.isalnum() else f"{p}: {i}\n" for i, p in enumerate(pieces))
dec = "models:\n  - opus.fake.npz\nvocabs:\n  - opus.fake.vocab.yml\n  - opus.fake.vocab.yml\nbeam-size: 4\n"
with zipfile.ZipFile(out_zip, "w") as z:
    z.writestr("opus.fake.npz", buf.getvalue())
    z.writestr("opus.fake.vocab.yml", vocab)
    z.writestr("decoder.yml", dec)
    z.write(os.path.join(tmp, "m.model"), "source.spm")
    z.write(os.path.join(tmp, "m.model"), "target.spm")
    z.writestr("README.md", "# fake model for tests\n")
print("ok", V)
