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
