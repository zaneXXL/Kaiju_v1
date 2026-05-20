# UI/UX Design Brief — Kaiju CAD
> Fill out as many answers as you can. Skip nothing if you want a great result.
> For anything you're unsure about, write "AI decides" and I'll make a reasoned choice.

---

## SECTION 1 — PROJECT IDENTITY

**1.1 What is the name of the project?**
> Answer: Kaiju CAD

**1.2 Describe the project in 1-3 sentences. What does it do? Who is it for?**
> Answer: A hybrid computational engineering CAD modeler combining parametric (FreeCAD) and voxel (PicoGK) engines. It is a professional-grade web application for engineers and designers.

**1.3 What type of product is this?** (circle all that apply)
- [x] Web Application (logged-in dashboard, tool)
- [ ] Marketing Website (homepage, landing page, product site)
- [ ] E-commerce / Shop
- [ ] Blog / Content Site / Documentation
- [ ] Desktop Application (Electron, Tauri, etc.)
- [ ] Mobile Application (iOS, Android, React Native, Flutter)
- [x] Mobile-responsive Web
- [ ] Admin Panel / Internal Tool
- [ ] Other: ___________

**1.4 What platforms must this work on?**
- [x] Desktop browsers (Chrome, Firefox, Safari, Edge)
- [ ] Mobile browsers (iOS Safari, Chrome Android)
- [ ] iOS native app
- [ ] Android native app
- [ ] Windows desktop app
- [ ] macOS desktop app
- [ ] Linux desktop app
- [ ] All of the above

**1.5 Who is the primary audience?**
> Answer: Computational engineers, industrial designers, and CAD professionals.

---

## SECTION 2 — VISUAL IDENTITY

**2.1 Does this project have an existing brand identity?**
- [ ] Yes, I'll provide brand guidelines / assets
- [ ] Partial — I have a logo but no full guidelines
- [x] No — build everything from scratch (Modernizing existing dark/blue prototype)

**2.2 If yes to above, provide or describe it here:**
> Answer: Current prototype uses dark mode with deep blues. The goal is to move to a professional white/professional aesthetic while keeping it feeling "premium" and state-of-the-art.

**2.3 What feeling/personality should this product convey?** (select all that apply or describe)
- [x] Professional / Trustworthy
- [x] Modern / Tech-forward
- [ ] Warm / Approachable / Friendly
- [ ] Bold / Confident / Energetic
- [x] Minimal / Clean / Focused
- [ ] Playful / Fun / Expressive
- [x] Luxury / Premium / Refined
- [ ] Edgy / Alternative / Unconventional
- [ ] Calm / Relaxed / Wellness
- [x] Authoritative / Serious / Corporate
- [ ] Creative / Artistic / Expressive
- Other: ___________

**2.4 What 3 adjectives describe the ideal visual feel of this product?**
> Answer: Precise, Professional, High-Tech.

**2.5 Are there any design styles or products you want to AVOID?**
> Answer: Avoid "AI slop" aesthetics (purple/white gradients). Avoid cluttered, non-standard CAD interfaces.

**2.6 Any inspiration references?** (websites, apps, brands you like the look of)
> Answer: Linear, Apple, Stripe (for clean professionalism), high-end industrial software like nTop or modern CAD webapps like Onshape.

---

## SECTION 3 — COLOR

**3.1 Color strategy:**
- [ ] I have specific brand colors I want to use (provide hex/rgb below)
- [ ] I have a general color direction (describe below)
- [x] AI decides everything based on the project personality (Aiming for a professional white/light theme with high-tech accents)

**3.2 If you have specific colors, list them:**
> Primary Brand Color: #___________
> Secondary/Accent Color: #___________
> Any other important colors: ___________

**3.3 General color direction (even if AI decides):**
- [ ] Dark/moody backgrounds preferred
- [x] Light/airy backgrounds preferred (Modern professional white)
- [ ] System-based (auto dark/light based on OS)
- [ ] Only light mode needed
- [ ] Only dark mode needed
- [x] Both light and dark modes required

**3.4 Are there colors that must NOT appear in this product?**
> Answer: No neon/unprofessional colors.

---

## SECTION 4 — TYPOGRAPHY

**4.1 Typography strategy:**
- [ ] I have specific fonts I want to use (list below)
- [ ] I have a general font direction (describe below)
- [x] AI decides everything (Selecting high-tech geometric sans-serif for display/UI)

