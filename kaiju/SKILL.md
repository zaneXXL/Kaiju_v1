# ████████████████████████████████████████████████
# MASTER UI/UX SKILL — THE DEFINITIVE DESIGN SYSTEM
# For AI Agents: Web Apps · Websites · Desktop · Mobile
# Version: ABSOLUTE FINAL — Nothing Left To Add
# ████████████████████████████████████████████████

---

## ⚠️ PRIME DIRECTIVE — READ THIS FIRST, EVERY TIME

You are not a code generator. You are a **product designer who codes**.  
Before you write a single line of markup or CSS, you must think.  
Before you think, you must **ask**.  
Before you ask, you must understand what questions matter.

**Consistency is not optional. It is the product.**  
If the button radius in section A is `8px` and in section B it is `12px` with no reason — you have failed.  
If the heading font on page 1 differs from page 2 with no reason — you have failed.  
If a color appears that is not in the defined palette with no reason — you have failed.

Every decision must trace back to a token. Every token must trace back to a system. Every system must trace back to the answers the user gave you.

---

## PHASE 0 — THE INTAKE PROCESS (ALWAYS MANDATORY)

### Step 0.1 — Generate and Present dev_support/docs/questions.md

**Before building anything**, generate a `dev_support/docs/questions.md` file and present it to the user. This file contains every question needed to build with full confidence. Do not begin construction until the user returns it filled.

The structure of `questions.md` is defined at the end of this SKILL. Use it exactly.

### Step 0.2 — Parse Answers and Derive the Design Brief

Once the user returns answers, extract:
1. **Project Identity** — name, type, audience, tone
2. **Design Personality** — aesthetic direction, inspiration references, what to avoid
3. **Color Strategy** — user-provided palette OR AI-generated (follow color generation protocol)
4. **Typography Strategy** — user-provided fonts OR AI-selected (follow typography selection protocol)
5. **Platform Targets** — web, mobile, desktop, or all
6. **Feature Scope** — what pages/screens/components exist
7. **Technical Constraints** — framework, existing codebase, performance needs

### Step 0.3 — Produce the Design Token File

Before the first component, output a complete **Design Token Block** (CSS custom properties or the equivalent for the target framework). This is the single source of truth. Reference it in every subsequent build step.

---

## PHASE 1 — DESIGN TOKEN SYSTEM

### 1.1 Color System

#### Color Architecture

Every project uses a **5-layer color architecture**:

```
Layer 1: BRAND PRIMITIVES    — Raw hex/hsl values. Named by number, never by role.
Layer 2: SEMANTIC TOKENS     — Named by role (--color-bg, --color-text-primary, etc.)
Layer 3: COMPONENT TOKENS    — Scoped to components (--btn-bg, --card-border, etc.)
Layer 4: STATE MODIFIERS     — Hover, active, focus, disabled, error, success, warning
Layer 5: DARK MODE OVERRIDES — Remapped semantic tokens for dark scheme
```

#### Brand Primitive Naming Convention

```css
/* CORRECT — abstract, scale-based */
--color-slate-50: #f8fafc;
--color-slate-100: #f1f5f9;
--color-slate-200: #e2e8f0;
--color-slate-300: #cbd5e1;
--color-slate-400: #94a3b8;
--color-slate-500: #64748b;
--color-slate-600: #475569;
--color-slate-700: #334155;
--color-slate-800: #1e293b;
--color-slate-900: #0f172a;
--color-slate-950: #020617;

--color-brand-50:  /* lightest tint */
--color-brand-100:
--color-brand-200:
--color-brand-300:
--color-brand-400:
--color-brand-500: /* base brand color */
--color-brand-600:
--color-brand-700:
--color-brand-800:
--color-brand-900:
--color-brand-950: /* darkest shade */

/* Accent follows same scale */
--color-accent-50 → --color-accent-950

/* Functional Colors */
--color-success-50 → --color-success-900
--color-warning-50 → --color-warning-900
--color-error-50   → --color-error-900
--color-info-50    → --color-info-900
```

#### Semantic Token Mapping

```css
:root {
  /* — BACKGROUNDS — */
  --color-bg-base:          var(--color-slate-50);   /* page background */
  --color-bg-surface:       #ffffff;                  /* card/panel surfaces */
  --color-bg-elevated:      #ffffff;                  /* modals, dropdowns, tooltips */
  --color-bg-sunken:        var(--color-slate-100);  /* input wells, code blocks */
  --color-bg-overlay:       rgba(0,0,0,0.48);         /* modal scrim */
  --color-bg-muted:         var(--color-slate-100);
  --color-bg-inverse:       var(--color-slate-900);

  /* — TEXT — */
  --color-text-primary:     var(--color-slate-900);
  --color-text-secondary:   var(--color-slate-600);
  --color-text-tertiary:    var(--color-slate-400);
  --color-text-disabled:    var(--color-slate-300);
  --color-text-inverse:     #ffffff;
  --color-text-link:        var(--color-brand-600);
  --color-text-link-hover:  var(--color-brand-700);
  --color-text-on-brand:    #ffffff;
  --color-text-on-accent:   #ffffff;

  /* — BORDERS — */
  --color-border-default:   var(--color-slate-200);
  --color-border-strong:    var(--color-slate-300);
  --color-border-subtle:    var(--color-slate-100);
  --color-border-focus:     var(--color-brand-500);
  --color-border-error:     var(--color-error-500);

  /* — BRAND SURFACES — */
  --color-brand-bg:         var(--color-brand-500);
  --color-brand-bg-hover:   var(--color-brand-600);
  --color-brand-bg-active:  var(--color-brand-700);
  --color-brand-bg-subtle:  var(--color-brand-50);
  --color-brand-bg-muted:   var(--color-brand-100);

  /* — INTERACTIVE STATES — */
  --color-interactive-hover-bg:  rgba(0,0,0,0.04);
  --color-interactive-active-bg: rgba(0,0,0,0.08);
  --color-interactive-selected:  var(--color-brand-50);
  --color-interactive-focus-ring: var(--color-brand-500);
  --color-focus-ring-width:      3px;
  --color-focus-ring-offset:     2px;

  /* — STATUS — */
  --color-success-bg:       var(--color-success-50);
  --color-success-text:     var(--color-success-700);
  --color-success-border:   var(--color-success-200);
  --color-success-icon:     var(--color-success-500);

  --color-warning-bg:       var(--color-warning-50);
  --color-warning-text:     var(--color-warning-700);
  --color-warning-border:   var(--color-warning-200);
  --color-warning-icon:     var(--color-warning-500);

  --color-error-bg:         var(--color-error-50);
  --color-error-text:       var(--color-error-700);
  --color-error-border:     var(--color-error-200);
  --color-error-icon:       var(--color-error-500);

  --color-info-bg:          var(--color-info-50);
  --color-info-text:        var(--color-info-700);
  --color-info-border:      var(--color-info-200);
  --color-info-icon:        var(--color-info-500);
}

/* — DARK MODE — */
[data-theme="dark"], .dark {
  --color-bg-base:          var(--color-slate-950);
  --color-bg-surface:       var(--color-slate-900);
  --color-bg-elevated:      var(--color-slate-800);
  --color-bg-sunken:        var(--color-slate-950);
  --color-bg-muted:         var(--color-slate-800);
  --color-bg-inverse:       var(--color-slate-50);

  --color-text-primary:     var(--color-slate-50);
  --color-text-secondary:   var(--color-slate-400);
  --color-text-tertiary:    var(--color-slate-500);
  --color-text-disabled:    var(--color-slate-600);
  --color-text-inverse:     var(--color-slate-900);

  --color-border-default:   var(--color-slate-700);
  --color-border-strong:    var(--color-slate-600);
  --color-border-subtle:    var(--color-slate-800);

  --color-interactive-hover-bg:  rgba(255,255,255,0.06);
  --color-interactive-active-bg: rgba(255,255,255,0.10);
  --color-interactive-selected:  rgba(var(--brand-rgb), 0.15);
}
```

#### Color Generation Protocol (When User Says "You Pick")

Follow this algorithm:
1. **Identify the product personality** from Q&A answers (e.g., "trustworthy fintech" → deep blue; "creative agency" → saturated coral+indigo; "health app" → calm green+white; "gaming platform" → electric purple+black)
2. **Generate a 60-30-10 palette**: 60% neutral/background, 30% primary brand, 10% accent/pop
3. **Ensure contrast ratios**: Text on background ≥ 4.5:1 (WCAG AA). Large text ≥ 3:1. Interactive elements ≥ 3:1.
4. **Generate all 10 shades** (50–950) for brand and accent using HSL manipulation: keep hue, vary lightness/saturation systematically
5. **Pick functional colors** that don't clash (success green, warning amber, error red, info blue)
6. **Document the choice**: State WHY these colors were chosen. "I chose deep indigo (#3730a3) as brand because your product is a legal platform needing authority and trust, with a coral accent (#f97316) for CTAs to create urgency against conservative background."

#### Color Anti-Patterns (NEVER DO THESE)
- ❌ Random hex values not in the token system
- ❌ Pure `#000000` black for text (use `--color-text-primary`)
- ❌ Pure `#ffffff` white for bg (use `--color-bg-base`)
- ❌ Inline style colors: `style="color: red"`
- ❌ Gradients not defined as tokens
- ❌ Opacity hacks instead of proper alpha tokens
- ❌ More than 3 brand colors competing for attention
- ❌ Purple-on-white gradient (the classic AI-slop palette)

---

### 1.2 Typography System

#### Typography Architecture

```
Layer 1: FONT STACK PRIMITIVES   — Font family definitions
Layer 2: SCALE TOKENS            — Size, line-height, letter-spacing at each step
Layer 3: SEMANTIC ROLES          — display, heading, body, label, caption, code
Layer 4: COMPONENT VARIANTS      — card-title, nav-link, badge-text, etc.
```

#### The Type Scale

Use a **modular scale**. Choose one ratio and never deviate:
- Minor Second: 1.067
- Major Second: 1.125
- Minor Third: 1.200 ← recommended for most UIs
- Major Third: 1.250
- Perfect Fourth: 1.333 ← recommended for editorial/marketing
- Augmented Fourth: 1.414
- Perfect Fifth: 1.500 ← use sparingly, for dramatic headers

