import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { I18n } from '../../core/i18n/i18n';

/**
 * Decorative school-day scene behind the sign-in form (our own drawing).
 * Colours are the `--art-*` tokens. The school sits left of centre so the form never covers it.
 */
@Component({
  selector: 'sms-login-art',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <svg
      viewBox="0 0 1366 650"
      preserveAspectRatio="xMinYMax slice"
      aria-hidden="true"
      focusable="false"
    >
      <!-- rainbow -->
      <g class="rainbow">
        <path class="bow1" d="M-150 520a250 250 0 0 1 500 0" />
        <path class="bow2" d="M-130 520a230 230 0 0 1 460 0" />
        <path class="bow3" d="M-110 520a210 210 0 0 1 420 0" />
        <path class="bow4" d="M-90 520a190 190 0 0 1 380 0" />
      </g>

      <!-- sun -->
      <g transform="translate(690 74)">
        <path
          class="rays"
          d="M0-62v-18M44-44l13-13M62 0h18M44 44l13 13M0 62v18M-44 44l-13 13M-62 0h-18M-44-44l-13-13"
        />
        <circle class="sun" r="48" />
        <path class="face" d="M-17-10v4M17-10v4M-20 12q20 20 40 0" />
        <circle class="cheek" cx="-27" cy="8" r="7" />
        <circle class="cheek" cx="27" cy="8" r="7" />
      </g>

      <!-- clouds -->
      <g class="cloud">
        <path
          d="M20 90a34 34 0 0 1 62-18 44 44 0 0 1 76 16 26 26 0 0 1-4 52H40a26 26 0 0 1-20-50z"
        />
        <path
          d="M600 230a26 26 0 0 1 48-12 34 34 0 0 1 58 14 20 20 0 0 1-2 40h-90a22 22 0 0 1-14-42z"
        />
        <path
          d="M1220 130a30 30 0 0 1 56-14 38 38 0 0 1 66 16 23 23 0 0 1-3 46h-102a25 25 0 0 1-17-48z"
        />
        <path
          d="M850 60a20 20 0 0 1 38-8 24 24 0 0 1 42 10 15 15 0 0 1-2 30h-68a16 16 0 0 1-10-32z"
        />
      </g>

      <!-- far hills -->
      <path class="hill-back" d="M0 500c150-90 300-70 430-30s270 20 420-50 360-60 516 20v210H0z" />

      <!-- flag -->
      <path class="pole" d="M430 345v-85" />
      <path class="flag" d="M432 262h56l-12 17 12 17h-56z" />

      <!-- school: wings -->
      <path class="wall" d="M210 422h130v145H210zM520 422h130v145H520z" />
      <path class="roof" d="M192 426l22-48h130v48zM516 378h130l22 48H516z" />
      <!-- centre block -->
      <path class="wall" d="M334 398h192v169H334z" />
      <path class="roof" d="M316 404l114-82 114 82z" />
      <circle class="clock" cx="430" cy="375" r="17" />
      <path class="hands" d="M430 365v10l8 5" />

      <!-- name board -->
      <rect class="board" x="366" y="408" width="128" height="36" rx="8" />
      <text class="board-text" x="430" y="433">{{ i18n.t('app.login.school') }}</text>

      <!-- windows and door -->
      <g class="glass">
        <path d="M230 450h34v34h-34zM286 450h34v34h-34zM540 450h34v34h-34zM596 450h34v34h-34z" />
        <path d="M230 506h34v34h-34zM286 506h34v34h-34zM540 506h34v34h-34zM596 506h34v34h-34z" />
        <path d="M350 466h34v46h-34zM476 466h34v46h-34z" />
      </g>
      <path
        class="frame"
        d="M247 450v34M303 450v34M557 450v34M613 450v34M247 506v34M303 506v34M557 506v34M613 506v34"
      />
      <path class="door" d="M398 567v-70a32 32 0 0 1 64 0v70z" />
      <path class="frame" d="M430 466v101" />

      <!-- trees -->
      <path class="trunk" d="M130 575v-90M735 575v-100" />
      <g class="leaf">
        <circle cx="130" cy="450" r="48" />
        <circle cx="96" cy="482" r="32" />
        <circle cx="164" cy="482" r="32" />
        <circle cx="735" cy="438" r="54" />
        <circle cx="698" cy="472" r="36" />
        <circle cx="772" cy="472" r="36" />
      </g>

      <!-- lawn and path -->
      <path class="hill" d="M0 560c190-26 330-4 470 0s300-34 470-18 290 30 426-4v112H0z" />
      <path class="walk" d="M398 565h64l54 85H344z" />

      <!-- bushes -->
      <g class="bush">
        <circle cx="30" cy="622" r="46" />
        <circle cx="88" cy="636" r="34" />
        <circle cx="236" cy="588" r="24" />
        <circle cx="270" cy="592" r="18" />
        <circle cx="590" cy="592" r="18" />
        <circle cx="624" cy="588" r="24" />
        <circle cx="820" cy="630" r="38" />
        <circle cx="872" cy="644" r="30" />
        <circle cx="1320" cy="616" r="52" />
        <circle cx="1254" cy="640" r="36" />
      </g>

      <!-- flowers -->
      <g class="petal">
        <circle cx="180" cy="618" r="7" />
        <circle cx="300" cy="630" r="7" />
        <circle cx="556" cy="626" r="7" />
        <circle cx="700" cy="610" r="7" />
        <circle cx="1010" cy="606" r="7" />
        <circle cx="1140" cy="628" r="7" />
      </g>
      <g class="pollen">
        <circle cx="180" cy="618" r="3" />
        <circle cx="300" cy="630" r="3" />
        <circle cx="556" cy="626" r="3" />
        <circle cx="700" cy="610" r="3" />
        <circle cx="1010" cy="606" r="3" />
        <circle cx="1140" cy="628" r="3" />
      </g>
    </svg>
  `,
  styles: `
    :host {
      display: block;
      overflow: hidden;
      background: linear-gradient(var(--art-sky), var(--art-sky-low));
    }

    svg {
      display: block;
      width: 100%;
      height: 100%;
    }

    .rainbow path {
      fill: none;
      stroke-width: 20;
      opacity: 0.8;
    }

    .bow1 {
      stroke: var(--art-red);
    }

    .bow2 {
      stroke: var(--art-orange);
    }

    .bow3 {
      stroke: var(--art-sun);
    }

    .bow4 {
      stroke: var(--art-grass-light);
    }

    .sun,
    .pollen {
      fill: var(--art-sun);
    }

    .rays {
      fill: none;
      stroke: var(--art-orange);
      stroke-width: 7;
      stroke-linecap: round;
    }

    .face {
      fill: none;
      stroke: var(--art-ink);
      stroke-width: 4;
      stroke-linecap: round;
    }

    .cheek {
      fill: var(--art-orange);
      opacity: 0.6;
    }

    .cloud,
    .clock,
    .board,
    .petal {
      fill: var(--surface);
    }

    .hill-back {
      fill: var(--art-grass-light);
    }

    .hill,
    .leaf {
      fill: var(--art-grass);
    }

    .bush {
      fill: var(--green);
    }

    .wall {
      fill: var(--art-wall);
    }

    .roof,
    .flag {
      fill: var(--art-red);
    }

    .door,
    .glass {
      fill: var(--art-glass);
    }

    .walk {
      fill: var(--art-path);
    }

    .frame,
    .pole,
    .hands,
    .trunk {
      fill: none;
      stroke-linecap: round;
    }

    .frame {
      stroke: var(--surface);
      stroke-width: 3;
    }

    .pole,
    .hands {
      stroke: var(--art-ink);
      stroke-width: 4;
    }

    .trunk {
      stroke: var(--art-wood);
      stroke-width: 14;
    }

    .board-text {
      font-family: var(--font-display);
      font-size: 20px;
      font-weight: 800;
      text-anchor: middle;
      fill: var(--art-ink);
    }
  `,
})
export class LoginArt {
  protected readonly i18n = inject(I18n);
}