**4.2 If you have specific fonts:**
> Heading/Display Font: ___________
> Body Font: ___________
> Monospace Font (for code/data): JetBrains Mono or similar for engineering data

**4.3 General font direction:**
- [x] Modern geometric sans-serif (clean, tech feel)
- [ ] Humanist sans-serif (friendly, readable)
- [ ] Serif (editorial, authoritative, premium)
- [ ] Rounded/soft sans-serif (approachable, consumer)
- [ ] Condensed/bold (impactful, editorial, sports)
- [ ] Mixed/expressive (I trust the AI's creative direction)

---

## SECTION 5 — LAYOUT & STRUCTURE

**5.1 List every page or screen that needs to be built:**
> Answer:
>
> 1. Main CAD Viewport (Central workspace)
> 2. Model Tree (Left panel)
> 3. Task Panel / Tool Options (Left/Floating panel)
> 4. Property View (Data panel)
> 5. Workbench Switcher / Toolbar
> 6. AI Command Bar / Search
> (add as many as needed)

**5.2 Is there a specific page/screen to start with?**
> Answer: Main modeling workspace (integrating the FreeCAD UI logic into the Kaiju shell).

**5.3 What density/information level is preferred?**
- [ ] Sparse / Lots of white space (minimal)
- [ ] Balanced / Normal density
- [x] Dense / Information-rich (data apps, dashboards - standard for CAD)

**5.4 Navigation style:**
- [ ] Top horizontal navigation bar
- [x] Left sidebar navigation (Workbench and Model Tree)
- [ ] Bottom navigation (mobile)
- [ ] Minimal / No visible navigation (single-purpose app)
- [ ] AI decides based on product type

---

## SECTION 6 — TECHNICAL CONSTRAINTS

**6.1 What tech stack / framework will be used?**
> Answer: Vanilla HTML/CSS/JS (with potential for future framework migration).

**6.2 Any specific CSS/component libraries already in use?**
> Answer: Custom vanilla CSS system. No external libraries currently.

**6.3 Any performance constraints?**
> Answer: High — must handle real-time 3D rendering and complex parametric updates.

**6.4 Accessibility requirements:**
- [ ] WCAG 2.1 AA (standard — recommended baseline)
- [ ] WCAG 2.1 AAA (highest — government, public services)
- [x] Basic accessibility only
- [ ] Unknown — AI applies AA by default

**6.5 Browser/OS support requirements:**
> Answer: Modern desktop browsers only.

---

## SECTION 7 — FEATURES & SPECIAL REQUIREMENTS

**7.1 Does the UI include any of the following?** (check all that apply)
- [ ] Authentication (Login, Register, Forgot Password)
- [ ] Dashboard with charts/data visualization
- [x] Data tables with filtering, sorting, pagination (Property View)
- [x] Forms (multi-step or complex) (Tool task panels)
- [x] Real-time updates / live data (3D Viewport)
- [ ] File upload / drag and drop
- [ ] Rich text editor
- [ ] Calendar / scheduling UI
- [ ] Maps
- [ ] Media player (video/audio)
- [ ] Notifications system
- [x] Search (with suggestions) (AI Command Bar)
- [ ] E-commerce (cart, checkout, product pages)
- [ ] User profiles / avatars
- [ ] Comments / discussion threads
- [x] Drag-and-drop (kanban, sorting lists) (Model Tree reordering)
- [ ] Onboarding flow / walkthrough
- [x] Settings / preferences panel
- [x] Other: 3D Gizmo interaction, Parametric Feature Tree

**7.2 Any other requirements, constraints, or context you want to share?**
> Answer: The UI must bridge FreeCAD's legacy logic (from C++ .ui files) into a modern, premium web interface. It must remain functional for "Hybrid" engineering.

---

## SECTION 8 — PRIORITIES

**8.1 What matters MOST for this project?** (rank 1-5, 1 = most important)
- (2) Visual Impact / Looking impressive and memorable
- (1) Usability / Being intuitive and easy to use
- (3) Performance / Loading fast and running smooth
- (5) Accessibility / Inclusive design for all users
- (4) Consistency / Pixel-perfect uniformity throughout

**8.2 Is there a deadline or timeframe for delivery?**
> Answer: Fast iteration for MVP.

**8.3 Anything else?**
> Answer: Keep the "Kaiju" spirit — it's powerful, professional, and slightly futuristic.

---
*Return this filled-out file and I'll build your design system and begin construction.*
