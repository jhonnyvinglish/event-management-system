/**
 * Application Frontend Logic for KLS VDIT Event Management System
 * Department of Computer Science & Engineering
 */

let currentUser = null;
let currentEvents = [];
let activeBookingMinQuantity = 1;
let activeBookingMaxQuantity = 20;
let activeBookingIdDocId = null;
let activeBookingIdDocType = null;
let activeBookingMemberDocs = [];
let bookingIdUploadInFlight = false;
let currentUPIEventId = null;
let html5QrScanner = null;
let typingDebounceTimer = null;
let charts = {};

// Chart.js Warm Limestone Folio Theme Defaults
if (typeof Chart !== "undefined") {
  Chart.defaults.color = "#484D58";
  Chart.defaults.borderColor = "rgba(22, 24, 29, 0.08)";
  Chart.defaults.font.family = "'Schibsted Grotesk', -apple-system, BlinkMacSystemFont, sans-serif";
  if (Chart.defaults.plugins && Chart.defaults.plugins.tooltip) {
    Chart.defaults.plugins.tooltip.backgroundColor = "#FCFBF7";
    Chart.defaults.plugins.tooltip.borderColor = "rgba(22, 24, 29, 0.16)";
    Chart.defaults.plugins.tooltip.borderWidth = 1;
    Chart.defaults.plugins.tooltip.titleColor = "#16181D";
    Chart.defaults.plugins.tooltip.bodyColor = "#484D58";
    Chart.defaults.plugins.tooltip.padding = 10;
    Chart.defaults.plugins.tooltip.cornerRadius = 8;
  }
}

// Unified Lucide-geometry 24x24 (stroke-width=1.5) SVG Icon System
const UI_ICON_PATHS = {
  checkCircle: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
  xCircle: '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6M9 9l6 6"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  alertTriangle: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  graduationCap: '<path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c0 2 2.7 3 6 3s6-1 6-3v-5"/>',
  chalkboard: '<path d="M2 6a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z"/><path d="M12 18v3M8 21h8"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
  logIn: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><polyline points="10 17 15 12 10 7"/><line x1="15" x2="3" y1="12" y2="12"/>',
  userPlus: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><line x1="19" x2="19" y1="8" y2="14"/><line x1="22" x2="16" y1="11" y2="11"/>',
  userCheck: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><polyline points="16 11 18 13 22 9"/>',
  eye: '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/>',
  mail: '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
  calendar: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  calendarX: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M10 14l4 4M14 14l-4 4"/>',
  mapPin: '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',
  briefcase: '<path d="M16 20V4a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16"/><rect width="20" height="14" x="2" y="6" rx="2"/>',
  qrCode: '<rect width="5" height="5" x="3" y="3" rx="1"/><rect width="5" height="5" x="16" y="3" rx="1"/><rect width="5" height="5" x="3" y="16" rx="1"/><path d="M21 16h-3a2 2 0 0 0-2 2v3M21 21v.01M12 7v3a2 2 0 0 1-2 2H7M3 12h.01M12 3h.01M12 16v.01M16 12h1M21 12v.01M12 21v-1"/>',
  ticket: '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 17v2M13 11v2"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  expand: '<polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" x2="14" y1="3" y2="10"/><line x1="3" x2="10" y1="21" y2="14"/>',
  messageSquare: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  edit: '<path d="M12 20h9"/><path d="M16.376 3.622a1 1 0 0 1 3.002 3.002L7.368 18.635a2 2 0 0 1-.855.506l-2.872.838a.5.5 0 0 1-.62-.62l.838-2.872a2 2 0 0 1 .506-.854z"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/>'
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function uiIcon(name, cls = "w-4 h-4 shrink-0") {
  const path = UI_ICON_PATHS[name] || UI_ICON_PATHS.info;
  return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>`;
}

function renderEventsSkeleton(count = 3) {
  const container = document.getElementById("events-grid");
  if (!container) return;
  container.innerHTML = Array.from({ length: count }, () => `
    <div class="bento-card p-5 rounded-xl space-y-4" aria-hidden="true">
      <div class="flex items-center justify-between gap-2">
        <div class="h-5 w-20 rounded-[6px] bg-[#EAE4D7]"></div>
        <div class="h-5 w-16 rounded-[6px] bg-[#EAE4D7]"></div>
      </div>
      <div class="space-y-2">
        <div class="h-5 w-4/5 rounded bg-[#EAE4D7]"></div>
        <div class="h-3.5 w-2/5 rounded bg-[#EAE4D7]"></div>
      </div>
      <div class="space-y-2 pt-1">
        <div class="h-3 w-3/4 rounded bg-[#EAE4D7]"></div>
        <div class="h-3 w-2/3 rounded bg-[#EAE4D7]"></div>
        <div class="h-3 w-1/2 rounded bg-[#EAE4D7]"></div>
      </div>
      <div class="pt-4 border-t border-[rgba(22,24,29,0.08)] flex items-center justify-between">
        <div class="h-7 w-16 rounded bg-[#EAE4D7]"></div>
        <div class="h-9 w-28 rounded-[8px] bg-[#EAE4D7]"></div>
      </div>
    </div>
  `).join("");
}

function renderTicketsSkeleton(count = 2) {
  const container = document.getElementById("tickets-list");
  if (!container) return;
  container.innerHTML = Array.from({ length: count }, () => `
    <div class="bento-card rounded-2xl p-6 space-y-4" aria-hidden="true">
      <div class="flex items-start justify-between gap-3">
        <div class="space-y-2 flex-1">
          <div class="h-3.5 w-24 rounded bg-[#EAE4D7]"></div>
          <div class="h-5 w-3/4 rounded bg-[#EAE4D7]"></div>
          <div class="h-3 w-1/2 rounded bg-[#EAE4D7]"></div>
        </div>
        <div class="h-6 w-20 rounded-[6px] bg-[#EAE4D7]"></div>
      </div>
      <div class="flex items-center space-x-4 pt-4 border-t border-[rgba(22,24,29,0.08)]">
        <div class="w-24 h-24 rounded-[8px] bg-[#EAE4D7] shrink-0"></div>
        <div class="space-y-2 flex-1">
          <div class="h-4 w-2/3 rounded bg-[#EAE4D7]"></div>
          <div class="h-3 w-4/5 rounded bg-[#EAE4D7]"></div>
          <div class="h-3 w-1/2 rounded bg-[#EAE4D7]"></div>
        </div>
      </div>
    </div>
  `).join("");
}

function renderTableSkeleton(tbodyId, cols = 5, rows = 3) {
  const tbody = document.getElementById(tbodyId);
  if (!tbody) return;
  tbody.innerHTML = Array.from({ length: rows }, () => `
    <tr aria-hidden="true">
      ${Array.from({ length: cols }, () => `<td class="py-3 px-3"><div class="h-4 w-full rounded bg-[#EAE4D7]"></div></td>`).join("")}
    </tr>
  `).join("");
}

function initModalKeyboardClose() {
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const modalClosers = [
      ["auth-modal", closeAuthModal],
      ["ticket-modal", closeTicketModal],
      ["booking-modal", closeBookingModal],
      ["upi-payment-modal", closeUPIModal],
      ["timeout-popup-modal", closeTimeoutPopupModal],
      ["feedback-modal", closeFeedbackModal],
      ["create-event-modal", closeCreateEventModal],
      ["create-account-modal", closeCreateAccountModal],
      ["delete-account-modal", closeDeleteAccountModal],
      ["delete-event-modal", closeDeleteEventModal],
      ["broadcast-modal", closeBroadcastModal],
      ["sus-modal", closeSUSModal]
    ];
    for (const [id, fn] of modalClosers) {
      const el = document.getElementById(id);
      if (el && !el.classList.contains("hidden") && typeof fn === "function") {
        fn();
        break;
      }
    }
  });
}

// Standard System Usability Scale (SUS) Questions (Brooke 1996)
const SUS_QUESTIONS = [
  "1. I think that I would like to use this campus event management system frequently.",
  "2. I found the system unnecessarily complex.",
  "3. I thought the system was easy to use.",
  "4. I think that I would need the support of a technical person to be able to use this system.",
  "5. I found the various functions in this system were well integrated.",
  "6. I thought there was too much inconsistency in this system.",
  "7. I would imagine that most students and coordinators would learn to use this system very quickly.",
  "8. I found the system very cumbersome to use.",
  "9. I felt very confident using the system.",
  "10. I needed to learn a lot of things before I could get going with this system."
];

// Token & Session Helper
function getAuthHeaders() {
  const token = localStorage.getItem("token");
  const headers = { "Content-Type": "application/json" };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  return headers;
}

// Real-time Session Broadcast Channel & Sync
const authChannel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("campus_events_auth_channel") : null;
let currentAuthPortal = "student"; // 'student' | 'faculty' | 'participant'
let currentAuthMode = "login";     // 'login' | 'signup'
let ssoValidationTimer = null;

// Hydrate Landing Page Admit Stub & Live Hall Timetable
async function loadPublicSchedulePreview() {
  const scheduleListEl = document.getElementById("landing-schedule-list");
  if (!scheduleListEl) return;

  try {
    const res = await fetch("/api/events/public-schedule?limit=3");
    if (!res.ok) return;
    const data = await res.json();

    const featured = data.featured_pass;
    if (featured) {
      const deptEl = document.getElementById("landing-pass-dept");
      const titleEl = document.getElementById("landing-pass-title");
      const metaEl = document.getElementById("landing-pass-meta");
      const eventIdEl = document.getElementById("landing-pass-event-id");
      const capEl = document.getElementById("landing-pass-capacity");
      const regNoEl = document.getElementById("landing-pass-regno");
      const passQrCodeEl = document.getElementById("landing-pass-qr-code");

      const registered = Number(featured.registered_count ?? 0);
      const capacity = Number(featured.venue_capacity ?? 0);
      const remaining = featured.remaining_slots != null ? Number(featured.remaining_slots) : Math.max(0, capacity - registered);
      const dayTime = [featured.day_of_week, featured.time].filter(Boolean).join(", ");
      const venueLine = [featured.venue, dayTime].filter(Boolean).join(" · ");

      if (deptEl) deptEl.textContent = String(featured.department || "CSE").toUpperCase();
      if (titleEl) titleEl.textContent = featured.title || "Campus Technical Session";
      if (metaEl) metaEl.textContent = venueLine || `${featured.venue || "Main Hall"} · Scheduled`;
      if (eventIdEl) eventIdEl.textContent = featured.event_id || "EVT-001";
      if (regNoEl) {
        const statusUpper = String(featured.status || "Upcoming").toUpperCase();
        regNoEl.textContent = `STATUS · ${statusUpper}`;
      }
      if (passQrCodeEl) {
        passQrCodeEl.textContent = Number(featured.fee || 0) > 0 ? `FEE · ₹${Number(featured.fee)}` : "FREE PASS";
      }
      if (capEl) {
        capEl.textContent = capacity > 0 ? `${registered} / ${capacity} seats` : `${registered} registered`;
        capEl.className = remaining === 0 && capacity > 0
          ? "mono-font text-sm font-medium text-[#9A3412] mt-0.5 tabular-nums"
          : "mono-font text-sm font-medium text-[#15803D] mt-0.5 tabular-nums";
      }
    }

    const sessions = Array.isArray(data.upcoming_sessions) ? data.upcoming_sessions : [];
    const countEl = document.getElementById("landing-schedule-count");
    if (countEl) {
      const totalActive = Number(data.active_events ?? sessions.length);
      countEl.textContent = `${totalActive} live session${totalActive === 1 ? "" : "s"}`;
    }

    if (sessions.length > 0) {
      scheduleListEl.innerHTML = sessions.map((s) => {
        const registered = Number(s.registered_count ?? 0);
        const capacity = Number(s.venue_capacity ?? 0);
        const seatLabel = capacity > 0 ? `${registered} / ${capacity} seats` : `${registered} seats`;
        const isFull = capacity > 0 && registered >= capacity;
        return `
          <button type="button" onclick="openAuthModal('student', 'login')" class="w-full text-left px-2 py-3 rounded-[8px] flex items-center justify-between gap-4 hover:bg-[#EAE4D7] transition-colors duration-150">
            <div class="flex items-center gap-3 min-w-0">
              ${uiIcon("calendar", "w-4 h-4 shrink-0 text-[#5D626E]")}
              <div class="min-w-0">
                <div class="text-sm font-medium text-[#16181D] truncate">${escapeHtml(s.title)}</div>
                <div class="text-xs text-[#5D626E] truncate">${escapeHtml(s.department || "CSE")} · ${escapeHtml(s.venue || "Main Hall")}</div>
              </div>
            </div>
            <span class="mono-font text-xs ${isFull ? 'text-[#9A3412] font-medium' : 'text-[#484D58]'} shrink-0 tabular-nums">${escapeHtml(seatLabel)}</span>
          </button>
        `;
      }).join("");
    }
  } catch (err) {
    console.warn("Unable to hydrate public hall schedule:", err);
  }
}

// Initialize on DOM Ready
document.addEventListener("DOMContentLoaded", async () => {
  initRealtimeAuthSync();
  initModalKeyboardClose();
  initSUSForm();
  const authed = await loadCurrentUser();
  if (authed) {
    await loadEvents();
    await loadNotifications();
    switchTab(isFacultyRole() ? "dashboard" : "explore");
  } else {
    loadPublicSchedulePreview();
  }
});

// =====================================================================
// GLOBAL TOAST NOTIFICATION SYSTEM (Warm Limestone Folio)
// =====================================================================
function showToast(title, message, type = "success", durationMs = 4000) {
  const container = document.getElementById("toast-container");
  if (!container) return;

  const toastId = "toast-" + Date.now() + "-" + Math.floor(Math.random() * 1000);
  const toastEl = document.createElement("div");
  toastEl.id = toastId;
  toastEl.setAttribute("role", "alert");
  toastEl.setAttribute("aria-live", "assertive");

  let borderColor = "border-[#15803D]/35";
  let iconHtml = uiIcon("checkCircle", "w-4 h-4 text-[#15803D]");

  if (type === "error") {
    borderColor = "border-[#C2410C]/40";
    iconHtml = uiIcon("xCircle", "w-4 h-4 text-[#9A3412]");
  } else if (type === "info") {
    borderColor = "border-[#1D4ED8]/35";
    iconHtml = uiIcon("info", "w-4 h-4 text-[#1D4ED8]");
  } else if (type === "warning") {
    borderColor = "border-[#B45309]/40";
    iconHtml = uiIcon("alertTriangle", "w-4 h-4 text-[#854D0E]");
  }

  toastEl.className = `pointer-events-auto p-4 rounded-xl bg-[#FCFBF7] border ${borderColor} shadow-[0_12px_28px_rgba(22,24,29,0.12)] flex items-start space-x-3 transition-[transform,opacity] duration-200 transform translate-y-2 opacity-0`;
  toastEl.innerHTML = `
    <div class="p-2 rounded-[8px] bg-[#EAE4D7] shrink-0 mt-0.5">
      ${iconHtml}
    </div>
    <div class="flex-1 min-w-0 pr-2">
      <h4 class="text-xs font-semibold text-[#16181D]">${escapeHtml(title)}</h4>
      <p class="text-xs text-[#484D58] mt-0.5 leading-snug">${escapeHtml(message)}</p>
    </div>
    <button type="button" onclick="dismissToast('${toastId}')" class="text-[#5D626E] hover:text-[#16181D] p-1 text-xs shrink-0 rounded transition-colors" title="Dismiss Notification" aria-label="Dismiss Notification">
      ${uiIcon("x", "w-3.5 h-3.5")}
    </button>
  `;

  container.appendChild(toastEl);

  requestAnimationFrame(() => {
    toastEl.classList.remove("translate-y-2", "opacity-0");
    toastEl.classList.add("translate-y-0", "opacity-100");
  });

  if (durationMs > 0) {
    setTimeout(() => {
      dismissToast(toastId);
    }, durationMs);
  }
}

function dismissToast(toastId) {
  const el = document.getElementById(toastId);
  if (!el) return;
  el.classList.add("opacity-0", "translate-y-2");
  setTimeout(() => {
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }, 300);
}

// Real-time Auth & Roster Synchronization (across tabs & live polling)
const rosterChannel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("campus_events_roster_channel") : null;
let lastRosterRevisionToken = null;
let rosterSearchTimer = null;
let rosterLiveInterval = null;

function initRealtimeAuthSync() {
  if (authChannel) {
    authChannel.onmessage = async (event) => {
      if (event.data) {
        if (event.data.type === "AUTH_LOGIN") {
          closeAuthModal();
          await completeAuthenticatedLanding();
        } else if (event.data.type === "AUTH_LOGOUT") {
          // Synchronized session destruction triggered from another tab
          await handleLogout({ showNotification: true, openLoginModal: false, broadcast: false });
        }
      }
    };
  }

  if (rosterChannel) {
    rosterChannel.onmessage = async (event) => {
      if (!event?.data || !isFacultyRole()) return;
      if (event.data.type === "ROSTER_CHANGED") {
        await loadEvents();
        loadAttendanceLog();
        if (isRosterTabActive()) {
          await loadRegistrationRoster(true);
        }
      }
    };
  }

  window.addEventListener("storage", async (e) => {
    if (e.key === "token" && !e.newValue) {
      // Token cleared in another tab
      await handleLogout({ showNotification: true, openLoginModal: false, broadcast: false });
    } else if (e.key === "token" && e.newValue) {
      closeAuthModal();
      await completeAuthenticatedLanding();
    }
  });
}

function broadcastAuthChange(type, payload = {}) {
  if (authChannel) {
    authChannel.postMessage({ type, payload, timestamp: Date.now() });
  }
}

function broadcastRosterUpdate(reason = "update", eventId = null) {
  if (rosterChannel) {
    rosterChannel.postMessage({ type: "ROSTER_CHANGED", reason, eventId, timestamp: Date.now() });
  }
}

// =====================================================================
// AUTHENTICATION & USER MANAGEMENT (RBAC)
// =====================================================================
const FACULTY_ONLY_TABS = new Set(["dashboard", "admin", "registrations", "analytics"]);

function isFacultyRole(user = currentUser) {
  return Boolean(user && (user.role === "faculty" || user.role === "admin"));
}

function applyAuthLayoutState(user) {
  const loggedInHeader = document.getElementById("auth-header-logged-in");
  const loggedOutHeader = document.getElementById("auth-header-logged-out");
  const headerAuthedTools = document.getElementById("header-authed-tools");
  const notifDropdown = document.getElementById("notif-dropdown");
  const mainNavBar = document.getElementById("main-nav-bar");
  const mainContent = document.getElementById("main-content");
  const preauthGate = document.getElementById("preauth-gate");
  const nameDisplay = document.getElementById("user-display-name");
  const roleBadge = document.getElementById("user-role-badge");
  const restrictedTabBtns = [
    document.getElementById("tab-btn-dashboard"),
    document.getElementById("tab-btn-admin"),
    document.getElementById("tab-btn-registrations"),
    document.getElementById("tab-btn-analytics")
  ];

  const isAuthenticated = Boolean(user && user.usn && user.usn !== "GUEST");
  const isStaff = isAuthenticated && isFacultyRole(user);

  if (isAuthenticated) {
    if (loggedInHeader) loggedInHeader.classList.remove("hidden");
    if (loggedOutHeader) loggedOutHeader.classList.add("hidden");
    if (headerAuthedTools) headerAuthedTools.classList.remove("hidden");
    if (mainNavBar) mainNavBar.classList.remove("hidden");
    if (mainContent) mainContent.classList.remove("hidden");
    if (preauthGate) preauthGate.classList.add("hidden");

    if (nameDisplay) nameDisplay.textContent = user.name || user.usn;
    if (roleBadge) {
      const roleUpper = (user.role || "student").toUpperCase();
      roleBadge.textContent = roleUpper === "ADMIN" ? "FACULTY ADMIN" : roleUpper;
      if (isStaff) {
        roleBadge.className = "text-xs font-semibold text-[#9A3412]";
      } else if (user.role === "student") {
        roleBadge.className = "text-xs font-semibold text-[#1D4ED8]";
      } else {
        roleBadge.className = "text-xs font-semibold text-[#15803D]";
      }
    }

    // RBAC: Show Dashboard, Admin & Analytics ONLY for Faculty / Admin
    restrictedTabBtns.forEach(btn => {
      if (btn) btn.classList.toggle("hidden", !isStaff);
    });
  } else {
    if (loggedInHeader) loggedInHeader.classList.add("hidden");
    if (loggedOutHeader) loggedOutHeader.classList.remove("hidden");
    if (headerAuthedTools) headerAuthedTools.classList.add("hidden");
    if (notifDropdown) notifDropdown.classList.add("hidden");
    if (mainNavBar) mainNavBar.classList.add("hidden");
    if (mainContent) mainContent.classList.add("hidden");
    if (preauthGate) {
      preauthGate.classList.remove("hidden");
      loadPublicSchedulePreview();
    }

    restrictedTabBtns.forEach(btn => {
      if (btn) btn.classList.add("hidden");
    });
    FACULTY_ONLY_TABS.forEach(t => {
      const section = document.getElementById(`tab-${t}`);
      if (section) section.classList.add("hidden");
    });
  }
}

async function completeAuthenticatedLanding() {
  const authed = await loadCurrentUser();
  if (!authed) return;
  await loadEvents();
  await loadNotifications();
  switchTab(isFacultyRole() ? "dashboard" : "explore");
}

async function loadCurrentUser() {
  try {
    const res = await fetch("/api/auth/me", { headers: getAuthHeaders() });
    const user = await res.json();

    if (user && user.usn && user.usn !== "GUEST") {
      currentUser = user;
      applyAuthLayoutState(user);
      return true;
    } else {
      currentUser = null;
      applyAuthLayoutState(null);
      return false;
    }
  } catch (e) {
    console.error("Failed to load user:", e);
    currentUser = null;
    applyAuthLayoutState(null);
    return false;
  }
}

// RBAC Route Guarding: Block unauthenticated access & non-faculty access to Dashboard/Admin/Analytics
function checkRouteGuard(tabId) {
  if (!currentUser || currentUser.usn === "GUEST") {
    applyAuthLayoutState(null);
    openAuthModal("student", "login");
    showAuthAlert("Sign in required to access campus events and tools.", "info");
    return false;
  }
  if (FACULTY_ONLY_TABS.has(tabId) && !isFacultyRole()) {
    showUnauthorizedBanner(
      `Access Denied: You are authenticated with the '${currentUser.role.toUpperCase()}' role. Dashboard, Admin Console, and Analytics are restricted to faculty and administrators.`
    );
    switchTab("explore", true);
    return false;
  }
  return true;
}

function showUnauthorizedBanner(message) {
  const banner = document.getElementById("unauthorized-banner");
  const bannerText = document.getElementById("unauthorized-banner-text");
  if (banner && bannerText) {
    bannerText.textContent = message;
    banner.classList.remove("hidden");
    banner.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function dismissUnauthorizedBanner() {
  const banner = document.getElementById("unauthorized-banner");
  if (banner) banner.classList.add("hidden");
}

function openAuthModal(portal = "student", mode = "login") {
  if (portal === "login" || portal === "signup") {
    mode = portal;
    portal = "student";
  }
  cancelGoogleVerifyFlow(false);
  setAuthPortal(portal);
  switchAuthMode(mode);
  hideAuthAlert();
  ensureGoogleAuthConfig();
  const modal = document.getElementById("auth-modal");
  if (modal) modal.classList.remove("hidden");
  const emailInput = document.getElementById("auth-input-email");
  if (emailInput) setTimeout(() => emailInput.focus(), 50);
}

function closeAuthModal() {
  clearTimeout(ssoValidationTimer);
  clearTimeout(identCheckTimer);
  cancelGoogleVerifyFlow(false);
  const modal = document.getElementById("auth-modal");
  if (modal) modal.classList.add("hidden");
  hideAuthAlert();
}

// Switch between the 3 dedicated user sections: Student | Faculty | Other Participants
function setAuthPortal(portal) {
  currentAuthPortal = portal;
  cancelGoogleVerifyFlow(false);
  hideAuthAlert();

  const tabStudent = document.getElementById("portal-tab-student");
  const tabFaculty = document.getElementById("portal-tab-faculty");
  const tabParticipant = document.getElementById("portal-tab-participant");

  const iconBox = document.getElementById("portal-icon-box");
  const badge = document.getElementById("portal-badge");
  const domainHint = document.getElementById("portal-domain-hint");
  const title = document.getElementById("auth-modal-title");
  const modeSwitcher = document.getElementById("auth-mode-switcher");
  const toggleRow = document.getElementById("auth-toggle-row");
  const googleSection = document.getElementById("google-auth-section");
  const googleLabel = document.getElementById("google-auth-btn-label");
  const domainNotice = document.getElementById("portal-domain-notice-text");
  const submitLabel = document.getElementById("auth-submit-label");
  const emailInput = document.getElementById("auth-input-email");
  const usnLabel = document.getElementById("auth-label-usn");
  const fieldYear = document.getElementById("field-group-year");

  // Reset tab button states
  [tabStudent, tabFaculty, tabParticipant].forEach(t => {
    if (t) t.className = "h-8 rounded-[6px] text-[#484D58] hover:text-[#16181D] transition-colors flex items-center justify-center gap-1.5";
  });
  if (googleSection) {
    googleSection.classList.toggle("hidden", portal !== "participant");
  }
  const isAdminFacultyPortal = portal === "faculty";
  if (modeSwitcher) {
    modeSwitcher.classList.toggle("hidden", isAdminFacultyPortal);
  }
  if (toggleRow) {
    toggleRow.classList.toggle("hidden", isAdminFacultyPortal);
  }

  if (portal === "faculty") {
    if (tabFaculty) tabFaculty.className = "h-8 rounded-[6px] bg-[#FCFBF7] text-[#16181D] border border-[rgba(22,24,29,0.14)] shadow-sm transition-colors flex items-center justify-center gap-1.5";
    if (iconBox) {
      iconBox.className = "w-8 h-8 rounded-[8px] bg-[#EAE4D7] border border-[rgba(22,24,29,0.12)] flex items-center justify-center text-[#484D58]";
      iconBox.innerHTML = uiIcon("chalkboard", "w-4 h-4");
    }
    if (badge) {
      badge.textContent = "Faculty & Admin Portal";
      badge.className = "text-xs font-medium text-[#9A3412] bg-[#FFF7ED] px-2 py-0.5 rounded-[6px] border border-[#C2410C]/30";
    }
    if (domainHint) domainHint.textContent = "@klsvdit.edu.in";
    if (title) title.textContent = "Admin & Faculty Access";
    if (domainNotice) domainNotice.textContent = "Admin & faculty accounts are created inside the Admin console. Sign in with existing credentials.";
    if (emailInput) emailInput.placeholder = "e.g. coordinator@klsvdit.edu.in";
    if (usnLabel) usnLabel.textContent = "Faculty Staff ID";
    if (fieldYear) fieldYear.classList.add("hidden");
    switchAuthMode("login", true);
  } else if (portal === "participant") {
    if (tabParticipant) tabParticipant.className = "h-8 rounded-[6px] bg-[#FCFBF7] text-[#16181D] border border-[rgba(22,24,29,0.14)] shadow-sm transition-colors flex items-center justify-center gap-1.5";
    if (iconBox) {
      iconBox.className = "w-8 h-8 rounded-[8px] bg-[#EAE4D7] border border-[rgba(22,24,29,0.12)] flex items-center justify-center text-[#484D58]";
      iconBox.innerHTML = uiIcon("users", "w-4 h-4");
    }
    if (badge) {
      badge.textContent = "Participant Portal";
      badge.className = "text-xs font-medium text-[#15803D] bg-[#F0FDF4] px-2 py-0.5 rounded-[6px] border border-[#15803D]/30";
    }
    if (domainHint) domainHint.textContent = "Public / External";
    if (title) title.textContent = "Guest & External Participant Sign-In";
    if (googleLabel) googleLabel.textContent = "Continue with Google (Participant)";
    if (domainNotice) domainNotice.textContent = "Open access: Personal emails (@gmail.com, @yahoo.com) and external colleges accepted.";
    if (emailInput) emailInput.placeholder = "e.g. participant@gmail.com";
    if (usnLabel) usnLabel.textContent = "Visitor Pass ID (Optional)";
    if (fieldYear) fieldYear.classList.add("hidden");
  } else {
    // Default Student
    if (tabStudent) tabStudent.className = "h-8 rounded-[6px] bg-[#FCFBF7] text-[#16181D] border border-[rgba(22,24,29,0.14)] shadow-sm transition-colors flex items-center justify-center gap-1.5";
    if (iconBox) {
      iconBox.className = "w-8 h-8 rounded-[8px] bg-[#EAE4D7] border border-[rgba(22,24,29,0.12)] flex items-center justify-center text-[#484D58]";
      iconBox.innerHTML = uiIcon("graduationCap", "w-4 h-4");
    }
    if (badge) {
      badge.textContent = "Student Portal";
      badge.className = "text-xs font-medium text-[#1D4ED8] bg-[#EFF6FF] px-2 py-0.5 rounded-[6px] border border-[#1D4ED8]/30";
    }
    if (domainHint) domainHint.textContent = "@klsvdit.edu.in";
    if (title) title.textContent = "Student Authentication & Passes";
    if (domainNotice) domainNotice.textContent = "Requires official campus email (@klsvdit.edu.in or @student.university.edu) or USN.";
    if (emailInput) emailInput.placeholder = "e.g. student@klsvdit.edu.in or 2VD24CI012";
    if (usnLabel) usnLabel.textContent = "College USN";
    if (fieldYear) fieldYear.classList.remove("hidden");
  }

  updateSubmitButtonLabel();
  renderQuickLoginButtons();

  // Re-trigger live domain check if an email is already typed
  if (emailInput && emailInput.value) {
    onAuthEmailInput(emailInput.value);
  } else {
    hideDomainPill();
  }
}

// Switch between 'login' and 'signup' mode (signup disabled on Faculty/Admin login portal)
function switchAuthMode(mode, preserveAlert = false) {
  if (currentAuthPortal === "faculty" && mode === "signup") {
    mode = "login";
  }
  currentAuthMode = mode;
  cancelGoogleVerifyFlow(false);
  if (!preserveAlert) hideAuthAlert();

  const btnLogin = document.getElementById("auth-tab-btn-login");
  const btnSignup = document.getElementById("auth-tab-btn-signup");
  const fieldName = document.getElementById("field-group-name");
  const fieldSignupDetails = document.getElementById("field-group-signup-details");
  const togglePrompt = document.getElementById("auth-toggle-prompt");
  const toggleBtn = document.getElementById("auth-toggle-btn");

  if (mode === "login") {
    if (btnLogin) btnLogin.className = "h-8 rounded-[6px] bg-[#FCFBF7] text-[#16181D] shadow-sm border border-[rgba(22,24,29,0.12)] transition-colors";
    if (btnSignup) btnSignup.className = "h-8 rounded-[6px] text-[#484D58] hover:text-[#16181D] transition-colors";
    if (fieldName) fieldName.classList.add("hidden");
    if (fieldSignupDetails) fieldSignupDetails.classList.add("hidden");
    if (togglePrompt) togglePrompt.textContent = "New user";
    if (toggleBtn) toggleBtn.textContent = "Create Account";
  } else {
    if (btnLogin) btnLogin.className = "h-8 rounded-[6px] text-[#484D58] hover:text-[#16181D] transition-colors";
    if (btnSignup) btnSignup.className = "h-8 rounded-[6px] bg-[#FCFBF7] text-[#16181D] shadow-sm border border-[rgba(22,24,29,0.12)] transition-colors";
    if (fieldName) fieldName.classList.remove("hidden");
    if (fieldSignupDetails) fieldSignupDetails.classList.remove("hidden");
    if (togglePrompt) togglePrompt.textContent = "Already have an account";
    if (toggleBtn) toggleBtn.textContent = "Sign In";
  }

  updateSubmitButtonLabel();

  // Re-evaluate domain badge visibility when switching mode
  const emailVal = (document.getElementById("auth-input-email")?.value || "").trim();
  if (emailVal && emailVal.includes("@") && mode === "signup") {
    validateDomainForAuthInput(emailVal.toLowerCase());
  } else if (lastUserCheckResult && lastUserCheckResult.exists && mode === "login") {
    hideDomainPill();
  }
}

function toggleAuthMode() {
  switchAuthMode(currentAuthMode === "login" ? "signup" : "login");
}

function updateSubmitButtonLabel() {
  const submitLabel = document.getElementById("auth-submit-label");
  const submitIcon = document.getElementById("auth-submit-icon");
  const portalName = currentAuthPortal === "faculty" ? "Faculty" : (currentAuthPortal === "participant" ? "Participant" : "Student");

  if (submitLabel && submitIcon) {
    if (currentAuthMode === "login") {
      submitLabel.textContent = `Sign In as ${portalName}`;
      submitIcon.innerHTML = uiIcon("logIn", "w-4 h-4");
    } else {
      submitLabel.textContent = `Create ${portalName} Account`;
      submitIcon.innerHTML = uiIcon("userPlus", "w-4 h-4");
    }
  }
}

function togglePasswordVisibility() {
  const pwdInput = document.getElementById("auth-input-password");
  const icon = document.getElementById("pwd-toggle-icon");
  if (!pwdInput || !icon) return;

  const btn = icon.closest("button");
  if (pwdInput.type === "password") {
    pwdInput.type = "text";
    icon.innerHTML = uiIcon("eyeOff", "w-4 h-4");
    if (btn) btn.setAttribute("aria-label", "Hide password");
  } else {
    pwdInput.type = "password";
    icon.innerHTML = uiIcon("eye", "w-4 h-4");
    if (btn) btn.setAttribute("aria-label", "Show password");
  }
}

// Live SSO / Institutional Domain Validation & Database User Auto-Detection
let identCheckTimer = null;
let lastUserCheckResult = null;

async function checkUserExistence(identifier, autoSwitch = true) {
  const trimmed = (identifier || "").trim();
  if (!trimmed || trimmed.length < 2) {
    lastUserCheckResult = null;
    hideAccountStatusPill();
    return null;
  }

  try {
    const res = await fetch("/api/auth/check-user", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ identifier: trimmed, role: currentAuthPortal })
    });
    if (!res.ok) return null;
    const data = await res.json();
    lastUserCheckResult = data;
    renderAccountStatusPill(data);

    if (data.exists) {
      // Existing user: hide false signup-only domain mismatch badge during login
      if (currentAuthMode === "login") hideDomainPill();
      if (autoSwitch) {
        if (data.role_mismatch) {
          showAuthAlert(`Account belongs to '${data.user.role}' role. Faculty Portal requires faculty permissions.`, "warning");
        } else {
          if (currentAuthMode === "signup") {
            switchAuthMode("login", true);
          }
          showAuthAlert(`Existing account verified for ${data.user.name}. Enter your password to sign in directly.`, "info");
        }
      }
    } else if (autoSwitch) {
      if (currentAuthPortal === "faculty") {
        showAuthAlert("No account found. Admin & Faculty accounts must be created inside the Admin console.", "warning");
        return data;
      }
      // New user: prompt explicitly to create a new account
      if (currentAuthMode === "login") {
        switchAuthMode("signup", true);
      }
      const usnInput = document.getElementById("auth-input-usn");
      if (usnInput && !usnInput.value && !trimmed.includes("@")) {
        usnInput.value = trimmed.toUpperCase();
      }
      if (data.recommended_portal === "participant" && currentAuthPortal === "student") {
        showAuthAlert(
          "No account found. Official @klsvdit.edu.in domain is required for Student accounts, or register as an external Participant.",
          "warning",
          {
            label: "Use Participant",
            handler: () => {
              setAuthPortal("participant");
              switchAuthMode("signup");
              showAuthAlert("Participant portal selected. Complete your details below to create an account.", "info");
            }
          }
        );
      } else {
        showAuthAlert("No account found with this identifier. Complete the details below to create a new account.", "info");
      }
    }
    return data;
  } catch (err) {
    console.error("User existence check failed:", err);
    return null;
  }
}

async function verifyIdentifierAction() {
  const emailInput = document.getElementById("auth-input-email");
  const val = (emailInput?.value || "").trim();
  if (!val) {
    showAuthAlert("Enter your email address or USN first to check account status.", "warning");
    if (emailInput) emailInput.focus();
    return;
  }
  const data = await checkUserExistence(val, true);
  if (data && data.exists && !data.role_mismatch) {
    const pwdInput = document.getElementById("auth-input-password");
    if (pwdInput) pwdInput.focus();
  } else if (data && !data.exists) {
    const nameInput = document.getElementById("auth-input-name");
    if (nameInput && currentAuthMode === "signup") nameInput.focus();
  }
}

function renderAccountStatusPill(data) {
  const pill = document.getElementById("account-status-pill");
  if (!pill) return;

  pill.classList.remove("hidden");
  if (data.exists) {
    pill.className = "text-xs font-medium px-2 py-0.5 rounded bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30 inline-flex items-center gap-1";
    pill.innerHTML = `${uiIcon("userCheck", "w-3.5 h-3.5")} <span>Existing User</span>`;
  } else {
    pill.className = "text-xs font-medium px-2 py-0.5 rounded bg-[#EFF6FF] text-[#1D4ED8] border border-[#1D4ED8]/30 inline-flex items-center gap-1";
    pill.innerHTML = `${uiIcon("userPlus", "w-3.5 h-3.5")} <span>New User</span>`;
  }
}

function hideAccountStatusPill() {
  const pill = document.getElementById("account-status-pill");
  if (pill) pill.classList.add("hidden");
}

function onAuthIdentBlur(eventOrVal) {
  // Ignore blur when clicking auth modal navigation controls so tabs/buttons aren't overridden
  const related = eventOrVal && eventOrVal.relatedTarget ? eventOrVal.relatedTarget : null;
  if (related) {
    const skipIds = new Set([
      "auth-tab-btn-login",
      "auth-tab-btn-signup",
      "portal-tab-student",
      "portal-tab-faculty",
      "portal-tab-participant",
      "google-auth-btn",
      "auth-toggle-btn",
      "auth-close-btn",
      "auth-check-ident-btn"
    ]);
    if (skipIds.has(related.id) || (related.closest && related.closest("#quick-login-container"))) {
      return;
    }
  }
  const emailInput = document.getElementById("auth-input-email");
  const trimmed = (typeof eventOrVal === "string" ? eventOrVal : (emailInput?.value || "")).trim();
  if (trimmed.length >= 3) {
    checkUserExistence(trimmed, true);
  }
}

async function validateDomainForAuthInput(trimmedEmail) {
  try {
    const res = await fetch("/api/auth/sso/validate-domain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: trimmedEmail, role: currentAuthPortal })
    });
    const data = await res.json();
    const pill = document.getElementById("domain-feedback-pill");
    if (!pill) return;

    // Do not flash domain mismatch on verified existing users in Sign In mode
    if (currentAuthMode === "login" && lastUserCheckResult && lastUserCheckResult.exists) {
      hideDomainPill();
      return;
    }

    pill.classList.remove("hidden");
    if (data.valid) {
      pill.className = "text-xs font-medium px-2 py-0.5 rounded bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30 inline-flex items-center gap-1";
      pill.innerHTML = `${uiIcon("checkCircle", "w-3.5 h-3.5")} <span>${data.domain ? `@${escapeHtml(data.domain)}` : 'Valid'} Verified</span>`;
    } else {
      pill.className = "text-xs font-medium px-2 py-0.5 rounded bg-[#FFF7ED] text-[#9A3412] border border-[#C2410C]/30 inline-flex items-center gap-1";
      pill.innerHTML = `${uiIcon("alertTriangle", "w-3.5 h-3.5")} <span>Domain Mismatch</span>`;
    }
  } catch (e) {
    console.error("SSO domain check error:", e);
  }
}

