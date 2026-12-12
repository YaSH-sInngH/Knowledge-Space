<a id="topic-4-2-2"></a>
# 4.2.2 FastAPI Pydantic integration

A client submits `copies="2"`, another submits `copies=true`, and a third adds `tenant_id="beta"` beside a valid title. The handler was written for an integer copy count and a server-owned tenant. Simply unpacking the JSON into an internal object makes the caller's assumptions part of the service's state.

Our hypothetical document service needs an intentional boundary between incoming content, accepted values, and public output. This is [4.2.2](README.md#topic-4-2-2), following [4.2.1](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1) and [4.1.4's API contracts](QA-4.1.4-api-versioning-pagination-and-errors.md#topic-4-1-4). Pydantic supplies runtime model validation and serialization; FastAPI connects those models to request/response handling and generated API descriptions.

## 4.2.2.1 Decide which conversions belong at the boundary

Python type annotations alone do not validate arbitrary runtime input. A parameter annotated as int remains an intention unless code enforces it. A Pydantic model constructs a value under declared field rules, and FastAPI invokes that boundary when a request body is declared as that model.

Pydantic's ordinary validation can convert compatible-looking inputs. That can be useful for text-based sources such as environment variables, but our JSON copy count must be an actual integer rather than a numeric string or Boolean. Strict mode asks for tighter type acceptance. Its exact rules depend on the type and whether validation starts from Python or JSON; it is not a universal “no conversion of any kind” switch.

The first construction fragment states the service's choice:

```python
model_config = ConfigDict(strict=True, extra='forbid')
copies: int = Field(default=1, ge=1, le=10)
```

ConfigDict configures this model. Strict integer validation rejects the string `"2"` and Boolean true in our tested request path. Field's ge and le mean greater-than-or-equal and less-than-or-equal. Omission uses the declared default 1. Forbidding extra keys rejects the attempted tenant_id instead of silently accepting a field that this request contract never authorized.

Keep identity outside the input model's authority. Even perfectly validated tenant text would not prove the caller may act as that tenant. [4.2.1's trusted dependency](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1) supplies identity separately; this isolated validation fixture does not implement authentication.

## 4.2.2.2 Follow one title through field and object rules

The raw title `"  Guide  "` first meets the declared length/type checks. A field validator then strips surrounding whitespace, checks that text remains, and returns Guide. A title containing only spaces can satisfy a raw minimum length of one yet become empty after stripping, so that extra check has a concrete job.

The decorator `@field_validator('title')` attaches the function to that field. The classmethod receives the class and the already validated value in this default after-validation mode. Returning the normalized string supplies the model's final title. Raising ValueError reports a validation failure; it is not a request to turn every programming exception into a client error.

Now increase the workload. Ten copies of a 4,096-token generation would satisfy each field's individual bounds but request 40,960 output tokens. A token is the model system's unit of text processing; this fixture uses max_tokens only as an illustrative per-copy output budget, not a provider billing claim. The service caps the product at 8,192. A model validator in after mode runs after the fields are available and can inspect their relationship:

```python
if self.copies * self.max_tokens > 8192:
    raise ValueError('combined token budget exceeds 8192')
return self
```

For three copies at 4,096, the product is 12,288 and construction fails. For omitted copies and max_tokens, defaults produce 1 times 512 and pass. This is a request-size policy; it is not a concurrent tenant spending limit. Two individually valid requests can still compete for credits, requiring the guarded database operation from [3.4.3](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3).

