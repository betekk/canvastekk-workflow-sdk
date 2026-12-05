import vectors from "../src/workflow-input-minimum-bump-vectors.json" with { type: "json" };

interface Vector {
  name: string;
  bump: string;
  reasons?: string[][];
  fields?: unknown[];
  requirements?: object[];
  schemas?: unknown[];
}

export const minimumBumpCases = (vectors.cases as Vector[]).map((testCase) => {
  const schemas = testCase.fields?.map((field) => ({ properties: { value: field } }))
    ?? testCase.requirements?.map((rules) => ({ properties: vectors.properties, ...rules }))
    ?? testCase.schemas;
  if (schemas?.length !== 2) throw new Error(`Expected two START schemas: ${testCase.name}`);
  return {
    name: testCase.name,
    previous: schemas[0],
    following: schemas[1],
    expected: {
      bump: testCase.bump,
      reasons: (testCase.reasons ?? []).map(([code, input, detail]) => ({
        code,
        input,
        message: `Input ${JSON.stringify(input)} ${detail}.`,
      })),
    },
  };
});
