# Portable GGUF Model

The PC/Linux-compatible GGUF is published as split GitHub Release assets because the full file is about 5.2 GB.

Release tag:

```text
gguf-q4-k-m
```

Model:

```text
jin_pure_ayah_9b_q4_k_m.gguf
```

Full SHA-256:

```text
ef914c3b5ff706f2a8744e31403eb0b174a2e5b32f678cd04db5a8faf9a1abf6
```

## Download And Reassemble

Because this repository is private, authenticate GitHub CLI first:

```bash
gh auth login
./scripts/download_gguf.sh
```

The script downloads:

```text
jin_pure_ayah_9b_q4_k_m.gguf.part-00
jin_pure_ayah_9b_q4_k_m.gguf.part-01
jin_pure_ayah_9b_q4_k_m.gguf.part-02
```

Then it reassembles and verifies:

```text
models/gguf/jin_pure_ayah_9b_q4_k_m.gguf
```

## Manual Reassembly

```bash
cat jin_pure_ayah_9b_q4_k_m.gguf.part-* > jin_pure_ayah_9b_q4_k_m.gguf
shasum -a 256 jin_pure_ayah_9b_q4_k_m.gguf
```
