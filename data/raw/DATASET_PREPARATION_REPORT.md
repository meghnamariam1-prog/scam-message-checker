# Dataset preparation report — seven-class scam detection

## 1. Source file
- File: `synthetic_audited_hi_en.csv`
- Rows / columns: 1068 / 9
- Languages: {'hinglish': 639, 'en': 262, 'hi': 167}
- Existing source categories: {'none': 531, 'electricity_bill': 80, 'courier_customs': 79, 'job_offer': 78, 'lottery': 77, 'loan_offer': 76, 'fake_bank_otp': 75, 'fake_kyc': 70, 'unknown': 2}
- Generator metadata: {'groq/openai/gpt-oss-120b': 700, 'gemini/gemini-3.5-flash-lite': 358, 'gemini/gemini-3.7-flash': 10}
- Original audit-action counts: {'unreviewed': 923, 'keep': 110, 'flip': 35}

**Data provenance warning:** all records in this source file have synthetic generator metadata. This is not an independent real-world SMS corpus. The `audit_action` field shows that most records are unreviewed; do not describe the entire dataset as human-verified.

## 2. Final seven-class mapping

| Final target label | Source category / decision |
|---|---|
| `genuine` | `none` |
| `kyc_update` | `fake_kyc` + 10 messages moved from `fake_bank_otp` |
| `fake_job` | `job_offer` |
| `lottery` | `lottery` + 2 messages moved from `fake_bank_otp` |
| `parcel` | `courier_customs` + 1 message moved from `fake_bank_otp` |
| `loan` | `loan_offer` |
| `fake_bank` | 52 remaining relevant messages from `fake_bank_otp` |

## 3. Exclusions and manual reclassification
- Excluded all 80 `electricity_bill` records.
- Excluded 2 `unknown` records.
- Reviewed all 75 records currently tagged `fake_bank_otp` at message level:
  - 52 retained as `fake_bank`.
  - 10 moved to `kyc_update`.
  - 2 moved to `lottery`.
  - 1 moved to `parcel`.
  - 10 excluded: 4 electricity/utility, 5 telecom/phone-bill/mobile-recharge, and 1 generic OTP request without enough evidence for one of the seven labels.

The complete row-level decision trail is in `source_label_mapping_audit.csv`.

## 4. Mapped base distribution before new synthesis

| target_label   |   count |
|:---------------|--------:|
| fake_bank      |      52 |
| fake_job       |      78 |
| genuine        |     531 |
| kyc_update     |      80 |
| loan           |      76 |
| lottery        |      79 |
| parcel         |      80 |

Mapped base rows: **976**.

## 5. Synthetic additions

To bring the six scam classes to 80 examples each, 35 new examples were added:
- `fake_bank`: 28
- `fake_job`: 2
- `lottery`: 1
- `loan`: 4

No additional examples were added to `genuine`, `kyc_update`, or `parcel`.

These are explicitly marked `source_type=new_synthetic` and `label_review_status=synthetic_not_human_verified`. They are not real messages and should not be used as evidence of real-world performance.

## 6. Final training dataset

Rows: **1011**.

| target_label   |   count |
|:---------------|--------:|
| genuine        |     531 |
| kyc_update     |      80 |
| fake_bank      |      80 |
| lottery        |      80 |
| parcel         |      80 |
| fake_job       |      80 |
| loan           |      80 |

### Language distribution by class

| target_label   |   en |   hi |   hinglish |
|:---------------|-----:|-----:|-----------:|
| fake_bank      |   25 |   20 |         35 |
| fake_job       |   22 |   11 |         47 |
| genuine        |  136 |   80 |        315 |
| kyc_update     |   19 |   11 |         50 |
| loan           |   19 |   16 |         45 |
| lottery        |   18 |   15 |         47 |
| parcel         |   20 |   15 |         45 |

## 7. Important modelling / evaluation cautions
1. The source corpus is synthetic. A held-out split from it measures performance on held-out synthetic examples, not necessarily on real forwarded messages.
2. Keep all 35 newly synthesised examples in training only; do not put them in validation or test.
3. Split existing examples carefully and avoid near-duplicate/template leakage. The source file has no explicit template-family identifier, so a random split can still be optimistic.
4. The final training distribution has 531 genuine messages versus 80 in each scam class. Use class-weighted loss or an appropriate sampler; do not assume the class counts are balanced overall.
5. `message_text` retains the original language. If the deployed classifier receives Sarvam-translated English text, create training inputs using the same translation pipeline before fine-tuning, or explicitly choose a multilingual original-text classifier. Do not train on one text representation and deploy on another.
6. Keep the original CSV unchanged. The training file deliberately uses one `target_label` column; the source mapping and provenance remain in the separate audit file.

## 8. Files
- `training_dataset.csv`: final mapped dataset plus 35 new synthetic examples.
- `source_label_mapping_audit.csv`: mapping / exclusion decision for every original source row.
- `synthetic_additions.csv`: only the 35 newly created messages.
- `class_distribution.csv`: final label counts.
- `class_language_distribution.csv`: final label-by-language counts.