function onAuthEmailInput(val) {
  clearTimeout(ssoValidationTimer);
  clearTimeout(identCheckTimer);
  const trimmed = (val || "").trim().toLowerCase();

  if (!trimmed) {
    lastUserCheckResult = null;
    hideDomainPill();
    hideAccountStatusPill();
    return;
  }

  // Live existence check debounce (updates visual pill without interrupting typing)
  if (trimmed.includes("@") || trimmed.length >= 5) {
    identCheckTimer = setTimeout(() => {
      checkUserExistence(trimmed, false);
    }, 300);
  } else {
    lastUserCheckResult = null;
    hideAccountStatusPill();
  }

  if (!trimmed.includes("@")) {
    hideDomainPill();
    return;
  }

  ssoValidationTimer = setTimeout(() => {
    validateDomainForAuthInput(trimmed);
  }, 180);
}

function hideDomainPill() {
  const pill = document.getElementById("domain-feedback-pill");
  if (pill) pill.classList.add("hidden");
}

// =====================================================================
// GOOGLE SIGN-IN HYBRID VERIFICATION (OAuth ID Token + Local Verification)
// =====================================================================
let googleAuthConfig = { oauth_enabled: false, client_id: "", mode: "local_verification" };
let googleConfigLoaded = false;
let googleGsiScriptPromise = null;
let googleVerifyState = {
  email: "",
  challengeId: "",
  signupToken: "",
  oauthVerified: false,
  requiresSignupDetails: false
};

async function ensureGoogleAuthConfig() {
  if (googleConfigLoaded) return googleAuthConfig;
  try {
    const res = await fetch("/api/auth/google/config");
    if (res.ok) {
      googleAuthConfig = await res.json();
      googleConfigLoaded = true;
    }
  } catch (e) {
    console.warn("Google OAuth config unavailable; defaulting to local verification.", e);
  }
  return googleAuthConfig;
}

function loadGoogleGsiScript() {
  if (window.google && window.google.accounts && window.google.accounts.id) {
    return Promise.resolve();
  }
  if (googleGsiScriptPromise) return googleGsiScriptPromise;
  googleGsiScriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Failed to load Google Identity Services SDK."));
    document.head.appendChild(script);
  });
  return googleGsiScriptPromise;
}

function updateGooglePortalPolicyHint() {
  const hint = document.getElementById("goog-portal-policy-hint");
  if (!hint) return;
  hint.textContent = "Participant portal: external and personal Google emails are verified via code or password before signing in.";
}

function resetGoogleToEmailStep() {
  hideAuthAlert();
  googleVerifyState = {
    email: "",
    challengeId: "",
    signupToken: "",
    oauthVerified: false,
    requiresSignupDetails: false
  };
  const stepEmail = document.getElementById("goog-step-email");
  const stepPwd = document.getElementById("goog-step-password");
  const stepChal = document.getElementById("goog-step-challenge");
  const devBanner = document.getElementById("goog-dev-code-banner");
  if (stepEmail) stepEmail.classList.remove("hidden");
  if (stepPwd) stepPwd.classList.add("hidden");
  if (stepChal) stepChal.classList.add("hidden");
  if (devBanner) devBanner.classList.add("hidden");
  const pwdInput = document.getElementById("goog-input-password");
  const otpInput = document.getElementById("goog-input-otp");
  if (pwdInput) pwdInput.value = "";
  if (otpInput) otpInput.value = "";
  const emailInput = document.getElementById("goog-input-email");
  if (emailInput) emailInput.focus();
}

function cancelGoogleVerifyFlow(clearAlert = true) {
  const panel = document.getElementById("google-verify-panel");
  const standard = document.getElementById("standard-auth-section");
  if (panel) panel.classList.add("hidden");
  if (standard) standard.classList.remove("hidden");
  if (clearAlert) hideAuthAlert();
  googleVerifyState = {
    email: "",
    challengeId: "",
    signupToken: "",
    oauthVerified: false,
    requiresSignupDetails: false
  };
  ["goog-input-email", "goog-input-password", "goog-input-otp", "goog-input-name", "goog-input-usn"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });
  const devBanner = document.getElementById("goog-dev-code-banner");
  if (devBanner) devBanner.classList.add("hidden");
}

function finishGoogleSignInSession(data) {
  localStorage.setItem("token", data.token);
  broadcastAuthChange("AUTH_LOGIN", data.user);
  showAuthAlert(data.message || `Verified via Google as ${data.user.role.toUpperCase()}`, "success");
  setTimeout(async () => {
    closeAuthModal();
    await completeAuthenticatedLanding();
  }, 350);
}

