// What the user chose last, kept on the device as the starting point for songs
// where it was never set.

const PAINT_STRENGTH_KEY = 'choro-parts.paint-strength';

/** The paint strength chosen last, on any song; undefined when none was. */
export function usualPaintStrength(): number | undefined {
  try {
    const value = Number(localStorage.getItem(PAINT_STRENGTH_KEY));
    return value > 0 ? value : undefined;
  } catch {
    return undefined;
  }
}

export function rememberPaintStrength(value: number): void {
  try {
    localStorage.setItem(PAINT_STRENGTH_KEY, String(value));
  } catch {
    // a browser that keeps nothing: the song still has it
  }
}