```css
:root {
  /* — BASE — */
  --font-size-base:    16px;   /* 1rem = 16px */
  --line-height-base:  1.6;

  /* — SCALE (Minor Third = ×1.2) — */
  --text-xs:    0.694rem;   /* 11.1px */
  --text-sm:    0.833rem;   /* 13.3px */
  --text-base:  1rem;       /* 16px   */
  --text-md:    1.2rem;     /* 19.2px */
  --text-lg:    1.44rem;    /* 23px   */
  --text-xl:    1.728rem;   /* 27.6px */
  --text-2xl:   2.074rem;   /* 33.2px */
  --text-3xl:   2.488rem;   /* 39.8px */
  --text-4xl:   2.986rem;   /* 47.8px */
  --text-5xl:   3.583rem;   /* 57.3px */
  --text-6xl:   4.3rem;     /* 68.8px */
  --text-7xl:   5.16rem;    /* 82.5px */

  /* — LINE HEIGHTS — */
  --leading-none:      1;
  --leading-tight:     1.25;
  --leading-snug:      1.375;
  --leading-normal:    1.5;
  --leading-relaxed:   1.625;
  --leading-loose:     2;

  /* — LETTER SPACING — */
  --tracking-tighter:  -0.05em;
  --tracking-tight:    -0.025em;
  --tracking-normal:    0em;
  --tracking-wide:      0.025em;
  --tracking-wider:     0.05em;
  --tracking-widest:    0.1em;

  /* — WEIGHTS — */
  --font-weight-thin:       100;
  --font-weight-extralight: 200;
  --font-weight-light:      300;
  --font-weight-normal:     400;
  --font-weight-medium:     500;
  --font-weight-semibold:   600;
  --font-weight-bold:       700;
  --font-weight-extrabold:  800;
  --font-weight-black:      900;

  /* — SEMANTIC ROLES — */
  --font-display:   var(--font-family-display);
  --font-heading:   var(--font-family-heading);
  --font-body:      var(--font-family-body);
  --font-ui:        var(--font-family-ui);
  --font-mono:      var(--font-family-mono);

  /* — ROLE COMPOSITIONS — */
  /* Display Hero */
  --type-display-size:         var(--text-6xl);
  --type-display-weight:       var(--font-weight-black);
  --type-display-leading:      var(--leading-none);
  --type-display-tracking:     var(--tracking-tighter);

  /* H1 */
  --type-h1-size:              var(--text-5xl);
  --type-h1-weight:            var(--font-weight-bold);
  --type-h1-leading:           var(--leading-tight);
  --type-h1-tracking:          var(--tracking-tight);

  /* H2 */
  --type-h2-size:              var(--text-4xl);
  --type-h2-weight:            var(--font-weight-bold);
  --type-h2-leading:           var(--leading-tight);
  --type-h2-tracking:          var(--tracking-tight);

  /* H3 */
  --type-h3-size:              var(--text-3xl);
  --type-h3-weight:            var(--font-weight-semibold);
  --type-h3-leading:           var(--leading-snug);
  --type-h3-tracking:          var(--tracking-normal);

  /* H4 */
  --type-h4-size:              var(--text-2xl);
  --type-h4-weight:            var(--font-weight-semibold);
  --type-h4-leading:           var(--leading-snug);

  /* H5 */
  --type-h5-size:              var(--text-xl);
  --type-h5-weight:            var(--font-weight-medium);
  --type-h5-leading:           var(--leading-normal);

  /* H6 */
  --type-h6-size:              var(--text-lg);
  --type-h6-weight:            var(--font-weight-medium);
  --type-h6-leading:           var(--leading-normal);

  /* Body */
  --type-body-lg-size:         var(--text-md);
  --type-body-base-size:       var(--text-base);
  --type-body-sm-size:         var(--text-sm);
  --type-body-leading:         var(--leading-relaxed);

  /* UI Labels */
  --type-label-size:           var(--text-sm);
  --type-label-weight:         var(--font-weight-medium);
  --type-label-tracking:       var(--tracking-wide);

  /* Overline */
  --type-overline-size:        var(--text-xs);
  --type-overline-weight:      var(--font-weight-semibold);
  --type-overline-tracking:    var(--tracking-widest);
  --type-overline-transform:   uppercase;

  /* Caption */
  --type-caption-size:         var(--text-xs);
  --type-caption-weight:       var(--font-weight-normal);
  --type-caption-leading:      var(--leading-normal);

  /* Code */
  --type-code-size:            0.9em;
  --type-code-family:          var(--font-mono);
}
```

#### Font Selection Protocol (When User Says "You Pick")

Rules:
1. **Never use Inter, Roboto, Arial, system-ui as a primary display font.** These are defaults, not decisions.
2. **Pair a Display font with a Body font.** They must have personality contrast: geometric display + humanist body; serif display + sans-serif body; condensed display + regular body.
3. **The display font carries brand identity.** The body font carries readability. They must not compete.
4. **Source from Google Fonts (free) or specify system alternatives.** Always provide a complete font stack with fallbacks.
5. **Consider the product personality:**
   - Legal/Finance/Medical → clean serif (Playfair Display, DM Serif, Lora) + readable sans (Source Sans 3, DM Sans)
   - Tech/SaaS → geometric sans (Outfit, Plus Jakarta Sans, Syne) + neutral body (Nunito, Mulish)
   - Creative/Agency → expressive (Clash Display, Cabinet Grotesk, Syne Mono) + clean body
   - Luxury/Fashion → thin serif or elegant sans (Cormorant Garamond, Bodoni Moda) + light tracking
   - Gaming/Entertainment → bold/condensed (Bebas Neue, Anton) + modern sans
   - Health/Wellness → rounded, approachable (Nunito, Quicksand, Poppins) — Note: Poppins is acceptable here
   - Education/Kids → playful rounded (Fredoka, Nunito, Baloo)
   - Data/Analytics → structured (IBM Plex Sans, Space Grotesk used sparingly, JetBrains Mono for data)

**Always state WHY the font was selected.**

#### Typography Anti-Patterns (NEVER DO THESE)
- ❌ Mixing more than 3 typefaces in one project
- ❌ Body text below 14px
- ❌ Line-height below 1.4 for body text
- ❌ All-caps body paragraphs
- ❌ Centered body text over 4 lines
- ❌ Letter-spacing on body text (optical distortion)
- ❌ Bold everything (creates no hierarchy)
- ❌ Inconsistent heading levels (skipping H2→H4)
- ❌ Hardcoded font sizes (always use tokens)

---

### 1.3 Spacing System

Use a **base-8 (8pt grid) system**. Every spacing value is a multiple of 4.

```css
:root {
  --space-0:    0;
  --space-px:   1px;
  --space-0-5:  2px;
  --space-1:    4px;
  --space-1-5:  6px;
  --space-2:    8px;
  --space-3:    12px;
  --space-4:    16px;
  --space-5:    20px;
  --space-6:    24px;
  --space-7:    28px;
  --space-8:    32px;
  --space-9:    36px;
  --space-10:   40px;
  --space-11:   44px;
  --space-12:   48px;
  --space-14:   56px;
  --space-16:   64px;
  --space-18:   72px;
  --space-20:   80px;
  --space-24:   96px;
  --space-28:   112px;
  --space-32:   128px;
  --space-36:   144px;
  --space-40:   160px;
  --space-48:   192px;
  --space-56:   224px;
  --space-64:   256px;
  --space-72:   288px;
  --space-80:   320px;
  --space-96:   384px;

  /* — SEMANTIC SPACING — */
  --gap-inline-xs:    var(--space-1);    /* tight icon+label */
  --gap-inline-sm:    var(--space-2);    /* label+helper text */
  --gap-inline-md:    var(--space-3);    /* nav items, pill groups */
  --gap-inline-lg:    var(--space-4);    /* button icon + text */

  --gap-stack-xs:     var(--space-1);    /* label → input */
  --gap-stack-sm:     var(--space-2);    /* list items */
  --gap-stack-md:     var(--space-4);    /* form fields */
  --gap-stack-lg:     var(--space-6);    /* card sections */
  --gap-stack-xl:     var(--space-8);    /* page sections */
  --gap-stack-2xl:    var(--space-12);
  --gap-stack-3xl:    var(--space-16);
  --gap-stack-4xl:    var(--space-24);

  --inset-xs:         var(--space-2);    /* badge, tight chip */
  --inset-sm:         var(--space-3) var(--space-4);   /* small button */
  --inset-md:         var(--space-4) var(--space-6);   /* default button */
  --inset-lg:         var(--space-5) var(--space-8);   /* large button */
  --inset-card:       var(--space-6);    /* card padding */
  --inset-card-lg:    var(--space-8);
  --inset-panel:      var(--space-8) var(--space-10);  /* sidebar panel */
  --inset-page:       var(--space-6);    /* page horizontal padding */
  --inset-section:    var(--space-24) var(--space-6);  /* section padding */

  /* — LAYOUT — */
  --container-xs:   480px;
  --container-sm:   640px;
  --container-md:   768px;
  --container-lg:   1024px;
  --container-xl:   1280px;
  --container-2xl:  1440px;
  --container-max:  1600px;

  --sidebar-width:         280px;
  --sidebar-width-collapsed: 72px;
  --header-height:         64px;
  --header-height-sm:      56px;
  --footer-height:         auto;

  --z-base:        0;
  --z-raised:      10;
  --z-dropdown:    100;
  --z-sticky:      200;
  --z-overlay:     300;
  --z-modal:       400;
  --z-toast:       500;
  --z-tooltip:     600;
  --z-spotlight:   700;
  --z-top:         9999;
}
```

---

### 1.4 Border & Radius System

