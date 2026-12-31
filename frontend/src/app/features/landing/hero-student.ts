import { ChangeDetectionStrategy, Component } from '@angular/core';

/** Our own drawing of a smiling student with a backpack, on a transparent background. */
@Component({
  selector: 'sms-hero-student',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <svg viewBox="0 0 360 460" aria-hidden="true" focusable="false">
      <rect class="bag" x="74" y="196" width="112" height="190" rx="46" />
      <rect class="pocket" x="82" y="290" width="60" height="70" rx="20" />
      <path class="shirt" d="M118 460c0-150 18-236 82-236s96 76 96 236z" />
      <path class="tee" d="M176 228h50l-10 232h-30z" />
      <path class="strap" d="M150 236c-22 30-26 90-18 150M252 240c20 34 24 92 14 150" />
      <path class="neck" d="M182 190h38v42c-10 16-28 16-38 0z" />
      <ellipse class="skin" cx="201" cy="140" rx="60" ry="68" />
      <circle class="skin" cx="141" cy="146" r="13" />
      <circle class="skin" cx="261" cy="146" r="13" />
      <path
        class="hair"
        d="M136 138c-24-66 30-112 82-94 46-10 66 42 48 92-6-22-14-34-24-42-26 20-66 22-90 12-10 8-14 18-16 32z"
      />
      <path class="line" d="M172 126q9-7 19 0M214 126q9-7 19 0" />
      <circle class="eye" cx="181" cy="142" r="5" />
      <circle class="eye" cx="223" cy="142" r="5" />
      <path class="mouth" d="M177 170q25 30 50 0z" />
      <!-- arm holding books -->
      <path class="arm" d="M276 270c34 44 30 92-22 108" />
      <rect class="book1" x="196" y="338" width="86" height="22" rx="4" />
      <rect class="book2" x="190" y="360" width="94" height="24" rx="4" />
      <circle class="skin" cx="252" cy="378" r="17" />
    </svg>
  `,
  styles: `
    :host {
      display: block;
    }

    svg {
      display: block;
      width: 100%;
      height: auto;
    }

    .bag,
    .strap {
      fill: #111827;
    }

    .pocket,
    .book1 {
      fill: var(--art-sun);
    }

    .shirt {
      fill: #4c93c4;
    }

    .tee {
      fill: #ffffff;
    }

    .strap {
      fill: none;
      stroke: #111827;
      stroke-width: 16;
      stroke-linecap: round;
    }

    .neck,
    .skin {
      fill: #c98a62;
    }

    .hair,
    .eye {
      fill: #2b1a12;
    }

    .line {
      fill: none;
      stroke: #2b1a12;
      stroke-width: 4;
      stroke-linecap: round;
    }

    .mouth {
      fill: #ffffff;
      stroke: #7a3b2b;
      stroke-width: 3;
      stroke-linejoin: round;
    }

    .arm {
      fill: none;
      stroke: #3f7fae;
      stroke-width: 34;
      stroke-linecap: round;
    }

    .book2 {
      fill: #d9604c;
    }
  `,
})
export class HeroStudent {}
