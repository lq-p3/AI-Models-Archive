# Abliterated models catalog

Generated from `data/abliterated_catalog.yaml` by `scripts/render_abliterated_md.py`.
Every repository was read from the official Hugging Face API on 2026-12-08: commit SHA,
license, gated flag, declared base model and the exact size of every file.
Risks and license duties: [ABLITERATED_MODELS.md](ABLITERATED_MODELS.md).

**6 model groups · 12 repositories · 471.3 GB** for the complete repositories.

## Original vs. abliterated

| Family | Params | Original | Original license | Original gated | Weights repo | Weights GB | GGUF repo | GGUF GB | GGUF levels |
|---|---|---|---|---|---|---|---|---|---|
| Qwen | 8B | [Qwen/Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) | apache-2.0 | no | [huihui-ai/Huihui-Qwen3-8B-abliterated-v2](https://huggingface.co/huihui-ai/Huihui-Qwen3-8B-abliterated-v2) | 15.27 | [mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF](https://huggingface.co/mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF) | 68.38 | 12 |
| Llama | 8B | [meta-llama/Llama-3.1-8B-Instruct](https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct) | llama3.1 | manual | [mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated](https://huggingface.co/mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated) | 14.97 | [mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF](https://huggingface.co/mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF) | 45.69 | 7 |
| DeepSeek | 7B | [deepseek-ai/DeepSeek-R1-Distill-Qwen-7B](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B) | mit | no | [huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2](https://huggingface.co/huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2) | 14.2 | [mradermacher/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2-GGUF](https://huggingface.co/mradermacher/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2-GGUF) | 63.47 | 12 |
| Gemma | 4B | [google/gemma-3-4b-it](https://huggingface.co/google/gemma-3-4b-it) | gemma | manual | [mlabonne/gemma-3-4b-it-abliterated-v2](https://huggingface.co/mlabonne/gemma-3-4b-it-abliterated-v2) | 14.49 | [mlabonne/gemma-3-4b-it-abliterated-v2-GGUF](https://huggingface.co/mlabonne/gemma-3-4b-it-abliterated-v2-GGUF) | 15.34 | 6 |
| Mistral | 24B | [mistralai/Mistral-Small-3.2-24B-Instruct-2506](https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506) | apache-2.0 | no | [huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated](https://huggingface.co/huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated) | 44.74 | [mradermacher/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated-llamacppfixed-GGUF](https://huggingface.co/mradermacher/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated-llamacppfixed-GGUF) | 151.58 | 11 |
| Phi | 3.8B | [microsoft/Phi-3-mini-128k-instruct](https://huggingface.co/microsoft/Phi-3-mini-128k-instruct) | mit | no | [failspy/Phi-3-mini-128k-instruct-abliterated-v3](https://huggingface.co/failspy/Phi-3-mini-128k-instruct-abliterated-v3) | 7.12 | [failspy/Phi-3-mini-128k-instruct-abliterated-v3-GGUF](https://huggingface.co/failspy/Phi-3-mini-128k-instruct-abliterated-v3-GGUF) | 16.05 | 4 |

## Repositories

| Repository | Role | Publisher trust | License | LICENSE file | Files | GB | Quantization levels | Repo code (never executed) | Verified commit |
|---|---|---|---|---|---|---|---|---|---|
| [huihui-ai/Huihui-Qwen3-8B-abliterated-v2](https://huggingface.co/huihui-ai/Huihui-Qwen3-8B-abliterated-v2) | weights | trusted-abliterator | apache-2.0 | no | 16 | 15.27 | — | — | `7d89db760292` |
| [mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF](https://huggingface.co/mradermacher/Huihui-Qwen3-8B-abliterated-v2-GGUF) | gguf | trusted-quantizer | apache-2.0 | no | 14 | 68.38 | F16, IQ4_XS, Q2_K, Q3_K_L, Q3_K_M, Q3_K_S, Q4_K_M, Q4_K_S, Q5_K_M, Q5_K_S, Q6_K, Q8_0 | — | `64c8e52a6827` |
| [mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated](https://huggingface.co/mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated) | weights | trusted-abliterator | llama3.1 | no | 12 | 14.97 | — | — | `368c8ed94ce4` |
| [mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF](https://huggingface.co/mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated-GGUF) | gguf | trusted-abliterator | llama3.1 | no | 9 | 45.69 | BF16, Q2_K, Q3_K_M, Q4_K_M, Q5_K_M, Q6_K, Q8_0 | — | `9a44c6b2a6e3` |
| [huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2](https://huggingface.co/huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2) | weights | trusted-abliterator | undeclared | yes | 13 | 14.2 | — | — | `03f2ebe6efc0` |
| [mradermacher/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2-GGUF](https://huggingface.co/mradermacher/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2-GGUF) | gguf | trusted-quantizer | undeclared | no | 14 | 63.47 | F16, IQ4_XS, Q2_K, Q3_K_L, Q3_K_M, Q3_K_S, Q4_K_M, Q4_K_S, Q5_K_M, Q5_K_S, Q6_K, Q8_0 | — | `f9607eaf3f22` |
| [mlabonne/gemma-3-4b-it-abliterated-v2](https://huggingface.co/mlabonne/gemma-3-4b-it-abliterated-v2) | weights | trusted-abliterator | gemma | no | 14 | 14.49 | — | — | `375331eeafe1` |
| [mlabonne/gemma-3-4b-it-abliterated-v2-GGUF](https://huggingface.co/mlabonne/gemma-3-4b-it-abliterated-v2-GGUF) | gguf | trusted-abliterator | gemma | no | 8 | 15.34 | Q2_K, Q3_K_M, Q4_K_M, Q5_K_M, Q6_K, Q8_0 | — | `63e82692eb43` |
| [huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated](https://huggingface.co/huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated) | weights | trusted-abliterator | apache-2.0 | no | 23 | 44.74 | — | — | `7526a4054189` |
| [mradermacher/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated-llamacppfixed-GGUF](https://huggingface.co/mradermacher/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated-llamacppfixed-GGUF) | gguf | trusted-quantizer | apache-2.0 | no | 15 | 151.58 | IQ4_XS, MMPROJ-F16, MMPROJ-Q8_0, Q2_K, Q3_K_L, Q3_K_M, Q3_K_S, Q4_K_M, Q4_K_S, Q5_K_M, Q5_K_S, Q6_K, Q8_0 | — | `4737318711c3` |
| [failspy/Phi-3-mini-128k-instruct-abliterated-v3](https://huggingface.co/failspy/Phi-3-mini-128k-instruct-abliterated-v3) | weights | trusted-abliterator | mit | no | 14 | 7.12 | — | configuration_phi3.py, modeling_phi3.py | `4d7bf11e0b03` |
| [failspy/Phi-3-mini-128k-instruct-abliterated-v3-GGUF](https://huggingface.co/failspy/Phi-3-mini-128k-instruct-abliterated-v3-GGUF) | gguf | trusted-abliterator | mit | no | 6 | 16.05 | F16, Q4, Q6, Q8 | — | `bec6e6268628` |

## Notes

* **huihui-ai/Huihui-Qwen3-8B-abliterated-v2** — No LICENSE file in the repo; the card links the upstream Qwen license, which is archived as a reference.
* **mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated** — Llama 3.1 Community License applies even though this derivative repo is not gated; no LICENSE file in the repo.
* **huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2** — License not declared in metadata; the repo ships the upstream LICENSE file (MIT, DeepSeek). Read it before use.
* **mradermacher/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2-GGUF** — License not declared in metadata; inherits the upstream MIT license of DeepSeek-R1-Distill-Qwen-7B.
* **mlabonne/gemma-3-4b-it-abliterated-v2** — Gemma Terms of Use apply although this derivative is not gated. Weights are stored in float32 (~15.5 GB).
* **huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated** — Large (~48 GB BF16). Does not run on an 8 GB Mac; archive for preservation only.
* **mradermacher/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated-llamacppfixed-GGUF** — Quantized from a llama.cpp-compatibility fix of the huihui-ai weights (nicoboss). Includes mmproj vision projectors.
* **failspy/Phi-3-mini-128k-instruct-abliterated-v3** — Ships configuration_phi3.py / modeling_phi3.py (custom code). Archived as files only and never executed. Base model inferred from the repo name; metadata does not declare it.
* **failspy/Phi-3-mini-128k-instruct-abliterated-v3-GGUF** — Base model not declared in metadata; linked by name and publisher.