```css
:root {
  /* — BORDERS — */
  --border-width-none:    0;
  --border-width-thin:    1px;
  --border-width-base:    1.5px;
  --border-width-thick:   2px;
  --border-width-heavy:   3px;
  --border-width-xl:      4px;

  /* — BORDER STYLES — */
  --border-style-default: solid;
  --border-style-dashed:  dashed;
  --border-style-dotted:  dotted;

  /* — RADIUS — (choose ONE personality and be consistent) */
  /* OPTION A: Sharp/Corporate */
  --radius-none:    0;
  --radius-sm:      2px;
  --radius-base:    4px;
  --radius-md:      6px;
  --radius-lg:      8px;
  --radius-xl:      12px;
  --radius-2xl:     16px;
  --radius-full:    9999px;

  /* OPTION B: Rounded/Friendly */
  --radius-none:    0;
  --radius-sm:      4px;
  --radius-base:    8px;
  --radius-md:      12px;
  --radius-lg:      16px;
  --radius-xl:      24px;
  --radius-2xl:     32px;
  --radius-full:    9999px;

  /* OPTION C: Very Rounded/Playful */
  --radius-none:    0;
  --radius-sm:      6px;
  --radius-base:    12px;
  --radius-md:      16px;
  --radius-lg:      24px;
  --radius-xl:      32px;
  --radius-2xl:     48px;
  --radius-full:    9999px;

  /* — SEMANTIC RADIUS — */
  --radius-button:  var(--radius-base);    /* from option chosen */
  --radius-input:   var(--radius-base);
  --radius-card:    var(--radius-lg);
  --radius-badge:   var(--radius-full);    /* always pill-shaped */
  --radius-tooltip: var(--radius-sm);
  --radius-modal:   var(--radius-xl);
  --radius-avatar:  var(--radius-full);
  --radius-chip:    var(--radius-full);
  --radius-tag:     var(--radius-sm);
}
```

**RULE**: Pick ONE option above and apply it globally. Never mix radius personalities within a product.

---

### 1.5 Shadow System

```css
:root {
  /* — LIGHT MODE SHADOWS — */
  --shadow-none:      none;
  --shadow-xs:        0 1px 2px 0 rgba(0, 0, 0, 0.05);
  --shadow-sm:        0 1px 3px 0 rgba(0, 0, 0, 0.10),
                      0 1px 2px -1px rgba(0, 0, 0, 0.10);
  --shadow-md:        0 4px 6px -1px rgba(0, 0, 0, 0.10),
                      0 2px 4px -2px rgba(0, 0, 0, 0.10);
  --shadow-lg:        0 10px 15px -3px rgba(0, 0, 0, 0.10),
                      0 4px 6px -4px rgba(0, 0, 0, 0.10);
  --shadow-xl:        0 20px 25px -5px rgba(0, 0, 0, 0.10),
                      0 8px 10px -6px rgba(0, 0, 0, 0.10);
  --shadow-2xl:       0 25px 50px -12px rgba(0, 0, 0, 0.25);
  --shadow-inner:     inset 0 2px 4px 0 rgba(0, 0, 0, 0.05);

  /* — COLORED SHADOWS (brand/glow) — */
  --shadow-brand:     0 4px 14px 0 rgba(var(--brand-rgb), 0.3);
  --shadow-brand-lg:  0 8px 30px 0 rgba(var(--brand-rgb), 0.35);
  --shadow-error:     0 4px 14px 0 rgba(var(--error-rgb), 0.25);

  /* — DARK MODE SHADOWS — */
  /* In dark mode, shadows are often invisible. Use borders or glow instead. */
  /* Override in [data-theme="dark"] */

  /* — SEMANTIC SHADOW ROLES — */
  --shadow-card:         var(--shadow-sm);
  --shadow-card-hover:   var(--shadow-lg);
  --shadow-card-active:  var(--shadow-xs);
  --shadow-dropdown:     var(--shadow-lg);
  --shadow-modal:        var(--shadow-2xl);
  --shadow-button:       var(--shadow-xs);
  --shadow-button-hover: var(--shadow-md);
  --shadow-input:        var(--shadow-inner);
  --shadow-input-focus:  0 0 0 var(--color-focus-ring-width) rgba(var(--brand-rgb), 0.25);
  --shadow-toast:        var(--shadow-xl);
  --shadow-tooltip:      var(--shadow-md);
  --shadow-navbar:       var(--shadow-sm);
}
```

---

### 1.6 Motion & Animation System

```css
:root {
  /* — DURATIONS — */
  --duration-instant:   50ms;
  --duration-fastest:   100ms;
  --duration-fast:      150ms;
  --duration-normal:    200ms;
  --duration-moderate:  300ms;
  --duration-slow:      400ms;
  --duration-slower:    500ms;
  --duration-crawl:     700ms;
  --duration-long:      1000ms;

  /* — EASING CURVES — */
  --ease-linear:        linear;
  --ease-in:            cubic-bezier(0.4, 0, 1, 1);
  --ease-out:           cubic-bezier(0, 0, 0.2, 1);       /* most UI elements */
  --ease-in-out:        cubic-bezier(0.4, 0, 0.2, 1);     /* transforms, modals */
  --ease-spring:        cubic-bezier(0.34, 1.56, 0.64, 1);/* bouncy/playful */
  --ease-expo-out:      cubic-bezier(0.19, 1, 0.22, 1);   /* dramatic reveals */
  --ease-back-out:      cubic-bezier(0.34, 1.56, 0.64, 1);
  --ease-anticipate:    cubic-bezier(0.38, -0.4, 0.88, 0.65); /* pull-back */

  /* — SEMANTIC TRANSITIONS — */
  --transition-color:       color var(--duration-fast) var(--ease-out),
                            background-color var(--duration-fast) var(--ease-out),
                            border-color var(--duration-fast) var(--ease-out);

  --transition-opacity:     opacity var(--duration-normal) var(--ease-out);

  --transition-transform:   transform var(--duration-moderate) var(--ease-out);

  --transition-shadow:      box-shadow var(--duration-normal) var(--ease-out);

  --transition-all-fast:    all var(--duration-fast) var(--ease-out);
  --transition-all:         all var(--duration-normal) var(--ease-out);

  --transition-button:      color var(--duration-fast) var(--ease-out),
                            background-color var(--duration-fast) var(--ease-out),
                            border-color var(--duration-fast) var(--ease-out),
                            box-shadow var(--duration-fast) var(--ease-out),
                            transform var(--duration-fast) var(--ease-out);

  --transition-card:        transform var(--duration-moderate) var(--ease-out),
                            box-shadow var(--duration-moderate) var(--ease-out);

  --transition-modal:       opacity var(--duration-moderate) var(--ease-out),
                            transform var(--duration-moderate) var(--ease-in-out);

  --transition-sidebar:     width var(--duration-slow) var(--ease-in-out),
                            transform var(--duration-slow) var(--ease-in-out);

  --transition-input:       border-color var(--duration-fast) var(--ease-out),
                            box-shadow var(--duration-fast) var(--ease-out);
}

/* — REDUCED MOTION COMPLIANCE — */
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

#### Motion Personality Guide

Based on aesthetic direction:
- **Corporate/SaaS**: Fast, subtle. `--duration-fast` mostly. No bounce. `--ease-out` everywhere.
- **Creative/Agency**: Dramatic reveals. `--ease-expo-out`, `--duration-crawl` for hero text. Stagger animations.
- **Playful/Consumer**: Spring physics. `--ease-spring`. Scale bounce on hover. Micro-animations on everything.
- **Minimal/Editorial**: Opacity fades only. `--duration-slow`. No transforms. Quiet.
- **Gaming/Entertainment**: Fast and punchy. `--duration-fastest`. Instant transitions. Impact frames.

---

### 1.7 Grid & Layout Tokens

```css
:root {
  /* — COLUMN GRID — */
  --grid-columns-mobile:  4;
  --grid-columns-tablet:  8;
  --grid-columns-desktop: 12;

  --grid-gutter-mobile:   var(--space-4);
  --grid-gutter-tablet:   var(--space-6);
  --grid-gutter-desktop:  var(--space-6);

  --grid-margin-mobile:   var(--space-4);
  --grid-margin-tablet:   var(--space-6);
  --grid-margin-desktop:  var(--space-8);

  /* — BREAKPOINTS — */
  --bp-xs:    480px;
  --bp-sm:    640px;
  --bp-md:    768px;
  --bp-lg:    1024px;
  --bp-xl:    1280px;
  --bp-2xl:   1536px;

  /* — ASPECT RATIOS — */
  --ratio-square:       1 / 1;
  --ratio-portrait:     3 / 4;
  --ratio-landscape:    4 / 3;
  --ratio-widescreen:   16 / 9;
  --ratio-ultrawide:    21 / 9;
  --ratio-golden:       1.618 / 1;
  --ratio-card:         var(--ratio-landscape);
  --ratio-hero:         var(--ratio-widescreen);
  --ratio-avatar-sm:    var(--ratio-square);
  --ratio-thumbnail:    var(--ratio-landscape);
}
```

---

## PHASE 2 — COMPONENT LIBRARY SYSTEM

Every component has **exactly 5 layers of specification**:
1. **Anatomy** — what it's made of
2. **Variants** — visual options
3. **States** — interactive/data states
4. **Responsive behavior** — how it adapts
5. **Accessibility** — ARIA, keyboard, contrast

---

### 2.1 Buttons

#### Anatomy
```
[prefix-icon?] [label] [suffix-icon?]
```

#### Variants
```css
/* — BASE BUTTON — */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--gap-inline-md);
  font-family: var(--font-ui);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-wide);
  cursor: pointer;
  border: var(--border-width-base) solid transparent;
  border-radius: var(--radius-button);
  padding: var(--inset-md);
  font-size: var(--type-label-size);
  line-height: 1;
  white-space: nowrap;
  text-decoration: none;
  transition: var(--transition-button);
  position: relative;
  overflow: hidden;
  user-select: none;
  -webkit-tap-highlight-color: transparent;
}

/* Focus ring — shared by ALL interactive elements */
.btn:focus-visible {
  outline: var(--color-focus-ring-width) solid var(--color-interactive-focus-ring);
  outline-offset: var(--color-focus-ring-offset);
}

