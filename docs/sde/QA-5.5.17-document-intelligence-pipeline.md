<a id="topic-5-5-17"></a>
# 5.5.17 Tier 3 (AI/data): document-intelligence pipeline

Acme uploads an invoice image. The extracted total is a perfectly valid number, but an OCR error turned 110.00 into 1100.00. Another document contains two invoice totals on different pages. A pipeline that returns valid JSON quickly can still populate the wrong business fields. Document intelligence must preserve where each candidate came from and decide which records are trustworthy enough for their intended downstream action.

## 5.5.17.1 Go beyond the text-ingestion pipeline

[5.5.4](QA-5.5.4-file-upload-and-processing-pipeline.md#topic-5-5-4) covered safe bytes, immutable revisions, stage recovery, and publication. Here the output is a structured record whose fields have business meaning. **OCR**, optical character recognition, converts document images into text candidates. Layout analysis associates text with page regions, tables, labels, and reading order. Neither task alone identifies which number is the authoritative invoice total.

Retain raw-object identity and processing generation, page images or permitted source references, OCR blocks, field candidates, normalized values, validation outcomes, and review decisions. A field's **provenance** records the source page/region and transformations used to obtain it. Provenance helps a reviewer inspect a claim; its existence does not prove the claim is correct.

```text
immutable pages -> OCR + layout -> field candidates
                                         |
                        schema + arithmetic + policy checks
                              |                    |
                         validated             review queue
                              |                    |
                              +--- approved record-+
```

Document classification can select the right schema before extraction: invoice, receipt, contract, or unknown. An unsupported type should route to review or rejection rather than forcing every page into one template. Multi-document files also require a boundary decision before assigning fields to one record.

## 5.5.17.2 Preserve layout when meaning depends on it

A table's flattened text can mix the subtotal from one column with tax from another. Retain rows, columns, headers, and page coordinates where needed. A label such as “total paid” can differ materially from “amount due,” despite similar nearby numbers.

LayoutLM is original research on combining text and layout for document understanding. It motivates using more than a plain string, but its reported research results do not establish accuracy for Acme's vendor forms or scans. Amazon Textract documents block relationships, geometry, and confidence as one provider representation. A different OCR provider needs its own adapter and verified output contract.

Pin extractor, model, prompt, schema, and normalization versions. Reprocessing the same source under a new schema creates a new derived generation; it should not silently rewrite the audit trail of a previously approved record. Keep the original extracted candidate separate from human corrections and downstream postings.

## 5.5.17.3 Validate values without mistaking validation for truth

For the fixed USD example, amounts must be bounded strings with exactly two decimal places. `Decimal` converts those strings into decimal values without introducing binary float representation error. The partial arithmetic check is:

```python
if values['subtotal'] + values['tax'] != values['total']:
    reasons.append('subtotal plus tax differs from total')
```

For 100.00 + 10.00 versus 1100.00, the mismatch routes to review. Do not automatically repair the total by replacing it with the computed sum: the subtotal or tax could be the misread field. A consistency check exposes disagreement; it does not identify which source interpretation is right.

Schema checks can reject missing/extra fields, impossible dates, unsupported currency, malformed identifiers, or disallowed precision. Cross-field rules can check line sums and reference relationships. External master data may verify a vendor identity under current authorization, but matching a name string alone is weak evidence.

Provider confidence is a model-specific signal, not a universal probability that a business field is correct. Choose review thresholds using labeled samples and the cost of false acceptance versus false review. The fixture's 0.9 cutoff is illustrative; it is not calibrated to any OCR system. High-confidence correlated mistakes can still pass.

## 5.5.17.4 Execute both useful checks and a counterexample

The complete Python 3.13 file starts from synthetic field candidates. A `Field` stores text, one-based page number, normalized `(x,y,width,height)` geometry, and a score. The validator checks source-shape plausibility, bounded decimal parsing, score policy, and one arithmetic relationship.

Runnable file: [document_validation.py](code/5.5.17/document_validation.py). From `docs/sde`, run `python code/5.5.17/document_validation.py`. The complete file is reproduced below.

```python file=document_validation.py
"""Synthetic field candidates; validates shape/arithmetic, not OCR truth."""
from dataclasses import dataclass
from decimal import Decimal
import math
import re


@dataclass(frozen=True)
class Field:
    value: str
    page: int
    box: tuple
    score: float


def amount(text):
    if type(text) is not str or re.fullmatch(r'[0-9]{1,9}\.[0-9]{2}', text) is None:
        raise ValueError('USD amount requires two decimal places within size limit')
    return Decimal(text)


def validate(fields):
    if set(fields) != {'subtotal','tax','total'}:
        return 'review',['missing or unexpected fields']
    reasons = []
    for name, candidate in fields.items():
        x,y,width,height = candidate.box
        if type(candidate.page) is not int or candidate.page < 1:
            reasons.append(name+': invalid page')
        if not all(math.isfinite(v) for v in candidate.box) or not (
                0 <= x <= 1 and 0 <= y <= 1 and 0 < width <= 1-x and 0 < height <= 1-y):
            reasons.append(name+': invalid source geometry')
        if not math.isfinite(candidate.score) or not 0 <= candidate.score <= 1 or candidate.score < 0.9:
            reasons.append(name+': review score')
    try:
        values = {name:amount(candidate.value) for name,candidate in fields.items()}
    except ValueError as error:
        reasons.append(str(error))
    else:
        if values['subtotal']+values['tax'] != values['total']:
            reasons.append('subtotal plus tax differs from total')
    return ('review' if reasons else 'validated'),reasons


def candidate(subtotal='100.00', tax='10.00', total='110.00', score=0.99):
    return {name:Field(value,1,(0.1,0.1+index*0.1,0.5,0.05),score)
            for index,(name,value) in enumerate([('subtotal',subtotal),('tax',tax),('total',total)])}


def main():
    assert validate(candidate())[0] == 'validated'
    assert validate(candidate(total='1100.00'))[0] == 'review'
    assert validate(candidate(score=0.4))[0] == 'review'
    assert validate(candidate(total='NaN'))[0] == 'review'
    assert validate(candidate(total='110.001'))[0] == 'review'
    # A consistent transcription error can pass every arithmetic rule.
    wrong = candidate('200.00','20.00','220.00')
    assert validate(wrong)[0] == 'validated'
    assert wrong['total'].value != candidate()['total'].value
    print('schema, source geometry, decimal precision, review routing, and false assurance passed')


if __name__ == '__main__':
    main()
```


The executed tests accept the internally consistent fixture, flag the extra-zero total, flag low scores, and refuse nonfinite or excessive-precision amount strings. The final case deliberately doubles subtotal, tax, and total together. It passes arithmetic while differing from the intended source values. That assertion prevents us from advertising validation as source accuracy.

Execution used CPython 3.13.11. No OCR, image geometry detection, document model, or human-review interface was run. The validator assumes candidates already have the shown typed shape; a public JSON adapter must validate types and box length before constructing them. Bounds check that evidence could point somewhere on a page, not that the indicated region actually supports the value.

## 5.5.17.5 Make human review a durable workflow

Review needs the source crop, candidate value, reasons, surrounding context, and permitted editing authority. Record reviewer identity, timestamp, original and corrected values, and processing generation. A reviewer should not approve a field while the underlying document or extraction generation changes unnoticed.

Protect approval with a version condition. Downstream consumers should see only an explicitly published approved generation and retain the approval identity with any effect. An invoice extraction system must not automatically make payments simply because its output passed JSON validation. Action authorization is a separate boundary.

Review queues can become the bottleneck. Under hypothetical 10,000 documents daily and a 5% review rate, 500 documents require review. At two minutes each, that is about 16.7 reviewer-hours before rework. Average document throughput can hide a growing human backlog. Track aged review items, field error categories, vendor/form distribution, and correction drift.

## 5.5.17.6 Evaluate the fields the business actually uses

Use held-out documents grouped by vendor/layout family to avoid training and evaluation sharing near-duplicate templates. Measure field-level correctness and provenance accuracy, not only character accuracy. A one-character error in a total can matter more than many harmless punctuation errors in a description.

Separate extraction quality, normalization quality, validation coverage, and review effectiveness. Monitor **false acceptance**, incorrect records allowed downstream, and **false review**, correct records unnecessarily escalated. New languages, low-resolution scans, handwriting, and new layouts can shift those rates. A model version change should rerun the same evaluation set plus representative new failures before rollout.

Protect private documents throughout source storage, crops, provider calls, review tools, logs, and exports. Deletion and tenant eligibility must reach derived structured records too. A precise normalized value can remain sensitive even after the original image is removed.

## 5.5.17.7 Try the well-formed wrong answer

The extractor returns subtotal 200.00, tax 20.00, total 220.00 for a source that says 100.00, 10.00, 110.00. Does passing every shown check establish correctness?

No. The values are internally consistent but externally unsupported. Inspect source evidence and evaluate extraction against labeled truth; rules alone cannot detect every correlated mistake.

For another exercise, a human approves generation 4 while an asynchronous reprocessor publishes generation 5. Which approval should downstream use? Bind approval to the exact reviewed generation and compare current workflow version before publication, preserving both histories instead of silently transferring approval.

Document intelligence becomes useful when a field can explain its source and survive scrutiny. A valid shape and a balanced equation are good reasons to continue checking, not permission to forget what the document actually said.

## Sources

- [LayoutLM: Text and Layout for Document Understanding](https://arxiv.org/abs/1912.13318) — Original KDD 2020 research on combining textual and spatial information; no model evaluated here.
- [Textract response objects](https://docs.aws.amazon.com/textract/latest/dg/how-it-works-document-layout.html) — Provider-specific blocks, relationships, geometry, and confidence representation.
- [Textract best practices](https://docs.aws.amazon.com/textract/latest/dg/textract-best-practices.html) — Input quality and application-dependent confidence/review considerations.
- [Python 3.13 Decimal](https://docs.python.org/3.13/library/decimal.html) — Decimal string arithmetic used by the executable validation fixture.

Verified on: 2026-12-15
