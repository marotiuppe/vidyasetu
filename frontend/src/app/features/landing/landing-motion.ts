import { gsap } from 'gsap';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(ScrollTrigger);

/**
 * All landing page animation, driven by data attributes. Nothing moves for people who ask for
 * reduced motion. Returns a function that undoes everything.
 */
export function startLandingMotion(root: HTMLElement): () => void {
  const media = gsap.matchMedia(root);
  media.add('(prefers-reduced-motion: no-preference)', () => {
    const all = (selector: string) => gsap.utils.toArray<HTMLElement>(selector, root);
    const onScroll = (trigger: Element) => ({ trigger, start: 'top 85%', once: true });

    gsap.from(all('[data-nav]'), { yPercent: -140, duration: 0.7, ease: 'power3.out' });
    gsap.from(all('[data-hero]'), {
      y: 32,
      autoAlpha: 0,
      duration: 0.7,
      stagger: 0.12,
      ease: 'power3.out',
    });
    gsap.from(all('[data-blob]'), { scale: 0.6, autoAlpha: 0, duration: 1.1, ease: 'power3.out' });
    all('[data-float]').forEach((el) =>
      gsap.to(el, { y: -14, duration: 3, ease: 'sine.inOut', yoyo: true, repeat: -1 }),
    );
    all('[data-slide]').forEach((el) =>
      gsap.from(el, {
        x: el.dataset['slide'] === 'left' ? -80 : 80,
        autoAlpha: 0,
        duration: 0.9,
        ease: 'power3.out',
        scrollTrigger: onScroll(el),
      }),
    );
    all('[data-parallax]').forEach((el) => {
      const depth = Number(el.dataset['parallax']);
      gsap.fromTo(
        el,
        { y: depth },
        { y: -depth, ease: 'none', scrollTrigger: { trigger: el, scrub: true } },
      );
    });
    all('[data-stagger]').forEach((el) => {
      const sideways = el.dataset['stagger'] === 'x';
      gsap.from(el.children, {
        x: sideways ? -48 : 0,
        y: sideways ? 0 : 40,
        autoAlpha: 0,
        duration: 0.6,
        stagger: 0.14,
        ease: 'power2.out',
        scrollTrigger: onScroll(el),
      });
    });
    all('[data-orbit]').forEach((el, i) => {
      const way = i % 2 ? -1 : 1;
      gsap
        .timeline({ repeat: -1, defaults: { duration: 2.2, ease: 'sine.inOut' } })
        .to(el, { x: 10 * way, y: -8 })
        .to(el, { x: 0, y: -16 })
        .to(el, { x: -10 * way, y: -8 })
        .to(el, { x: 0, y: 0 });
    });
    all('[data-lift]').forEach((el) =>
      gsap.from(el, {
        y: 90,
        autoAlpha: 0,
        duration: 1,
        ease: 'back.out(1.4)',
        scrollTrigger: onScroll(el),
      }),
    );
  });
  return () => media.revert();
}