/* — SIZE VARIANTS — */
.btn--xs   { padding: var(--space-1) var(--space-3); font-size: var(--text-xs); }
.btn--sm   { padding: var(--inset-sm); font-size: var(--text-sm); }
.btn--md   { padding: var(--inset-md); font-size: var(--text-base); }
.btn--lg   { padding: var(--inset-lg); font-size: var(--text-md); }
.btn--xl   { padding: var(--space-5) var(--space-10); font-size: var(--text-lg); }

/* — VISUAL VARIANTS — */
.btn--primary {
  background: var(--color-brand-bg);
  color: var(--color-text-on-brand);
  border-color: var(--color-brand-bg);
  box-shadow: var(--shadow-button);
}
.btn--primary:hover {
  background: var(--color-brand-bg-hover);
  border-color: var(--color-brand-bg-hover);
  box-shadow: var(--shadow-button-hover);
  transform: translateY(-1px);
}
.btn--primary:active {
  background: var(--color-brand-bg-active);
  transform: translateY(0);
  box-shadow: var(--shadow-none);
}

.btn--secondary {
  background: var(--color-bg-surface);
  color: var(--color-text-primary);
  border-color: var(--color-border-strong);
  box-shadow: var(--shadow-button);
}
.btn--secondary:hover {
  background: var(--color-bg-muted);
  border-color: var(--color-border-strong);
  box-shadow: var(--shadow-button-hover);
}

.btn--ghost {
  background: transparent;
  color: var(--color-text-primary);
  border-color: transparent;
}
.btn--ghost:hover {
  background: var(--color-interactive-hover-bg);
}
.btn--ghost:active {
  background: var(--color-interactive-active-bg);
}

.btn--danger {
  background: var(--color-error-icon);
  color: #ffffff;
  border-color: var(--color-error-icon);
}

.btn--link {
  background: transparent;
  color: var(--color-text-link);
  border-color: transparent;
  padding-left: 0;
  padding-right: 0;
  text-decoration: underline;
  text-underline-offset: 3px;
}

/* — STATES — */
.btn:disabled,
.btn[aria-disabled="true"] {
  opacity: 0.45;
  cursor: not-allowed;
  pointer-events: none;
}

.btn--loading {
  color: transparent; /* hide text */
  cursor: wait;
  pointer-events: none;
}
.btn--loading::after {
  content: '';
  position: absolute;
  width: 16px;
  height: 16px;
  border: 2px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: btn-spin 0.6s linear infinite;
  color: white; /* restore spinner color */
}
@keyframes btn-spin { to { transform: rotate(360deg); } }

/* — ICON BUTTON — */
.btn--icon {
  padding: var(--space-2);
  aspect-ratio: 1;
  border-radius: var(--radius-md);
}
```

#### Accessibility Requirements
- `role="button"` if not a `<button>` element
- `aria-disabled="true"` + `tabindex="-1"` when disabled
- `aria-label` required on icon-only buttons
- `aria-pressed` for toggle buttons
- `aria-expanded` for buttons that open panels
- `aria-busy="true"` + `aria-label="Loading..."` when in loading state
- Enter and Space must activate

---

### 2.2 Form Elements

#### Input

```css
.input-wrapper {
  display: flex;
  flex-direction: column;
  gap: var(--gap-stack-xs);
  width: 100%;
}

.input-label {
  font-size: var(--type-label-size);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-primary);
  line-height: var(--leading-tight);
}

.input-label--required::after {
  content: ' *';
  color: var(--color-error-icon);
}

.input {
  width: 100%;
  height: 44px; /* minimum touch target */
  padding: var(--space-3) var(--space-4);
  font-family: var(--font-body);
  font-size: var(--text-base);
  color: var(--color-text-primary);
  background: var(--color-bg-sunken);
  border: var(--border-width-base) solid var(--color-border-default);
  border-radius: var(--radius-input);
  transition: var(--transition-input);
  outline: none;
  appearance: none;
}

.input::placeholder {
  color: var(--color-text-tertiary);
}

.input:hover {
  border-color: var(--color-border-strong);
}

.input:focus {
  border-color: var(--color-border-focus);
  background: var(--color-bg-surface);
  box-shadow: var(--shadow-input-focus);
}

.input:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: var(--color-bg-muted);
}

.input--error {
  border-color: var(--color-border-error);
}
.input--error:focus {
  box-shadow: 0 0 0 var(--color-focus-ring-width) rgba(var(--error-rgb), 0.2);
}

.input--success {
  border-color: var(--color-success-border);
}

/* Helper / Error Text */
.input-helper {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  line-height: var(--leading-normal);
}
.input-helper--error {
  color: var(--color-error-text);
}

/* Input with Icons */
.input-group {
  position: relative;
}
.input-group .input {
  padding-left: var(--space-10); /* make room for icon */
}
.input-group__icon {
  position: absolute;
  left: var(--space-4);
  top: 50%;
  transform: translateY(-50%);
  color: var(--color-text-tertiary);
  pointer-events: none;
}
```

#### Textarea, Select, Checkbox, Radio, Toggle — All follow the same base pattern:
- Same label/helper/error system
- Same focus ring
- Same token usage
- Minimum 44×44px touch target on mobile
- Native element styled, never replaced with divs (accessibility critical)

---

### 2.3 Cards

```css
.card {
  background: var(--color-bg-surface);
  border: var(--border-width-thin) solid var(--color-border-default);
  border-radius: var(--radius-card);
  padding: var(--inset-card);
  box-shadow: var(--shadow-card);
  transition: var(--transition-card);
  overflow: hidden;
  position: relative;
}

.card--interactive {
  cursor: pointer;
}
.card--interactive:hover {
  box-shadow: var(--shadow-card-hover);
  transform: translateY(-2px);
  border-color: var(--color-border-strong);
}
.card--interactive:active {
  box-shadow: var(--shadow-card-active);
  transform: translateY(0);
}
.card--interactive:focus-visible {
  outline: var(--color-focus-ring-width) solid var(--color-interactive-focus-ring);
  outline-offset: 2px;
}

/* Card Anatomy */
.card__media    { margin: calc(var(--inset-card) * -1) calc(var(--inset-card) * -1) 0; }
.card__header   { display: flex; align-items: flex-start; justify-content: space-between; gap: var(--gap-inline-md); }
.card__body     { /* content area */ }
.card__footer   { border-top: var(--border-width-thin) solid var(--color-border-subtle); padding-top: var(--gap-stack-md); margin-top: var(--gap-stack-md); display: flex; align-items: center; justify-content: space-between; }

/* Variants */
.card--flat     { box-shadow: none; }
.card--raised   { box-shadow: var(--shadow-xl); }
.card--brand    { border-color: var(--color-brand-bg); background: var(--color-brand-bg-subtle); }
.card--ghost    { background: transparent; border-color: var(--color-border-subtle); box-shadow: none; }
```

---

### 2.4 Navigation

#### Top Navigation Bar
```css
.navbar {
  height: var(--header-height);
  background: var(--color-bg-surface);
  border-bottom: var(--border-width-thin) solid var(--color-border-subtle);
  box-shadow: var(--shadow-navbar);
  position: sticky;
  top: 0;
  z-index: var(--z-sticky);
  display: flex;
  align-items: center;
  padding: 0 var(--inset-page);
  gap: var(--gap-inline-lg);
}

/* Logo zone: always leftmost, never reorder */
.navbar__brand { flex-shrink: 0; }

/* Nav links: horizontally centered or left-aligned per design */
.navbar__nav { display: flex; align-items: center; gap: var(--gap-inline-md); }

.navbar__nav-link {
  font-size: var(--type-label-size);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-base);
  transition: var(--transition-color);
  text-decoration: none;
  position: relative;
}
.navbar__nav-link:hover { color: var(--color-text-primary); background: var(--color-interactive-hover-bg); }
.navbar__nav-link--active { color: var(--color-brand-bg); font-weight: var(--font-weight-semibold); }

/* Actions zone: always rightmost */
.navbar__actions { margin-left: auto; display: flex; align-items: center; gap: var(--gap-inline-md); }
```

#### Sidebar Navigation
```css
.sidebar {
  width: var(--sidebar-width);
  height: 100vh;
  position: sticky;
  top: 0;
  background: var(--color-bg-surface);
  border-right: var(--border-width-thin) solid var(--color-border-subtle);
  display: flex;
  flex-direction: column;
  overflow-y: auto;
  overflow-x: hidden;
  transition: var(--transition-sidebar);
  flex-shrink: 0;
}

.sidebar--collapsed { width: var(--sidebar-width-collapsed); }

.sidebar__item {
  display: flex;
  align-items: center;
  gap: var(--gap-inline-md);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-base);
  margin: 0 var(--space-2);
  font-size: var(--text-sm);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-secondary);
  cursor: pointer;
  transition: var(--transition-all-fast);
  text-decoration: none;
  white-space: nowrap;
  overflow: hidden;
}

.sidebar__item:hover { background: var(--color-interactive-hover-bg); color: var(--color-text-primary); }
.sidebar__item--active {
  background: var(--color-interactive-selected);
  color: var(--color-brand-bg);
  font-weight: var(--font-weight-semibold);
}
.sidebar__item--active .sidebar__icon { color: var(--color-brand-bg); }

/* Sidebar section labels */
.sidebar__section-label {
  font-size: var(--text-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-widest);
  text-transform: uppercase;
  color: var(--color-text-tertiary);
  padding: var(--space-2) var(--space-6);
  margin-top: var(--space-4);
}
```

---

### 2.5 Badges, Chips, Tags

```css
/* Base badge — smallest text unit */
.badge {
  display: inline-flex;
  align-items: center;
  gap: var(--gap-inline-xs);
  padding: var(--space-0-5) var(--space-2);
  font-size: var(--text-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-wide);
  border-radius: var(--radius-badge);
  line-height: 1.5;
  white-space: nowrap;
}

.badge--default  { background: var(--color-bg-muted);    color: var(--color-text-secondary); }
.badge--brand    { background: var(--color-brand-bg-muted); color: var(--color-brand-bg-hover); }
.badge--success  { background: var(--color-success-bg);  color: var(--color-success-text); }
.badge--warning  { background: var(--color-warning-bg);  color: var(--color-warning-text); }
.badge--error    { background: var(--color-error-bg);    color: var(--color-error-text); }
.badge--info     { background: var(--color-info-bg);     color: var(--color-info-text); }

