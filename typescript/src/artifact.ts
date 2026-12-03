/** What flows on an edge of the workflow graph. */
export type Kind = "image" | "mask" | "video";

/**
 * The single typed value every op produces. Only `url` is ever piped into the next op, and
 * only into a named declared slot. Everything else (seed, dims, ...) lives in `meta` — carried
 * on the node and queryable, but never auto-forwarded unless an op declares it in `carry`.
 */
export interface Artifact {
  kind: Kind;
  url: string;
  meta: Record<string, unknown>;
}
