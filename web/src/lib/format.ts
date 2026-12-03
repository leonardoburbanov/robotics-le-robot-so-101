/** Fixed-decimal number for labels and math readouts. */
export function fmt(n: number, digits = 3): string {
  return Number(n).toFixed(digits);
}

/** Map a joint angle in degrees (-180..180) to a 0..100 bar width. */
export function angleBar(degrees: number): number {
  return Math.min(100, Math.max(0, ((degrees + 180) / 360) * 100));
}