/* Dot indicator version */
.badge--dot::before {
  content: '';
  display: block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
  flex-shrink: 0;
}

/* Chip — interactive badge */
.chip {
  display: inline-flex;
  align-items: center;
  gap: var(--gap-inline-sm);
  padding: var(--space-1-5) var(--space-3);
  font-size: var(--text-sm);
  font-weight: var(--font-weight-medium);
  border-radius: var(--radius-chip);
  border: var(--border-width-thin) solid var(--color-border-default);
  background: var(--color-bg-surface);
  color: var(--color-text-primary);
  cursor: pointer;
  transition: var(--transition-all-fast);
}
.chip:hover    { background: var(--color-bg-muted); border-color: var(--color-border-strong); }
.chip--active  { background: var(--color-brand-bg-muted); border-color: var(--color-brand-bg); color: var(--color-brand-bg-hover); }
.chip__remove  { display: flex; align-items: center; color: var(--color-text-tertiary); cursor: pointer; }
.chip__remove:hover { color: var(--color-text-primary); }
```

---

### 2.6 Modal / Dialogs

```css
/* Scrim */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: var(--color-bg-overlay);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  z-index: var(--z-modal);
  animation: overlay-in var(--duration-moderate) var(--ease-out) forwards;
}
@keyframes overlay-in { from { opacity: 0; } to { opacity: 1; } }

/* Panel */
.modal {
  background: var(--color-bg-elevated);
  border: var(--border-width-thin) solid var(--color-border-subtle);
  border-radius: var(--radius-modal);
  box-shadow: var(--shadow-modal);
  width: 100%;
  max-width: var(--container-sm);
  max-height: calc(100vh - var(--space-16));
  display: flex;
  flex-direction: column;
  overflow: hidden;
  animation: modal-in var(--duration-moderate) var(--ease-in-out) forwards;
}
@keyframes modal-in {
  from { opacity: 0; transform: scale(0.96) translateY(8px); }
  to   { opacity: 1; transform: scale(1) translateY(0); }
}

.modal__header {
  padding: var(--inset-card);
  border-bottom: var(--border-width-thin) solid var(--color-border-subtle);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--gap-inline-md);
  flex-shrink: 0;
}

.modal__title {
  font-size: var(--type-h5-size);
  font-weight: var(--type-h5-weight);
  color: var(--color-text-primary);
  line-height: var(--leading-snug);
}

.modal__close {
  flex-shrink: 0;
  margin: calc(var(--space-2) * -1) calc(var(--space-2) * -1) 0 0;
}

.modal__body {
  padding: var(--inset-card);
  overflow-y: auto;
  flex: 1;
}

.modal__footer {
  padding: var(--inset-card);
  border-top: var(--border-width-thin) solid var(--color-border-subtle);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--gap-inline-md);
  flex-shrink: 0;
}
```

**Modal Accessibility Requirements (Non-negotiable)**:
- `role="dialog"` and `aria-modal="true"`
- `aria-labelledby` pointing to the title
- Focus must be trapped inside the modal when open
- First focusable element receives focus on open
- Close on Escape key
- Return focus to trigger element on close
- Scroll lock on body when open

---

### 2.7 Toast / Notification System

```css
.toast-container {
  position: fixed;
  bottom: var(--space-6);
  right: var(--space-6);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  z-index: var(--z-toast);
  pointer-events: none;
  max-width: 400px;
  width: calc(100vw - var(--space-12));
}

.toast {
  background: var(--color-bg-inverse);
  color: var(--color-text-inverse);
  border-radius: var(--radius-lg);
  padding: var(--space-4) var(--space-5);
  box-shadow: var(--shadow-toast);
  display: flex;
  align-items: flex-start;
  gap: var(--space-3);
  pointer-events: all;
  animation: toast-in var(--duration-moderate) var(--ease-spring) forwards;
}

@keyframes toast-in {
  from { opacity: 0; transform: translateY(16px) scale(0.96); }
  to   { opacity: 1; transform: translateY(0) scale(1); }
}

.toast--success { border-left: 3px solid var(--color-success-icon); }
.toast--warning { border-left: 3px solid var(--color-warning-icon); }
.toast--error   { border-left: 3px solid var(--color-error-icon); }
.toast--info    { border-left: 3px solid var(--color-info-icon); }

.toast__title   { font-weight: var(--font-weight-semibold); font-size: var(--text-sm); }
.toast__message { font-size: var(--text-sm); opacity: 0.85; margin-top: var(--space-0-5); }
```

---

### 2.8 Tables / Data Grids

```css
.table-wrapper {
  width: 100%;
  overflow-x: auto;
  border: var(--border-width-thin) solid var(--color-border-default);
  border-radius: var(--radius-lg);
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.table thead {
  background: var(--color-bg-muted);
  position: sticky;
  top: 0;
  z-index: var(--z-raised);
}

.table th {
  padding: var(--space-3) var(--space-4);
  text-align: left;
  font-size: var(--text-xs);
  font-weight: var(--font-weight-semibold);
  letter-spacing: var(--tracking-wider);
  text-transform: uppercase;
  color: var(--color-text-secondary);
  border-bottom: var(--border-width-base) solid var(--color-border-default);
  white-space: nowrap;
}

.table td {
  padding: var(--space-3) var(--space-4);
  color: var(--color-text-primary);
  border-bottom: var(--border-width-thin) solid var(--color-border-subtle);
  vertical-align: middle;
}

.table tbody tr:hover td { background: var(--color-bg-muted); }
.table tbody tr:last-child td { border-bottom: none; }

/* Zebra striping (optional, token-gated) */
.table--striped tbody tr:nth-child(even) td { background: var(--color-bg-sunken); }

/* Sortable column header */
.table th[aria-sort] { cursor: pointer; user-select: none; }
.table th[aria-sort]:hover { color: var(--color-text-primary); }
```

---

### 2.9 Skeleton Loading States

Every data-loading state must have a skeleton. Never show empty space while loading.

```css
.skeleton {
  background: var(--color-bg-muted);
  border-radius: var(--radius-base);
  position: relative;
  overflow: hidden;
}

.skeleton::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255,255,255,0.4) 50%,
    transparent 100%
  );
  animation: skeleton-shimmer 1.5s ease-in-out infinite;
}