async function handleGoogleSignIn() {
  hideAuthAlert();
  if (currentAuthPortal !== "participant") {
    showAuthAlert("Google Sign-In is available only for Participants. Please sign in with Student or Faculty credentials.");
    return;
  }
  const btn = document.getElementById("google-auth-btn");
  const spinner = document.getElementById("google-spinner");
  if (btn) btn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    const cfg = await ensureGoogleAuthConfig();
    const panel = document.getElementById("google-verify-panel");
    const standard = document.getElementById("standard-auth-section");
    const oauthSlot = document.getElementById("goog-oauth-slot");
    const stepEmail = document.getElementById("goog-step-email");
    const stepPwd = document.getElementById("goog-step-password");
    const stepChal = document.getElementById("goog-step-challenge");
    const subtitle = document.getElementById("goog-mode-subtitle");

    if (standard) standard.classList.add("hidden");
    if (panel) panel.classList.remove("hidden");
    if (stepPwd) stepPwd.classList.add("hidden");
    if (stepChal) stepChal.classList.add("hidden");
    updateGooglePortalPolicyHint();

    if (cfg.oauth_enabled && cfg.client_id) {
      if (subtitle) subtitle.textContent = "Sign in and verify with Google Identity Services";
      if (oauthSlot) oauthSlot.classList.remove("hidden");
      if (stepEmail) stepEmail.classList.add("hidden");

      await loadGoogleGsiScript();
      const renderSlot = document.getElementById("google-gsi-button-render");
      if (renderSlot && window.google?.accounts?.id) {
        renderSlot.innerHTML = "";
        window.google.accounts.id.initialize({
          client_id: cfg.client_id,
          callback: handleGoogleGsiCredential
        });
        window.google.accounts.id.renderButton(renderSlot, {
          theme: "outline",
          size: "large",
          width: 340,
          text: "continue_with"
        });
        window.google.accounts.id.prompt();
      }
    } else {
      if (subtitle) subtitle.textContent = "Identity verification required before signing in (Local Mode)";
      if (oauthSlot) oauthSlot.classList.add("hidden");
      if (stepEmail) stepEmail.classList.remove("hidden");

      const mainEmail = (document.getElementById("auth-input-email")?.value || "").trim();
      const googEmailInput = document.getElementById("goog-input-email");
      if (googEmailInput) {
        googEmailInput.value = mainEmail.includes("@") ? mainEmail : "";
        setTimeout(() => googEmailInput.focus(), 50);
      }
    }
  } catch (e) {
    showAuthAlert("Unable to initialize Google verification: " + e.message);
  } finally {
    if (btn) btn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
  }
}

async function handleGoogleGsiCredential(response) {
  hideAuthAlert();
  if (!response || !response.credential) {
    showAuthAlert("Google sign-in did not return a verification credential.");
    return;
  }
  try {
    const res = await fetch("/api/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        credential: response.credential,
        role: currentAuthPortal
      })
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthAlert(data.detail || "Google credential verification failed.");
      return;
    }

    if (data.requires_registration) {
      googleVerifyState.oauthVerified = true;
      googleVerifyState.email = data.verified_email;
      googleVerifyState.signupToken = data.signup_token;
      googleVerifyState.requiresSignupDetails = true;

      document.getElementById("goog-oauth-slot")?.classList.add("hidden");
      document.getElementById("goog-step-challenge")?.classList.remove("hidden");
      document.getElementById("goog-otp-section")?.classList.add("hidden");
      document.getElementById("goog-profile-section")?.classList.remove("hidden");
      document.getElementById("goog-chal-heading").textContent = "Confirm Google Profile";
      document.getElementById("goog-chal-email").textContent = data.verified_email;

      const nameEl = document.getElementById("goog-input-name");
      if (nameEl) {
        nameEl.value = data.verified_name || "";
        nameEl.required = true;
      }
      const yearRow = document.getElementById("goog-year-row");
      if (yearRow) {
        yearRow.classList.toggle("hidden", currentAuthPortal !== "student");
      }
      showAuthAlert(data.message || "Google email verified. Complete registration to sign in.", "info");
      return;
    }

    finishGoogleSignInSession(data);
  } catch (e) {
    showAuthAlert("Google OAuth verification error: " + e);
  }
}

async function inspectGoogleEmail(e) {
  if (e && e.preventDefault) e.preventDefault();
  hideAuthAlert();

  const email = (document.getElementById("goog-input-email")?.value || "").trim().toLowerCase();
  if (!email || !email.includes("@")) {
    showAuthAlert("Please enter a valid Google email address.");
    return;
  }

  const submitBtn = document.getElementById("goog-inspect-btn");
  const spinner = document.getElementById("goog-inspect-spinner");
  if (submitBtn) submitBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    const res = await fetch("/api/auth/google/inspect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, role: currentAuthPortal })
    });
    const data = await res.json();
    if (!res.ok || !data.allowed) {
      showAuthAlert(data.message || data.detail || "Unable to verify this email for the selected portal.");
      return;
    }

    googleVerifyState.email = email;
    googleVerifyState.oauthVerified = false;
    googleVerifyState.requiresSignupDetails = Boolean(data.requires_signup_details);

    if (data.verification_method === "password") {
      document.getElementById("goog-step-email")?.classList.add("hidden");
      document.getElementById("goog-step-password")?.classList.remove("hidden");
      document.getElementById("goog-pwd-user-name").textContent = data.name || "Registered User";
      document.getElementById("goog-pwd-user-email").textContent = email;
      const pwdInput = document.getElementById("goog-input-password");
      if (pwdInput) {
        pwdInput.value = "";
        setTimeout(() => pwdInput.focus(), 40);
      }
      showAuthAlert(data.message, "info");
    } else {
      await requestAndShowGoogleChallenge(email, Boolean(data.requires_signup_details), data.name || "");
    }
  } catch (err) {
    showAuthAlert("Verification check error: " + err);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
  }
}

async function completeGoogleVerifyPassword(e) {
  if (e && e.preventDefault) e.preventDefault();
  hideAuthAlert();

  const pwdInput = document.getElementById("goog-input-password");
  const password = (pwdInput?.value || "").trim();
  if (!password) {
    showAuthAlert("Please enter your account password to verify ownership.");
    return;
  }

  const submitBtn = document.getElementById("goog-pwd-submit-btn");
  const spinner = document.getElementById("goog-pwd-spinner");
  if (submitBtn) submitBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    const res = await fetch("/api/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: googleVerifyState.email,
        password,
        role: currentAuthPortal
      })
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthAlert(data.detail || "Password verification failed.");
      if (pwdInput) pwdInput.focus();
      return;
    }
    finishGoogleSignInSession(data);
  } catch (err) {
    showAuthAlert("Verification error: " + err);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
  }
}

async function requestAndShowGoogleChallenge(email, requiresSignupDetails, existingName = "") {
  const res = await fetch("/api/auth/google/challenge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, role: currentAuthPortal })
  });
  const cdata = await res.json();
  if (!res.ok) {
    showAuthAlert(cdata.detail || "Failed to generate verification challenge.");
    return;
  }

  googleVerifyState.challengeId = cdata.challenge_id;
  googleVerifyState.requiresSignupDetails = requiresSignupDetails;

  document.getElementById("goog-step-email")?.classList.add("hidden");
  document.getElementById("goog-step-password")?.classList.add("hidden");
  document.getElementById("goog-step-challenge")?.classList.remove("hidden");
  document.getElementById("goog-otp-section")?.classList.remove("hidden");

  document.getElementById("goog-chal-heading").textContent = requiresSignupDetails
    ? "Verify Email & Complete Profile"
    : "Enter Email Verification Code";
  document.getElementById("goog-chal-email").textContent = email;

  const devBanner = document.getElementById("goog-dev-code-banner");
  const devCodeVal = document.getElementById("goog-dev-code-value");
  if (devBanner && devCodeVal) {
    if (cdata.dev_code) {
      devCodeVal.textContent = cdata.dev_code;
      devBanner.classList.remove("hidden");
    } else {
      devBanner.classList.add("hidden");
    }
  }

  const profileSec = document.getElementById("goog-profile-section");
  const nameInput = document.getElementById("goog-input-name");
  const yearRow = document.getElementById("goog-year-row");
  const deptSelect = document.getElementById("goog-input-dept");
  const usnLabel = document.getElementById("goog-label-usn");

  if (profileSec) {
    profileSec.classList.toggle("hidden", !requiresSignupDetails);
  }
  if (nameInput) {
    nameInput.required = requiresSignupDetails;
    if (existingName) nameInput.value = existingName;
  }
  if (yearRow) {
    yearRow.classList.toggle("hidden", currentAuthPortal !== "student");
  }
  if (deptSelect && currentAuthPortal === "participant") {
    deptSelect.value = "External";
  }
  if (usnLabel) {
    usnLabel.textContent = currentAuthPortal === "participant" ? "Visitor Pass ID (Optional)" : "College USN (Optional)";
  }

  const otpInput = document.getElementById("goog-input-otp");
  if (otpInput) {
    otpInput.value = "";
    setTimeout(() => otpInput.focus(), 40);
  }
  showAuthAlert(cdata.message, "info");
}

async function resendGoogleChallenge() {
  hideAuthAlert();
  if (!googleVerifyState.email) return;
  try {
    await requestAndShowGoogleChallenge(
      googleVerifyState.email,
      googleVerifyState.requiresSignupDetails,
      document.getElementById("goog-input-name")?.value || ""
    );
  } catch (err) {
    showAuthAlert("Failed to resend verification code: " + err);
  }
}

async function submitGoogleVerifiedChallenge(e) {
  if (e && e.preventDefault) e.preventDefault();
  hideAuthAlert();

  const submitBtn = document.getElementById("goog-chal-submit-btn");
  const spinner = document.getElementById("goog-chal-spinner");
  const nameVal = (document.getElementById("goog-input-name")?.value || "").trim();
  const usnVal = (document.getElementById("goog-input-usn")?.value || "").trim().toUpperCase();
  const deptVal = document.getElementById("goog-input-dept")?.value || "General";
  const yearVal = parseInt(document.getElementById("goog-input-year")?.value, 10) || 1;
  const otpVal = (document.getElementById("goog-input-otp")?.value || "").trim();

  if (!googleVerifyState.oauthVerified && otpVal.length < 6) {
    showAuthAlert("Enter the 6-digit verification code to verify your email.");
    return;
  }
  if (googleVerifyState.requiresSignupDetails && !nameVal) {
    showAuthAlert("Please enter your Full Legal Name to complete Google registration.");
    return;
  }

  if (submitBtn) submitBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    const payload = googleVerifyState.oauthVerified
      ? {
          signup_token: googleVerifyState.signupToken,
          email: googleVerifyState.email,
          role: currentAuthPortal,
          confirm_registration: true,
          name: nameVal,
          usn: usnVal || null,
          department: currentAuthPortal === "participant" ? "External Guest" : deptVal,
          year: currentAuthPortal === "student" ? yearVal : 0
        }
      : {
          email: googleVerifyState.email,
          role: currentAuthPortal,
          challenge_id: googleVerifyState.challengeId,
          verification_code: otpVal,
          confirm_registration: true,
          name: nameVal,
          usn: usnVal || null,
          department: currentAuthPortal === "participant" ? "External Guest" : deptVal,
          year: currentAuthPortal === "student" ? yearVal : 0
        };

    const res = await fetch("/api/auth/google", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthAlert(data.detail || "Google verification failed.");
      return;
    }
    finishGoogleSignInSession(data);
  } catch (err) {
    showAuthAlert("Google verification error: " + err);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
  }
}

// Unified Form Submission (Login & Signup)
async function handleAuthSubmit(e) {
  if (e && e.preventDefault) e.preventDefault();
  hideAuthAlert();

  const submitBtn = document.getElementById("auth-submit-btn");
  const spinner = document.getElementById("auth-submit-spinner");
  const icon = document.getElementById("auth-submit-icon");

  const emailVal = document.getElementById("auth-input-email").value.trim();
  const passwordVal = document.getElementById("auth-input-password").value.trim();

  if (!emailVal || !passwordVal) {
    showAuthAlert("Please provide both email/identifier and password.");
    return;
  }

  if (submitBtn) submitBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");
  if (icon) icon.classList.add("hidden");

  try {
    if (currentAuthMode === "login") {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          identifier: emailVal,
          password: passwordVal,
          role: currentAuthPortal
        })
      });
      const data = await res.json();
      if (!res.ok) {
        // Auto-detect new user attempting login: smoothly transition to account creation
        const userNotFound = res.status === 401 && (
          res.headers.get("X-User-Exists") === "false" ||
          (data.detail && data.detail.toLowerCase().includes("no registered account"))
        );
        if (userNotFound) {
          await checkUserExistence(emailVal, true);
          const nameInput = document.getElementById("auth-input-name");
          if (nameInput && currentAuthMode === "signup") nameInput.focus();
          return;
        }
        showAuthAlert(data.detail || "Sign-in failed. Please verify credentials.");
        return;
      }

      localStorage.setItem("token", data.token);
      broadcastAuthChange("AUTH_LOGIN", data.user);
      showAuthAlert(data.message, "success");

      setTimeout(async () => {
        closeAuthModal();
        await completeAuthenticatedLanding();
      }, 350);

    } else {
      // SIGNUP MODE
      if (currentAuthPortal === "faculty") {
        switchAuthMode("login", true);
        showAuthAlert("Admin & Faculty accounts must be created inside the Admin console.");
        return;
      }
      const nameVal = document.getElementById("auth-input-name").value.trim();
      const usnVal = document.getElementById("auth-input-usn").value.trim();
      const deptVal = document.getElementById("auth-input-dept").value;
      const yearVal = parseInt(document.getElementById("auth-input-year").value) || 1;
      const interestsVal = document.getElementById("auth-input-interests").value.trim();

      if (!nameVal) {
        showAuthAlert("Please provide your Full Legal Name for profile provisioning.");
        return;
      }

      const payload = {
        name: nameVal,
        usn: usnVal,
        email: emailVal,
        password: passwordVal,
        department: deptVal,
        year: currentAuthPortal === "student" ? yearVal : 0,
        role: currentAuthPortal,
        interests: interestsVal || "AI;Events"
      };

      const res = await fetch("/api/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) {
        // Auto-detect existing user attempting duplicate signup: transition to login
        if (res.status === 400 && (data.detail && data.detail.toLowerCase().includes("already exists"))) {
          switchAuthMode("login", true);
          showAuthAlert("An account with this email or ID already exists. Enter your password to sign in directly.", "info");
          const pwdInput = document.getElementById("auth-input-password");
          if (pwdInput) pwdInput.focus();
          return;
        }
        showAuthAlert(data.detail || "Registration failed.");
        return;
      }

      localStorage.setItem("token", data.token);
      broadcastAuthChange("AUTH_LOGIN", data.user);
      showAuthAlert(data.message, "success");

      setTimeout(async () => {
        closeAuthModal();
        await completeAuthenticatedLanding();
      }, 350);
    }
  } catch (err) {
    showAuthAlert("Authentication error: " + err);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
    if (icon) icon.classList.remove("hidden");
  }
}

function showAuthAlert(msg, type = "error", action = null) {
  const alertEl = document.getElementById("auth-alert");
  const textEl = document.getElementById("auth-alert-text");
  const actionBtn = document.getElementById("auth-alert-action");
  if (!alertEl) return;

  if (textEl) {
    textEl.textContent = msg;
  } else {
    alertEl.textContent = msg;
  }

  if (actionBtn) {
    if (action && action.label && typeof action.handler === "function") {
      actionBtn.textContent = action.label;
      actionBtn.onclick = action.handler;
      actionBtn.classList.remove("hidden");
    } else {
      actionBtn.classList.add("hidden");
      actionBtn.onclick = null;
    }
  }

  alertEl.classList.remove("hidden");
  if (type === "error") {
    alertEl.className = "p-3 rounded-xl text-xs font-medium border bg-[#FFF7ED] text-[#9A3412] border-[#C2410C]/35 flex items-center justify-between gap-2";
  } else if (type === "warning") {
    alertEl.className = "p-3 rounded-xl text-xs font-medium border bg-[#FEFCE8] text-[#854D0E] border-[#B45309]/35 flex items-center justify-between gap-2";
  } else if (type === "info") {
    alertEl.className = "p-3 rounded-xl text-xs font-medium border bg-[#EFF6FF] text-[#1D4ED8] border-[#1D4ED8]/35 flex items-center justify-between gap-2";
  } else {
    alertEl.className = "p-3 rounded-xl text-xs font-medium border bg-[#F0FDF4] text-[#15803D] border-[#15803D]/35 flex items-center justify-between gap-2";
  }
}

function hideAuthAlert() {
  const alertEl = document.getElementById("auth-alert");
  if (alertEl) alertEl.classList.add("hidden");
}

// Quick Login Demo Credentials per Section
function renderQuickLoginButtons() {
  const container = document.getElementById("quick-login-container");
  if (!container) return;

  if (currentAuthPortal === "faculty") {
    container.innerHTML = `
      <button type="button" onclick="setDemoCredentials('coordinator@klsvdit.edu.in', 'faculty123')" class="h-8 px-3 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] text-xs font-medium rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center gap-1.5">
        ${uiIcon("chalkboard", "w-3.5 h-3.5 text-[#484D58]")}
        <span>Faculty Demo</span>
      </button>
      <button type="button" onclick="setDemoCredentials('ADMIN01', 'admin123')" class="h-8 px-3 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] text-xs font-medium rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center gap-1.5">
        ${uiIcon("shield", "w-3.5 h-3.5 text-[#484D58]")}
        <span>Admin Demo</span>
      </button>
    `;
  } else if (currentAuthPortal === "participant") {
    container.innerHTML = `
      <button type="button" onclick="setDemoCredentials('participant@gmail.com', 'part123')" class="h-8 px-3 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] text-xs font-medium rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center gap-1.5 col-span-2">
        ${uiIcon("users", "w-3.5 h-3.5 text-[#484D58]")}
        <span>Guest Participant Demo (participant@gmail.com)</span>
      </button>
    `;
  } else {
    container.innerHTML = `
      <button type="button" onclick="setDemoCredentials('2VD24CI012', 'pass123')" class="h-8 px-3 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] text-xs font-medium rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center gap-1.5">
        ${uiIcon("graduationCap", "w-3.5 h-3.5 text-[#484D58]")}
        <span>Student USN Demo</span>
      </button>
      <button type="button" onclick="setDemoCredentials('student@klsvdit.edu.in', 'pass123')" class="h-8 px-3 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] text-xs font-medium rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center gap-1.5">
        ${uiIcon("mail", "w-3.5 h-3.5 text-[#484D58]")}
        <span>Campus Email Demo</span>
      </button>
    `;
  }
}

function setDemoCredentials(identifier, password) {
  clearTimeout(ssoValidationTimer);
  clearTimeout(identCheckTimer);
  switchAuthMode("login");
  const emailInput = document.getElementById("auth-input-email");
  const pwdInput = document.getElementById("auth-input-password");
  if (emailInput) emailInput.value = identifier;
  if (pwdInput) pwdInput.value = password;
  handleAuthSubmit(new Event("submit"));
}

// Fully Functional Logout Feature with Complete Session Destruction
async function handleLogout(options = { showNotification: true, openLoginModal: false, broadcast: true }) {
  // 1. Invalidate Token on Backend Server
  try {
    const token = localStorage.getItem("token");
    if (token) {
      await fetch("/api/auth/logout", {
        method: "POST",
        headers: getAuthHeaders()
      });
    }
  } catch (e) {
    console.warn("Logout endpoint notification error:", e);
  }

  // 2. Real-time Session Broadcast to all open tabs
  if (options.broadcast !== false) {
    broadcastAuthChange("AUTH_LOGOUT");
  }

  // 3. Complete Session Destruction: Wipe all localStorage, sessionStorage, and cookies
  try {
    localStorage.clear();
    sessionStorage.clear();
  } catch (e) {
    console.error("Storage clearance error:", e);
  }

  // Wipe all accessible document cookies
  try {
    const cookies = document.cookie.split(";");
    for (let i = 0; i < cookies.length; i++) {
      const cookie = cookies[i];
      const eqPos = cookie.indexOf("=");
      const name = eqPos > -1 ? cookie.substr(0, eqPos).trim() : cookie.trim();
      document.cookie = name + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/";
    }
  } catch (e) {
    console.error("Cookie clearance error:", e);
  }

  // 4. Global State Reset to prevent data leaks & "back-button" exploits
  currentUser = null;
  lastRosterRevisionToken = null;
  stopRosterRealtimeWatcher();
  applyAuthLayoutState(null);

  // Reset Header User Profile UI
  const nameDisplay = document.getElementById("user-display-name");
  const roleBadge = document.getElementById("user-role-badge");

  if (nameDisplay) nameDisplay.textContent = "Guest";
  if (roleBadge) {
    roleBadge.textContent = "UNAUTHENTICATED";
    roleBadge.className = "text-xs font-semibold text-[#5D626E]";
  }

  // Clear sensitive DOM views (Ticket passes, manual token input, attendance scans)
  const ticketsList = document.getElementById("tickets-list");
  if (ticketsList) {
    ticketsList.innerHTML = `
      <div class="col-span-2 bento-card p-8 rounded-[12px] text-center space-y-3">
        <div class="flex justify-center text-[#5D626E]">${uiIcon("ticket", "w-8 h-8")}</div>
        <h3 class="text-sm font-semibold text-[#16181D]">No Active Session Passes</h3>
        <p class="text-xs text-[#484D58]">Please sign in to view your registered event digital QR code passes.</p>
        <button type="button" onclick="openAuthModal('student', 'login')" class="h-9 px-4 bg-[#1D4ED8] hover:bg-[#1E40AF] text-[#FCFBF7] text-xs font-medium rounded-[8px] transition-colors">Sign In</button>
      </div>
    `;
  }

  const manualQrInput = document.getElementById("manual-qr-input");
  if (manualQrInput) manualQrInput.value = "";
  const scanResultBox = document.getElementById("scan-result-box");
  if (scanResultBox) scanResultBox.classList.add("hidden");

  // Stop camera if running
  if (typeof stopCameraScanner === "function") {
    stopCameraScanner();
  }

  // Prevent back-button navigation exploit by replacing history state
  if (window.history && window.history.replaceState) {
    window.history.replaceState({ session: "terminated", user: null }, "", window.location.pathname);
  }

  // Dismiss any unauthorized banners
  dismissUnauthorizedBanner();

  // 5. Clear notifications/events state until re-authenticated
  currentEvents = [];

  // 6. Toast Notification & Pop Login Modal Before Main Page
  if (options.showNotification !== false) {
    showToast(
      "You have logged out successfully",
      "All session credentials, tokens, and local data have been securely destroyed.",
      "success"
    );
  }

  if (options.openLoginModal === true) {
    setTimeout(() => {
      openAuthModal("student", "login");
    }, 350);
  }
}

