/** Animated transition between two bodygraph states (GSAP + DrawSVG). */
import { gsap } from "gsap";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";
import { applyState } from "./apply";
import type { BodygraphState } from "./state";

gsap.registerPlugin(DrawSVGPlugin);

export const prefersReducedMotion = (): boolean =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export interface TransitionOptions {
  duration?: number;
  stagger?: number;
}

/**
 * Fade out what goes away, then draw in what arrives: half-channels grow out of
 * their gates, badges pop. Resolves when the animation finishes. With reduced
 * motion the state is applied instantly.
 */
export function transitionTo(
  svg: Element,
  state: BodygraphState,
  { duration = 0.7, stagger = 0.012 }: TransitionOptions = {},
): Promise<void> {
  if (prefersReducedMotion()) {
    applyState(svg, state);
    return Promise.resolve();
  }
  const fading = [...svg.querySelectorAll(".bg-half.is-active .bg-half__a, .bg-half.is-active .bg-half__b")];
  return new Promise((resolve) => {
    const tl = gsap.timeline({ onComplete: () => resolve() });
    if (fading.length) tl.to(fading, { opacity: 0, duration: duration * 0.35, ease: "power1.in" });
    tl.add(() => {
      gsap.set(fading, { clearProps: "opacity" });
      const { activated } = applyState(svg, state);
      const strokes = activated
        .filter((el) => el.matches("[data-half]"))
        .flatMap((el) => [...el.querySelectorAll(".bg-half__a, .bg-half__b")]);
      const badges = activated.filter((el) => el.matches(".bg-gate"));
      gsap.fromTo(
        strokes,
        { drawSVG: "0%" },
        { drawSVG: "100%", duration, ease: "power2.out", stagger, clearProps: "strokeDasharray,strokeDashoffset" },
      );
      gsap.fromTo(
        badges.map((b) => b.querySelector("circle")),
        { scale: 0.4, transformOrigin: "50% 50%" },
        { scale: 1, duration: duration * 0.6, ease: "back.out(2.2)", stagger: stagger * 2, clearProps: "transform" },
      );
    });
    tl.to({}, { duration });
  });
}

/** First paint: draw every active element from nothing. */
export function drawIn(svg: Element, opts: TransitionOptions = {}): Promise<void> {
  if (prefersReducedMotion()) return Promise.resolve();
  const strokes = [...svg.querySelectorAll(".bg-half.is-active .bg-half__a, .bg-half.is-active .bg-half__b")];
  const outlines = [...svg.querySelectorAll(".bg-center")];
  return new Promise((resolve) => {
    const tl = gsap.timeline({ onComplete: () => resolve() });
    tl.fromTo(outlines, { drawSVG: "0%" }, { drawSVG: "100%", duration: 1.1, ease: "power2.inOut", stagger: 0.05 });
    tl.fromTo(
      strokes,
      { drawSVG: "0%" },
      {
        drawSVG: "100%",
        duration: opts.duration ?? 0.9,
        ease: "power2.out",
        stagger: opts.stagger ?? 0.015,
        clearProps: "strokeDasharray,strokeDashoffset",
      },
      "-=0.5",
    );
  });
}