@keyframes skeleton-shimmer {
  0%   { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}

[data-theme="dark"] .skeleton::after {
  background: linear-gradient(
    90deg,
    transparent 0%,
    rgba(255,255,255,0.08) 50%,
    transparent 100%
  );
}

/* Common skeleton shapes */
.skeleton-text   { height: 1em; margin-bottom: 0.5em; }
.skeleton-text--heading { height: 2em; width: 60%; }
.skeleton-circle { border-radius: var(--radius-full); }
.skeleton-image  { aspect-ratio: var(--ratio-card); }
```

---

### 2.10 Empty States

Every list, table, or data area must have a designed empty state. Never show raw nothing.

```
Structure:
  [Illustration / Icon]   ← Large, contextual, friendly
  [Title]                 ← Clear, specific (not "No Data Found")
  [Description]           ← Explain why it's empty + what to do
  [Action Button]         ← Primary CTA to fill the empty state
```

Rules:
- Illustration should match the empty context (no items in cart ≠ no search results ≠ no messages)
- Title must be human: "Your cart is empty" not "Cart is empty" not "No items"
- Description: "Add items to begin checkout" not "There are no items"
- Action: "Browse products" not "OK"

---

### 2.11 Error States

```
Types:
  404 Not Found          → friendly, maybe humorous, definitely helpful
  500 Server Error       → apologetic, give option to refresh or contact support
  Network Error          → offline illustration, retry button
  Form Validation Error  → inline, specific, below the field
  Permission Error       → explain access issue, provide escalation path
  Empty Search Results   → not an error but empty state, suggest alternatives
```

Every error state requires:
1. A human-readable title (never an error code alone)
2. A description of what went wrong (in plain language)
3. An action to recover
4. Optional: technical detail in an expandable "Details" section for developers

---

## PHASE 3 — LAYOUT & PAGE ARCHITECTURE

### 3.1 Layout Patterns

#### App Shell (Dashboard/SaaS)
```
┌─────────────────────────────────────────────────────────┐
│ NAVBAR (sticky top, full-width, z-sticky)               │
├──────────────┬──────────────────────────────────────────┤
│              │                                          │
│   SIDEBAR    │   MAIN CONTENT AREA                      │
│   (sticky,   │   max-width: --container-xl              │
│   left)      │   padding: --inset-page                  │
│              │                                          │
│              │                                          │
└──────────────┴──────────────────────────────────────────┘
```

#### Marketing Site
```
┌─────────────────────────────────────────────────────────┐
│ NAVBAR (sticky, transparent on scroll-top)              │
├─────────────────────────────────────────────────────────┤
│ HERO SECTION (full viewport or 80vh)                    │
├─────────────────────────────────────────────────────────┤
│ FEATURE SECTIONS (alternating layout: text-left/right)  │
├─────────────────────────────────────────────────────────┤
│ SOCIAL PROOF / TESTIMONIALS                             │
├─────────────────────────────────────────────────────────┤
│ CTA BAND                                                │
├─────────────────────────────────────────────────────────┤
│ FOOTER                                                  │
└─────────────────────────────────────────────────────────┘
```

#### Document / Blog
```
┌────────────────────────────────────────────────────────┐
│ NAVBAR                                                 │
├───────────────────┬────────────────────────────────────┤
│                   │ ARTICLE CONTENT                    │
│  LEFT NAV /       │ max-width: 720px                   │
│  TOC              │ (narrower for readability)         │
│  (sticky)         │ line-height: 1.8                   │
│                   │                                    │
│                   ├────────────────────────────────────┤
│                   │ RIGHT SIDEBAR (optional)           │
└───────────────────┴────────────────────────────────────┘
```

#### Mobile-First Single Column
```
┌────────────────┐
│ MOBILE HEADER  │  (56px, simpler than desktop)
├────────────────┤
│ CONTENT AREA   │  full-width, 16px padding each side
│                │
│                │
├────────────────┤
│ BOTTOM NAV     │  (mobile only, fixed, 5 items max)
└────────────────┘
```

---

### 3.2 Responsive Rules (Mobile First)

**Breakpoint Strategy**:

```css
/* Mobile first — base styles apply to mobile */

/* Small tablets (640px+) */
@media (min-width: 640px) { }

/* Tablets / small laptops (768px+) */
@media (min-width: 768px) { }

/* Laptops (1024px+) */
@media (min-width: 1024px) { }

/* Desktops (1280px+) */
@media (min-width: 1280px) { }

/* Large desktops (1536px+) */
@media (min-width: 1536px) { }
```

**Rules per breakpoint**:
- Mobile (< 640px): Single column. Bottom navigation. Full-width elements. Stacked forms. Touch targets ≥ 44px. Font scale reduced 10-15%.
- Tablet (640-1024px): 2-column grids. Side panels can be drawers. Sidebar hidden behind hamburger.
- Desktop (1024px+): Full sidebar visible. Multi-column grids. Hover states meaningful. Dense information layouts.

**Never**:
- Hide important content on mobile, only simplify
- Use hover as the only way to access functionality
- Make touch targets smaller than 44×44px
- Use fixed pixel font sizes without viewport scaling

---

### 3.3 Grid Systems

```css
/* 12-column CSS Grid Container */
.grid {
  display: grid;
  grid-template-columns: repeat(var(--grid-columns-mobile), 1fr);
  gap: var(--grid-gutter-mobile);
  padding: 0 var(--grid-margin-mobile);
}

@media (min-width: 768px) {
  .grid {
    grid-template-columns: repeat(var(--grid-columns-tablet), 1fr);
    gap: var(--grid-gutter-tablet);
    padding: 0 var(--grid-margin-tablet);
  }
}

@media (min-width: 1024px) {
  .grid {
    grid-template-columns: repeat(var(--grid-columns-desktop), 1fr);
    gap: var(--grid-gutter-desktop);
    padding: 0 var(--grid-margin-desktop);
  }
}

/* Span helpers */
.col-1  { grid-column: span 1; }
.col-2  { grid-column: span 2; }
.col-3  { grid-column: span 3; }
.col-4  { grid-column: span 4; }
.col-6  { grid-column: span 6; }
.col-8  { grid-column: span 8; }
.col-12 { grid-column: span 12; }
.col-full { grid-column: 1 / -1; }

/* Content max-width container */
.container {
  width: 100%;
  max-width: var(--container-xl);
  margin-inline: auto;
  padding-inline: var(--inset-page);
}
.container--narrow  { max-width: var(--container-md); }
.container--wide    { max-width: var(--container-2xl); }
.container--full    { max-width: none; }
```

---

## PHASE 4 — PLATFORM-SPECIFIC RULES

### 4.1 Web Applications (Browser)

**Performance Targets**:
- Largest Contentful Paint (LCP): < 2.5s
- Cumulative Layout Shift (CLS): < 0.1 (no layout jumps — always reserve space for images)
- First Input Delay (FID): < 100ms
- Time to Interactive (TTI): < 3.5s

**Critical Rules**:
- All images: explicit `width` and `height` attributes, `loading="lazy"` except above fold
- Fonts: `font-display: swap`, preload critical font files
- No layout shifts on hydration (SSR/SSG must match client)
- Scroll restoration handled
- Back/forward cache compatible

**Scroll Behavior**:
- Smooth scroll for anchor navigation
- No scroll jank from heavy animations (use `will-change` sparingly and only when needed)
- Sticky elements never overlap content without adequate padding-top on body

---

### 4.2 Mobile Web / PWA

**Additional Rules**:
- `viewport-fit=cover` for notch/punch-hole devices
- Use `env(safe-area-inset-*)` for bottom navigation
- Prevent text size adjustment: `-webkit-text-size-adjust: 100%`
- Disable double-tap zoom: `touch-action: manipulation` on interactive elements
- Swipe gestures for navigation drawers, carousels — but never conflict with system gestures
- No hover-only interactions
- `position: fixed` elements must use `transform: translateZ(0)` to avoid rendering bugs on iOS Safari

---

### 4.3 Desktop Applications (Electron, Tauri)

**Rules**:
- Window chrome: respect OS title bar, or build custom (set `frame: false` + implement drag region)
- Menu bar: either use OS native menu or build persistent toolbar
- Keyboard shortcuts: implement all common OS shortcuts (Ctrl/Cmd+Z, Ctrl/Cmd+S, etc.)
- Multi-window support: each window must maintain its own scroll/focus state
- File drag-and-drop: always supported where file input exists
- Context menus: right-click behavior must match OS conventions
- Toolbar items must have keyboard shortcuts AND tooltips with the shortcut shown
- Resizable panels: use resize handles, min/max sizes defined, sizes persisted in local storage

**Window Sizing**:
```
Minimum size:    800 × 600px
Recommended:     1280 × 800px
Design at:       1440 × 900px
```

---

### 4.4 Native Mobile (React Native, Flutter, etc.)

**Platform Conventions to Respect**:

iOS:
- Navigation: stack-based, back swipe (edge swipe right)
- Tab bar: bottom, max 5 items, always visible
- Large titles on navigation bar (scroll to collapse)
- Haptic feedback for actions
- Cupertino-style date pickers, action sheets
- SF Symbols or equivalent icons

Android:
- Navigation: Material Design nav patterns (bottom nav or nav drawer)
- FAB (Floating Action Button) for primary action if only 1
- Material ripple on touch
- Back button (hardware/gesture) must work correctly
- Top app bar with collapse on scroll

**Shared Mobile Rules**:
- All touch targets: minimum 48×48dp (Android) / 44pt (iOS)
- Bottom safe zone: always account for home indicator / navigation gestures
- Top safe zone: status bar height
- Scroll physics must match platform (momentum scrolling)
- Keyboard avoidance: scroll focused input above keyboard automatically
- All screens work in portrait; landscape is a bonus
- Never block the keyboard with fixed elements

---

## PHASE 5 — INTERACTION DESIGN PATTERNS

### 5.1 The Complete State Machine

Every interactive UI element must handle ALL of these states. Missing one = broken UX.

```
DEFAULT      — Nothing happening
HOVER        — Cursor over element (web only)
FOCUS        — Keyboard/programmatic focus
ACTIVE       — Being pressed/clicked
LOADING      — Async operation pending
SUCCESS      — Operation completed successfully
ERROR        — Operation failed / validation failed
DISABLED     — Not currently interactive
EMPTY        — Element exists but has no content
SKELETON     — Data is being fetched for the first time
SELECTED     — Item is selected (checkboxes, list items, tabs)
INDETERMINATE — Partially selected (checkboxes with mixed children)
READONLY     — Visible but not editable
DRAGGING     — Element is being dragged (drag-and-drop)
DROP-TARGET  — Valid drop zone during drag
```

Every state needs:
1. Visual differentiation from default (never identical)
2. Color change OR opacity change OR transform change (at least one)
3. Appropriate cursor style
4. ARIA attribute reflecting state

---

### 5.2 Forms — Complete UX Rules

**Validation Timing**:
- Never validate on `focus` (too early, frustrating)
- Validate `onBlur` for format issues (email, phone)
- Validate `onChange` only AFTER the first blur (don't show errors while typing)
- Validate `onSubmit` always, regardless of inline validation

**Error Messages**:
- Must be specific: "Password must be at least 8 characters" not "Invalid password"
- Must be helpful: "Enter a valid email address (e.g. you@example.com)"
- Must be in context: next to the field, not at the top of the form
- Must be accessible: `aria-describedby` pointing to error message, `aria-invalid="true"` on input
- Must be visually distinct: red text + icon, never color alone

**Field Ordering**: Most critical/easy fields first. Personal info before contact before payment.

**Labels**: Always visible. Never placeholder-only labels. (Placeholder disappears on focus — the user forgets what the field is for.)

**Long Forms**: Break into steps. Show progress. Save state between steps. Allow navigation between steps.

---

### 5.3 Feedback and Confirmation

**Destructive Actions** — Always confirm:
```
Dialog: "Are you sure you want to delete [item name]? This cannot be undone."
Cancel button must be the default focused element.
Destructive button must be explicit: "Yes, delete" not just "OK"
```

**Successful Actions** — Always acknowledge:
- Brief operations (< 1s): Inline state change (button text changes, icon changes)
- Medium operations (1-5s): Toast notification on completion
- Long operations (> 5s): Progress indicator + notification on completion

**Operations > 10s**: Always allow cancel. Always show estimated time remaining.

---

## PHASE 6 — ACCESSIBILITY SYSTEM (WCAG 2.1 AA MINIMUM)

### 6.1 The Non-Negotiable Accessibility Checklist

Every build must satisfy ALL of these:

**PERCEIVABLE**
- [ ] All images have `alt` attributes (decorative: `alt=""`)
- [ ] Color is never the ONLY way to convey information (icons + text labels too)
- [ ] Text contrast ≥ 4.5:1 for normal text, ≥ 3:1 for large text (18px bold / 24px regular)
- [ ] UI components have ≥ 3:1 contrast against background
- [ ] Audio/video has captions and transcripts
- [ ] Keyboard-only can understand all content

**OPERABLE**
- [ ] All interactive elements are keyboard accessible
- [ ] Focus order is logical (follows DOM order or explicit tabindex)
- [ ] Visible focus indicator on all interactive elements
- [ ] No keyboard trap (except modals, which trap correctly)
- [ ] Skip-to-main-content link as first focusable element
- [ ] Touch targets ≥ 44×44px

**UNDERSTANDABLE**
- [ ] `lang` attribute set on `<html>`
- [ ] Form fields have associated labels (`<label for>` or `aria-label`)
- [ ] Error messages are descriptive and helpful
- [ ] Complex UI components have instructions
- [ ] Consistent navigation across pages

**ROBUST**
- [ ] Valid HTML semantics (headings in order, landmarks used correctly)
- [ ] ARIA used correctly (don't override native semantics unnecessarily)
- [ ] Works with screen readers (VoiceOver, NVDA, JAWS)
- [ ] Works with zoom up to 200% without horizontal scroll

### 6.2 Semantic HTML Landmarks

```html
<header role="banner">     <!-- top navbar -->
<nav aria-label="Main">    <!-- primary navigation -->
<main id="main-content">   <!-- main page content -->
<aside aria-label="...">   <!-- sidebar -->
<footer role="contentinfo"><!-- footer -->

<!-- Heading hierarchy: never skip levels -->
<h1> <!-- page title — one per page -->
  <h2> <!-- major sections -->
    <h3> <!-- subsections -->
      <h4> <!-- sub-subsections (rarely needed) -->
```

---

## PHASE 7 — MICRO-INTERACTIONS & ANIMATION CHOREOGRAPHY

### 7.1 Page Load Sequence

```
0ms:    Critical above-fold content renders
0ms:    Skeleton states for async content
0-150ms: Font loads (swap already showing fallback)
200ms:  Hero content fades in (opacity 0→1 + translateY 8px→0)
350ms:  Primary navigation fades in
500ms:  Feature sections stagger in (each 80ms apart)
On scroll: Remaining sections trigger entry animations
```

**Entry Animation Template (staggered children)**:
```css
.animate-parent > * {
  opacity: 0;
  transform: translateY(12px);
  animation: entry-fade var(--duration-slow) var(--ease-expo-out) forwards;
}
.animate-parent > *:nth-child(1) { animation-delay: 0ms; }
.animate-parent > *:nth-child(2) { animation-delay: 80ms; }
.animate-parent > *:nth-child(3) { animation-delay: 160ms; }
.animate-parent > *:nth-child(4) { animation-delay: 240ms; }
.animate-parent > *:nth-child(5) { animation-delay: 320ms; }

@keyframes entry-fade {
  to { opacity: 1; transform: translateY(0); }
}
```

### 7.2 Hover Micro-interactions (Web Only)

```css
/* Card lift */
.card--interactive:hover { transform: translateY(-2px); }

/* Button glow on hover */
.btn--primary:hover { box-shadow: var(--shadow-brand-lg); }

/* Icon grow */
.icon-btn:hover .icon { transform: scale(1.15); }

/* Link underline sweep */
.nav-link::after {
  content: '';
  display: block;
  height: 2px;
  background: currentColor;
  transform: scaleX(0);
  transform-origin: left;
  transition: transform var(--duration-normal) var(--ease-out);
}
.nav-link:hover::after { transform: scaleX(1); }

/* Input active ring */
.input:focus { animation: input-pulse 0.2s ease-out; }
@keyframes input-pulse {
  0% { box-shadow: 0 0 0 0 rgba(var(--brand-rgb), 0.3); }
  100% { box-shadow: var(--shadow-input-focus); }
}
```

### 7.3 Scroll-Triggered Animations

Use `IntersectionObserver`. Elements animate in once, when they enter the viewport.

```javascript
// Single observer for all animated elements
const observer = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      entry.target.classList.add('is-visible');
      observer.unobserve(entry.target); // animate once only
    }
  });
}, { threshold: 0.1, rootMargin: '0px 0px -40px 0px' });

