// ITERATION_010: pure helpers to turn a decoded photo into fixed-size 32 x 32 RGB patches for /perceive (unit-tested).
export const PATCH = 32;
export const MAX_PATCHES = 192;
export const MIN_PATCHES = 4;
export const MAX_LONG_SIDE = 480;
export const MAX_PHOTO_BYTES = 15 * 1024 * 1024;

/** Size to scale a w x h photo to: longest side at most MAX_LONG_SIDE, both sides at least one patch. */
export function scaledSize(w: number, h: number): { w: number; h: number } {
  if (!(w > 0) || !(h > 0)) throw new Error("the photo has no pixels");
  const k = Math.min(1, MAX_LONG_SIDE / Math.max(w, h));
  return { w: Math.max(PATCH, Math.round(w * k)), h: Math.max(PATCH, Math.round(h * k)) };
}

/** Non-overlapping 32 x 32 tiles of RGBA pixels, evenly strided down to at most `max` tiles. Returns raw RGB bytes. */
export interface Tiled { n: number; bytes: Uint8Array; cols: number; rows: number; ids: number[] }
export function tilePatches(rgba: Uint8ClampedArray | Uint8Array, w: number, h: number, max = MAX_PATCHES): Tiled {
  if (rgba.length !== w * h * 4) throw new Error("pixel buffer does not match the image size");
  const cols = Math.floor(w / PATCH), rows = Math.floor(h / PATCH), total = cols * rows;
  if (total < MIN_PATCHES) throw new Error(`the photo is too small: at least ${MIN_PATCHES} patches of ${PATCH} x ${PATCH} pixels are needed`);
  const take = Math.min(total, max);
  const out = new Uint8Array(take * PATCH * PATCH * 3);
  let o = 0;
  const ids: number[] = [];
  for (let k = 0; k < take; k++) {
    const t = Math.floor((k * total) / take);
    ids.push(t);
    const tx = (t % cols) * PATCH, ty = Math.floor(t / cols) * PATCH;
    for (let y = 0; y < PATCH; y++) {
      for (let x = 0; x < PATCH; x++) {
        const i = ((ty + y) * w + tx + x) * 4;
        out[o++] = rgba[i]; out[o++] = rgba[i + 1]; out[o++] = rgba[i + 2];
      }
    }
  }
  return { n: take, bytes: out, cols, rows, ids };
}

export function toBase64(bytes: Uint8Array): string {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

export interface Suggestion { field: string; value: string | number | boolean | null; confidence: number; band: string; status: "suggested" | "ask_the_soldier"; note: string }
import type { Overlay } from "./overlay";
export interface Perceived {
  overlay: Overlay | null;
  structure_id: string; quality: { usable: boolean; reasons: string[]; metrics: Record<string, number> }; threshold: number;
  suggestions: Suggestion[]; observations: { field: string; text: string; confidence: number }[]; notice: string; message: string; n_patches: number; domain_gap: string;
}
/** One line per suggestion; low-confidence ones say 'ask the soldier' and never show a value. */
export function suggestionText(s: Suggestion): string {
  const name = s.field.replace(/_/g, " ");
  return s.status === "suggested"
    ? `${name}: ${String(s.value)} (${s.band} confidence ${s.confidence.toFixed(2)}; ${s.note})`
    : `${name}: ask the soldier (model confidence ${s.confidence.toFixed(2)}). ${s.note}`;
}
