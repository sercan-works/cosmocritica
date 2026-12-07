/** Mirrors cosmocritica/modules/humandesign/bodygraph/state.py. */
export type CenterState = "defined" | "undefined" | "open";
export type Token = "d" | "p" | "t" | "m1" | "m2" | "m3" | "m4" | "m5";

export interface BodygraphState {
  gates: Record<string, Token[]>;
  centers: Record<string, CenterState>;
  channels: string[];
}

export const EMPTY_STATE: BodygraphState = { gates: {}, centers: {}, channels: [] };

export function isBodygraphState(value: unknown): value is BodygraphState {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return typeof v.gates === "object" && typeof v.centers === "object" && Array.isArray(v.channels);
}
