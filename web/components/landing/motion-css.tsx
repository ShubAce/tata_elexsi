/**
 * Keyframes used only by the landing page (globals.css is shared, so they live here).
 * Every one animates transform / opacity / filter only. Reduced motion: the global rule in globals.css zeroes
 * durations, delays and iteration counts, so each element lands on its final frame at once.
 */
const CSS = [
  // hero lines: rise + de-blur
  "@keyframes lt-rise{from{opacity:0;transform:translateY(18px);filter:blur(8px)}to{opacity:1;transform:none;filter:none}}",
  // the label wall rises into place
  "@keyframes lt-wall{from{opacity:0;transform:translateY(96px) scale(.965)}to{opacity:1;transform:none}}",
  // calm sideways drift of the wall (alternate, 26 s)
  "@keyframes lt-drift{from{transform:translateX(0)}to{transform:translateX(-64px)}}",
  // a pulse travelling along a clipped track (the wrapper is as wide as the track; the pulse starts left of it)
  "@keyframes lt-track{from{transform:translateX(0)}to{transform:translateX(calc(100% + 112px))}}",
  // one-off ring ping (focus ring on the changed symbol)
  "@keyframes lt-ping{0%{opacity:.9;transform:scale(1)}100%{opacity:0;transform:scale(1.55)}}",
  // a soft glint across a button (the glint layer is as wide as the button; its band sits in the middle)
  "@keyframes lt-glint{from{transform:translateX(-100%)}to{transform:translateX(100%)}}",
].join("");

export function LandingMotionCss() {
  return <style dangerouslySetInnerHTML={{ __html: CSS }} />;
}
