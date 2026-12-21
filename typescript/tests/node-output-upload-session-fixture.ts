import type { NodeOutputUploadSessionDescriptor, NodeOutputUploadTarget } from "../src/index.js";

// engine#2100: a multi-format scalar descriptor carries the extensions it may be stored under.
const multiFormat = {
  kind: "multipart-upload-session",
  session_token: "tok",
  initiate_url: "https://engine.example/initiate",
  complete_url: "https://engine.example/complete",
  abort_url: "https://engine.example/abort",
  status_url: "https://engine.example/status",
  scalar_suffixes: [".las", ".laz"],
} satisfies NodeOutputUploadSessionDescriptor;

const asTarget: NodeOutputUploadTarget = multiFormat;
type ScalarSuffixes = NonNullable<NodeOutputUploadTarget["scalar_suffixes"]>;

const _advertised: ScalarSuffixes = [".las", ".laz"];
// @ts-expect-error a number is not a suffix
const _notASuffix: ScalarSuffixes = [".las", 7];
// The field is optional: a single-format descriptor, or one from an older engine, omits it.
const _singleFormat: NodeOutputUploadSessionDescriptor = { ...multiFormat, scalar_suffixes: undefined };

void asTarget;
void _advertised;
void _notASuffix;
void _singleFormat;
