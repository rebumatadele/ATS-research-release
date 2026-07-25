# Phi-3 bilingual explanation adapter

## Model

- Base model: `microsoft/Phi-3-mini-4k-instruct`
- Adaptation: four-bit quantized low-rank adaptation
- LoRA rank: 16
- LoRA alpha: 32
- LoRA dropout: 0.05
- Training subset: 8,000 generated bilingual instruction rows
- Epochs: 2
- Optimiser steps: 1,000
- Effective batch size: 16
- Completion masking: prompt and padding labels set to `-100`

The release asset contains only the final adapter, tokenizer files, configuration, evaluation summary, chat template, and model card. It does not contain the Microsoft base-model weights, intermediate checkpoints, optimiser state, or raw CV data.

## Intended use

The adapter converts structured candidate-job evidence into an English or Amharic explanation. It is downstream of deterministic evidence extraction and matching. It is not an independent candidate evaluator and must not determine rejection, shortlisting, interview, or hiring.

## Validation

- Completed training: 1,000 optimiser steps
- Final logged training loss: 0.0193
- Final synthetic development loss: 0.0420
- Saved-adapter runtime verification: passed
- Controlled functional checks: 5 of 5 passed
- Manual output verification: completed by the first author for the predefined case

The functional check verifies model loading, schema-valid output, a bounded numeric score, and correct communication of matched and missing skills for one controlled input. It is not an independent human-panel evaluation of explanation quality.

## Training data

Training used generated bilingual instructions derived from the controlled project dataset. The loss therefore measures completion prediction on that generated distribution. No raw public CV documents are included in the model release.

## Limitations

- The adapter was not evaluated as an autonomous employment-decision model.
- Synthetic development loss does not establish human usefulness or real-world fairness.
- Generated explanations must be checked against the structured evidence displayed alongside them.
- The base model and adapter may produce unsupported or malformed text outside the validated prompt contract.

## Licence

The adapter is released subject to the base model's MIT licence and the project release terms. Users must obtain the base model separately from its original repository.