// Strict Client-Side Route Guarding
function switchTab(tabId, preserveBanner = false) {
  if (!checkRouteGuard(tabId)) {
    return;
  }

  if (!preserveBanner && !FACULTY_ONLY_TABS.has(tabId)) {
    dismissUnauthorizedBanner();
  }

  const tabs = ["dashboard", "explore", "tickets", "admin", "registrations", "analytics"];
  tabs.forEach(t => {
    const section = document.getElementById(`tab-${t}`);
    const btn = document.getElementById(`tab-btn-${t}`);
    if (section && btn) {
      if (t === tabId) {
        section.classList.remove("hidden");
        btn.classList.add("active");
      } else {
        section.classList.add("hidden");
        btn.classList.remove("active");
      }
    }
  });

  if (tabId === "dashboard") loadBentoDashboard();
  if (tabId === "tickets") loadMyTickets();
  if (tabId === "admin") {
    loadAttendanceLog();
    renderAdminEventsTable();
    loadAdminAccounts();
  }
  if (tabId === "registrations") {
    initAndLoadRegistrationRoster(true);
    startRosterRealtimeWatcher();
  } else {
    stopRosterRealtimeWatcher();
  }
  if (tabId === "analytics") loadAnalytics();
}

async function loadBentoDashboard() {
  if (!isFacultyRole()) return;
  try {
    const [dashRes, susRes] = await Promise.all([
      fetch("/api/analytics/dashboard", { headers: getAuthHeaders() }),
      fetch("/api/system/sus/summary", { headers: getAuthHeaders() })
    ]);
    if (!dashRes.ok) return;
    const data = await dashRes.json();
    const kpiEvents = document.getElementById("kpi-events");
    const kpiRegs = document.getElementById("kpi-regs");
    const kpiRegsSub = document.getElementById("kpi-regs-sub");
    const kpiTurnout = document.getElementById("kpi-turnout");
    const kpiRevenue = document.getElementById("kpi-revenue");
    const kpiSentiment = document.getElementById("kpi-sentiment");
    const kpiSentimentSub = document.getElementById("kpi-sentiment-sub");

    if (kpiEvents) kpiEvents.textContent = data.summary.total_events;
    if (kpiRegs) kpiRegs.textContent = data.summary.total_registrations;
    if (kpiRegsSub) kpiRegsSub.textContent = `${data.summary.total_attended} checked in`;
    if (kpiTurnout) kpiTurnout.textContent = `${data.summary.attendance_rate}%`;
    if (kpiRevenue) kpiRevenue.textContent = `₹${Number(data.summary.total_revenue || 0).toLocaleString("en-IN")}`;

    if (kpiSentiment && data.sentiment_distribution) {
      const pos = data.sentiment_distribution.Positive || 0;
      const neu = data.sentiment_distribution.Neutral || 0;
      const neg = data.sentiment_distribution.Negative || 0;
      const totalFb = pos + neu + neg;
      const posPct = totalFb > 0 ? ((pos / totalFb) * 100).toFixed(1) : "0.0";
      kpiSentiment.textContent = posPct;
      if (kpiSentimentSub) kpiSentimentSub.textContent = `${pos} positive of ${totalFb} reviews`;
    }

    if (susRes && susRes.ok) {
      const susData = await susRes.json();
      const kpiSus = document.getElementById("kpi-sus");
      const kpiSusGrade = document.getElementById("kpi-sus-grade");
      if (kpiSus) kpiSus.textContent = susData.average_score;
      if (kpiSusGrade && susData.grade) kpiSusGrade.textContent = susData.grade.split(" ")[0];
    }
  } catch (e) {
    console.error("Failed to load bento dashboard:", e);
  }
}

// =====================================================================
// TAB 1: EXPLORE EVENTS (Real-Time Calendar, Time & Duration)
// =====================================================================
function getTodayLocalIsoDate() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function parseEventDateTimeWindow(evt) {
  if (!evt) return null;
  const rawDate = String(evt.start_date || evt.date || "").trim().slice(0, 10);
  const dateParts = rawDate.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!dateParts) return null;

  const year = parseInt(dateParts[1], 10);
  const month = parseInt(dateParts[2], 10) - 1;
  const day = parseInt(dateParts[3], 10);

  let hours = 10;
  let minutes = 0;
  const rawTime = String(evt.time || "10:00 AM").trim().toUpperCase().replace(/\s+/g, " ");
  const ampmMatch = rawTime.match(/^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$/);
  const h24Match = rawTime.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
  if (ampmMatch) {
    let h = parseInt(ampmMatch[1], 10);
    const min = parseInt(ampmMatch[2] || "0", 10);
    const meridiem = ampmMatch[3];
    if (meridiem === "PM" && h < 12) h += 12;
    if (meridiem === "AM" && h === 12) h = 0;
    hours = h;
    minutes = min;
  } else if (h24Match) {
    hours = parseInt(h24Match[1], 10);
    minutes = parseInt(h24Match[2], 10);
  }

  const startDt = new Date(year, month, day, hours, minutes, 0, 0);
  const durHours = Math.max(1, parseInt(evt.event_duration ?? evt.duration_hours ?? 4, 10) || 4);
  const endDt = new Date(startDt.getTime() + durHours * 3600000);
  return { startMs: startDt.getTime(), endMs: endDt.getTime(), durHours };
}

function getRealtimeEventStatus(evt, nowMs = Date.now()) {
  const win = parseEventDateTimeWindow(evt);
  if (!win) {
    return (evt && evt.status ? String(evt.status).trim() : "Upcoming") || "Upcoming";
  }
  if (nowMs >= win.endMs) return "Completed";
  if (nowMs >= win.startMs) return "Ongoing";
  return "Upcoming";
}

function updateExploreRealtimeHeader(events = currentEvents) {
  const clockDateEl = document.getElementById("explore-clock-date");
  const clockSummaryEl = document.getElementById("explore-clock-summary");
  if (!clockDateEl && !clockSummaryEl) return;

  const now = new Date();
  if (clockDateEl) {
    const formattedDate = now.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
    const formattedTime = now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: true });
    clockDateEl.textContent = `${formattedDate} · ${formattedTime}`;
  }
  if (clockSummaryEl) {
    const nowMs = now.getTime();
    let ongoingCount = 0;
    let upcomingCount = 0;
    let completedCount = 0;
    (events || []).forEach(e => {
      const st = getRealtimeEventStatus(e, nowMs).toLowerCase();
      if (st === "ongoing") ongoingCount += 1;
      else if (st === "completed") completedCount += 1;
      else upcomingCount += 1;
    });
    clockSummaryEl.textContent = `${ongoingCount} Ongoing · ${upcomingCount} Upcoming · ${completedCount} Completed`;
  }
}

function updateCreateModalRealtimeStatus() {
  const dateEl = document.getElementById("ce-date");
  const timeEl = document.getElementById("ce-time");
  const durEl = document.getElementById("ce-duration");
  const statusEl = document.getElementById("ce-status");
  const hintEl = document.getElementById("ce-realtime-status-hint");
  if (!dateEl || !statusEl) return;

  const draft = {
    date: dateEl.value,
    start_date: dateEl.value,
    time: timeEl ? timeEl.value : "10:00 AM",
    duration_hours: durEl ? durEl.value : 4
  };
  const liveStatus = getRealtimeEventStatus(draft);
  statusEl.value = liveStatus;
  if (hintEl) {
    const dur = Math.max(1, parseInt(draft.duration_hours || 4, 10) || 4);
    hintEl.textContent = liveStatus === "Completed"
      ? `Duration (${dur}h) already elapsed`
      : (liveStatus === "Ongoing" ? `Active right now (${dur}h window)` : `Scheduled ahead (${dur}h)`);
  }
}

function getEventStatusPriority(status) {
  const s = (status || "Upcoming").trim().toLowerCase();
  if (s === "ongoing") return 0;
  if (s === "completed") return 2;
  return 1;
}

function getEventNumericId(eventId) {
  const digits = String(eventId || "").replace(/\D+/g, "");
  return digits ? parseInt(digits, 10) : 0;
}

function sortEventsByPriority(events) {
  const nowMs = Date.now();
  return [...(events || [])].sort((a, b) => {
    const stA = getRealtimeEventStatus(a, nowMs);
    const stB = getRealtimeEventStatus(b, nowMs);
    const statusDiff = getEventStatusPriority(stA) - getEventStatusPriority(stB);
    if (statusDiff !== 0) return statusDiff;

    const dateCompare = String(b.date || "").localeCompare(String(a.date || ""));
    if (dateCompare !== 0) return dateCompare;

    const idDiff = getEventNumericId(b.event_id) - getEventNumericId(a.event_id);
    if (idDiff !== 0) return idDiff;

    return (b.ai_match_score || 0) - (a.ai_match_score || 0);
  });
}

async function loadEvents(category = "All") {
  renderEventsSkeleton(3);
  try {
    const url = category && category !== "All" ? `/api/events?category=${encodeURIComponent(category)}` : "/api/events";
    const res = await fetch(url, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    currentEvents = sortEventsByPriority(await res.json());
    updateExploreRealtimeHeader(currentEvents);
    renderEvents(currentEvents);
    if (isFacultyRole()) renderAdminEventsTable();
  } catch (e) {
    console.error("Failed to load events:", e);
    const container = document.getElementById("events-grid");
    if (container) {
      container.innerHTML = `
        <div class="col-span-3 bento-card p-8 rounded-xl text-center space-y-2 text-[#484D58]">
          <div class="flex justify-center text-[#9A3412]">${uiIcon("alertTriangle", "w-8 h-8")}</div>
          <p class="text-sm font-medium text-[#16181D]">Unable to load campus events.</p>
          <p class="text-xs text-[#484D58]">Please refresh or check your connection and try again.</p>
        </div>`;
    }
  }
}

function filterCategory(category) {
  document.querySelectorAll(".cat-pill").forEach(p => {
    const catAttr = p.getAttribute("data-category");
    const matches = catAttr ? (catAttr === category) : (p.textContent.includes(category) || (category === "All" && p.textContent === "All Events"));
    if (matches) {
      p.className = "cat-pill active whitespace-nowrap px-3 py-1.5 text-xs font-medium rounded-[8px] bg-[#16181D] text-[#FCFBF7]";
    } else {
      p.className = "cat-pill whitespace-nowrap px-3 py-1.5 text-xs font-medium rounded-[8px] bg-[#EAE4D7] text-[#484D58] hover:text-[#16181D] hover:bg-[#D6CEBD]";
    }
  });
  loadEvents(category);
}

function searchEvents(query) {
  const q = query.toLowerCase().trim();
  if (!q) {
    renderEvents(currentEvents);
    return;
  }
  const filtered = currentEvents.filter(e => 
    e.title.toLowerCase().includes(q) ||
    e.category.toLowerCase().includes(q) ||
    e.venue.toLowerCase().includes(q) ||
    e.tags.toLowerCase().includes(q) ||
    e.department.toLowerCase().includes(q)
  );
  renderEvents(filtered);
}

function renderEvents(events) {
  const container = document.getElementById("events-grid");
  const sortedEvents = sortEventsByPriority(events);
  if (!sortedEvents || sortedEvents.length === 0) {
    container.innerHTML = `
      <div class="col-span-3 text-center py-12 text-[#484D58] space-y-2">
        <div class="flex justify-center text-[#5D626E]">${uiIcon("calendarX", "w-9 h-9")}</div>
        <p class="text-sm">No campus events found matching your criteria.</p>
      </div>`;
    return;
  }

  const nowMs = Date.now();
  container.innerHTML = sortedEvents.map(e => {
    const isRegistered = e.user_registered;
    const isRecommended = e.is_recommended;
    const matchScore = e.ai_match_score || 0;
    const durHours = e.event_duration ?? e.duration_hours ?? 4;
    const statusText = getRealtimeEventStatus(e, nowMs);
    const statusLower = statusText.toLowerCase();
    const isCompleted = statusLower === "completed";
    const isOngoing = statusLower === "ongoing";

    const statusBadgeHtml = isOngoing
      ? `<span class="inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-[6px] bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30"><span class="w-1.5 h-1.5 rounded-full bg-[#15803D]"></span>Ongoing</span>`
      : (isCompleted
          ? `<span class="text-xs font-medium px-2 py-0.5 rounded-[6px] bg-[#EAE4D7] text-[#5D626E]">Completed</span>`
          : `<span class="text-xs font-medium px-2 py-0.5 rounded-[6px] bg-[#EFF6FF] text-[#1D4ED8] border border-[#1D4ED8]/28">Upcoming</span>`);

    return `
      <div class="bento-card p-0 rounded-xl overflow-hidden flex flex-col justify-between ${isCompleted ? 'opacity-75' : ''}">
        <div class="p-5 space-y-3">
          
          <!-- Status, Category & Match Badges -->
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-1.5 flex-wrap">
              ${statusBadgeHtml}
              <span class="text-xs font-medium px-2 py-0.5 rounded-[6px] bg-[#EAE4D7] text-[#484D58]">
                ${escapeHtml(e.category)}
              </span>
            </div>
            ${isRecommended && !isCompleted ? `
              <span class="text-xs font-mono text-[#1D4ED8] bg-[#EFF6FF] px-2 py-0.5 rounded-[6px] shrink-0" title="Interest match score">
                ${matchScore}% match
              </span>
            ` : ''}
          </div>

          <!-- Title & Department -->
          <div>
            <h3 class="font-semibold text-[#16181D] text-base leading-snug line-clamp-2">${escapeHtml(e.title)}</h3>
            <p class="text-xs text-[#1D4ED8] font-medium mt-0.5">Dept. of ${escapeHtml(e.department)}</p>
          </div>

          <!-- Details -->
          <div class="space-y-1.5 text-xs text-[#484D58] pt-1">
            <div class="flex items-center space-x-2">
              ${uiIcon("calendar", "w-3.5 h-3.5 text-[#5D626E] shrink-0")}
              <span>${escapeHtml(e.date)} (${escapeHtml(e.day_of_week)}) · ${escapeHtml(e.time)} · ${durHours}h</span>
            </div>
            <div class="flex items-center space-x-2">
              ${uiIcon("mapPin", "w-3.5 h-3.5 text-[#5D626E] shrink-0")}
              <span>${renderEventVenueSlotLabel(e)}</span>
            </div>
            <div class="flex items-center space-x-2">
              ${uiIcon("briefcase", "w-3.5 h-3.5 text-[#5D626E] shrink-0")}
              <span>${escapeHtml(e.speaker_tier)}</span>
            </div>
          </div>

          <!-- Tags -->
          <div class="flex flex-wrap gap-1.5 pt-1">
            ${String(e.tags || "").split(";").filter(Boolean).map(t => `<span class="text-xs bg-[#EAE4D7] text-[#484D58] px-2 py-0.5 rounded-[4px]">${escapeHtml(t)}</span>`).join("")}
          </div>
        </div>

        <!-- Footer / Action -->
        <div class="px-5 py-4 border-t border-[rgba(22,24,29,0.08)] flex items-center justify-between gap-2">
          <div>
            <span class="text-xs text-[#5D626E] block">Entry Fee</span>
            <span class="text-xs font-medium ${e.fee > 0 ? 'text-[#854D0E]' : 'text-[#15803D]'}">${e.fee > 0 ? `₹${Number(e.fee)}` : 'Free Entry'}</span>
          </div>

          <div class="flex items-center gap-1.5">
            ${isFacultyRole() ? `
              <button type="button" onclick="openEditEventModal('${escapeHtml(e.event_id)}')" class="h-9 w-9 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#484D58] hover:text-[#16181D] rounded-[8px] border border-[rgba(22,24,29,0.12)] transition-colors flex items-center justify-center" title="Edit Event" aria-label="Edit ${escapeHtml(e.title)}">
                ${uiIcon("edit", "w-3.5 h-3.5 shrink-0")}
              </button>
              <button type="button" onclick="openDeleteEventModal('${escapeHtml(e.event_id)}')" class="h-9 w-9 bg-[#FFF7ED] hover:bg-[#FFEDD5] text-[#9A3412] rounded-[8px] border border-[#C2410C]/30 transition-colors flex items-center justify-center" title="Delete Event" aria-label="Delete ${escapeHtml(e.title)}">
                ${uiIcon("trash", "w-3.5 h-3.5 shrink-0")}
              </button>
            ` : ''}
            ${renderEventActionButton(e, isRegistered, isCompleted)}
          </div>
        </div>
      </div>
    `;
  }).join("");
}

// =====================================================================
// EVENT REGISTRATION & DIGITAL TICKET
// =====================================================================
async function registerForEvent(eventId) {
  if (!currentUser || currentUser.usn === "GUEST") {
    openAuthModal("student", "login");
    showAuthAlert("Please sign in or create an account to register for events.", "info");
    return;
  }
  const cachedEvt = (currentEvents || []).find(item => item.event_id === eventId);
  if (cachedEvt && (cachedEvt.status || "").toLowerCase() === "completed") {
    showToast("Registration Closed", "This event has already concluded and is no longer accepting registrations.", "error");
    return;
  }
  try {
    const res = await fetch(`/api/events/${eventId}/register`, {
      method: "POST",
      headers: getAuthHeaders()
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Registration Unavailable", data.detail || "Registration failed", "error");
      return;
    }
    await loadEvents();
    await loadNotifications();
    // Open digital ticket pass
    viewMyTicket(data.reg_id);
  } catch (e) {
    showToast("Registration Error", String(e), "error");
  }
}

async function viewMyTicket(regId) {
  try {
    const res = await fetch(`/api/tickets/${regId}`, { headers: getAuthHeaders() });
    const data = await res.json();
    if (!res.ok) {
      showToast("Ticket Unavailable", data.detail || "Unable to load ticket", "error");
      return;
    }

    document.getElementById("ticket-modal-title").textContent = data.event_title;
    document.getElementById("ticket-modal-date").textContent = `${data.event_date} • ${data.event_time}`;
    document.getElementById("ticket-modal-student").textContent = data.student_name;
    document.getElementById("ticket-modal-usn").textContent = `${data.usn} • Dept of ${data.student_dept} (Year ${data.student_year})`;
    document.getElementById("ticket-modal-venue").textContent = `Venue: ${data.event_venue}`;
    document.getElementById("ticket-modal-qr").src = data.qr_data_uri;
    document.getElementById("ticket-modal-token").textContent = data.qr_token;

    document.getElementById("ticket-modal").classList.remove("hidden");
  } catch (e) {
    showToast("Ticket Error", "Error viewing ticket: " + String(e), "error");
  }
}

function closeTicketModal() {
  document.getElementById("ticket-modal").classList.add("hidden");
}

// =====================================================================
// TAB 2: MY TICKETS
// =====================================================================
async function loadMyTickets() {
  const container = document.getElementById("tickets-list");
  if (!currentUser || currentUser.usn === "GUEST") {
    container.innerHTML = `
      <div class="col-span-2 text-center py-12 text-[#484D58] bento-card rounded-xl space-y-2">
        <div class="flex justify-center text-[#5D626E]">${uiIcon("lock", "w-9 h-9")}</div>
        <p class="text-sm font-semibold text-[#16181D]">Sign in required to view your digital ticket passes.</p>
        <button type="button" onclick="openAuthModal('student', 'login')" class="mt-2 h-9 px-4 bg-[#1D4ED8] hover:bg-[#1E40AF] text-[#FCFBF7] font-semibold text-xs rounded-[8px] transition-colors">
          Sign In or Create Account
        </button>
      </div>`;
    return;
  }
  renderTicketsSkeleton(2);
  try {
    const res = await fetch("/api/registrations/my", { headers: getAuthHeaders() });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const regs = await res.json();

    if (!regs || regs.length === 0) {
      container.innerHTML = `
        <div class="col-span-2 text-center py-12 text-[#484D58] bento-card rounded-2xl space-y-2">
          <div class="flex justify-center text-[#5D626E]">${uiIcon("ticket", "w-9 h-9")}</div>
          <p class="text-sm font-semibold text-[#16181D]">No event registrations found.</p>
          <p class="text-xs text-[#5D626E]">Explore upcoming events and register to receive your verifiable QR Code Pass.</p>
        </div>`;
      return;
    }

    container.innerHTML = regs.map(r => `
      <div class="bento-card rounded-2xl p-6 ticket-card flex flex-col justify-between space-y-4">
        <div class="flex items-start justify-between gap-3">
          <div>
            <span class="text-xs font-mono text-[#1D4ED8]">
              Ticket ID: ${escapeHtml(r.reg_id)}
            </span>
            <h3 class="font-semibold text-[#16181D] text-lg mt-0.5">${escapeHtml(r.event_title)}</h3>
            <p class="text-xs text-[#484D58]">${escapeHtml(r.event_date)} · ${escapeHtml(r.event_time)} at ${escapeHtml(r.event_venue)}</p>
          </div>
          <span class="text-xs font-medium px-2.5 py-1 rounded-[6px] shrink-0 inline-flex items-center gap-1 ${r.attended ? 'bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30' : 'bg-[#FEFCE8] text-[#854D0E] border border-[#B45309]/30'}">
            ${r.attended ? `${uiIcon("check", "w-3.5 h-3.5")}<span>Attended</span>` : `${uiIcon("clock", "w-3.5 h-3.5")}<span>Registered</span>`}
          </span>
        </div>

        <div class="flex items-center space-x-4 pt-4 border-t border-[rgba(22,24,29,0.08)]">
          <img src="${escapeHtml(r.qr_data_uri)}" alt="QR Pass" class="w-24 h-24 object-contain rounded-[8px] bg-[#FCFBF7] p-1.5 shrink-0 border border-[rgba(22,24,29,0.12)]">
          <div class="space-y-1 text-xs text-[#484D58] min-w-0">
            <p class="font-medium text-[#16181D]">${escapeHtml((currentUser && currentUser.name) ? currentUser.name : 'Registered Attendee')} (${escapeHtml((currentUser && currentUser.usn) ? currentUser.usn : '')})</p>
            <p class="text-xs mono-font text-[#5D626E] truncate max-w-xs">${escapeHtml(r.qr_token)}</p>
            <p class="text-xs text-[#5D626E]">Registered: ${escapeHtml(r.registered_at)}</p>
            ${r.id_doc_label ? `<p class="text-xs text-[#15803D]">Verified ID: ${escapeHtml(r.id_doc_label)}</p>` : ''}
          </div>
        </div>

        <div class="flex space-x-2 pt-3 border-t border-[rgba(22,24,29,0.08)]">
          <button type="button" onclick="viewMyTicket('${escapeHtml(r.reg_id)}')" class="flex-1 h-9 bg-[#16181D] hover:bg-[#262932] text-[#FCFBF7] text-xs font-medium rounded-[8px] transition-colors inline-flex items-center justify-center gap-1.5">
            ${uiIcon("expand", "w-3.5 h-3.5")}
            <span>Fullscreen Pass</span>
          </button>
          <button type="button" data-event-id="${escapeHtml(r.event_id)}" data-event-title="${escapeHtml(r.event_title)}" onclick="openFeedbackModalFromBtn(this)" class="h-9 px-4 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] border border-[rgba(22,24,29,0.12)] text-xs font-medium rounded-[8px] transition-colors inline-flex items-center justify-center gap-1.5">
            ${uiIcon("messageSquare", "w-3.5 h-3.5")}
            <span>Feedback</span>
          </button>
        </div>
      </div>
    `).join("");
  } catch (e) {
    console.error("Failed to load tickets:", e);
    if (container) {
      container.innerHTML = `
        <div class="col-span-2 bento-card p-8 rounded-[12px] text-center space-y-2 text-[#484D58]">
          <div class="flex justify-center text-[#C2410C]">${uiIcon("alertTriangle", "w-8 h-8")}</div>
          <p class="text-sm font-medium text-[#16181D]">Unable to load digital passes.</p>
        </div>`;
    }
  }
}

// =====================================================================
// TAB 3: ADMIN & QR SCANNER
// =====================================================================
function startCameraScanner() {
  document.getElementById("start-cam-btn").classList.add("hidden");
  document.getElementById("stop-cam-btn").classList.remove("hidden");
  document.getElementById("scanner-placeholder").classList.add("hidden");

  html5QrScanner = new Html5Qrcode("qr-reader");
  html5QrScanner.start(
    { facingMode: "environment" },
    { fps: 10, qrbox: { width: 220, height: 220 } },
    (decodedText) => {
      // Scanned successfully!
      verifyScannedToken(decodedText);
      stopCameraScanner();
    },
    (errorMessage) => {
      // Ignore frame errors
    }
  ).catch(err => {
    showToast("Camera Unavailable", "Camera initialization failed (" + err + "). Use manual token entry below.", "warning");
    stopCameraScanner();
  });
}

function stopCameraScanner() {
  if (html5QrScanner) {
    html5QrScanner.stop().then(() => {
      html5QrScanner.clear();
      document.getElementById("start-cam-btn").classList.remove("hidden");
      document.getElementById("stop-cam-btn").classList.add("hidden");
      document.getElementById("scanner-placeholder").classList.remove("hidden");
    }).catch(e => console.log(e));
  }
}

function handleManualCheckIn() {
  const token = document.getElementById("manual-qr-input").value.trim();
  if (!token) {
    showToast("Token Required", "Enter a ticket ID or token string to verify.", "warning");
    return;
  }
  verifyScannedToken(token);
}

async function verifyScannedToken(token) {
  try {
    const res = await fetch("/api/attendance/scan", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ qr_token: token })
    });
    const result = await res.json();
    const box = document.getElementById("scan-result-box");
    box.classList.remove("hidden");

    if (result.success) {
      box.className = "p-4 rounded-[10px] border bg-[#F0FDF4] border-[#15803D]/35 text-[#16181D] text-xs space-y-1";
      box.innerHTML = `
        <div class="font-semibold flex items-center space-x-1.5 text-sm text-[#15803D]">
          ${uiIcon("checkCircle", "w-4 h-4 text-[#15803D] shrink-0")}
          <span>Check-In Verified</span>
        </div>
        <p class="text-[#484D58]">${escapeHtml(result.message)}</p>
        <p class="text-xs text-[#15803D] mono-font">Event: <strong>${escapeHtml(result.data.event_title)}</strong> · ${escapeHtml(result.data.attended_at)}</p>
      `;
    } else {
      box.className = "p-4 rounded-[10px] border bg-[#FFF4EE] border-[#C2410C]/35 text-[#16181D] text-xs space-y-1";
      box.innerHTML = `
        <div class="font-semibold flex items-center space-x-1.5 text-sm text-[#9A3412]">
          ${uiIcon("xCircle", "w-4 h-4 text-[#C2410C] shrink-0")}
          <span>Verification Alert: ${escapeHtml(result.status)}</span>
        </div>
        <p class="text-[#484D58]">${escapeHtml(result.message)}</p>
      `;
    }

    loadAttendanceLog();
    if (isRosterTabActive()) loadRegistrationRoster(true);
    broadcastRosterUpdate("attendance");
  } catch (e) {
    showToast("Verification Error", "Scan verification failed: " + String(e), "error");
  }
}