FastAPI returns its default HTTP 422 validation response for these invalid requests, meaning it could not process the supplied content under this contract. The handler should not have inserted a row first. Malformed JSON also fails before our handler in the tested stack, although its failure cause differs from a cross-field policy error. A service can install a deliberate error adapter if it needs [4.1.4's problem-details contract](QA-4.1.4-api-versioning-pagination-and-errors.md#topic-4-1-4); FastAPI's default validation envelope is not automatically that format.

## 4.2.2.3 Give output its own shape

The internal row contains max_tokens and a private prompt as well as public document metadata. Returning every internal field couples clients to storage and can disclose sensitive content. DocumentOut declares the public response independently from CreateDocument. FastAPI validates and serializes the returned value under that response model and filters fields outside it.

```text
JSON request -> CreateDocument -> handler/internal row
                                     |
                              DocumentOut
                                     |
                             public JSON response
```

In the fixture the internal row keeps `private_prompt='fixture-secret'`, but the response contains only ID, normalized title, copies, note, and created_at. A timezone-aware Python datetime becomes an ISO-formatted JSON string. `model_dump()` normally supplies Python-compatible values; JSON serialization and `model_dump(mode='json')` can produce JSON-compatible representations. A datetime inside an ordinary Python dictionary is not already serialized text.

Response validation is also a server correctness check. The deliberately broken route returns only a title while promising required ID and other fields. That is our bug, so the client receives HTTP 500, a server failure, rather than 422 blaming its input. TestClient normally raises application exceptions to the test; the fixture disables that propagation to inspect the actual 500 response boundary.

Output filtering complements authorization and careful internal data handling. It does not make logging private prompts safe, and a route returning a raw Response can bypass the usual response-model serialization path. Keep the chosen boundary visible during code review.

## 4.2.2.4 Distinguish omitted from explicitly cleared

The note-edit contract permits only note. Omitting it preserves the existing note; sending null clears it. A nullable type and an omittable field are separate decisions: PatchNote supplies a default so omission is accepted, while DocumentOut requires the note field to be present even though its value may be null. Both update inputs construct a PatchNote whose note attribute is None, so inspecting that attribute alone loses the distinction.

Pydantic remembers which fields were supplied. `model_dump(exclude_unset=True)` emits only those fields: `{}` for omission and `{'note': None}` for explicit null. Updating from the first changes nothing; updating from the second clears the note. `exclude_none=True` would remove the explicit null and defeat the clearing operation.

This is a documented, one-field PATCH contract using ordinary JSON content. It is not a general implementation of every standardized patch format. Adding arbitrary writable fields would require revisiting their validation and ownership rather than unpacking the full internal row into an unrestricted update.

Save `pydantic_lab.py`, install `fastapi==0.121.0 starlette==0.49.3 pydantic==2.12.4 httpx==0.28.1` in a virtual environment, and run `python pydantic_lab.py`. The checks were executed with CPython 3.13.11. The store is an in-memory fixture, the timestamp is fixed, and no database uniqueness, account authorization, or provider execution is implemented.

```python file=pydantic_lab.py
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


class CreateDocument(BaseModel):
    model_config = ConfigDict(strict=True,extra='forbid')
    title:str = Field(min_length=1,max_length=80)
    copies:int = Field(default=1,ge=1,le=10)
    max_tokens:int = Field(default=512,ge=1,le=4096)
    note:str|None = Field(default=None,max_length=200)

    @field_validator('title')
    @classmethod
    def nonblank(cls,value):
        value = value.strip()
        if not value:
            raise ValueError('title must contain non-whitespace text')
        return value

    @model_validator(mode='after')
    def bounded_work(self):
        if self.copies*self.max_tokens>8192:
            raise ValueError('combined token budget exceeds 8192')
        return self


class PatchNote(BaseModel):
    model_config = ConfigDict(strict=True,extra='forbid')
    note:str|None = Field(default=None,max_length=200)


class DocumentOut(BaseModel):
    id:int
    title:str
    copies:int
    note:str|None
    created_at:datetime


app = FastAPI()
rows = {}


@app.post('/documents',response_model=DocumentOut,status_code=201)
def create(value:CreateDocument):
    row = value.model_dump()
    row.update(id=len(rows)+1,created_at=datetime(2026,1,1,tzinfo=timezone.utc),private_prompt='fixture-secret')
    rows[row['id']] = row
    return row


@app.patch('/documents/{document}',response_model=DocumentOut)
def patch(document:int,value:PatchNote):
    if document not in rows:
        raise HTTPException(404,'Document not found')
    changes = value.model_dump(exclude_unset=True)
    rows[document].update(changes)
    return rows[document]


@app.get('/broken',response_model=DocumentOut)
def broken():
    return {'title':'Missing required server fields'}


if __name__ == '__main__':
    with TestClient(app,raise_server_exceptions=False) as client:
        valid = client.post('/documents',json={'title':'  Guide  ','note':'Keep'})
        assert valid.status_code==201 and valid.json()['title']=='Guide'
        assert valid.json()['created_at']=='2026-01-01T00:00:00Z'
        assert 'private_prompt' not in valid.json() and 'max_tokens' not in valid.json()
        for invalid in [{'title':' '},{'title':'G','copies':'2'},{'title':'G','copies':True},
                        {'title':'G','copies':3,'max_tokens':4096},{'title':'G','tenant_id':'beta'}]:
            assert client.post('/documents',json=invalid).status_code==422
        assert len(rows)==1
        assert client.post('/documents',content='{"title":',headers={'Content-Type':'application/json'}).status_code==422
        assert client.patch('/documents/1',json={}).json()['note']=='Keep'
        assert client.patch('/documents/1',json={'note':None}).json()['note'] is None
        assert client.patch('/documents/1',json={'title':'Other'}).status_code==422
        assert client.get('/broken').status_code==500
        assert 'CreateDocument' in client.get('/openapi.json').json()['components']['schemas']
    value = CreateDocument(title='Guide')
    invalid_copy = value.model_copy(update={'copies':0})
    assert invalid_copy.copies==0
    try:
        CreateDocument.model_validate(invalid_copy.model_dump())
    except ValidationError:
        pass
    else:
        raise AssertionError('invalid update accepted at validation boundary')
    print('strict inputs; field and model rules; output filtering; omitted/null; server 500; unvalidated copy verified')
```

The executed tests accepted the normalized title, rejected strict-type, blank, extra-field, and combined-budget violations without extra rows, filtered private fields, serialized the timestamp, distinguished omission/null, and observed a server-side 500 for a broken response. They also retrieved OpenAPI, the generated machine-readable API description. That schema describes the declared boundary; it does not prove all application code preserves it afterward.

## 4.2.2.5 Try an update that bypasses validation

The final test copies an accepted model with `model_copy(update={'copies':0})`. Predict whether the original constraints automatically run again. **Explanation:** model_copy's update data is not revalidated. The copied object contains zero until we explicitly reconstruct/validate under CreateDocument, which rejects it. Likewise, assignment validation is a separate configuration choice, and model_construct is an intentional path that bypasses validation. Avoid treating a model instance as a permanent proof about every later mutation.

For an independent variation, make max_tokens optional and allow omission to select a server default, but forbid explicit null. **Solution reasoning:** specify whether the external contract treats missing and null differently, then model/validate presence deliberately rather than reading only a defaulted attribute. Test missing, null, zero, a numeric string, and a valid integer through the real request path. Keep provider defaults out of the promise unless the exact provider/model behavior is verified.

Validation turns an untrusted description into a value under stated rules. The lasting guarantee depends on where that boundary runs, which transformations follow it, and what the public response promises.

## Sources

- [FastAPI: Request body](https://fastapi.tiangolo.com/tutorial/body/) and [Response model](https://fastapi.tiangolo.com/tutorial/response-model/) — model-driven request handling, output filtering, API descriptions, and server response-validation failures; exercised with FastAPI 0.121.0.
- [Pydantic 2.12: Strict mode](https://pydantic.dev/docs/validation/2.12/concepts/strict_mode/) — type/input-dependent strict validation rules.
- [Pydantic 2.12: Validators](https://pydantic.dev/docs/validation/2.12/concepts/validators/) — field and model after-validators and error signaling.
- [Pydantic 2.12: Models](https://pydantic.dev/docs/validation/2.12/concepts/models/) and [Serialization](https://pydantic.dev/docs/validation/2.12/concepts/serialization/) — field presence, model copying/constructing, dumping, and serialization behavior exercised with 2.12.4.

Verified on: 2026-12-13
