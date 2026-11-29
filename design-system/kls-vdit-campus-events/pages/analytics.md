# Analytics Page Overrides

> **PROJECT:** KLS VDIT Campus Events
> **Generated:** 2026-11-27
> **Page Type:** Operate / Data Visualizations (`#tab-analytics`)

> Rules in this file override `design-system/kls-vdit-campus-events/MASTER.md` where specified.

---

## Charting & Accessibility Rules

1. **Category Count (>5 items):** `chart-category` tracks 7 event categories (`Technical Workshop`, `Hackathon`, `Seminar / Guest Lecture`, `Cultural Fest`, `Coding Contest`, `Sports Meet`, `Webinar`). Render as a **sorted Horizontal Bar Chart (`indexAxis: 'y'`)** rather than a multi-slice doughnut/pie chart for clear scanability and contrast.
2. **Cohesive Data Series Palette:**
   - **Branch Registrations (`chart-dept`):** Descending sorted bar series anchored in Prussian Cobalt (`#1D4ED8`, hover `#3B5FBF`).
   - **Registered vs. Verified Turnout (`chart-turnout-comp`):** Grouped bars comparing `Registered` (`rgba(22, 24, 29, 0.15)` neutral limestone) against `Verified Attendance (QR)` (`#15803D` semantic positive).
   - **Sentiment Polarity (`chart-sentiment`):** Strictly 3 segments (`Positive` `#15803D`, `Neutral` `#A16207`, `Negative` `#C2410C`) rendered as a thin-ring Doughnut (`cutout: '64%'`).
3. **Warm Limestone Gridlines & Ticks:**
   - Gridlines: `rgba(22, 24, 29, 0.08)` (horizontal only on vertical bar charts; vertical only on horizontal bar charts).
   - Ticks & Legends: `#484D58` (`--text-secondary`).
4. **Refresh Feedback:** Keep interactive refresh control crisp without disabling focus; avoid blocking layout shifts on redraw.