async function loadAttendanceLog() {
  if (!isFacultyRole()) return;
  renderTableSkeleton("attendance-log-table", 5, 3);
  try {
    const res = await fetch("/api/analytics/dashboard", { headers: getAuthHeaders() });
    if (!res.ok) return;
    const data = await res.json();
    // Load attendance rows for recent events
    const table = document.getElementById("attendance-log-table");
    const evts = data.turnout_comparison || [];
    table.innerHTML = evts.map(e => `
      <tr class="hover:bg-[#EAE4D7] transition-colors">
        <td class="py-2.5 px-3 font-semibold text-[#16181D]">${escapeHtml(e.title)}</td>
        <td class="py-2.5 px-3 text-[#484D58]">${Number(e.venue_capacity) || 0} seats</td>
        <td class="py-2.5 px-3 font-bold text-[#1D4ED8] font-mono tabular-nums">${Number(e.registered_count) || 0}</td>
        <td class="py-2.5 px-3">
          <span class="px-2 py-0.5 rounded-[6px] text-xs font-medium bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30">
            ${Number(e.actual_turnout) || 0} Checked In (${e.registered_count > 0 ? Math.round((e.actual_turnout/e.registered_count)*100) : 0}%)
          </span>
        </td>
        <td class="py-2.5 px-3 text-xs text-[#5D626E] font-mono">Live Synchronized</td>
      </tr>
    `).join("");
  } catch (e) {
    console.error("Failed to load attendance log:", e);
  }
}

// =====================================================================
// TAB 5: DATA VISUALIZATIONS
// =====================================================================
async function loadAnalytics() {
  if (!isFacultyRole()) return;
  try {
    const res = await fetch("/api/analytics/dashboard", { headers: getAuthHeaders() });
    if (!res.ok) return;
    const data = await res.json();

    // KPIs
    document.getElementById("kpi-events").textContent = data.summary.total_events;
    document.getElementById("kpi-regs").textContent = data.summary.total_registrations;
    document.getElementById("kpi-turnout").textContent = `${data.summary.attendance_rate}%`;
    document.getElementById("kpi-revenue").textContent = `₹${data.summary.total_revenue}`;

    // Destroy existing charts to prevent canvas re-use errors
    Object.values(charts).forEach(c => c && c.destroy());

    const sortedDepts = [...(data.registrations_by_dept || [])].sort((a, b) => b.count - a.count);
    const sortedCats = [...(data.events_by_category || [])].sort((a, b) => b.count - a.count);
    const inkGrid = "rgba(22, 24, 29, 0.08)";
    const inkTick = "#484D58";

    // 1. Department Breakdown (Sorted Cohesive Cobalt Bars)
    const ctxDept = document.getElementById("chart-dept").getContext("2d");
    charts.dept = new Chart(ctxDept, {
      type: "bar",
      data: {
        labels: sortedDepts.map(d => d.department),
        datasets: [{
          label: "Attended Students",
          data: sortedDepts.map(d => d.count),
          backgroundColor: "#1D4ED8",
          hoverBackgroundColor: "#3B5FBF",
          borderRadius: 6,
          maxBarThickness: 38
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { display: false }, ticks: { color: inkTick } },
          y: { beginAtZero: true, grid: { color: inkGrid }, ticks: { color: inkTick, precision: 0 } }
        }
      }
    });

    // 2. Category Share (Sorted Horizontal Bar Chart for 7 categories)
    const ctxCat = document.getElementById("chart-category").getContext("2d");
    charts.cat = new Chart(ctxCat, {
      type: "bar",
      data: {
        labels: sortedCats.map(c => c.category),
        datasets: [{
          label: "Events",
          data: sortedCats.map(c => c.count),
          backgroundColor: "#484D58",
          hoverBackgroundColor: "#5D626E",
          borderRadius: 6,
          maxBarThickness: 26
        }]
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, grid: { color: inkGrid }, ticks: { color: inkTick, precision: 0 } },
          y: { grid: { display: false }, ticks: { color: inkTick } }
        }
      }
    });

    // 3. Turnout Comparison (Neutral capacity baseline vs verified Emerald turnout)
    const ctxComp = document.getElementById("chart-turnout-comp").getContext("2d");
    charts.comp = new Chart(ctxComp, {
      type: "bar",
      data: {
        labels: (data.turnout_comparison || []).map(e => e.title.length > 18 ? e.title.substring(0, 18) + "..." : e.title),
        datasets: [
          {
            label: "Registered",
            data: (data.turnout_comparison || []).map(e => e.registered_count),
            backgroundColor: "rgba(22,24,29,0.15)",
            borderRadius: 4
          },
          {
            label: "Actual Attendance (QR)",
            data: (data.turnout_comparison || []).map(e => e.actual_turnout),
            backgroundColor: "#15803D",
            borderRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top", labels: { color: inkTick, usePointStyle: true, pointStyle: "circle" } }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: inkTick } },
          y: { beginAtZero: true, grid: { color: inkGrid }, ticks: { color: inkTick, precision: 0 } }
        }
      }
    });

    // 4. Feedback Sentiment (3-slice semantic Doughnut)
    const ctxSent = document.getElementById("chart-sentiment").getContext("2d");
    charts.sent = new Chart(ctxSent, {
      type: "doughnut",
      data: {
        labels: ["Positive", "Neutral", "Negative"],
        datasets: [{
          data: [
            data.sentiment_distribution?.Positive ?? 0,
            data.sentiment_distribution?.Neutral ?? 0,
            data.sentiment_distribution?.Negative ?? 0
          ],
          backgroundColor: ["#15803D", "#B45309", "#C2410C"],
          borderColor: "#FCFBF7",
          borderWidth: 2
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: { position: "bottom", labels: { color: inkTick, usePointStyle: true, pointStyle: "circle", padding: 16 } }
        }
      }
    });

  } catch (e) {
    console.error("Failed to load analytics:", e);
  }
}

// =====================================================================
// FEEDBACK & LIVE NEURAL SENTIMENT
// =====================================================================
function openFeedbackModalFromBtn(btn) {
  if (!btn) return;
  openFeedbackModal(btn.getAttribute("data-event-id") || "", btn.getAttribute("data-event-title") || "");
}

function openFeedbackModal(eventId, eventTitle) {
  document.getElementById("feedback-event-id").value = eventId;
  document.getElementById("feedback-modal-title").textContent = `Feedback for ${eventTitle}`;
  document.getElementById("feedback-text-input").value = "";
  setStarRating(5);
  onFeedbackTyping("");
  document.getElementById("feedback-modal").classList.remove("hidden");
}

function closeFeedbackModal() {
  document.getElementById("feedback-modal").classList.add("hidden");
}

function setStarRating(rating) {
  document.getElementById("feedback-rating-val").value = rating;
  const stars = document.querySelectorAll(".star-btn");
  stars.forEach((s, idx) => {
    const active = idx < rating;
    if (s.tagName && s.tagName.toLowerCase() === "svg") {
      s.setAttribute("class", `w-5 h-5 star-btn ${active ? "text-[#B45309]" : "text-[#9E9585]"}`);
      s.setAttribute("fill", active ? "currentColor" : "none");
    } else {
      s.className = active ? "star-btn text-[#B45309]" : "star-btn text-[#9E9585]";
    }
  });
}

function onFeedbackTyping(text) {
  clearTimeout(typingDebounceTimer);
  typingDebounceTimer = setTimeout(async () => {
    if (!text.trim()) {
      document.getElementById("live-sentiment-badge").textContent = "Awaiting input";
      document.getElementById("live-sentiment-badge").className = "px-2 py-0.5 rounded-[4px] text-xs font-medium bg-[#EAE4D7] border border-[rgba(22,24,29,0.12)] text-[#484D58]";
      document.getElementById("live-confidence-val").textContent = "--%";
      document.getElementById("live-aspect-val").textContent = "General Experience";
      document.getElementById("live-polarity-bar").style.width = "50%";
      return;
    }

    try {
      const res = await fetch("/api/ai/analyze-feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text })
      });
      const data = await res.json();

      const badge = document.getElementById("live-sentiment-badge");
      badge.textContent = `${data.sentiment} (${Math.round(data.confidence * 100)}%)`;

      if (data.sentiment === "Positive") {
        badge.className = "px-2 py-0.5 rounded-[4px] text-xs font-medium bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30";
        document.getElementById("live-polarity-bar").className = "h-full bg-[#15803D] transition-[width] duration-200";
      } else if (data.sentiment === "Negative") {
        badge.className = "px-2 py-0.5 rounded-[4px] text-xs font-medium bg-[#FFF4EE] text-[#9A3412] border border-[#C2410C]/35";
        document.getElementById("live-polarity-bar").className = "h-full bg-[#C2410C] transition-[width] duration-200";
      } else {
        badge.className = "px-2 py-0.5 rounded-[4px] text-xs font-medium bg-[#FEFCE8] text-[#854D0E] border border-[#B45309]/35";
        document.getElementById("live-polarity-bar").className = "h-full bg-[#B45309] transition-[width] duration-200";
      }

      document.getElementById("live-confidence-val").textContent = `${Math.round(data.confidence * 100)}%`;
      document.getElementById("live-aspect-val").textContent = data.aspect;
      document.getElementById("live-polarity-bar").style.width = `${Math.round(data.polarity * 100)}%`;

    } catch (e) {
      console.error("Live sentiment analysis error:", e);
    }
  }, 250);
}

async function submitFeedbackForm() {
  if (!currentUser || currentUser.usn === "GUEST") {
    openAuthModal("student", "login");
    showAuthAlert("Please sign in or create an account to submit feedback.", "info");
    return;
  }
  const eventId = document.getElementById("feedback-event-id").value;
  const rating = parseInt(document.getElementById("feedback-rating-val").value);
  const review_text = document.getElementById("feedback-text-input").value.trim();

  if (!review_text) {
    showToast("Review Required", "Enter review comments before submitting.", "warning");
    return;
  }

  try {
    const res = await fetch(`/api/events/${eventId}/feedback`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ rating, review_text })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Feedback Error", data.detail || "Unable to submit feedback.", "error");
      return;
    }
    showToast("Feedback Recorded", `Sentiment recorded: ${data.neural_analysis?.sentiment || "Neutral"}`, "success");
    closeFeedbackModal();
  } catch (e) {
    showToast("Feedback Error", "Error submitting feedback: " + String(e), "error");
  }
}

// =====================================================================
// SYSTEM USABILITY SCALE (SUS) EVALUATION
// =====================================================================
function initSUSForm() {
  const container = document.getElementById("sus-questions-container");
  container.innerHTML = SUS_QUESTIONS.map((q, idx) => `
    <div class="bg-[#EAE4D7] p-3 rounded-[10px] border border-[rgba(22,24,29,0.12)] space-y-2">
      <p class="font-medium text-[#16181D]">${q}</p>
      <div class="flex items-center justify-between text-xs text-[#5D626E] pt-1">
        <span>Strongly Disagree (1)</span>
        <div class="flex space-x-4">
          ${[1, 2, 3, 4, 5].map(v => `
            <label class="flex items-center space-x-1 cursor-pointer">
              <input type="radio" name="sus_q_${idx}" value="${v}" ${v === 4 ? 'checked' : ''} class="text-[#1D4ED8] focus:ring-[#1D4ED8]">
              <span class="font-medium text-[#16181D] font-mono">${v}</span>
            </label>
          `).join("")}
        </div>
        <span>Strongly Agree (5)</span>
      </div>
    </div>
  `).join("");
}

function openSUSModal() {
  document.getElementById("sus-modal").classList.remove("hidden");
}
function closeSUSModal() {
  document.getElementById("sus-modal").classList.add("hidden");
}

async function submitSUSForm(e) {
  e.preventDefault();
  const answers = [];
  for (let i = 0; i < 10; i++) {
    const selected = document.querySelector(`input[name="sus_q_${i}"]:checked`);
    answers.push(parseInt(selected ? selected.value : 4));
  }

  try {
    const res = await fetch("/api/system/sus", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ answers })
    });
    const result = await res.json();

    const card = document.getElementById("sus-result-card");
    card.classList.remove("hidden");
    document.getElementById("sus-score-display").textContent = `${result.sus_score} / 100`;
    document.getElementById("sus-grade-display").textContent = `Usability Grade: ${result.grade}`;
  } catch (err) {
    showToast("Survey Error", "SUS submission error: " + String(err), "error");
  }
}

// =====================================================================
// NOTIFICATIONS
// =====================================================================
async function loadNotifications() {
  try {
    const res = await fetch("/api/notifications", { headers: getAuthHeaders() });
    const notifs = await res.json();
    const countBadge = document.getElementById("notif-badge");
    const countText = document.getElementById("notif-count");
    const list = document.getElementById("notif-list");

    const unread = notifs.filter(n => !n.is_read).length;
    if (unread > 0) {
      countBadge.classList.remove("hidden");
      countText.textContent = `${unread} New`;
    } else {
      countBadge.classList.add("hidden");
      countText.textContent = `${notifs.length}`;
    }

    if (!notifs || notifs.length === 0) {
      container.innerHTML = `<div class="p-4 text-center text-xs text-[#5D626E]">No notifications yet.</div>`;
      return;
    }

    list.innerHTML = notifs.map(n => `
      <div class="p-3 hover:bg-[#EAE4D7] transition-colors ${n.is_read ? 'opacity-70' : 'bg-[rgba(29,78,216,0.06)]'}">
        <div class="flex items-center justify-between gap-2">
          <span class="font-semibold text-xs text-[#16181D]">${escapeHtml(n.title)}</span>
          <span class="text-xs mono-font text-[#5D626E] shrink-0">${escapeHtml((n.created_at || "").substring(11, 16))}</span>
        </div>
        <p class="text-xs text-[#484D58] mt-1 leading-snug">${escapeHtml(n.message)}</p>
      </div>
    `).join("");
  } catch (e) {
    console.error("Failed to load notifications:", e);
  }
}

function toggleNotifications() {
  const dropdown = document.getElementById("notif-dropdown");
  dropdown.classList.toggle("hidden");
}