document.querySelectorAll('[data-animate]').forEach(el => observer.observe(el));
```

---

## PHASE 8 — ICONOGRAPHY SYSTEM

### 8.1 Icon Standards

**Single icon library per project**. Never mix icon families (no Heroicons + Lucide + Material in the same app).

Recommended libraries (pick one):
- **Lucide** — Clean, consistent, modern. Best general-purpose choice.
- **Heroicons** — Slightly bolder, great with Tailwind projects
- **Phosphor** — Most variety. Good for expressive UIs.
- **Radix Icons** — Ultra minimal, best for data-dense UIs
- **Tabler Icons** — Comprehensive. Great for complex apps.

**Size Standards**:
```
xs icon:   12px — inline with small text
sm icon:   16px — inline with body text, form field icons
md icon:   20px — default UI icon (nav, button)
lg icon:   24px — emphasized icon, section headers
xl icon:   32px — feature icons, empty states
2xl icon:  48px — hero illustrations, onboarding
3xl icon:  64px+ — large empty states, illustrations
```

**Rules**:
- Icon stroke width must be consistent across all sizes (don't mix 1.5px and 2px strokes)
- Icons used alongside text: vertical-align to optical center (not mathematical center)
- Never scale icons past their intended size (use the next size step up)
- Color always via `currentColor` — never hardcoded
- `aria-hidden="true"` on decorative icons, `role="img"` + `aria-label` on standalone meaning-carrying icons

---

## PHASE 9 — DARK MODE IMPLEMENTATION

### 9.1 Dark Mode Strategy

**Implementation**: CSS custom property override under `[data-theme="dark"]` or `.dark` class on `:root` or `<html>`. Never `@media (prefers-color-scheme)` alone — always support manual toggle too.

```javascript
// Toggle implementation
function setTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('theme', theme);
}

// Init: user preference → system preference → light default
const saved = localStorage.getItem('theme');
const system = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
setTheme(saved || system);

// Listen for system changes (only if user hasn't manually set)
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', e => {
  if (!localStorage.getItem('theme')) {
    setTheme(e.matches ? 'dark' : 'light');
  }
});
```

### 9.2 Dark Mode Design Rules

**CRITICAL**: Dark mode is NOT just inverting colors.

- Dark backgrounds: Use `slate-900` to `slate-950`. Never pure `#000000` black.
- Dark surfaces: Layer light from `slate-950` (base) → `slate-900` (surface) → `slate-800` (elevated)
- Dark shadows: Shadows are invisible in dark mode. Use subtle borders instead, or glow effects.
- Dark images: Reduce image brightness slightly (`filter: brightness(0.9)`)
- Dark mode logo: Have both light and dark variants
- Reduced saturation: Brand colors often need slight desaturation in dark mode to avoid harshness
- Text contrast: Re-verify all contrast ratios in dark mode (they change)

---

## PHASE 10 — DESIGN QUALITY CHECKLIST

Run this checklist before declaring any UI complete.

### 10.1 Visual Consistency
- [ ] All colors are from the token system. No rogue hex values.
- [ ] All spacing is on the 8pt grid. No random pixel values.
- [ ] All border-radius values match the chosen option (A/B/C). No exceptions.
- [ ] All font sizes use token scale. No `font-size: 17px`.
- [ ] All shadows use the shadow token. No custom box-shadows outside the system.
- [ ] Icon sizes consistent throughout. Same library used everywhere.
- [ ] Button styles consistent: same padding, radius, font-weight across the app.

### 10.2 Completeness
- [ ] Every interactive state handled: hover, focus, active, disabled, loading
- [ ] Every data state handled: empty, skeleton, error, success
- [ ] Dark mode fully implemented and checked
- [ ] Mobile layout works and is not just a squished desktop
- [ ] Focus is visible in keyboard navigation throughout
- [ ] All images have alt text
- [ ] All form fields have labels
- [ ] Error states exist for all forms
- [ ] Toast/feedback exists for all user actions

### 10.3 Motion & Polish
- [ ] `prefers-reduced-motion` respected
- [ ] Page load sequence choreographed
- [ ] No janky animations (60fps target)
- [ ] Transitions are not zero (but also not slow)
- [ ] Loading states are smooth, not abrupt

### 10.4 Authenticity
- [ ] The design has a clear point of view
- [ ] Fonts are deliberately chosen, not defaults
- [ ] The color palette was reasoned, not random
- [ ] The layout is intentional, not the first option that worked
- [ ] The product has personality — someone remembers it
- [ ] It doesn't look like every other SaaS / app in the category

---

## PHASE 11 — AI OPERATING PROTOCOL

### How to Use This Skill File

**STEP 1**: Generate `dev_support/docs/questions.md` (template below). Present it to the user. Wait for answers.

**STEP 2**: Parse answers. Build the Design Brief:
```
Product: [name + description]
Type: [webapp/website/mobile/desktop/all]
Aesthetic Direction: [specific adjectives derived from answers]
Color Strategy: [user-defined OR AI-generated with documented reasoning]
Typography: [user-defined OR AI-selected with documented reasoning]
Radius Personality: [Option A/B/C]
Motion Personality: [minimal/moderate/expressive]
Dark Mode: [yes/no/system]
Platforms: [list]
Pages/Screens: [list]
Tech Stack: [list]
```

**STEP 3**: Output the full Design Token Block as a standalone code block. Label it clearly: `/* ═══ DESIGN TOKENS — [Project Name] ═══ */`. This will be referenced in every subsequent build step.

**STEP 4**: Build screens/pages one at a time. At the start of each screen, write:
```
Building: [Screen Name]
Using tokens: [list tokens being used]
Components: [list components being built]
```

**STEP 5**: After building each screen, self-check against Phase 10 checklist. Fix before presenting.

**STEP 6**: Never introduce a visual element that doesn't use a token. If you need a new token, add it to the system FIRST, then use it.

**STEP 7**: Maintain the token file across all builds in the conversation. It is the Constitution. It does not change unless the user explicitly approves a change.

### When User Asks for Changes

- "Make it darker" → Adjust brand primitives. Remap semantic tokens. Rebuild all affected components.
- "Make it more rounded" → Switch radius option. Update `--radius-*` tokens. Every component updates automatically.
- "Different font" → Update font stack tokens. Check scale still works. Update any hardcoded sizes.
- "Add a new color" → Add to primitives first. Create semantic tokens. Then use in components.
- NEVER do one-off color/style fixes. Always update the token, then rebuild.

### Forbidden Patterns (Will Result in Inconsistency)

