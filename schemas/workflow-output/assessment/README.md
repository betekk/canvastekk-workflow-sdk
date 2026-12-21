# HS photo assessment workflow output

Use `load_photo_assessment_envelope_schema` or `loadPhotoAssessmentEnvelopeSchema`
to get the Draft 7 `output_schema` for a workflow node that returns
`{ "assessment": { "v1": { "model": ..., "subjects": [...], "checks": [...] } } }`.
Pass the whole `assessment` member through the workflow's `__end__` output.
Use `properties.assessment` from the schema for that member alone. Its only
supported key is `v1`. This contract is for inline findings, separate from
report result files.

`model` records provenance. Each entry in `subjects` classifies the photo for
its workflow slot (`subject_id`): `matched`, `wrong_object`,
`insufficient_evidence` (identity not established from the image), or
`unavailable` (a technical failure). Retaking a photo can help with insufficient
evidence; retrying can help with a technical failure. Neither means that a
condition was found or absent.

Each `checks` entry has a stable producer-defined `check` ID, its saved display
`label` and one reading per subject. Render the label without a check ID
lookup. A matched photo can have an `answered` reading with a boolean, number
or string answer, an `uncertain` reading with no conclusive answer, or a
`not_evaluated` reading for a skipped check. Other photo classifications
always get `not_evaluated`. Both non-answer states use `answer: null`.
Confidence is either null or a `{ value, type }` pair. A `model_score` is a
model-reported score, not a calibrated `probability`. `unit_ref` is optional;
there is no overall verdict field.

[`examples.json`](examples.json) gives the complete B2 and B1 outputs and the
wrong-object, insufficient-evidence and technical-partial cases.
[`invalid.json`](invalid.json) contains mutations both SDKs must reject.
The SDK readers enforce unique IDs and check-to-subject links in addition to
Draft 7 validation. They accept the v1.30 `assessment.schema_version` input
for compatibility. Unknown versions, extra version keys and mixed envelopes
are rejected. The envelope schema accepts only the literal nested form.

## Installed SDKs

Python:

```python
from canvastekk_workflow_sdk.photo_assessment import (
    load_photo_assessment_envelope_examples,
    load_photo_assessment_envelope_schema,
    read_photo_assessment_envelope,
)

output_schema = load_photo_assessment_envelope_schema()
fixture = load_photo_assessment_envelope_examples()["b1_technical_partial"]
findings = read_photo_assessment_envelope(fixture)["assessment"]["v1"]
```

TypeScript:

```typescript
import {
  loadPhotoAssessmentEnvelopeExamples,
  loadPhotoAssessmentEnvelopeSchema,
  readPhotoAssessmentEnvelope,
} from "@betekk/canvastekk-workflow-sdk/photo-assessment";

const outputSchema = loadPhotoAssessmentEnvelopeSchema();
const fixture = loadPhotoAssessmentEnvelopeExamples().b2_single_photo;
const findings = readPhotoAssessmentEnvelope(fixture).assessment.v1;
```

For real runs, call the reader on the decoded output instead of the fixture.
If your caller already extracted the nested assessment, pass `{ assessment }`
to the reader. Invalid outputs throw `PhotoAssessmentError`.

Existing callers can keep `load_photo_assessment_output_schema` /
`loadPhotoAssessmentOutputSchema` for the original v1.30 writer schema.
That schema remains at [`1.0.0.json`](1.0.0.json), unchanged. Both SDKs
derive the nested writer schema from its findings rules.

Existing callers can also keep `read_photo_assessment_output` /
`readPhotoAssessmentOutput` and `load_photo_assessment_examples` /
`loadPhotoAssessmentExamples`. They still return the v1.30 shape with
`assessment.schema_version` and the findings directly under `assessment`.
Use the envelope APIs above for new integrations, manifests and writer fixtures. Pin a
published SDK release containing the correction before making pilot runs.