// Admin Events Catalog Table (Edit & Delete Controls)
async function renderAdminEventsTable() {
  if (!isFacultyRole()) return;
  const tbody = document.getElementById("admin-events-table");
  const countEl = document.getElementById("admin-events-count");
  if (!tbody) return;

  if (!currentEvents || currentEvents.length === 0) {
    renderTableSkeleton("admin-events-table", 5, 3);
    try {
      const res = await fetch("/api/events", { headers: getAuthHeaders() });
      if (res.ok) currentEvents = sortEventsByPriority(await res.json());
    } catch (e) {
      console.error("Failed to fetch events for admin table:", e);
    }
  }

  const ordered = sortEventsByPriority(currentEvents);
  if (countEl) countEl.textContent = `${ordered.length} events`;

  if (!ordered.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center py-6 text-[#5D626E]">No events found in catalog.</td></tr>`;
    return;
  }

  const nowMs = Date.now();
  tbody.innerHTML = ordered.map(e => {
    const durHours = e.event_duration ?? e.duration_hours ?? 4;
    const st = getRealtimeEventStatus(e, nowMs);
    const stLower = st.toLowerCase();
    const badgeCls = stLower === "ongoing"
      ? "bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30"
      : (stLower === "completed"
          ? "bg-[#EAE4D7] text-[#5D626E] border border-[rgba(22,24,29,0.12)]"
          : "bg-[#EFF6FF] text-[#1D4ED8] border border-[#1D4ED8]/28");

    return `
      <tr class="hover:bg-[#EAE4D7]/60 transition-colors" data-admin-event-id="${escapeHtml(e.event_id)}">
        <td class="py-2.5 px-3">
          <div class="font-semibold text-[#16181D]">${escapeHtml(e.title)}</div>
          <div class="text-xs text-[#5D626E] mono-font">${escapeHtml(e.event_id)} · ${escapeHtml(e.category)} · ${escapeHtml(e.department)}</div>
        </td>
        <td class="py-2.5 px-3 text-[#484D58]">
          <div class="mono-font text-xs text-[#16181D]">${escapeHtml(e.date)} · ${escapeHtml(e.time)} (${durHours}h)</div>
          <div class="text-xs text-[#5D626E]">${escapeHtml(e.venue)}</div>
        </td>
        <td class="py-2.5 px-3">
          <span class="px-2 py-0.5 rounded-[6px] text-xs font-medium ${badgeCls}">${escapeHtml(st)}</span>
        </td>
        <td class="py-2.5 px-3 mono-font text-xs tabular-nums">
          <div class="text-[#16181D]">${e.registered_count || 0} / ${e.venue_capacity} <span class="text-xs mono-font ${getEventSlotMetrics(e).isFull ? 'text-[#9A3412]' : 'text-[#15803D]'}">(${getEventSlotMetrics(e).avail} left)</span></div>
          <div class="flex items-center gap-2">
            <span class="${e.fee > 0 ? 'text-[#854D0E]' : 'text-[#15803D]'}">${e.fee > 0 ? `₹${e.fee}` : 'Free'}</span>
            <span class="text-[#5D626E]">· ${getEventSlotMetrics(e).minTickets}–${getEventSlotMetrics(e).maxTickets}/user</span>
          </div>
        </td>
        <td class="py-2.5 px-3 text-right whitespace-nowrap">
          <div class="inline-flex items-center gap-1.5">
            <button type="button" onclick="openEditEventModal('${escapeHtml(e.event_id)}')" class="h-7 px-2.5 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] border border-[rgba(22,24,29,0.14)] rounded-[6px] text-xs font-medium inline-flex items-center gap-1 transition-colors" aria-label="Edit ${escapeHtml(e.title)}">
              ${uiIcon("edit", "w-3 h-3 shrink-0")}
              <span>Edit</span>
            </button>
            <button type="button" onclick="openDeleteEventModal('${escapeHtml(e.event_id)}')" class="h-7 px-2.5 bg-[#FFF4EE] hover:bg-[#C2410C] text-[#9A3412] hover:text-[#FCFBF7] border border-[#C2410C]/35 rounded-[6px] text-xs font-medium inline-flex items-center gap-1 transition-colors" aria-label="Delete ${escapeHtml(e.title)}">
              ${uiIcon("trash", "w-3 h-3 shrink-0")}
              <span>Delete</span>
            </button>
          </div>
        </td>
      </tr>
    `;
  }).join("");
}

// Modals (Create / Edit / Delete Event)
function openCreateEventModal() {
  const idInput = document.getElementById("ce-event-id");
  const titleEl = document.getElementById("ce-modal-title");
  const submitBtn = document.getElementById("ce-submit-btn");
  if (idInput) idInput.value = "";
  if (titleEl) titleEl.textContent = "Create Campus Event";
  if (submitBtn) submitBtn.textContent = "Publish Event & Broadcast Notification";

  const form = document.getElementById("create-event-form");
  if (form) form.reset();
  const dateEl = document.getElementById("ce-date");
  if (dateEl) dateEl.value = getTodayLocalIsoDate();
  const durEl = document.getElementById("ce-duration");
  if (durEl) durEl.value = 4;
  const minEl = document.getElementById("ce-min-tickets");
  if (minEl) minEl.value = 1;
  const maxEl = document.getElementById("ce-max-tickets");
  if (maxEl) maxEl.value = 20;
  updateCreateModalRealtimeStatus();

  document.getElementById("create-event-modal").classList.remove("hidden");
}

function openEditEventModal(eventId) {
  if (!isFacultyRole()) return;
  const evt = (currentEvents || []).find(item => item.event_id === eventId);
  if (!evt) {
    showToast("Event Not Found", "Could not locate event details to edit.", "error");
    return;
  }

  document.getElementById("ce-event-id").value = evt.event_id;
  document.getElementById("ce-modal-title").textContent = `Edit Event (${evt.event_id})`;
  document.getElementById("ce-submit-btn").textContent = "Save Event Changes";

  document.getElementById("ce-title").value = evt.title || "";
  document.getElementById("ce-category").value = evt.category || "Technical Workshop";
  document.getElementById("ce-dept").value = evt.department || "AI & ML";
  document.getElementById("ce-venue").value = evt.venue || "";
  document.getElementById("ce-capacity").value = evt.venue_capacity ?? 100;
  document.getElementById("ce-date").value = (evt.start_date || evt.date || "").slice(0, 10);
  document.getElementById("ce-time").value = evt.time || "10:00 AM";
  const durEl = document.getElementById("ce-duration");
  if (durEl) durEl.value = evt.event_duration ?? evt.duration_hours ?? 4;
  document.getElementById("ce-fee").value = evt.fee ?? 0;
  const minEl = document.getElementById("ce-min-tickets");
  if (minEl) minEl.value = evt.min_tickets_per_user ?? 1;
  const maxEl = document.getElementById("ce-max-tickets");
  if (maxEl) maxEl.value = evt.max_tickets_per_user ?? 20;
  document.getElementById("ce-tags").value = evt.tags || "";
  document.getElementById("ce-desc").value = evt.description || "";
  updateCreateModalRealtimeStatus();

  document.getElementById("create-event-modal").classList.remove("hidden");
}

function closeCreateEventModal() {
  document.getElementById("create-event-modal").classList.add("hidden");
}

async function handleCreateEvent(e) {
  e.preventDefault();
  const editingId = (document.getElementById("ce-event-id")?.value || "").trim();
  const dateVal = document.getElementById("ce-date").value;
  const timeVal = document.getElementById("ce-time").value.trim();
  const durVal = Math.max(1, parseInt(document.getElementById("ce-duration")?.value || "4", 10) || 4);
  const computedStatus = getRealtimeEventStatus({ date: dateVal, start_date: dateVal, time: timeVal, duration_hours: durVal });

  const capVal = parseInt(document.getElementById("ce-capacity").value, 10);
  const minTicketsVal = parseInt(document.getElementById("ce-min-tickets")?.value || "1", 10);
  const maxTicketsVal = parseInt(document.getElementById("ce-max-tickets")?.value || "20", 10);

  if (!Number.isFinite(minTicketsVal) || minTicketsVal < 1) {
    showToast("Invalid Ticket Limit", "Minimum tickets per person must be at least 1.", "error");
    return;
  }
  if (!Number.isFinite(maxTicketsVal) || maxTicketsVal < minTicketsVal) {
    showToast("Invalid Ticket Limit", "Maximum tickets per person cannot be less than minimum tickets.", "error");
    return;
  }
  if (Number.isFinite(capVal) && minTicketsVal > capVal) {
    showToast("Invalid Ticket Limit", "Minimum tickets per person cannot exceed venue capacity.", "error");
    return;
  }

  const payload = {
    title: document.getElementById("ce-title").value.trim(),
    category: document.getElementById("ce-category").value,
    department: document.getElementById("ce-dept").value,
    venue: document.getElementById("ce-venue").value.trim(),
    venue_capacity: capVal,
    min_tickets_per_user: minTicketsVal,
    max_tickets_per_user: maxTicketsVal,
    date: dateVal,
    start_date: dateVal,
    time: timeVal,
    duration_hours: durVal,
    event_duration: durVal,
    fee: parseFloat(document.getElementById("ce-fee").value) || 0,
    status: computedStatus,
    tags: document.getElementById("ce-tags").value.trim(),
    description: document.getElementById("ce-desc").value.trim()
  };

  try {
    const isEdit = Boolean(editingId);
    const url = isEdit ? `/api/events/${encodeURIComponent(editingId)}` : "/api/events";
    const res = await fetch(url, {
      method: isEdit ? "PUT" : "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(isEdit ? "Update Failed" : "Publish Failed", data.detail || "Unable to save event.", "error");
      return;
    }
    closeCreateEventModal();
    await loadEvents();
    await loadAttendanceLog();
    if (isRosterTabActive()) {
      populateRosterEventOptions();
      await loadRegistrationRoster(true);
    }
    broadcastRosterUpdate("event");
    showToast(
      isEdit ? "Event Updated" : "Event Published",
      isEdit ? `${payload.title} saved successfully.` : "Event published and broadcast alerts dispatched.",
      "success"
    );
  } catch (err) {
    showToast("Event Error", String(err), "error");
  }
}

function openDeleteEventModal(eventId) {
  if (!isFacultyRole()) return;
  const evt = (currentEvents || []).find(item => item.event_id === eventId);
  document.getElementById("de-event-id").value = eventId;
  document.getElementById("de-event-title").textContent = evt ? `${evt.title} (${evt.event_id})` : eventId;
  document.getElementById("delete-event-modal").classList.remove("hidden");
}

function closeDeleteEventModal() {
  document.getElementById("delete-event-modal").classList.add("hidden");
}

async function confirmDeleteEventAction() {
  const eventId = (document.getElementById("de-event-id")?.value || "").trim();
  if (!eventId) return;
  const btn = document.getElementById("de-confirm-btn");
  if (btn) btn.disabled = true;

  try {
    const res = await fetch(`/api/events/${encodeURIComponent(eventId)}`, {
      method: "DELETE",
      headers: getAuthHeaders()
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Delete Failed", data.detail || "Unable to delete event.", "error");
      return;
    }
    closeDeleteEventModal();
    await loadEvents();
    await loadAttendanceLog();
    if (isRosterTabActive()) {
      populateRosterEventOptions();
      await loadRegistrationRoster(true);
    }
    broadcastRosterUpdate("event");
    showToast("Event Deleted", data.message || `Removed event ${eventId}.`, "success");
  } catch (err) {
    showToast("Delete Error", String(err), "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

// =====================================================================
// ADMIN CONSOLE: CREATE, VIEW & DELETE ADMIN / FACULTY / STAFF / STUDENT ACCOUNTS
// =====================================================================
let adminAccountsCache = [];
let adminAccountsSearchTimer = null;

function debouncedLoadAdminAccounts() {
  clearTimeout(adminAccountsSearchTimer);
  adminAccountsSearchTimer = setTimeout(() => {
    loadAdminAccounts();
  }, 200);
}

async function loadAdminAccounts() {
  if (!isFacultyRole()) return;
  const tbody = document.getElementById("admin-accounts-table");
  const countEl = document.getElementById("admin-accounts-count");
  if (!tbody) return;

  const roleFilter = (document.getElementById("admin-accounts-role-filter")?.value || "all").trim().toLowerCase();
  const searchVal = (document.getElementById("admin-accounts-search")?.value || "").trim();
  const params = new URLSearchParams();
  if (roleFilter && roleFilter !== "all") params.set("role", roleFilter);
  if (searchVal) params.set("search", searchVal);
  const qs = params.toString();

  renderTableSkeleton("admin-accounts-table", 5, 3);
  try {
    const res = await fetch(`/api/admin/accounts${qs ? `?${qs}` : ""}`, { headers: getAuthHeaders() });
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-[#9A3412]">Unable to load accounts (${res.status}).</td></tr>`;
      return;
    }
    const data = await res.json();
    const accounts = data.accounts || [];
    adminAccountsCache = accounts;
    if (countEl) countEl.textContent = `${accounts.length} accounts`;

    if (!accounts.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-[#5D626E]">No matching accounts found.</td></tr>`;
      return;
    }

    const isAdminCaller = Boolean(currentUser && (currentUser.role || "").toLowerCase() === "admin");
    const callerUsn = String(currentUser?.usn || "").trim().toUpperCase();

    tbody.innerHTML = accounts.map(acc => {
      const rLower = (acc.role || "staff").toLowerCase();
      let roleCls = "bg-[#EFF6FF] text-[#1D4ED8] border border-[#1D4ED8]/30";
      if (rLower === "admin") {
        roleCls = "bg-[#FFF4EE] text-[#9A3412] border border-[#C2410C]/30";
      } else if (rLower === "student") {
        roleCls = "bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30";
      } else if (rLower === "participant") {
        roleCls = "bg-[#FEFCE8] text-[#854D0E] border border-[#B45309]/30";
      }

      const postOrYear = acc.post
        ? acc.post
        : (rLower === "student" && acc.year ? `Year ${acc.year}` : (rLower === "participant" ? "External Participant" : "Coordinator"));

      const accUsnUpper = String(acc.usn || "").trim().toUpperCase();
      let actionHtml = `<span class="text-xs text-[#5D626E]">Admin only</span>`;
      if (accUsnUpper === callerUsn) {
        actionHtml = `<span class="text-xs mono-font text-[#5D626E]">Current session</span>`;
      } else if (isAdminCaller) {
        actionHtml = `
          <button type="button" onclick="openDeleteAccountModal('${escapeHtml(acc.usn)}')" class="h-7 px-2.5 bg-[#FFF4EE] hover:bg-[#C2410C] text-[#9A3412] hover:text-[#FCFBF7] border border-[#C2410C]/35 rounded-[6px] text-xs font-medium inline-flex items-center gap-1 transition-colors" aria-label="Delete ${escapeHtml(acc.name || acc.usn)}">
            ${uiIcon("trash", "w-3 h-3 shrink-0")}
            <span>Delete</span>
          </button>
        `;
      }

      return `
        <tr class="hover:bg-[#EAE4D7]/60 transition-colors">
          <td class="py-2.5 px-2.5 mono-font text-xs text-[#16181D] whitespace-nowrap">${escapeHtml(acc.usn)}</td>
          <td class="py-2.5 px-2.5 min-w-0 max-w-[220px]">
            <div class="font-semibold text-[#16181D] truncate">${escapeHtml(acc.name)}</div>
            <div class="text-xs mono-font text-[#5D626E] truncate">${escapeHtml(acc.email)}</div>
          </td>
          <td class="py-2.5 px-2.5 whitespace-nowrap">
            <span class="px-2 py-0.5 rounded-[6px] text-xs font-medium ${roleCls}">${escapeHtml(String(acc.role || "").toUpperCase())}</span>
          </td>
          <td class="py-2.5 px-2.5">
            <div class="text-xs text-[#16181D]">${escapeHtml(postOrYear)}</div>
            <div class="text-xs text-[#5D626E]">${escapeHtml(acc.department || "CSE")}</div>
          </td>
          <td class="py-2.5 px-2.5 text-right whitespace-nowrap">${actionHtml}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="5" class="text-center py-4 text-[#9A3412]">Error loading accounts: ${escapeHtml(String(err))}</td></tr>`;
  }
}

function openDeleteAccountModal(accountId) {
  if (!currentUser || (currentUser.role || "").toLowerCase() !== "admin") {
    showToast("Administrator Required", "Only an Administrator can delete accounts.", "error");
    return;
  }
  const idClean = String(accountId || "").trim();
  if (!idClean) return;
  const acc = (adminAccountsCache || []).find(a => String(a.usn || "").toUpperCase() === idClean.toUpperCase());
  const idEl = document.getElementById("da-account-id");
  const labelEl = document.getElementById("da-account-label");
  if (idEl) idEl.value = acc ? acc.usn : idClean;
  if (labelEl) labelEl.textContent = acc ? `${acc.name} (${acc.usn})` : idClean;
  document.getElementById("delete-account-modal")?.classList.remove("hidden");
}

function closeDeleteAccountModal() {
  document.getElementById("delete-account-modal")?.classList.add("hidden");
}

async function confirmDeleteAccountAction() {
  const accountId = (document.getElementById("da-account-id")?.value || "").trim();
  if (!accountId) return;
  const btn = document.getElementById("da-confirm-btn");
  if (btn) btn.disabled = true;

  try {
    const res = await fetch(`/api/admin/accounts/${encodeURIComponent(accountId)}`, {
      method: "DELETE",
      headers: getAuthHeaders()
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Delete Account Failed", data.detail || "Unable to delete account.", "error");
      return;
    }
    closeDeleteAccountModal();
    await loadAdminAccounts();
    await loadEvents();
    await loadAttendanceLog();
    if (isRosterTabActive()) await loadRegistrationRoster(true);
    broadcastRosterUpdate("account");
    showToast("Account Deleted", data.message || `Deleted account ${accountId}.`, "success");
  } catch (err) {
    showToast("Delete Account Error", String(err), "error");
  } finally {
    if (btn) btn.disabled = false;
  }
}

function onCreateAccountRoleChange() {
  const roleVal = (document.getElementById("ca-role")?.value || "admin").toLowerCase();
  const postWrap = document.getElementById("ca-post-wrap");
  const yearWrap = document.getElementById("ca-year-wrap");
  const dobWrap = document.getElementById("ca-dob-wrap");
  const usnLabel = document.getElementById("ca-usn-label");
  const postInput = document.getElementById("ca-post");

  const isStudent = roleVal === "student";
  if (postWrap) postWrap.classList.toggle("hidden", isStudent);
  if (yearWrap) yearWrap.classList.toggle("hidden", !isStudent);
  if (dobWrap) dobWrap.classList.toggle("hidden", !isStudent);
  if (usnLabel) {
    usnLabel.textContent = roleVal === "admin"
      ? "Admin ID (Optional)"
      : (isStudent ? "College USN (Optional)" : "Staff ID (Optional)");
  }
  if (postInput && !postInput.value) {
    postInput.placeholder = roleVal === "admin" ? "e.g. System Administrator" : "e.g. Faculty Coordinator";
  }
}

function openCreateAccountModal() {
  if (!isFacultyRole()) return;
  const form = document.getElementById("admin-create-account-form");
  if (form) form.reset();

  const roleSelect = document.getElementById("ca-role");
  const isAdminCaller = currentUser && (currentUser.role || "").toLowerCase() === "admin";
  if (roleSelect) {
    const adminOpt = roleSelect.querySelector('option[value="admin"]');
    if (adminOpt) {
      adminOpt.disabled = !isAdminCaller;
      adminOpt.hidden = !isAdminCaller;
    }
    roleSelect.value = isAdminCaller ? "admin" : "faculty";
  }
  onCreateAccountRoleChange();
  document.getElementById("create-account-modal")?.classList.remove("hidden");
}

function closeCreateAccountModal() {
  document.getElementById("create-account-modal")?.classList.add("hidden");
}

async function handleAdminCreateAccount(e) {
  e.preventDefault();
  const submitBtn = document.getElementById("ca-submit-btn");
  if (submitBtn) submitBtn.disabled = true;

  const roleVal = (document.getElementById("ca-role")?.value || "admin").trim().toLowerCase();
  const payload = {
    role: roleVal,
    department: document.getElementById("ca-dept")?.value || "CSE",
    name: (document.getElementById("ca-name")?.value || "").trim(),
    usn: (document.getElementById("ca-usn")?.value || "").trim().toUpperCase() || null,
    email: (document.getElementById("ca-email")?.value || "").trim().toLowerCase(),
    password: (document.getElementById("ca-password")?.value || "").trim(),
    post: (document.getElementById("ca-post")?.value || "").trim(),
    year: roleVal === "student" ? (parseInt(document.getElementById("ca-year")?.value || "1", 10) || 1) : 0,
    dob: (document.getElementById("ca-dob")?.value || "").trim(),
    address: (document.getElementById("ca-address")?.value || "").trim()
  };

  try {
    const res = await fetch("/api/admin/accounts", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Account Creation Failed", data.detail || "Unable to create account.", "error");
      return;
    }
    closeCreateAccountModal();
    await loadAdminAccounts();
    showToast("Account Provisioned", data.message || `Created ${payload.role} account.`, "success");
  } catch (err) {
    showToast("Account Creation Error", String(err), "error");
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
}

function openBroadcastModal() {
  const evtSel = document.getElementById("bc-event");
  if (evtSel) {
    const prev = evtSel.value || "all";
    evtSel.innerHTML = `<option value="all">All Registered Events</option>` +
      (currentEvents || []).map(ev => `<option value="${escapeHtml(ev.event_id)}">${escapeHtml(ev.title)} (${escapeHtml(ev.event_id)})</option>`).join("");
    if ([...evtSel.options].some(o => o.value === prev)) {
      evtSel.value = prev;
    }
  }
  document.getElementById("broadcast-modal").classList.remove("hidden");
}
function closeBroadcastModal() {
  document.getElementById("broadcast-modal").classList.add("hidden");
}

async function handleBroadcast(e) {
  e.preventDefault();
  const payload = {
    title: document.getElementById("bc-title").value,
    message: document.getElementById("bc-msg").value,
    department: document.getElementById("bc-dept").value,
    eventId: document.getElementById("bc-event")?.value || "all"
  };

  try {
    const res = await fetch("/api/notifications/broadcast", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (!res.ok) {
      showToast("Broadcast Failed", result.detail || "Unable to send broadcast.", "error");
      return;
    }
    showToast("Broadcast Dispatched", result.message || "Broadcast email & notification sent.", "success");
    closeBroadcastModal();
    loadNotifications();
  } catch (err) {
    showToast("Broadcast Error", "Error broadcasting: " + String(err), "error");
  }
}

// =====================================================================
// =====================================================================
// =====================================================================
// STANDARD PASS BOOKING, QUEUE PACING & 5-MIN UPI PAYMENT TIMEOUT
// =====================================================================

let activeBookingEvent = null;
let activeBookingQuantity = 1;
let activeBookingPricing = null;
let activeBookingSlotId = null;
let bookingQueueTotal = 0;
let bookingQueueRemaining = 0;
let bookingQueueInterval = null;
let bookingWindowRemaining = 300;
let bookingWindowInterval = null;
let currentUPIOrderId = null;
let upiTimerInterval = null;

function formatTimerMMSS(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

function triggerTimeLimitExceededPopup(contextType = "payment", customMessage = "") {
  if (bookingQueueInterval) {
    clearInterval(bookingQueueInterval);
    bookingQueueInterval = null;
  }
  if (bookingWindowInterval) {
    clearInterval(bookingWindowInterval);
    bookingWindowInterval = null;
  }
  if (upiTimerInterval) {
    clearInterval(upiTimerInterval);
    upiTimerInterval = null;
  }
  document.getElementById("booking-modal")?.classList.add("hidden");
  document.getElementById("upi-payment-modal")?.classList.add("hidden");
  activeBookingEvent = null;
  activeBookingSlotId = null;
  currentUPIOrderId = null;

  const titleEl = document.getElementById("timeout-popup-title");
  const msgEl = document.getElementById("timeout-popup-message");
  if (titleEl) titleEl.textContent = "Time Limit Exceeded";
  if (msgEl) {
    msgEl.textContent = customMessage || (
      contextType === "payment"
        ? "Time Limit Exceeded: You did not complete your UPI payment within 5 minutes. Please start a new booking if seats remain."
        : "Time Limit Exceeded: Your 5-minute registration time window has expired. Please reopen the event to book again."
    );
  }
  document.getElementById("timeout-popup-modal")?.classList.remove("hidden");
  loadEvents();
}

function closeTimeoutPopupModal() {
  document.getElementById("timeout-popup-modal")?.classList.add("hidden");
}

function updateBookingSubmitButtonState() {
  const submitBtn = document.getElementById("booking-submit-btn");
  const submitBtnText = document.getElementById("booking-btn-text");
  if (!submitBtn || !submitBtnText) return;

  if (bookingQueueRemaining > 0) {
    submitBtn.disabled = true;
    submitBtn.classList.add("opacity-60", "cursor-not-allowed");
    submitBtnText.textContent = `Please wait ${bookingQueueRemaining}s (Queue Pacing)...`;
    return;
  }

  submitBtn.disabled = false;
  submitBtn.classList.remove("opacity-60", "cursor-not-allowed");
  if (activeBookingPricing && (activeBookingPricing.is_free || activeBookingPricing.total_amount === 0)) {
    submitBtnText.textContent = "Confirm Free Event Pass";
  } else if (activeBookingPricing) {
    submitBtnText.textContent = `Proceed to UPI Payment (₹${activeBookingPricing.total_amount.toFixed(2)})`;
  } else {
    submitBtnText.textContent = "Proceed to UPI Payment";
  }
}

function startBookingQueueAndWindowTimers(queueSeconds, windowSeconds) {
  if (bookingQueueInterval) clearInterval(bookingQueueInterval);
  if (bookingWindowInterval) clearInterval(bookingWindowInterval);

  bookingQueueTotal = Math.max(0, Number(queueSeconds) || 0);
  bookingQueueRemaining = bookingQueueTotal;
  bookingWindowRemaining = Math.max(1, Number(windowSeconds) || 300);

  const timerEl = document.getElementById("booking-timer");
  const timerBadge = document.getElementById("booking-timer-badge");
  if (timerEl) timerEl.textContent = formatTimerMMSS(bookingWindowRemaining);
  if (timerBadge) {
    timerBadge.className = "text-xs mono-font text-[#854D0E] bg-[#FEFCE8] border border-[#B45309]/30 px-2 py-0.5 rounded-[6px] shrink-0 tabular-nums";
  }

  const queueBanner = document.getElementById("booking-queue-banner");
  const queueTitle = document.getElementById("booking-queue-title");
  const queueCountdown = document.getElementById("booking-queue-countdown");
  const queueDesc = document.getElementById("booking-queue-desc");
  const queueProgress = document.getElementById("booking-queue-progress");

  if (bookingQueueTotal > 0 && queueBanner) {
    queueBanner.classList.remove("hidden");
    if (queueTitle) {
      queueTitle.textContent = "Anti-Surge Registration Queue";
      queueTitle.className = "font-medium text-[#1D4ED8]";
    }
    if (queueCountdown) queueCountdown.textContent = `Wait ${bookingQueueRemaining}s`;
    if (queueDesc) queueDesc.textContent = "Adding a brief registration delay for students & participants to keep the portal responsive without crashing.";
    if (queueProgress) queueProgress.style.width = "0%";

    bookingQueueInterval = setInterval(() => {
      bookingQueueRemaining = Math.max(0, bookingQueueRemaining - 1);
      const elapsed = bookingQueueTotal - bookingQueueRemaining;
      const pct = Math.min(100, Math.round((elapsed / bookingQueueTotal) * 100));
      if (queueProgress) queueProgress.style.width = `${pct}%`;

      if (bookingQueueRemaining <= 0) {
        clearInterval(bookingQueueInterval);
        bookingQueueInterval = null;
        if (queueTitle) {
          queueTitle.textContent = "Registration Slot Secured";
          queueTitle.className = "font-medium text-[#15803D]";
        }
        if (queueCountdown) queueCountdown.textContent = "Ready";
        if (queueDesc) queueDesc.textContent = "Complete your reservation before the 5:00 window timer expires.";
      } else if (queueCountdown) {
        queueCountdown.textContent = `Wait ${bookingQueueRemaining}s`;
      }
      updateBookingSubmitButtonState();
    }, 1000);
  } else if (queueBanner) {
    queueBanner.classList.add("hidden");
  }

  bookingWindowInterval = setInterval(() => {
    bookingWindowRemaining--;
    if (timerEl) timerEl.textContent = formatTimerMMSS(bookingWindowRemaining);
    if (bookingWindowRemaining <= 60 && timerBadge) {
      timerBadge.className = "text-xs mono-font text-[#9A3412] bg-[#FFF4EE] border border-[#C2410C]/40 px-2 py-0.5 rounded-[6px] shrink-0 tabular-nums";
    }
    if (bookingWindowRemaining <= 0) {
      triggerTimeLimitExceededPopup(
        "registration",
        "Time Limit Exceeded: Your 5-minute registration window has expired. Please reopen the event to book again."
      );
    }
  }, 1000);

  updateBookingSubmitButtonState();
}

async function openBookingModal(eventId) {
  if (!currentUser || currentUser.usn === "GUEST") {
    openAuthModal("student", "login");
    showAuthAlert("Please sign in or create an account to reserve event passes.", "info");
    return;
  }

  const cachedEvt = (currentEvents || []).find(item => item.event_id === eventId);
  if (cachedEvt && (cachedEvt.status || "").toLowerCase() === "completed") {
    showToast("Registration Closed", "Completed events are no longer accepting registrations.", "error");
    return;
  }
  if (cachedEvt && getEventSlotMetrics(cachedEvt).isFull) {
    showToast("Event Full", "Event registration is full (0 slots remaining).", "error");
    return;
  }
  if (cachedEvt && getEventSlotMetrics(cachedEvt).userTicketCount >= getEventSlotMetrics(cachedEvt).maxTickets) {
    showToast("Ticket Limit Reached", `You already hold the maximum ${getEventSlotMetrics(cachedEvt).maxTickets} ticket(s) for this event.`, "error");
    return;
  }

  try {
    const [evRes, slotRes] = await Promise.all([
      fetch(`/api/events/${eventId}`, { headers: getAuthHeaders() }),
      fetch(`/api/events/${eventId}/registration-slot`, {
        method: "POST",
        headers: getAuthHeaders()
      })
    ]);
    if (!evRes.ok) {
      showToast("Booking Error", "Failed to load event details.", "error");
      return;
    }
    const ev = await evRes.json();
    const slotData = await slotRes.json();
    if (!slotRes.ok) {
      showToast("Registration Unavailable", slotData.detail || "Unable to open registration slot.", "error");
      loadEvents();
      return;
    }

    const slotStats = getEventSlotMetrics(ev);
    if (slotStats.userTicketCount >= slotStats.maxTickets) {
      showToast("Ticket Limit Reached", `Maximum ${slotStats.maxTickets} ticket(s) per person allowed for this event.`, "error");
      return;
    }
    if (slotStats.maxAllowed < slotStats.minAllowed) {
      showToast("Insufficient Slots", `Only ${slotStats.avail} slot(s) remain, which is below the minimum ${slotStats.minAllowed} ticket(s) required per person.`, "error");
      return;
    }

    activeBookingMinQuantity = Math.max(1, slotStats.minAllowed);
    activeBookingMaxQuantity = Math.max(activeBookingMinQuantity, slotStats.maxAllowed);
    activeBookingQuantity = activeBookingMinQuantity;

    const hintEl = document.getElementById("booking-group-hint");
    if (hintEl) {
      const rangeText = activeBookingMinQuantity === activeBookingMaxQuantity
        ? `${activeBookingMinQuantity} pass${activeBookingMinQuantity === 1 ? "" : "es"}`
        : `${activeBookingMinQuantity} to ${activeBookingMaxQuantity} passes`;
      hintEl.textContent = `Reserve ${rangeText} (Limit: ${slotStats.minTickets}–${slotStats.maxTickets}/person · ${slotStats.avail} slots left)`;
    }

    activeBookingEvent = ev;
    activeBookingSlotId = slotData.slot_id || null;

    document.getElementById("booking-modal-title").textContent = ev.title;
    document.getElementById("booking-modal-category").textContent = ev.category;
    document.getElementById("booking-modal-datetime").textContent = `${ev.date} • ${ev.time} • Venue: ${ev.venue}`;
    document.getElementById("booking-quantity-display").textContent = String(activeBookingQuantity);

    const collegeInput = document.getElementById("booking-college-input");
    if (collegeInput) {
      const rLower = String(currentUser?.role || "").toLowerCase();
      const defaultCol = String(currentUser?.college || "").trim()
        || ((rLower === "student" || rLower === "faculty" || rLower === "admin" || rLower === "staff") ? "KLS VDIT, Haliyal" : "");
      collegeInput.value = defaultCol;
    }

    configureBookingIdUploadForRole();
    startBookingQueueAndWindowTimers(slotData.queue_delay_seconds || 0, slotData.window_seconds || 300);
    await recalculatePrice();
    document.getElementById("booking-modal").classList.remove("hidden");
  } catch (err) {
    showToast("Booking Error", "Error preparing booking: " + String(err), "error");
  }
}

function closeBookingModal() {
  if (bookingQueueInterval) {
    clearInterval(bookingQueueInterval);
    bookingQueueInterval = null;
  }
  if (bookingWindowInterval) {
    clearInterval(bookingWindowInterval);
    bookingWindowInterval = null;
  }
  document.getElementById("booking-modal").classList.add("hidden");
  activeBookingEvent = null;
  activeBookingSlotId = null;
  activeBookingMinQuantity = 1;
  activeBookingMaxQuantity = 20;
  activeBookingIdDocId = null;
  activeBookingIdDocType = null;
  activeBookingMemberDocs = [];
  bookingIdUploadInFlight = false;
}

function changeBookingQuantity(delta) {
  const minQty = Math.max(1, activeBookingMinQuantity || 1);
  const maxQty = Math.max(minQty, activeBookingMaxQuantity || 20);
  activeBookingQuantity = Math.max(minQty, Math.min(maxQty, activeBookingQuantity + delta));
  document.getElementById("booking-quantity-display").textContent = activeBookingQuantity;
  syncBookingIdUploadVisibility();
  recalculatePrice();
}

async function recalculatePrice() {
  if (!activeBookingEvent) return;

  try {
    const res = await fetch("/api/pricing/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        eventId: activeBookingEvent.event_id,
        quantity: activeBookingQuantity,
        ticketType: "Standard",
        bookingDate: new Date().toISOString()
      })
    });
    const pricing = await res.json();
    if (!res.ok) {
      console.error("Pricing calculation failed:", pricing);
      return;
    }
    activeBookingPricing = pricing;

    document.getElementById("calc-unit-price").textContent = `₹${pricing.unit_price.toFixed(2)}`;
    document.getElementById("calc-qty-multiplier").textContent = `${pricing.quantity} ticket${pricing.quantity > 1 ? 's' : ''}`;
    document.getElementById("calc-subtotal").textContent = `₹${pricing.subtotal.toFixed(2)}`;
    document.getElementById("calc-total-amount").textContent = `₹${pricing.total_amount.toFixed(2)}`;
    document.getElementById("calc-breakdown-note").textContent = pricing.breakdown_summary;
    const indicatorEl = document.getElementById("calc-pricing-indicator");
    if (indicatorEl) {
      indicatorEl.textContent = (pricing.is_free || pricing.total_amount === 0) ? "Free Admission" : "Standard Fee";
    }

    updateBookingSubmitButtonState();
  } catch (err) {
    console.error("Error calculating price:", err);
  }
}

async function proceedToUPIPayment() {
  if (!activeBookingEvent || !activeBookingPricing || bookingQueueRemaining > 0) return;

  const userRole = String(currentUser?.role || "").toLowerCase();
  const extraCount = Math.max(0, (Number(activeBookingQuantity) || 1) - 1);
  const activeMembersSlice = (activeBookingMemberDocs || []).slice(0, extraCount);

  if (bookingIdUploadInFlight || activeMembersSlice.some(m => m && m.inFlight)) {
    showToast("Upload In Progress", "Please wait a moment while ID card images finish uploading.", "info");
    return;
  }

  if (userRole === "student" || userRole === "participant") {
    if (!activeBookingIdDocId) {
      const msg = userRole === "student"
        ? "Please upload your College ID Card image before completing registration."
        : "Please choose an ID type (Aadhaar, PAN, Government ID, or College ID) and upload your ID image before completing registration.";
      showToast("ID Image Required", msg, "error");
      return;
    }
  }

  if (extraCount > 0) {
    for (let i = 0; i < extraCount; i++) {
      if (!activeMembersSlice[i] || !activeMembersSlice[i].docId) {
        showToast(
          "Group ID Proofs Required",
          `Please upload the ID proof image (College ID, Aadhaar, PAN, or Government ID) for Person #${i + 2} before completing registration.`,
          "error"
        );
        return;
      }
    }
  }

  const memberDocIds = extraCount > 0 ? activeMembersSlice.map(m => m.docId) : [];

  const submitBtn = document.getElementById("booking-submit-btn");
  const spinner = document.getElementById("booking-btn-spinner");
  if (submitBtn) submitBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    // If free event, fulfill immediately via registration
    const collegeVal = (document.getElementById("booking-college-input")?.value || "").trim();
    if (activeBookingPricing.total_amount === 0) {
      const regRes = await fetch(`/api/events/${activeBookingEvent.event_id}/register`, {
        method: "POST",
        headers: getAuthHeaders(),
        body: JSON.stringify({
          slotId: activeBookingSlotId,
          quantity: activeBookingQuantity,
          idDocumentId: activeBookingIdDocId,
          idDocType: activeBookingIdDocType,
          memberDocIds: memberDocIds.length ? memberDocIds : undefined,
          college: collegeVal || undefined
        })
      });
      const regData = await regRes.json();
      if (regRes.status === 408 || String(regData.detail || "").toLowerCase().includes("time limit exceeded")) {
        triggerTimeLimitExceededPopup("registration", regData.detail);
        return;
      }
      if (regRes.status === 429) {
        showToast("Queue Pacing Active", regData.detail || "Please wait briefly before retrying.", "error");
        return;
      }
      if (!regRes.ok) {
        showToast("Registration Failed", regData.detail || "Unable to complete registration.", "error");
        loadEvents();
        return;
      }
      const bookedEid = activeBookingEvent.event_id;
      const confMail = regData.confirmation_email?.sent_to;
      closeBookingModal();
      showToast(
        "Registration Confirmed",
        confMail ? `Pass issued and confirmation email sent to ${confMail}.` : (regData.message || "Pass issued successfully."),
        "success"
      );
      await loadEvents();
      await loadNotifications();
      if (isRosterTabActive()) await loadRegistrationRoster(true);
      broadcastRosterUpdate("registration", bookedEid);
      viewMyTicket(regData.reg_id);
      return;
    }

    // Call UPI create order handshake API
    const orderRes = await fetch("/api/payments/upi/create-order", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        eventId: activeBookingEvent.event_id,
        quantity: activeBookingQuantity,
        ticketType: "Standard",
        bookingDate: new Date().toISOString(),
        slotId: activeBookingSlotId,
        idDocumentId: activeBookingIdDocId,
        idDocType: activeBookingIdDocType,
        memberDocIds: memberDocIds.length ? memberDocIds : undefined,
        college: collegeVal || undefined
      })
    });
    const orderData = await orderRes.json();
    if (orderRes.status === 408 || String(orderData.detail || "").toLowerCase().includes("time limit exceeded")) {
      triggerTimeLimitExceededPopup("registration", orderData.detail);
      return;
    }
    if (orderRes.status === 429) {
      showToast("Queue Pacing Active", orderData.detail || "Please wait briefly before retrying.", "error");
      return;
    }
    if (!orderRes.ok) {
      showToast("Booking Failed", orderData.detail || "UPI Order generation failed", "error");
      loadEvents();
      return;
    }

    const upiEvtId = activeBookingEvent.event_id;
    // Close booking modal and open 5-minute locked UPI Payment modal
    closeBookingModal();
    openUPIModal(orderData, upiEvtId);
  } catch (err) {
    showToast("Payment Error", "Payment handshake initiation failed: " + String(err), "error");
  } finally {
    if (spinner) spinner.classList.add("hidden");
    updateBookingSubmitButtonState();
  }
}

function openUPIModal(orderData, eventId = null) {
  currentUPIOrderId = orderData.order_id;
  currentUPIEventId = eventId || orderData.event_id || null;
  document.getElementById("upi-qr-image").src = orderData.qr_data_uri;
  document.getElementById("upi-locked-amount").textContent = `₹${orderData.total_amount.toFixed(2)}`;
  document.getElementById("upi-payee-vpa").textContent = orderData.merchant_vpa || orderData.payee_vpa || "klsvdit.events@upi";
  document.getElementById("upi-order-id-display").textContent = orderData.order_id;
  document.getElementById("upi-app-link").href = orderData.upi_intent_uri;

  // Strict 5-minute payment countdown timer (300 seconds)
  let remainingSeconds = Math.max(1, Number(orderData.timeout_seconds || 300));
  const timerDisplay = document.getElementById("upi-timer");
  if (upiTimerInterval) clearInterval(upiTimerInterval);
  if (timerDisplay) {
    timerDisplay.textContent = formatTimerMMSS(remainingSeconds);
    timerDisplay.className = "text-xs mono-font font-semibold text-[#854D0E] tabular-nums";
  }

  upiTimerInterval = setInterval(() => {
    remainingSeconds--;
    if (remainingSeconds <= 60 && timerDisplay) {
      timerDisplay.className = "text-xs mono-font font-semibold text-[#C2410C] tabular-nums";
    }
    if (remainingSeconds <= 0) {
      if (timerDisplay) timerDisplay.textContent = "EXPIRED";
      triggerTimeLimitExceededPopup(
        "payment",
        "Time Limit Exceeded: The 5-minute payment window has expired. Please start a new booking if seats remain."
      );
      return;
    }
    if (timerDisplay) timerDisplay.textContent = formatTimerMMSS(remainingSeconds);
  }, 1000);

  document.getElementById("upi-payment-modal").classList.remove("hidden");
}

function closeUPIModal() {
  if (upiTimerInterval) {
    clearInterval(upiTimerInterval);
    upiTimerInterval = null;
  }
  document.getElementById("upi-payment-modal").classList.add("hidden");
  currentUPIOrderId = null;
  currentUPIEventId = null;
}

async function confirmSimulatedUPIPayment() {
  if (!currentUPIOrderId) return;
  const confirmBtn = document.getElementById("upi-confirm-btn");
  const spinner = document.getElementById("upi-verify-spinner");
  if (confirmBtn) confirmBtn.disabled = true;
  if (spinner) spinner.classList.remove("hidden");

  try {
    const res = await fetch("/api/payments/upi/verify", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        orderId: currentUPIOrderId,
        simulateSuccess: true
      })
    });
    const result = await res.json();
    const detailLower = String(result.detail || "").toLowerCase();
    if (res.status === 408 || detailLower.includes("time limit exceeded") || detailLower.includes("expired")) {
      triggerTimeLimitExceededPopup("payment", result.detail);
      return;
    }
    if (!res.ok) {
      showToast("Payment Failed", result.detail || "Payment verification failed", "error");
      loadEvents();
      return;
    }

    const confMail = result.confirmation_email?.sent_to;
    closeUPIModal();
    showToast(
      "Payment Confirmed",
      confMail
        ? `UPI Payment Confirmed. Pass provisioned and confirmation email sent to ${confMail}.`
        : "UPI Payment Handshake Confirmed. Pass provisioned.",
      "success"
    );
    await loadEvents();
    await loadNotifications();
    if (isRosterTabActive()) await loadRegistrationRoster(true);
    broadcastRosterUpdate("registration");

    if (result.registrations && result.registrations.length > 0) {
      viewMyTicket(result.registrations[0].reg_id);
    }
  } catch (err) {
    showToast("Payment Error", "Error verifying payment: " + String(err), "error");
  } finally {
    if (confirmBtn) confirmBtn.disabled = false;
    if (spinner) spinner.classList.add("hidden");
  }
}

// Keep live calendar clock and auto-calculated event lifecycle synced every 30s
setInterval(() => {
  if (!currentUser || currentUser.usn === "GUEST") return;
  updateExploreRealtimeHeader(currentEvents);
  if (currentEvents && currentEvents.length > 0) {
    const searchInput = document.getElementById("event-search");
    const q = searchInput ? searchInput.value.trim() : "";
    currentEvents = sortEventsByPriority(currentEvents);
    if (q) {
      searchEvents(q);
    } else {
      renderEvents(currentEvents);
    }
    if (isFacultyRole()) renderAdminEventsTable();
  }
}, 30000);

// =====================================================================
// AVAILABLE SLOTS, TICKET LIMITS & ID UPLOAD HELPERS
// =====================================================================
function getEventSlotMetrics(e) {
  const cap = Math.max(0, Number(e?.venue_capacity) || 0);
  const reg = Math.max(0, Number(e?.registered_count) || 0);
  const avail = typeof e?.available_slots === "number"
    ? Math.max(0, e.available_slots)
    : Math.max(0, cap - reg);
  const isFull = Boolean(e?.is_full) || avail <= 0;
  const minTickets = Math.max(1, Number(e?.min_tickets_per_user) || 1);
  const maxTickets = Math.max(minTickets, Number(e?.max_tickets_per_user) || 20);
  const userTicketCount = Math.max(0, Number(e?.user_ticket_count) || 0);
  const remainingUserQuota = Math.max(0, maxTickets - userTicketCount);
  const minAllowed = userTicketCount === 0 ? minTickets : Math.max(1, minTickets - userTicketCount);
  const maxAllowed = Math.min(avail, remainingUserQuota);
  return {
    cap,
    reg,
    avail,
    isFull,
    minTickets,
    maxTickets,
    userTicketCount,
    remainingUserQuota,
    minAllowed,
    maxAllowed
  };
}

function renderEventVenueSlotLabel(e) {
  const { cap, avail, isFull, minTickets, maxTickets } = getEventSlotMetrics(e);
  const isComp = String(e?.status || "").toLowerCase() === "completed";
  const slotColor = isComp ? "text-[#5D626E]" : (isFull ? "text-[#9A3412]" : "text-[#15803D]");
  return `${escapeHtml(e.venue)} (Cap: ${cap} &middot; <strong class="${slotColor} mono-font">${avail}</strong> slots left &middot; ${minTickets}–${maxTickets} tix/user)`;
}

function renderEventActionButton(e, isRegistered, isCompleted) {
  const { isFull, maxTickets, userTicketCount, maxAllowed, minAllowed } = getEventSlotMetrics(e);
  if (isRegistered) {
    const canBookMore = !isCompleted && !isFull && userTicketCount < maxTickets && maxAllowed >= minAllowed;
    return `
      <div class="flex items-center gap-1.5">
        <button type="button" onclick="viewMyTicket('${escapeHtml(e.user_registration.reg_id)}')" class="h-9 px-3.5 bg-[#15803D] hover:bg-[#166534] text-[#FCFBF7] font-medium text-xs rounded-[8px] transition-colors flex items-center space-x-1.5">
          ${uiIcon("qrCode", "w-3.5 h-3.5 shrink-0")}
          <span>View QR Pass</span>
        </button>
        ${canBookMore ? `
          <button type="button" onclick="openBookingModal('${escapeHtml(e.event_id)}')" class="h-9 px-2.5 bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#16181D] border border-[rgba(22,24,29,0.14)] font-medium text-xs rounded-[8px] transition-colors flex items-center" title="Register additional passes (${userTicketCount}/${maxTickets})">
            <span>+${Math.max(1, maxTickets - userTicketCount)} More</span>
          </button>
        ` : ''}
      </div>
    `;
  }
  if (isCompleted) {
    return `
      <button type="button" disabled class="h-9 px-3.5 bg-[#EAE4D7] text-[#5D626E] border border-[rgba(22,24,29,0.12)] font-medium text-xs rounded-[8px] cursor-not-allowed flex items-center space-x-1.5" aria-label="Registration closed for completed event ${escapeHtml(e.title)}">
        ${uiIcon("calendarX", "w-3.5 h-3.5 shrink-0")}
        <span>Completed · Closed</span>
      </button>
    `;
  }
  if (isFull) {
    return `
      <button type="button" disabled class="h-9 px-3.5 bg-[#FFF4EE] text-[#9A3412] border border-[#C2410C]/30 font-medium text-xs rounded-[8px] cursor-not-allowed flex items-center space-x-1.5" aria-label="Registration full for ${escapeHtml(e.title)}">
        ${uiIcon("xCircle", "w-3.5 h-3.5 shrink-0")}
        <span>Event Full</span>
      </button>
    `;
  }
  return `
    <button type="button" onclick="openBookingModal('${escapeHtml(e.event_id)}')" class="h-9 px-3.5 bg-[#16181D] hover:bg-[#262932] text-[#FCFBF7] font-medium text-xs rounded-[8px] transition-colors flex items-center space-x-1.5">
      ${uiIcon("ticket", "w-3.5 h-3.5 shrink-0")}
      <span>Book Pass / RSVP</span>
    </button>
  `;
}

function configureBookingIdUploadForRole() {
  const section = document.getElementById("booking-id-upload-section");
  const primaryWrap = document.getElementById("booking-id-primary-wrap");
  const adminNote = document.getElementById("booking-id-admin-primary-note");
  const studentLocked = document.getElementById("booking-id-student-locked");
  const participantSelectWrap = document.getElementById("booking-id-participant-select-wrap");
  const participantSelect = document.getElementById("booking-id-doc-type");
  const roleBadge = document.getElementById("booking-id-role-badge");
  const fileInput = document.getElementById("booking-id-file-input");
  const uploadBtn = document.getElementById("booking-id-upload-btn");
  const previewWrap = document.getElementById("booking-id-preview-wrap");
  const previewImg = document.getElementById("booking-id-preview-img");

  activeBookingIdDocId = null;
  activeBookingIdDocType = null;
  activeBookingMemberDocs = [];
  bookingIdUploadInFlight = false;
  if (fileInput) fileInput.value = "";
  if (previewImg) previewImg.src = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
  if (previewWrap) previewWrap.classList.add("hidden");
  if (uploadBtn) uploadBtn.classList.remove("hidden");

  if (!section) return;
  const role = String(currentUser?.role || "").toLowerCase();
  if (role === "student") {
    if (primaryWrap) primaryWrap.classList.remove("hidden");
    if (adminNote) adminNote.classList.add("hidden");
    if (studentLocked) studentLocked.classList.remove("hidden");
    if (participantSelectWrap) participantSelectWrap.classList.add("hidden");
    if (roleBadge) roleBadge.textContent = "Required · College ID Card";
    activeBookingIdDocType = "college_id";
  } else if (role === "participant") {
    if (primaryWrap) primaryWrap.classList.remove("hidden");
    if (adminNote) adminNote.classList.add("hidden");
    if (studentLocked) studentLocked.classList.add("hidden");
    if (participantSelectWrap) participantSelectWrap.classList.remove("hidden");
    if (participantSelect) participantSelect.value = "aadhaar";
    if (roleBadge) roleBadge.textContent = "Required · Aadhaar / PAN / Govt / College ID";
    activeBookingIdDocType = participantSelect ? participantSelect.value : "aadhaar";
  } else {
    if (primaryWrap) primaryWrap.classList.add("hidden");
    if (adminNote) adminNote.classList.remove("hidden");
    if (roleBadge) roleBadge.textContent = "Required for 2+ Attendees";
  }
  syncBookingIdUploadVisibility();
}

function syncBookingIdUploadVisibility() {
  const section = document.getElementById("booking-id-upload-section");
  const otherWrap = document.getElementById("booking-other-members-id-wrap");
  if (!section) return;

  const role = String(currentUser?.role || "").toLowerCase();
  const extraCount = Math.max(0, (Number(activeBookingQuantity) || 1) - 1);
  const showSection = (role === "student" || role === "participant" || extraCount > 0);
  section.classList.toggle("hidden", !showSection);

  if (otherWrap) {
    otherWrap.classList.toggle("hidden", extraCount === 0);
  }
  renderBookingMemberIdInputs();
}

function renderBookingMemberIdInputs() {
  const listEl = document.getElementById("booking-other-members-id-list");
  if (!listEl) return;
  const extraCount = Math.max(0, (Number(activeBookingQuantity) || 1) - 1);
  if (extraCount === 0) {
    listEl.innerHTML = "";
    return;
  }

  for (let i = 0; i < extraCount; i++) {
    if (!activeBookingMemberDocs[i]) {
      activeBookingMemberDocs[i] = {
        docType: "aadhaar",
        docId: null,
        docLabel: "",
        filename: "",
        previewUrl: "",
        inFlight: false,
      };
    }
  }

  const cardsHtml = [];
  for (let i = 0; i < extraCount; i++) {
    const slot = activeBookingMemberDocs[i];
    const personNum = i + 2;
    const isReady = Boolean(slot.docId);
    cardsHtml.push(`
      <div class="p-3 rounded-[10px] bg-[#EAE4D7]/55 border border-[rgba(22,24,29,0.12)] space-y-2" data-member-id-slot="${personNum}">
        <div class="flex items-center justify-between gap-2">
          <span class="text-xs font-medium text-[#16181D]">Person #${personNum} ID Proof</span>
          <span class="text-xs mono-font ${isReady ? 'text-[#15803D]' : 'text-[#854D0E]'}">${slot.inFlight ? 'Uploading...' : (isReady ? escapeHtml(slot.docLabel || 'Verified') : 'Required')}</span>
        </div>
        <select id="booking-member-doc-type-${i}" onchange="onMemberIdDocTypeChange(${i})" class="w-full h-8 text-xs px-2.5 bg-[#FCFBF7] border border-[rgba(22,24,29,0.14)] text-[#16181D] rounded-[6px] focus:outline-none">
          <option value="aadhaar" ${slot.docType === 'aadhaar' ? 'selected' : ''}>Aadhaar Card</option>
          <option value="pan" ${slot.docType === 'pan' ? 'selected' : ''}>PAN Card</option>
          <option value="govt_id" ${slot.docType === 'govt_id' ? 'selected' : ''}>Government ID (Passport / Voter ID / DL)</option>
          <option value="college_id" ${slot.docType === 'college_id' ? 'selected' : ''}>College ID Card</option>
        </select>
        <input type="file" id="booking-member-file-input-${i}" accept="image/png,image/jpeg,image/webp" onchange="handleMemberIdFileChange(${i}, event)" class="hidden">
        ${isReady || slot.inFlight ? `
          <div class="p-2 rounded-[8px] bg-[#F0FDF4] border border-[#15803D]/30 flex items-center justify-between gap-2">
            <div class="flex items-center gap-2 min-w-0">
              ${slot.previewUrl ? `<img src="${slot.previewUrl}" alt="Person #${personNum} ID Preview" class="w-10 h-10 rounded-[5px] object-cover border border-[rgba(22,24,29,0.14)] shrink-0">` : ""}
              <div class="min-w-0">
                <p class="text-xs text-[#16181D] truncate">${escapeHtml(slot.filename || 'id_card.png')}</p>
                <p class="text-xs mono-font text-[#15803D]">${slot.inFlight ? 'Uploading...' : escapeHtml(slot.docId || '')}</p>
              </div>
            </div>
            <button type="button" onclick="triggerMemberIdFilePicker(${i})" class="text-xs text-[#1D4ED8] hover:underline shrink-0">Change</button>
          </div>
        ` : `
          <button type="button" id="booking-member-upload-btn-${i}" onclick="triggerMemberIdFilePicker(${i})" class="w-full py-2 px-3 rounded-[8px] border border-dashed border-[rgba(22,24,29,0.28)] bg-[#FCFBF7] hover:bg-[#EAE4D7] text-xs text-[#484D58] transition-colors">
            Upload Person #${personNum} ID Image
          </button>
        `}
      </div>
    `);
  }
  listEl.innerHTML = cardsHtml.join("");
}

function triggerMemberIdFilePicker(idx) {
  document.getElementById(`booking-member-file-input-${idx}`)?.click();
}

function onMemberIdDocTypeChange(idx) {
  const sel = document.getElementById(`booking-member-doc-type-${idx}`);
  if (!activeBookingMemberDocs[idx]) return;
  activeBookingMemberDocs[idx].docType = sel ? sel.value : "aadhaar";
  const fileInput = document.getElementById(`booking-member-file-input-${idx}`);
  if (fileInput && fileInput.files && fileInput.files[0]) {
    uploadMemberIdDocument(idx, fileInput.files[0]);
  }
}

function handleMemberIdFileChange(idx, evt) {
  const file = evt?.target?.files?.[0];
  if (!file) return;
  uploadMemberIdDocument(idx, file);
}

async function uploadMemberIdDocument(idx, file) {
  if (!["image/png", "image/jpeg", "image/jpg", "image/webp"].includes((file.type || "").toLowerCase())) {
    showToast("Invalid Image Type", "Please upload a valid PNG, JPG, or WEBP ID image.", "error");
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    showToast("File Too Large", "Uploaded ID image must be 5 MB or smaller.", "error");
    return;
  }

  const slot = activeBookingMemberDocs[idx] || { docType: "aadhaar" };
  const docType = document.getElementById(`booking-member-doc-type-${idx}`)?.value || slot.docType || "aadhaar";
  slot.docType = docType;
  slot.filename = file.name;
  slot.docId = null;
  slot.inFlight = true;
  activeBookingMemberDocs[idx] = slot;

  const reader = new FileReader();
  reader.onload = (e) => {
    if (e.target?.result) {
      slot.previewUrl = String(e.target.result);
      renderBookingMemberIdInputs();
    }
  };
  reader.readAsDataURL(file);
  renderBookingMemberIdInputs();

  try {
    const formData = new FormData();
    formData.append("doc_type", docType);
    formData.append("member_index", String(idx + 2));
    formData.append("isOtherMember", "true");
    formData.append("file", file);

    const token = localStorage.getItem("token");
    const res = await fetch("/api/registrations/upload-id", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData
    });
    const data = await res.json();
    if (!res.ok) {
      slot.inFlight = false;
      slot.docId = null;
      renderBookingMemberIdInputs();
      showToast("ID Upload Failed", data.detail || "Could not validate member ID image.", "error");
      return;
    }

    slot.docId = data.doc_id;
    slot.docType = data.doc_type;
    slot.docLabel = data.doc_label || docType;
    slot.inFlight = false;
    renderBookingMemberIdInputs();
    showToast("Member ID Uploaded", `Person #${idx + 2} (${slot.docLabel}) verified.`, "success");
  } catch (err) {
    slot.inFlight = false;
    slot.docId = null;
    renderBookingMemberIdInputs();
    showToast("Upload Error", "Failed to upload member ID image: " + String(err), "error");
  }
}

function triggerBookingIdFilePicker() {
  const fileInput = document.getElementById("booking-id-file-input");
  if (fileInput) fileInput.click();
}

function onBookingIdDocTypeChange() {
  const select = document.getElementById("booking-id-doc-type");
  activeBookingIdDocType = select ? select.value : "aadhaar";
  const fileInput = document.getElementById("booking-id-file-input");
  if (fileInput && fileInput.files && fileInput.files[0]) {
    uploadSelectedIdDocument(fileInput.files[0]);
  }
}

function handleBookingIdFileChange(evt) {
  const file = evt?.target?.files?.[0];
  if (!file) return;
  uploadSelectedIdDocument(file);
}

async function uploadSelectedIdDocument(file) {
  const role = String(currentUser?.role || "").toLowerCase();
  const docType = role === "student"
    ? "college_id"
    : (document.getElementById("booking-id-doc-type")?.value || "aadhaar");

  if (!["image/png", "image/jpeg", "image/jpg", "image/webp"].includes((file.type || "").toLowerCase())) {
    showToast("Invalid Image Type", "Please upload a valid PNG, JPG, or WEBP ID image.", "error");
    return;
  }
  if (file.size > 5 * 1024 * 1024) {
    showToast("File Too Large", "Uploaded ID image must be 5 MB or smaller.", "error");
    return;
  }

  const previewWrap = document.getElementById("booking-id-preview-wrap");
  const previewImg = document.getElementById("booking-id-preview-img");
  const filenameEl = document.getElementById("booking-id-filename");
  const statusEl = document.getElementById("booking-id-status");
  const uploadBtn = document.getElementById("booking-id-upload-btn");

  const reader = new FileReader();
  reader.onload = (e) => {
    if (previewImg && e.target?.result) previewImg.src = String(e.target.result);
  };
  reader.readAsDataURL(file);

  if (filenameEl) filenameEl.textContent = file.name;
  if (statusEl) {
    statusEl.textContent = "Uploading ID document...";
    statusEl.className = "text-xs text-[#854D0E] mono-font";
  }
  if (previewWrap) previewWrap.classList.remove("hidden");
  if (uploadBtn) uploadBtn.classList.add("hidden");

  bookingIdUploadInFlight = true;
  activeBookingIdDocId = null;

  try {
    const formData = new FormData();
    formData.append("doc_type", docType);
    formData.append("file", file);

    const token = localStorage.getItem("token");
    const res = await fetch("/api/registrations/upload-id", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData
    });
    const data = await res.json();
    if (!res.ok) {
      if (previewWrap) previewWrap.classList.add("hidden");
      if (uploadBtn) uploadBtn.classList.remove("hidden");
      showToast("ID Upload Failed", data.detail || "Could not validate uploaded ID image.", "error");
      return;
    }

    activeBookingIdDocId = data.doc_id;
    activeBookingIdDocType = data.doc_type;
    if (statusEl) {
      statusEl.textContent = `${data.doc_label || docType} uploaded (${data.doc_id})`;
      statusEl.className = "text-xs text-[#15803D] mono-font";
    }
    showToast("ID Uploaded", `${data.doc_label || docType} verified and attached.`, "success");
  } catch (err) {
    if (previewWrap) previewWrap.classList.add("hidden");
    if (uploadBtn) uploadBtn.classList.remove("hidden");
    showToast("Upload Error", "Failed to upload ID image: " + String(err), "error");
  } finally {
    bookingIdUploadInFlight = false;
  }
}

// =====================================================================
// SEPARATE TAB: REGISTRATION & LIVE ATTENDANCE ROSTER + EXPORTS
// =====================================================================
function isRosterTabActive() {
  const sec = document.getElementById("tab-registrations");
  return Boolean(sec && !sec.classList.contains("hidden") && isFacultyRole());
}

function populateRosterEventOptions() {
  const sel = document.getElementById("reg-roster-event-select");
  if (!sel) return;
  const prevVal = sel.value;
  const sorted = sortEventsByPriority(currentEvents || []);

  const options = ['<option value="all">All Campus Events</option>'];
  sorted.forEach(ev => {
    const st = getRealtimeEventStatus(ev);
    options.push(
      `<option value="${escapeHtml(ev.event_id)}">[${escapeHtml(st)}] ${escapeHtml(ev.title)} (${Number(ev.registered_count) || 0}/${Number(ev.venue_capacity) || 0})</option>`
    );
  });
  sel.innerHTML = options.join("");

  const hasPrev = prevVal && (prevVal === "all" || sorted.some(ev => ev.event_id === prevVal));
  if (hasPrev) {
    sel.value = prevVal;
  } else {
    const suitable = sorted.find(ev => {
      const st = getRealtimeEventStatus(ev).toLowerCase();
      return st === "ongoing" || st === "upcoming";
    }) || sorted.find(ev => (Number(ev.registered_count) || 0) > 0) || sorted[0];
    sel.value = suitable ? suitable.event_id : "all";
  }
}

async function initAndLoadRegistrationRoster(forceRender = true) {
  if (!isFacultyRole()) return;
  if (!currentEvents || currentEvents.length === 0) {
    await loadEvents();
  }
  populateRosterEventOptions();
  await loadRegistrationRoster(forceRender);
}

function onRosterFilterChanged() {
  lastRosterRevisionToken = null;
  loadRegistrationRoster(true);
}

function debouncedLoadRegistrationRoster() {
  if (rosterSearchTimer) clearTimeout(rosterSearchTimer);
  rosterSearchTimer = setTimeout(() => {
    lastRosterRevisionToken = null;
    loadRegistrationRoster(true);
  }, 220);
}

async function loadRegistrationRoster(forceRender = false) {
  if (!isFacultyRole()) return;
  const sel = document.getElementById("reg-roster-event-select");
  if (sel && sel.options.length <= 1 && (currentEvents || []).length > 0) {
    populateRosterEventOptions();
  }
  const eventId = sel ? sel.value : "all";
  const statusFilter = document.getElementById("reg-roster-status-filter")?.value || "all";
  const search = (document.getElementById("reg-roster-search")?.value || "").trim();

  const params = new URLSearchParams();
  if (eventId) params.set("event_id", eventId);
  if (statusFilter) params.set("attendance", statusFilter);
  if (search) params.set("search", search);

  try {
    const res = await fetch(`/api/registrations/roster?${params.toString()}`, { headers: getAuthHeaders() });
    if (!res.ok) return;
    const data = await res.json();

    if (!forceRender && lastRosterRevisionToken && data.revision_token === lastRosterRevisionToken) {
      return;
    }
    lastRosterRevisionToken = data.revision_token;
    renderRegistrationRoster(data);
  } catch (err) {
    console.error("Failed to refresh registration roster:", err);
  }
}

function renderRegistrationRoster(data) {
  const summary = data.summary || {};
  const rows = data.rows || [];

  const regEl = document.getElementById("roster-kpi-registrants");
  const memEl = document.getElementById("roster-kpi-members");
  const attEl = document.getElementById("roster-kpi-attended");
  const penEl = document.getElementById("roster-kpi-pending");
  const updatedEl = document.getElementById("roster-last-updated");

  if (regEl) regEl.textContent = summary.total_registrants ?? 0;
  if (memEl) memEl.textContent = summary.total_members ?? 0;
  if (attEl) attEl.textContent = summary.attended_members ?? 0;
  if (penEl) penEl.textContent = summary.pending_members ?? 0;
  if (updatedEl) updatedEl.textContent = `Updated ${new Date().toLocaleTimeString()}`;

  const tbody = document.getElementById("reg-roster-table-body");
  if (!tbody) return;

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="7" class="text-center py-8 text-[#5D626E]">No registration records match this event or filter yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map((r, idx) => {
    const isAtt = r.attendance_status === "Attended";
    const isPartial = r.attendance_status === "Partial";
    const attBadgeCls = isAtt
      ? "bg-[#F0FDF4] text-[#15803D] border border-[#15803D]/30"
      : (isPartial
          ? "bg-[#FEFCE8] text-[#854D0E] border border-[#B45309]/30"
          : "bg-[#EAE4D7] text-[#484D58] border border-[rgba(22,24,29,0.12)]");

    return `
      <tr class="hover:bg-[#EAE4D7]/60 transition-colors" data-roster-usn="${escapeHtml(r.usn)}">
        <td class="py-3 px-3 mono-font text-[#5D626E]">${idx + 1}</td>
        <td class="py-3 px-3">
          <div class="font-semibold text-[#16181D]">${escapeHtml(r.name)}</div>
          <div class="text-xs mono-font text-[#5D626E]">${escapeHtml(r.usn)} · ${escapeHtml((r.role || "").toUpperCase())}</div>
          ${r.event_id && document.getElementById("reg-roster-event-select")?.value === "all" ? `<div class="text-xs text-[#1D4ED8] font-medium">${escapeHtml(r.event_title)}</div>` : ""}
        </td>
        <td class="py-3 px-3 mono-font text-xs text-[#484D58]">${escapeHtml(r.email)}</td>
        <td class="py-3 px-3 text-[#16181D]">
          <div>${escapeHtml(r.college)}</div>
          ${r.id_doc_label ? `<span class="inline-block mt-0.5 text-xs mono-font text-[#15803D]">ID: ${escapeHtml(r.id_doc_label)}</span>` : ""}
        </td>
        <td class="py-3 px-3 mono-font font-semibold text-[#16181D] tabular-nums">${Number(r.member_count) || 1}</td>
        <td class="py-3 px-3">
          <span class="inline-flex items-center px-2 py-0.5 rounded-[6px] text-xs font-medium ${attBadgeCls}">
            ${escapeHtml(r.attendance_status)} (${r.attended_members}/${r.member_count})
          </span>
          <div class="text-xs mono-font text-[#5D626E] mt-0.5">${escapeHtml(r.attended_at || r.registered_at || "")}</div>
        </td>
        <td class="py-3 px-3 text-right whitespace-nowrap">
          <button type="button" onclick="toggleRosterAttendance('${escapeHtml(r.event_id)}', '${escapeHtml(r.usn)}', ${!isAtt})" class="h-7 px-2.5 ${isAtt ? 'bg-[#EAE4D7] hover:bg-[#D6CEBD] text-[#484D58] border border-[rgba(22,24,29,0.14)]' : 'bg-[#15803D] hover:bg-[#166534] text-[#FCFBF7]'} text-xs font-medium rounded-[6px] transition-colors">
            ${isAtt ? 'Undo Check-In' : 'Mark Attended'}
          </button>
        </td>
      </tr>
    `;
  }).join("");
}

async function toggleRosterAttendance(eventId, usn, markAttended) {
  if (!isFacultyRole()) return;
  try {
    const res = await fetch("/api/registrations/attendance/mark", {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({ eventId, usn, attended: Boolean(markAttended) })
    });
    const data = await res.json();
    if (!res.ok) {
      showToast("Attendance Update Failed", data.detail || "Unable to update attendance.", "error");
      return;
    }
    showToast("Attendance Updated", data.message || "Attendance saved.", "success");
    await loadEvents();
    loadAttendanceLog();
    await loadRegistrationRoster(true);
    broadcastRosterUpdate("attendance", eventId);
  } catch (err) {
    showToast("Attendance Error", String(err), "error");
  }
}

async function downloadRegistrationRoster(format = "pdf") {
  if (!isFacultyRole()) return;
  const eventId = document.getElementById("reg-roster-event-select")?.value || "all";
  const statusFilter = document.getElementById("reg-roster-status-filter")?.value || "all";
  const search = (document.getElementById("reg-roster-search")?.value || "").trim();

  const params = new URLSearchParams({ format });
  if (eventId) params.set("event_id", eventId);
  if (statusFilter) params.set("attendance", statusFilter);
  if (search) params.set("search", search);

  try {
    const token = localStorage.getItem("token");
    const res = await fetch(`/api/registrations/roster/export?${params.toString()}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast("Export Failed", err.detail || "Unable to generate roster export.", "error");
      return;
    }

    const blob = await res.blob();
    const disp = res.headers.get("Content-Disposition") || "";
    const match = disp.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : `event_roster.${format === "docx" ? "docx" : "pdf"}`;

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast("Export Ready", `Downloaded ${filename}`, "success");
  } catch (err) {
    showToast("Export Error", String(err), "error");
  }
}

function startRosterRealtimeWatcher() {
  stopRosterRealtimeWatcher();
  if (!isFacultyRole()) return;
  rosterLiveInterval = setInterval(() => {
    if (isRosterTabActive()) {
      loadRegistrationRoster(false);
    }
  }, 3000);
}

function stopRosterRealtimeWatcher() {
  if (rosterLiveInterval) {
    clearInterval(rosterLiveInterval);
    rosterLiveInterval = null;
  }
}