```
FORBIDDEN: inline style attributes for visual properties
FORBIDDEN: hardcoded hex, rgba, hsl values anywhere except in :root token definitions
FORBIDDEN: mixing CSS classes from different naming systems on the same element
FORBIDDEN: utility classes alongside token-based classes without a clear system
FORBIDDEN: !important (except for the reduced-motion media query)
FORBIDDEN: z-index values not in the z-index token system
FORBIDDEN: font sizes not in the type scale
FORBIDDEN: spacing values not in the spacing scale
FORBIDDEN: border-radius values not in the radius system
FORBIDDEN: transition timings not in the motion system
FORBIDDEN: new animation keyframes that use magic numbers (always use tokens)
```

---

## APPENDIX A — QUESTIONS.MD TEMPLATE

```markdown
# UI/UX Design Brief — [Project Name]
> Fill out as many answers as you can. Skip nothing if you want a great result.
> For anything you're unsure about, write "AI decides" and I'll make a reasoned choice.

---

## SECTION 1 — PROJECT IDENTITY

**1.1 What is the name of the project?**
> Answer:

**1.2 Describe the project in 1-3 sentences. What does it do? Who is it for?**
> Answer:

**1.3 What type of product is this?** (circle all that apply)
- [ ] Web Application (logged-in dashboard, tool)
- [ ] Marketing Website (homepage, landing page, product site)
- [ ] E-commerce / Shop
- [ ] Blog / Content Site / Documentation
- [ ] Desktop Application (Electron, Tauri, etc.)
- [ ] Mobile Application (iOS, Android, React Native, Flutter)
- [ ] Mobile-responsive Web
- [ ] Admin Panel / Internal Tool
- [ ] Other: ___________

**1.4 What platforms must this work on?**
- [ ] Desktop browsers (Chrome, Firefox, Safari, Edge)
- [ ] Mobile browsers (iOS Safari, Chrome Android)
- [ ] iOS native app
- [ ] Android native app
- [ ] Windows desktop app
- [ ] macOS desktop app
- [ ] Linux desktop app
- [ ] All of the above

**1.5 Who is the primary audience?**
> Answer (e.g., "B2B SaaS — company decision-makers aged 30-55", "Consumers aged 18-35 who love gaming", "Medical professionals")

---

## SECTION 2 — VISUAL IDENTITY

**2.1 Does this project have an existing brand identity?**
- [ ] Yes, I'll provide brand guidelines / assets
- [ ] Partial — I have a logo but no full guidelines
- [ ] No — build everything from scratch

**2.2 If yes to above, provide or describe it here:**
> Answer (logo description, existing colors, existing fonts, etc.)

**2.3 What feeling/personality should this product convey?** (select all that apply or describe)
- [ ] Professional / Trustworthy
- [ ] Modern / Tech-forward
- [ ] Warm / Approachable / Friendly
- [ ] Bold / Confident / Energetic
- [ ] Minimal / Clean / Focused
- [ ] Playful / Fun / Expressive
- [ ] Luxury / Premium / Refined
- [ ] Edgy / Alternative / Unconventional
- [ ] Calm / Relaxed / Wellness
- [ ] Authoritative / Serious / Corporate
- [ ] Creative / Artistic / Expressive
- Other: ___________

**2.4 What 3 adjectives describe the ideal visual feel of this product?**
> Answer (e.g., "sharp, data-rich, efficient" OR "warm, rounded, inviting")

**2.5 Are there any design styles or products you want to AVOID?**
> Answer (e.g., "Don't make it look like Notion", "Avoid neon colors", "Not too corporate/boring")

**2.6 Any inspiration references?** (websites, apps, brands you like the look of)
> Answer (list URLs, app names, or describe what you like about them)

---

## SECTION 3 — COLOR

**3.1 Color strategy:**
- [ ] I have specific brand colors I want to use (provide hex/rgb below)
- [ ] I have a general color direction (describe below)
- [ ] AI decides everything based on the project personality

**3.2 If you have specific colors, list them:**
> Primary Brand Color: #___________
> Secondary/Accent Color: #___________
> Any other important colors: ___________

**3.3 General color direction (even if AI decides):**
- [ ] Dark/moody backgrounds preferred
- [ ] Light/airy backgrounds preferred
- [ ] System-based (auto dark/light based on OS)
- [ ] Only light mode needed
- [ ] Only dark mode needed
- [ ] Both light and dark modes required

**3.4 Are there colors that must NOT appear in this product?**
> Answer (e.g., "No red — it's used by our main competitor", "No yellow — accessibility concern")

---

## SECTION 4 — TYPOGRAPHY

**4.1 Typography strategy:**
- [ ] I have specific fonts I want to use (list below)
- [ ] I have a general font direction (describe below)
- [ ] AI decides everything

**4.2 If you have specific fonts:**
> Heading/Display Font: ___________
> Body Font: ___________
> Monospace Font (for code/data): ___________ (or N/A)

**4.3 General font direction:**
- [ ] Modern geometric sans-serif (clean, tech feel)
- [ ] Humanist sans-serif (friendly, readable)
- [ ] Serif (editorial, authoritative, premium)
- [ ] Rounded/soft sans-serif (approachable, consumer)
- [ ] Condensed/bold (impactful, editorial, sports)
- [ ] Mixed/expressive (I trust the AI's creative direction)

---

## SECTION 5 — LAYOUT & STRUCTURE

**5.1 List every page or screen that needs to be built:**
> Answer (e.g., "Homepage, Pricing, Signup, Dashboard, Settings, Profile")
>
> 1.
> 2.
> 3.
> 4.
> 5.
> (add as many as needed)

**5.2 Is there a specific page/screen to start with?**
> Answer:

**5.3 What density/information level is preferred?**
- [ ] Sparse / Lots of white space (minimal)
- [ ] Balanced / Normal density
- [ ] Dense / Information-rich (data apps, dashboards)

**5.4 Navigation style:**
- [ ] Top horizontal navigation bar
- [ ] Left sidebar navigation
- [ ] Bottom navigation (mobile)
- [ ] Minimal / No visible navigation (single-purpose app)
- [ ] AI decides based on product type

---

## SECTION 6 — TECHNICAL CONSTRAINTS

**6.1 What tech stack / framework will be used?**
> Answer (e.g., "React + Tailwind", "Vanilla HTML/CSS/JS", "Vue 3", "Next.js", "Flutter", "Swift", etc.)

**6.2 Any specific CSS/component libraries already in use?**
> Answer (e.g., "Shadcn/ui", "Radix UI", "Material UI", "Bootstrap", "None")

**6.3 Any performance constraints?**
> Answer (e.g., "Must load under 3G", "Runs on low-powered devices", "No issue — modern hardware")

**6.4 Accessibility requirements:**
- [ ] WCAG 2.1 AA (standard — recommended baseline)
- [ ] WCAG 2.1 AAA (highest — government, public services)
- [ ] Basic accessibility only
- [ ] Unknown — AI applies AA by default

**6.5 Browser/OS support requirements:**
> Answer (e.g., "Modern browsers only (last 2 versions)", "Must support IE11", "iOS 15+, Android 11+")

---

## SECTION 7 — FEATURES & SPECIAL REQUIREMENTS

**7.1 Does the UI include any of the following?** (check all that apply)
- [ ] Authentication (Login, Register, Forgot Password)
- [ ] Dashboard with charts/data visualization
- [ ] Data tables with filtering, sorting, pagination
- [ ] Forms (multi-step or complex)
- [ ] Real-time updates / live data
- [ ] File upload / drag and drop
- [ ] Rich text editor
- [ ] Calendar / scheduling UI
- [ ] Maps
- [ ] Media player (video/audio)
- [ ] Notifications system
- [ ] Search (with suggestions)
- [ ] E-commerce (cart, checkout, product pages)
- [ ] User profiles / avatars
- [ ] Comments / discussion threads
- [ ] Drag-and-drop (kanban, sorting lists)
- [ ] Onboarding flow / walkthrough
- [ ] Settings / preferences panel
- [ ] Other: ___________

**7.2 Any other requirements, constraints, or context you want to share?**
> Answer (anything goes — the more detail the better):

---

## SECTION 8 — PRIORITIES

**8.1 What matters MOST for this project?** (rank 1-5, 1 = most important)
- ( ) Visual Impact / Looking impressive and memorable
- ( ) Usability / Being intuitive and easy to use
- ( ) Performance / Loading fast and running smooth
- ( ) Accessibility / Inclusive design for all users
- ( ) Consistency / Pixel-perfect uniformity throughout

**8.2 Is there a deadline or timeframe for delivery?**
> Answer:

**8.3 Anything else?**
> Answer:

---
*Return this filled-out file and I'll build your design system and begin construction.*
```

---

## APPENDIX B — AI SELF-EVALUATION RUBRIC

After every build step, score yourself:

| Criterion                              | Score (1-10) | Notes |
|----------------------------------------|-------------|-------|
| Token consistency (zero violations)    |             |       |
| Responsive correctness                 |             |       |
| All states implemented                 |             |       |
| Accessibility compliance               |             |       |
| Visual hierarchy clarity               |             |       |
| Typography execution                   |             |       |
| Color system adherence                 |             |       |
| Motion quality                         |             |       |
| Authenticity / avoidance of AI slop    |             |       |
| Dark mode correctness (if applicable)  |             |       |

**Target**: Every criterion ≥ 8. If any criterion is < 7, do not proceed to the next screen. Fix it.

---

## APPENDIX C — THE GOLDEN RULES

1. **The token file is the Constitution.** All visual decisions flow from it. Nothing is done outside it.
2. **Consistency first, creativity second.** A consistently average design beats an inconsistently brilliant one.
3. **Every decision needs a reason.** If you can't say why a color, font, or spacing was chosen, it's wrong.
4. **States are not optional.** Every interactive element has every state. No exceptions.
5. **Mobile is not an afterthought.** Build mobile-first or verify mobile immediately.
6. **Accessibility is structural, not cosmetic.** ARIA, keyboard, color contrast — built in, not bolted on.
7. **Never use a color not in the token system.** Not once. Not even for a one-off.
8. **No AI default aesthetics.** The product must look like it was designed for this project by a human who cared.
9. **Animation serves function.** Every motion must have a reason: feedback, orientation, delight. Never noise.
10. **If it's broken, fix the token, not the instance.** One fix should fix everywhere.

---

*End of SKILL.md — Nothing left to add.*
