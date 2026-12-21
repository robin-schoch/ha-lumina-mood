/**
 * Lumina Mood Card (`custom:lumina-mood-card`)
 * Zero-click, dependency-free Lovelace dashboard card + visual editor.
 * Auto-discovers Lumina Mood rooms and the Central Home Controller via WebSocket.
 */

const CARD_VERSION = "0.11.0";
const WS_GET_ROOMS = "lumina_mood/get_rooms";
const DEFAULT_MOODS = [
  "auto",
  "day",
  "focus",
  "relax",
  "night",
  "movie",
  "dinner",
  "cook",
  "clean",
  "party",
];
const HOME_QUICK_MOODS = ["auto", "relax", "movie", "dinner", "cook", "night"];

const MOOD_ICONS = {
  auto: "mdi:theme-light-dark",
  day: "mdi:white-balance-sunny",
  focus: "mdi:head-lightbulb-outline",
  relax: "mdi:sofa-outline",
  night: "mdi:weather-night",
  movie: "mdi:movie-open-outline",
  dinner: "mdi:silverware-fork-knife",
  cook: "mdi:chef-hat",
  clean: "mdi:broom",
  party: "mdi:party-popper",
};

const TEXT = {
  en: {
    brand: "Lumina Mood",
    homeTitle: "Home Controls",
    roomsTitle: "Rooms & Moods",
    homeMeta: (lit, total, occ) => `${lit}/${total} lit · ${occ} occupied`,
    homeStatusNight: "Night Mode active",
    homeStatusFaker: "Faker Mode active",
    homeStatusPaused: "Automation paused",
    homeStatusEmergency: "Emergency 100%",
    roomCount: (lit, total, occ, autoOn) =>
      `${lit} of ${total} lit · ${occ} occupied · ${autoOn}/${total} auto`,
    filterAll: "All",
    filterLit: "Lit",
    filterOccupied: "Occupied",
    filterAttention: "Attention",
    emptyFilter: "No rooms match this filter.",
    emptySetupTitle: "No Lumina Mood rooms found yet",
    emptySetupBody:
      "Add an Area in Settings → Devices & Services → Lumina Mood and this card will populate automatically.",
    emptySetupAction: "Open Lumina Mood Setup",
    nightMode: "Night",
    homeMood: "Home Mood",
    moreMoods: "More",
    allLights: "All Lights",
    allAuto: "Auto",
    resumeAll: "Resume All",
    emergency: "Emergency",
    emergencyConfirm: "100%?",
    emergencyEnd: "End Emergency",
    emergencyBanner: "Emergency Mode Active — All lights at 100% / 5000K",
    emergencyRoomBanner: "Emergency 100% active",
    faker: "Faker",
    fakerEnd: "End Faker",
    fakerBanner: "Faker Mode Active — Simulating presence",
    fakerRoomBanner: "Simulated presence active",
    manualOverrideBanner: "Manual override active",
    snoozedUntil: (time) => `Snoozed until ${time}`,
    snoozedBanner: "Automation snoozed",
    resume: "Resume",
    mood: "Mood",
    occupied: "Occupied",
    clear: "Clear",
    tvOn: "TV",
    tvOff: "TV off",
    nightLock: "Night Lock",
    nightLocked: "Night Lock",
    automation: "Auto",
    snooze1h: "1h",
    snooze1hTitle: "Snooze for 1 hour",
    daylightOk: "Daylight OK",
    dimming: "Dimming",
    harvest: (pct) => `Harvest ${pct}%`,
    dark: "Dark",
    unknown: "Unknown",
    details: "Details & Tuning",
    lightsBadge: (on, total) => `${on}/${total} lights`,
    managedLights: "Managed Lights",
    noLights: "No lights discovered",
    quickActions: "Quick Actions",
    previousMood: "Previous",
    snoozeShort: "1h Pause",
    recalibrate: "Recalibrate",
    controls: "Behavior",
    daylightControl: "Daylight Control",
    daylightHarvesting: "Daylight Harvesting",
    autoMovie: "Auto Movie",
    doorEntry: "Door Entry",
    tuning: "Timing & Thresholds",
    occupancyHold: "Occupancy Hold",
    cooldown: "Cooldown",
    darkThreshold: "Dark Lux",
    brightThreshold: "Bright Lux",
    minOnDwell: "Min Dwell",
    diagnostics: "Diagnostics",
    effectiveLux: "Effective Lux",
    learnedOffset: "Learned Offset",
    daylightFactor: "Daylight Factor",
    decisionReason: "Decision",
    activeSensors: "Active Sensors",
    noSensors: "No sensors discovered",
    sensorOn: "on",
    sensorOff: "off",
    sensorOpen: "open",
    sensorClosed: "closed",
    sensorOffline: "offline",
    stateOn: "On",
    stateOff: "Off",
    stateCooldown: "Dimming…",
    stateSuppressed: "Daylight paused",
    stateManual: "Manual override",
    stateSnoozed: "Snoozed",
    stateEmergency: "Emergency 100%",
    stateFaker: "Faker",
    actionDone: "Updated.",
    actionError: (msg) => `Action failed: ${msg}`,
    moods: {
      auto: "Auto",
      day: "Day",
      focus: "Focus",
      relax: "Relax",
      night: "Night",
      movie: "Movie",
      dinner: "Dinner",
      cook: "Cook",
      clean: "Clean",
      party: "Party",
    },
    reasons: {
      natural_lux_below_bright_threshold: "Below bright threshold",
      natural_lux_below_dark_threshold: "Below dark threshold",
      natural_lux_above_bright_threshold: "Bright daylight",
      natural_lux_maintaining_daylight: "Maintaining daylight",
      sustained_bright_daylight: "Sustained bright sun",
      sun_below_horizon: "Sun below horizon",
      dwell_hold_active: "On-dwell lock active",
      pending_daylight_suppress: "Checking bright stability",
      pending_daylight_dark: "Checking dark stability",
      solar_weather_prior_dark: "Low sun / overcast",
      solar_weather_prior_daylight: "Daylight (solar/weather)",
      solar_weather_prior_bright: "Bright sun (solar/weather)",
      solar_weather_prior_below_bright: "Below bright solar prior",
      solar_prior_dark: "Low sun elevation",
      solar_prior_bright: "Strong solar prior",
      min_on_dwell_active: "On-dwell lock active",
      weather_variability_hold: "Cloud variability hold",
      daylight_control_disabled: "Daylight control off",
      initializing: "Initializing",
    },
    editor: {
      layout: "Layout",
      layoutFull: "All Rooms + Home Bar",
      layoutRoom: "Single Room",
      layoutHub: "Home Controls Bar Only",
      room: "Room",
      roomsFilter: "Rooms (leave all unchecked for auto-all)",
      title: "Custom Title (optional)",
      titlePlaceholder: "e.g. Lights & Moods",
      style: "Visual Style",
      styleVivid: "Lumina Vivid (Luminous Glow)",
      styleNative: "Home Assistant Native",
      moodStyle: "Mood Control",
      moodSelect: "Compact Dropdown",
      moodChips: "Quick Mood Chips",
      language: "Language",
      langAuto: "Auto (match HA)",
      columns: "Columns",
      colAuto: "Auto (responsive)",
      showHomeBar: "Show Home Control Bar",
      showFilters: "Show Filter Pills",
      showDetails: "Show Details & Tuning Drawer",
      noRooms: "No Lumina Mood rooms discovered yet.",
    },
  },
  de: {
    brand: "Lumina Mood",
    homeTitle: "Haus-Steuerung",
    roomsTitle: "Stimmungen & Licht",
    homeMeta: (lit, total, occ) => `${lit}/${total} an · ${occ} Präsenz`,
    homeStatusNight: "Nachtmodus aktiv",
    homeStatusFaker: "Faker-Modus aktiv",
    homeStatusPaused: "Automatik pausiert",
    homeStatusEmergency: "Notfall 100%",
    roomCount: (lit, total, occ, autoOn) =>
      `${lit} von ${total} an · ${occ} Präsenz · ${autoOn}/${total} Auto`,
    filterAll: "Alle",
    filterLit: "Licht an",
    filterOccupied: "Präsenz",
    filterAttention: "Hinweis",
    emptyFilter: "Keine Räume für diesen Filter.",
    emptySetupTitle: "Noch keine Lumina Mood Räume",
    emptySetupBody:
      "Füge unter Einstellungen → Geräte & Dienste → Lumina Mood einen Bereich hinzu. Diese Karte füllt sich automatisch.",
    emptySetupAction: "Lumina Mood einrichten",
    nightMode: "Nacht",
    homeMood: "Haus-Stimmung",
    moreMoods: "Mehr",
    allLights: "Lichter",
    allAuto: "Auto",
    resumeAll: "Auto fortsetzen",
    emergency: "Notfall",
    emergencyConfirm: "100%?",
    emergencyEnd: "Notfall beenden",
    emergencyBanner: "Notfallmodus aktiv — Alle Lichter auf 100% / 5000K",
    emergencyRoomBanner: "Notfall 100% aktiv",
    faker: "Faker",
    fakerEnd: "Faker beenden",
    fakerBanner: "Faker-Modus aktiv — Anwesenheit wird simuliert",
    fakerRoomBanner: "Anwesenheit simuliert",
    manualOverrideBanner: "Manuell angepasst",
    snoozedUntil: (time) => `Pausiert bis ${time}`,
    snoozedBanner: "Automatik pausiert",
    resume: "Auto",
    mood: "Stimmung",
    occupied: "Präsenz",
    clear: "Frei",
    tvOn: "TV",
    tvOff: "TV aus",
    nightLock: "Nachtsperre",
    nightLocked: "Nachtsperre",
    automation: "Automatik",
    snooze1h: "1h",
    snooze1hTitle: "1 Stunde pausieren",
    daylightOk: "Genug Tageslicht",
    dimming: "Dimmt ab",
    harvest: (pct) => `Tageslicht ${pct}%`,
    dark: "Zu dunkel",
    unknown: "Unbekannt",
    details: "Einstellungen & Details",
    lightsBadge: (on, total) => `${on}/${total} Lichter`,
    managedLights: "Gesteuerte Lichter",
    noLights: "Keine Lichter erkannt",
    quickActions: "Schnellaktionen",
    previousMood: "Vorherige",
    snoozeShort: "1h Pause",
    recalibrate: "Kalibrieren",
    controls: "Verhalten",
    daylightControl: "Tageslicht beachten",
    daylightHarvesting: "Tageslicht-Dimmen",
    autoMovie: "Auto Film",
    doorEntry: "Tür-Auslöser",
    tuning: "Zeiten & Schwellenwerte",
    occupancyHold: "Haltezeit",
    cooldown: "Abdimmzeit",
    darkThreshold: "Dunkel-Schwelle",
    brightThreshold: "Hell-Schwelle",
    minOnDwell: "Mindest-Leuchtzeit",
    diagnostics: "Diagnose",
    effectiveLux: "Effektive Lux",
    learnedOffset: "Eigenlicht-Offset",
    daylightFactor: "Tageslicht-Faktor",
    decisionReason: "Entscheidung",
    activeSensors: "Aktive Sensoren",
    noSensors: "Keine Sensoren erkannt",
    sensorOn: "an",
    sensorOff: "aus",
    sensorOpen: "offen",
    sensorClosed: "zu",
    sensorOffline: "offline",
    stateOn: "An",
    stateOff: "Aus",
    stateCooldown: "Dimmt ab…",
    stateSuppressed: "Genug Tageslicht",
    stateManual: "Manuell angepasst",
    stateSnoozed: "Pausiert",
    stateEmergency: "Notfall 100%",
    stateFaker: "Faker",
    actionDone: "Übernommen.",
    actionError: (msg) => `Fehlgeschlagen: ${msg}`,
    moods: {
      auto: "Auto",
      day: "Tag",
      focus: "Fokus",
      relax: "Entspannen",
      night: "Nacht",
      movie: "Film",
      dinner: "Essen",
      cook: "Kochen",
      clean: "Putzen",
      party: "Party",
    },
    reasons: {
      natural_lux_below_bright_threshold: "Unter Hell-Schwelle",
      natural_lux_below_dark_threshold: "Unter Dunkel-Schwelle",
      natural_lux_above_bright_threshold: "Helles Tageslicht",
      natural_lux_maintaining_daylight: "Ausreichend Tageslicht",
      sustained_bright_daylight: "Anhaltende Sonne",
      sun_below_horizon: "Sonne unter Horizont",
      dwell_hold_active: "Mindest-Leuchtzeit aktiv",
      pending_daylight_suppress: "Prüft Tageslicht-Stabilität",
      pending_daylight_dark: "Prüft Dunkelheits-Stabilität",
      solar_weather_prior_dark: "Wenig Sonnenlicht",
      solar_weather_prior_daylight: "Tageslicht (Sonne/Wetter)",
      solar_weather_prior_bright: "Helles Tageslicht (Sonne)",
      solar_weather_prior_below_bright: "Unter Sonnen-Schwelle",
      solar_prior_dark: "Niedriger Sonnenstand",
      solar_prior_bright: "Starkes Tageslicht (Sonne)",
      min_on_dwell_active: "Mindest-Leuchtzeit aktiv",
      weather_variability_hold: "Wolken-Stabilisierung",
      daylight_control_disabled: "Tageslicht deaktiviert",
      initializing: "Initialisiert",
    },
    editor: {
      layout: "Layout",
      layoutFull: "Alle Räume + Haus-Leiste",
      layoutRoom: "Einzelner Raum",
      layoutHub: "Nur Haus-Steuerung",
      room: "Raum",
      roomsFilter: "Räume (leer lassen = automatisch alle)",
      title: "Eigener Titel (optional)",
      titlePlaceholder: "z. B. Licht & Stimmungen",
      style: "Stil",
      styleVivid: "Lumina Vivid (Licht-Glow)",
      styleNative: "Home Assistant Standard",
      moodStyle: "Stimmungs-Auswahl",
      moodSelect: "Kompaktes Dropdown",
      moodChips: "Schnellwahl-Chips",
      language: "Sprache",
      langAuto: "Auto (wie HA)",
      columns: "Spalten",
      colAuto: "Auto (responsiv)",
      showHomeBar: "Haus-Steuerung anzeigen",
      showFilters: "Filter-Leiste anzeigen",
      showDetails: "Einstellungen & Details anzeigen",
      noRooms: "Noch keine Lumina Mood Räume erkannt.",
    },
  },
};

const ROOM_ICON_RULES = [
  [/wohnk|essz|dining/, "mdi:silverware-fork-knife"],
  [/küche|kuche|kitchen/, "mdi:chef-hat"],
  [/wohnz|living|lounge|sofa/, "mdi:sofa-outline"],
  [/schlaf|bed/, "mdi:bed-king-outline"],
  [/ankleide|schrank|closet|wardrobe|dressing/, "mdi:wardrobe-outline"],
  [/klein.*bad|wc|toilet|guest.*bath|gäste/, "mdi:toilet"],
  [/bad|bath|shower|dusche/, "mdi:shower"],
  [/eingang|flur|gang|hall|entry|corridor|foyer/, "mdi:door"],
  [/office|büro|buro|desk|work|study/, "mdi:desk"],
  [/server|technik|rack|lab/, "mdi:server"],
  [/kinder|nursery|kids/, "mdi:teddy-bear"],
  [/balkon|terrasse|lodga|loggia|patio|garden|garten/, "mdi:flower-outline"],
  [/garage|keller|basement|storage/, "mdi:garage-outline"],
];

const escapeHTML = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );

const iconHTML = (name) =>
  `<ha-icon icon="${escapeHTML(name)}" aria-hidden="true"></ha-icon>`;

const isAvailable = (state) =>
  !!state && state.state !== "unavailable" && state.state !== "unknown";

const pickRoomIcon = (room) => {
  if (room?.icon) return room.icon;
  const hay = `${room?.name || ""} ${(room?.area_ids || []).join(" ")}`.toLowerCase();
  for (const [re, icon] of ROOM_ICON_RULES) {
    if (re.test(hay)) return icon;
  }
  return "mdi:lightbulb-group-outline";
};

const formatReason = (raw, t) => {
  if (!raw) return t.unknown;
  return t.reasons[raw] || String(raw).replace(/_/g, " ");
};

const formatClock = (iso, lang) => {
  if (!iso) return "";
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return "";
  return new Intl.DateTimeFormat(lang === "de" ? "de-CH" : "en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
};

/** Approximate warm-to-cool hex tint for circadian Kelvin readings (1800..6500K). */
function kelvinToHex(kelvin) {
  const k = Math.max(1800, Math.min(6500, Number(kelvin) || 2700));
  if (k <= 2250) return "#f59e0b";
  if (k <= 2850) return "#fbbf24";
  if (k <= 3550) return "#facc15";
  return "#60a5fa";
}

/** Pure helper mapping mood + live Kelvin into luminous glow, bar, and orb tokens. */
function moodVisual(mood, kelvin, isEmergency = false) {
  if (isEmergency) {
    return {
      glow: "rgba(239, 68, 68, 0.34)",
      bar: "linear-gradient(90deg, #ef4444, #f87171)",
      badgeBg: "rgba(239, 68, 68, 0.16)",
      badgeText: "#ef4444",
      orbBg: "linear-gradient(145deg, #ffffff, #fee2e2)",
      orbBorder: "#ef4444",
      orbIcon: "#dc2626",
      orbShadow: "0 0 0 4px rgba(239, 68, 68, 0.22), 0 6px 18px rgba(239, 68, 68, 0.28)",
      chipBg: "#ef4444",
      chipText: "#ffffff",
    };
  }
  if (mood === "party") {
    return {
      glow: "rgba(168, 85, 247, 0.30)",
      bar: "linear-gradient(90deg, #ec4899, #8b5cf6, #06b6d4)",
      badgeBg: "rgba(168, 85, 247, 0.16)",
      badgeText: "#a855f7",
      orbBg: "linear-gradient(145deg, #f472b6, #8b5cf6)",
      orbBorder: "#7c3aed",
      orbIcon: "#ffffff",
      orbShadow: "0 0 0 4px rgba(168, 85, 247, 0.22), 0 6px 18px rgba(236, 72, 153, 0.26)",
      chipBg: "linear-gradient(135deg, #ec4899, #8b5cf6)",
      chipText: "#ffffff",
    };
  }
  if (mood === "movie") {
    return {
      glow: "rgba(99, 102, 241, 0.30)",
      bar: "linear-gradient(90deg, #6366f1, #a855f7, #f59e0b)",
      badgeBg: "rgba(99, 102, 241, 0.16)",
      badgeText: "#6366f1",
      orbBg: "linear-gradient(145deg, #818cf8, #6366f1)",
      orbBorder: "#4f46e5",
      orbIcon: "#ffffff",
      orbShadow: "0 0 0 4px rgba(99, 102, 241, 0.22), 0 6px 16px rgba(99, 102, 241, 0.28)",
      chipBg: "#6366f1",
      chipText: "#ffffff",
    };
  }
  if (mood === "night") {
    return {
      glow: "rgba(217, 119, 6, 0.28)",
      bar: "linear-gradient(90deg, #b45309, #f59e0b)",
      badgeBg: "rgba(99, 102, 241, 0.16)",
      badgeText: "#818cf8",
      orbBg: "linear-gradient(145deg, #fbbf24, #d97706)",
      orbBorder: "#b45309",
      orbIcon: "#1f1400",
      orbShadow: "0 0 0 4px rgba(245, 158, 11, 0.20), 0 6px 16px rgba(180, 83, 9, 0.24)",
      chipBg: "#4f46e5",
      chipText: "#ffffff",
    };
  }
  if (mood === "relax" || mood === "dinner") {
    return {
      glow: "rgba(251, 146, 60, 0.30)",
      bar: "linear-gradient(90deg, #f97316, #fbbf24)",
      badgeBg: "rgba(249, 115, 22, 0.15)",
      badgeText: "#ea580c",
      orbBg: "linear-gradient(145deg, #fde68a, #fb923c)",
      orbBorder: "#c2410c",
      orbIcon: "#271400",
      orbShadow: "0 0 0 4px rgba(251, 146, 60, 0.22), 0 6px 16px rgba(249, 115, 22, 0.26)",
      chipBg: "#ea580c",
      chipText: "#ffffff",
    };
  }
  if (mood === "focus" || mood === "clean") {
    return {
      glow: "rgba(56, 189, 248, 0.28)",
      bar: "linear-gradient(90deg, #fde047, #93c5fd, #38bdf8)",
      badgeBg: "rgba(56, 189, 248, 0.15)",
      badgeText: "#0284c7",
      orbBg: "linear-gradient(145deg, #fef9c3, #bae6fd)",
      orbBorder: "#0284c7",
      orbIcon: "#082f49",
      orbShadow: "0 0 0 4px rgba(56, 189, 248, 0.22), 0 6px 16px rgba(14, 165, 233, 0.22)",
      chipBg: "#0284c7",
      chipText: "#ffffff",
    };
  }
  if (mood === "cook" || mood === "day") {
    return {
      glow: "rgba(250, 204, 21, 0.30)",
      bar: "linear-gradient(90deg, #facc15, #fef08a, #93c5fd)",
      badgeBg: "rgba(250, 204, 21, 0.18)",
      badgeText: "#a16207",
      orbBg: "linear-gradient(145deg, #fef08a, #facc15)",
      orbBorder: "#ca8a04",
      orbIcon: "#241900",
      orbShadow: "0 0 0 4px rgba(250, 204, 21, 0.24), 0 6px 16px rgba(234, 179, 8, 0.26)",
      chipBg: "#ca8a04",
      chipText: "#ffffff",
    };
  }
  // Circadian `auto` dynamically tracks kelvin
  const k = Number(kelvin) || 2700;
  const accentHex = kelvinToHex(k);
  if (k <= 2250) {
    return {
      glow: "rgba(245, 158, 11, 0.30)",
      bar: "linear-gradient(90deg, #d97706, #fbbf24)",
      badgeBg: "rgba(245, 158, 11, 0.16)",
      badgeText: "#d97706",
      orbBg: "linear-gradient(145deg, #fcd34d, #f59e0b)",
      orbBorder: "#b45309",
      orbIcon: "#231700",
      orbShadow: "0 0 0 4px rgba(245, 158, 11, 0.22), 0 6px 16px rgba(217, 119, 6, 0.25)",
      chipBg: accentHex,
      chipText: "#1f1400",
    };
  }
  if (k <= 2850) {
    return {
      glow: "rgba(251, 191, 36, 0.32)",
      bar: "linear-gradient(90deg, #f59e0b, #fde047)",
      badgeBg: "rgba(251, 191, 36, 0.18)",
      badgeText: "#b45309",
      orbBg: "linear-gradient(145deg, #fde68a, #fbbf24)",
      orbBorder: "#b45309",
      orbIcon: "#231700",
      orbShadow: "0 0 0 4px rgba(251, 191, 36, 0.24), 0 6px 16px rgba(245, 158, 11, 0.25)",
      chipBg: "#1967d2",
      chipText: "#ffffff",
    };
  }
  if (k <= 3550) {
    return {
      glow: "rgba(250, 204, 21, 0.30)",
      bar: "linear-gradient(90deg, #fbbf24, #fef08a)",
      badgeBg: "rgba(250, 204, 21, 0.18)",
      badgeText: "#a16207",
      orbBg: "linear-gradient(145deg, #fef08a, #facc15)",
      orbBorder: "#a16207",
      orbIcon: "#201800",
      orbShadow: "0 0 0 4px rgba(250, 204, 21, 0.22), 0 6px 16px rgba(234, 179, 8, 0.24)",
      chipBg: "#1967d2",
      chipText: "#ffffff",
    };
  }
  return {
    glow: "rgba(96, 165, 250, 0.28)",
    bar: "linear-gradient(90deg, #fef08a, #93c5fd, #60a5fa)",
    badgeBg: "rgba(96, 165, 250, 0.16)",
    badgeText: "#2563eb",
    orbBg: "linear-gradient(145deg, #fef9c3, #93c5fd)",
    orbBorder: "#2563eb",
    orbIcon: "#0f172a",
    orbShadow: "0 0 0 4px rgba(96, 165, 250, 0.22), 0 6px 16px rgba(59, 130, 246, 0.22)",
    chipBg: "#1967d2",
    chipText: "#ffffff",
  };
}

// In-place keyed DOM patcher: preserves <ha-icon>, <details open>, focused inputs, and scroll height.
function updateDashboardDOM(root, markup) {
  const template = document.createElement("template");
  template.innerHTML = markup;
  let active = root.activeElement;
  while (active?.shadowRoot?.activeElement) {
    active = active.shadowRoot.activeElement;
  }
  const keyOf = (node) => {
    if (node.nodeType !== 1) return null;
    for (const attr of [
      "data-room-card",
      "data-details-key",
      "data-focus",
      "data-filter",
      "data-mood",
      "data-light-entity",
      "data-sensor-entity",
    ]) {
      if (node.hasAttribute(attr)) return `${attr}:${node.getAttribute(attr)}`;
    }
    if (node.localName === "option") return `option:${node.value}`;
    if (node.hasAttribute("data-action")) {
      return ["data-action", "data-room", "data-key", "data-entity"]
        .map((attr) => node.getAttribute(attr) || "")
        .join("|");
    }
    return null;
  };
  const compatible = (cur, nxt) =>
    cur.nodeType === nxt.nodeType &&
    (cur.nodeType !== 1 ||
      (cur.nodeName === nxt.nodeName && cur.namespaceURI === nxt.namespaceURI)) &&
    keyOf(cur) === keyOf(nxt);

  const patchChildren = (cur, nxt) => {
    const keyed = new Map(
      [...cur.childNodes]
        .map((node) => [keyOf(node), node])
        .filter(([k]) => k !== null),
    );
    let cursor = cur.firstChild;
    for (const desired of [...nxt.childNodes]) {
      const k = keyOf(desired);
      let existing = k === null ? cursor : keyed.get(k);
      if (!existing || !compatible(existing, desired)) {
        existing = desired.cloneNode(true);
        cur.insertBefore(existing, cursor);
      } else if (existing !== cursor) {
        cur.insertBefore(existing, cursor);
      }
      if (k !== null) keyed.delete(k);
      patchNode(existing, desired);
      cursor = existing.nextSibling;
    }
    while (cursor) {
      const nextSibling = cursor.nextSibling;
      cur.removeChild(cursor);
      cursor = nextSibling;
    }
  };

  const patchNode = (cur, nxt) => {
    if (cur.nodeType !== 1) {
      if (cur.nodeValue !== nxt.nodeValue) cur.nodeValue = nxt.nodeValue;
      return;
    }
    for (const attr of [...cur.attributes]) {
      if (!nxt.hasAttribute(attr.name)) cur.removeAttribute(attr.name);
    }
    for (const attr of [...nxt.attributes]) {
      if (cur === active && attr.name === "value") continue;
      if (cur.getAttribute(attr.name) !== attr.value) {
        cur.setAttribute(attr.name, attr.value);
      }
    }
    if (
      cur.localName !== "ha-icon" &&
      !(cur === active && cur.localName === "select")
    ) {
      patchChildren(cur, nxt);
    }
    if (
      cur !== active &&
      ["input", "select", "textarea"].includes(cur.localName) &&
      cur.value !== nxt.value
    ) {
      cur.value = nxt.value;
    }
  };

  patchChildren(root, template.content);
}

/** Fallback entity-map discovery directly from `hass.states` when WS is unavailable. */
function discoverFromStates(hass) {
  const states = hass?.states || {};
  const rooms = [];
  let hub = null;

  const findBySuffix = (prefix, suffix) => {
    for (const domain of [
      "sensor",
      "binary_sensor",
      "switch",
      "select",
      "button",
      "number",
    ]) {
      const candidate = `${domain}.${prefix}_${suffix}`;
      if (states[candidate]) return candidate;
    }
    return null;
  };

  for (const [entityId, stateObj] of Object.entries(states)) {
    if (
      entityId.startsWith("sensor.") &&
      entityId.endsWith("_home_status") &&
      stateObj?.attributes &&
      "room_count" in stateObj.attributes
    ) {
      const prefix = entityId.slice("sensor.".length, -"_home_status".length);
      const entities = {};
      for (const key of [
        "home_status",
        "controlled_rooms",
        "any_room_occupied",
        "night_mode",
        "faker_mode",
        "emergency_mode",
        "all_lights",
        "all_automation",
        "home_mood",
        "resume_auto_all",
      ]) {
        const eid = findBySuffix(prefix, key);
        if (eid) entities[key] = eid;
      }
      const friendly = stateObj.attributes.friendly_name || "Lumina Home";
      hub = {
        entry_id: prefix,
        device_id: null,
        name: friendly.replace(/\s+Home Status$/i, ""),
        entities,
      };
    }

    if (
      entityId.startsWith("sensor.") &&
      entityId.endsWith("_lighting_state") &&
      stateObj?.attributes &&
      "room_state" in stateObj.attributes &&
      "primary_lights" in stateObj.attributes
    ) {
      const prefix = entityId.slice("sensor.".length, -"_lighting_state".length);
      const entities = {};
      const keys = [
        "lighting_state",
        "natural_lux",
        "daylight_factor",
        "decision_reason",
        "learned_light_lux",
        "managed_lights",
        "active_sensors",
        "occupancy_sensors",
        "door_sensors",
        "illuminance_sensors",
        "occupied",
        "cooldown",
        "daylight_sufficient",
        "manual_override",
        "snoozed",
        "mood",
        "automation",
        "room_lights",
        "daylight_control",
        "daylight_harvesting",
        "auto_movie",
        "door_entry",
        "night_lock",
        "toggle_lights",
        "previous_mood",
        "snooze_one_hour",
        "resume_auto",
        "recalibrate_light_offset",
        "occupancy_hold",
        "cooldown_duration",
        "dark_threshold",
        "bright_threshold",
        "min_on_dwell",
      ];
      for (const key of keys) {
        let eid = findBySuffix(prefix, key);
        if (!eid && key === "natural_lux") {
          eid = findBySuffix(prefix, "effective_natural_lux");
        } else if (!eid && key === "learned_light_lux") {
          eid = findBySuffix(prefix, "learned_light_contribution");
        } else if (!eid && key === "decision_reason") {
          eid = findBySuffix(prefix, "daylight_decision_reason");
        } else if (!eid && key === "snooze_one_hour") {
          eid = findBySuffix(prefix, "snooze_1_hour");
        } else if (!eid && key === "min_on_dwell") {
          eid = findBySuffix(prefix, "minimum_on_dwell");
        }
        if (eid) entities[key] = eid;
      }
      const friendly = stateObj.attributes.friendly_name || prefix;
      const name = friendly
        .replace(/\s+Lighting State$/i, "")
        .replace(/\s+Lumina$/i, "");
      rooms.push({
        entry_id: prefix,
        device_id: null,
        name,
        area_ids: stateObj.attributes.area_ids || [],
        icon: null,
        entities,
      });
    }
  }

  rooms.sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
  return { version: CARD_VERSION, moods: DEFAULT_MOODS, hub, rooms };
}

function buildDemoDiscovery() {
  const demoRooms = [
    {
      entry_id: "demo_wohnkuche",
      name: "Wohnküche",
      area_ids: ["kuche", "esszimmer"],
      icon: "mdi:silverware-fork-knife",
      entities: {
        lighting_state: "sensor.demo_wk_state",
        mood: "select.demo_wk_mood",
        room_lights: "switch.demo_wk_lights",
        automation: "switch.demo_wk_auto",
        occupied: "binary_sensor.demo_wk_occ",
        daylight_sufficient: "binary_sensor.demo_wk_day",
        managed_lights: "sensor.demo_wk_ml",
        active_sensors: "sensor.demo_wk_as",
      },
    },
    {
      entry_id: "demo_ankleide",
      name: "Ankleide",
      area_ids: ["ankleide"],
      icon: "mdi:wardrobe-outline",
      entities: {
        lighting_state: "sensor.demo_an_state",
        mood: "select.demo_an_mood",
        room_lights: "switch.demo_an_lights",
        automation: "switch.demo_an_auto",
        occupied: "binary_sensor.demo_an_occ",
        daylight_sufficient: "binary_sensor.demo_an_day",
        managed_lights: "sensor.demo_an_ml",
      },
    },
  ];
  const demoStates = {
    "sensor.demo_hub_status": { state: "normal", attributes: { room_count: 2 } },
    "switch.demo_hub_night": { state: "off", attributes: {} },
    "switch.demo_hub_faker": { state: "off", attributes: {} },
    "switch.demo_hub_emergency": { state: "off", attributes: {} },
    "switch.demo_hub_lights": { state: "on", attributes: {} },
    "switch.demo_hub_auto": { state: "on", attributes: {} },
    "select.demo_hub_mood": { state: "auto", attributes: { options: DEFAULT_MOODS } },
    "sensor.demo_wk_state": {
      state: "on",
      attributes: {
        room_state: "on",
        mood: "auto",
        circadian_kelvin: 2450,
        smoothed_natural_lux: 14,
        daylight_factor_pct: 8,
        harvesting_scale: 1,
        estimated_light_lux: 19.1,
        primary_lights: ["light.mount_baker"],
      },
    },
    "select.demo_wk_mood": { state: "auto", attributes: { options: DEFAULT_MOODS } },
    "switch.demo_wk_lights": { state: "on", attributes: {} },
    "switch.demo_wk_auto": { state: "on", attributes: {} },
    "binary_sensor.demo_wk_occ": { state: "on", attributes: {} },
    "binary_sensor.demo_wk_day": { state: "off", attributes: {} },
    "sensor.demo_wk_ml": {
      state: "mount_baker [P:on 72%]",
      attributes: {
        lights: [
          {
            entity_id: "light.mount_baker",
            name: "Mount Baker",
            role: "primary",
            state: "on",
            brightness_pct: 72,
          },
        ],
      },
    },
    "sensor.demo_wk_as": {
      state: "1 occupancy, 1 lux, weather",
      attributes: {
        total: 3,
        sensors: [
          {
            entity_id: "binary_sensor.demo_wk_occ",
            name: "Wohnküche Präsenz",
            kind: "occupancy",
            state: "on",
            available: true,
          },
          {
            entity_id: "sensor.demo_wk_lux",
            name: "Wohnküche Lux",
            kind: "illuminance",
            state: "14 lx",
            available: true,
          },
          {
            entity_id: "weather.demo_home",
            name: "Zuhause",
            kind: "weather",
            state: "cloudy (85% clouds)",
            available: true,
          },
        ],
      },
    },
    "sensor.demo_an_state": {
      state: "off",
      attributes: {
        room_state: "off",
        mood: "auto",
        circadian_kelvin: 2450,
        smoothed_natural_lux: 4,
        daylight_factor_pct: 2,
        harvesting_scale: 1,
        estimated_light_lux: 12.0,
        primary_lights: ["light.ankleide"],
      },
    },
    "select.demo_an_mood": { state: "auto", attributes: { options: DEFAULT_MOODS } },
    "switch.demo_an_lights": { state: "off", attributes: {} },
    "switch.demo_an_auto": { state: "on", attributes: {} },
    "binary_sensor.demo_an_occ": { state: "off", attributes: {} },
    "binary_sensor.demo_an_day": { state: "off", attributes: {} },
    "sensor.demo_an_ml": { state: "ankleide [P:off]", attributes: { lights: [] } },
  };
  return {
    discovery: {
      version: CARD_VERSION,
      moods: DEFAULT_MOODS,
      hub: {
        entry_id: "demo_hub",
        name: "Lumina Home",
        entities: {
          home_status: "sensor.demo_hub_status",
          night_mode: "switch.demo_hub_night",
          faker_mode: "switch.demo_hub_faker",
          emergency_mode: "switch.demo_hub_emergency",
          all_lights: "switch.demo_hub_lights",
          all_automation: "switch.demo_hub_auto",
          home_mood: "select.demo_hub_mood",
        },
      },
      rooms: demoRooms,
    },
    states: demoStates,
  };
}

class LuminaMoodCard extends HTMLElement {
  static getConfigElement() {
    return document.createElement("lumina-mood-card-editor");
  }

  static getStubConfig() {
    return {};
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._discovery = null;
    this._wsSignature = null;
    this._loading = false;
    this._filter = "all";
    this._busyEntities = new Set();
    this._emergencyArmedUntil = 0;
    this._emergencyTimer = null;
    this._toast = "";
    this._toastTimer = null;
    this._demoMode = false;
    this._demoStates = null;

    this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
  }

  disconnectedCallback() {
    if (this._emergencyTimer) {
      clearTimeout(this._emergencyTimer);
      this._emergencyTimer = null;
    }
    if (this._toastTimer) {
      clearTimeout(this._toastTimer);
      this._toastTimer = null;
    }
  }

  setConfig(config) {
    const cfg = config && typeof config === "object" ? config : {};
    this._config = {
      layout: cfg.layout || "full",
      room: cfg.room || "",
      rooms: Array.isArray(cfg.rooms) ? cfg.rooms.slice() : [],
      title: cfg.title || "",
      style: cfg.style || "vivid",
      mood_style: cfg.mood_style || "select",
      language: cfg.language || "auto",
      show_home_bar: cfg.show_home_bar !== false,
      show_filters: cfg.show_filters !== false,
      show_details: cfg.show_details !== false,
      columns: cfg.columns || "auto",
      preview: !!cfg.preview,
    };
    this._render();
  }

  getCardSize() {
    const layout = this._config?.layout || "full";
    if (layout === "hub") return 2;
    if (layout === "room") return 4;
    const count = this._visibleRooms().length || 2;
    return Math.max(4, 2 + Math.ceil(count / 3) * 4);
  }

  getGridOptions() {
    const layout = this._config?.layout || "full";
    if (layout === "hub") return { columns: 12, min_columns: 6 };
    if (layout === "room") return { columns: 6, min_columns: 4 };
    return { columns: "full", min_columns: 6 };
  }

  set hass(hass) {
    const prev = this._hass;
    this._hass = hass;
    const sig = this._computeLuminaSignature(hass);
    if (sig !== this._wsSignature) {
      this._wsSignature = sig;
      this._loadDiscovery();
    }
    if (!this._hasMeaningfulChange(prev, hass)) return;
    this._render();
  }

  _computeLuminaSignature(hass) {
    if (!hass?.states) return "";
    const keys = [];
    for (const [id, st] of Object.entries(hass.states)) {
      if (
        (id.startsWith("sensor.") &&
          id.endsWith("_lighting_state") &&
          st?.attributes &&
          "primary_lights" in st.attributes) ||
        (id.startsWith("sensor.") &&
          id.endsWith("_home_status") &&
          st?.attributes &&
          "room_count" in st.attributes)
      ) {
        keys.push(id);
      }
    }
    keys.sort();
    return keys.join(",");
  }

  _hasMeaningfulChange(prev, next) {
    if (!prev || !next) return true;
    if (prev.themes?.darkMode !== next.themes?.darkMode) return true;
    if (prev.language !== next.language) return true;
    const tracked = this._trackedEntityIds();
    if (!tracked.length) return true;
    return tracked.some((id) => prev.states?.[id] !== next.states?.[id]);
  }

  _trackedEntityIds() {
    const ids = new Set();
    const disc = this._discovery;
    if (disc?.hub?.entities) {
      for (const eid of Object.values(disc.hub.entities)) ids.add(eid);
    }
    for (const room of disc?.rooms || []) {
      for (const eid of Object.values(room.entities || {})) ids.add(eid);
      const ml = this._state(room.entities?.managed_lights);
      const lights = ml?.attributes?.lights;
      if (Array.isArray(lights)) {
        for (const item of lights) {
          if (item?.entity_id) ids.add(item.entity_id);
        }
      }
      const as = this._state(room.entities?.active_sensors);
      const sensors = as?.attributes?.sensors;
      if (Array.isArray(sensors)) {
        for (const item of sensors) {
          if (item?.entity_id) ids.add(item.entity_id);
        }
      }
      const lsAttrs = this._state(room.entities?.lighting_state)?.attributes;
      if (lsAttrs) {
        for (const key of [
          "occupancy_sensors",
          "door_sensors",
          "illuminance_sensors",
          "media_players",
        ]) {
          if (Array.isArray(lsAttrs[key])) {
            for (const eid of lsAttrs[key]) {
              if (eid) ids.add(eid);
            }
          }
        }
        if (lsAttrs.weather_entity) ids.add(lsAttrs.weather_entity);
      }
    }
    return [...ids];
  }

  _isInCardPickerPreview() {
    if (this._config?.preview) return true;
    let node = this;
    while (node) {
      if (node.localName === "hui-card-preview") return true;
      node = node.parentNode || node.host || null;
    }
    return false;
  }

  async _loadDiscovery() {
    if (!this._hass || this._loading) return;
    this._loading = true;
    let payload = null;
    try {
      if (typeof this._hass.callWS === "function") {
        payload = await this._hass.callWS({ type: WS_GET_ROOMS });
      }
    } catch (_err) {
      payload = null;
    }
    if (!payload || (!payload.rooms?.length && !payload.hub)) {
      const fallback = discoverFromStates(this._hass);
      if (fallback.rooms.length || fallback.hub) {
        payload = fallback;
      }
    }
    if (
      (!payload || (!payload.rooms?.length && !payload.hub)) &&
      (this._isInCardPickerPreview() || typeof this._hass.callWS !== "function")
    ) {
      const demo = buildDemoDiscovery();
      payload = demo.discovery;
      this._demoMode = true;
      this._demoStates = demo.states;
    } else {
      this._demoMode = false;
      this._demoStates = null;
    }
    this._discovery = payload || {
      version: CARD_VERSION,
      moods: DEFAULT_MOODS,
      hub: null,
      rooms: [],
    };
    this._loading = false;
    this._render();
  }

  _lang() {
    const cfgLang = this._config?.language || "auto";
    if (cfgLang === "de" || cfgLang === "en") return cfgLang;
    const haLang = String(this._hass?.language || navigator.language || "en");
    return haLang.toLowerCase().startsWith("de") ? "de" : "en";
  }

  _t() {
    return TEXT[this._lang()] || TEXT.en;
  }

  _state(entityId) {
    if (!entityId) return undefined;
    if (this._demoMode && this._demoStates?.[entityId]) {
      return this._demoStates[entityId];
    }
    return this._hass?.states?.[entityId];
  }

  _isOn(entityId) {
    return this._state(entityId)?.state === "on";
  }

  _visibleRooms() {
    const all = this._discovery?.rooms || [];
    if (this._config.layout === "room") {
      if (this._config.room) {
        const needle = this._config.room.toLowerCase();
        const found = all.find(
          (r) => r.entry_id === this._config.room || r.name.toLowerCase() === needle,
        );
        if (found) return [found];
      }
      return all.slice(0, 1);
    }
    if (this._config.rooms?.length) {
      const byId = new Map(all.map((r) => [r.entry_id, r]));
      return this._config.rooms.map((id) => byId.get(id)).filter(Boolean);
    }
    return all;
  }

  _managedLightCounts(room) {
    const mlAttrs = this._state(room.entities?.managed_lights)?.attributes || {};
    const lights = Array.isArray(mlAttrs.lights) ? mlAttrs.lights : [];
    let onCount = 0;
    const briSamples = [];
    for (const item of lights) {
      const live = this._state(item.entity_id);
      const liveState = live?.state || item.state || "off";
      if (liveState === "on") {
        onCount++;
        const bri =
          live?.attributes?.brightness != null
            ? Math.round((live.attributes.brightness * 100) / 255)
            : item.brightness_pct;
        if (Number.isFinite(Number(bri))) briSamples.push(Number(bri));
      }
    }
    return { onCount, totalCount: lights.length, lights, briSamples };
  }

  _activeSensorsList(room, meta) {
    const t = this._t();
    const asAttrs = this._state(room.entities?.active_sensors)?.attributes || {};
    let rawSensors = Array.isArray(asAttrs.sensors) ? asAttrs.sensors : [];
    if (!rawSensors.length && meta?.attrs) {
      const fallback = [];
      for (const [key, kind] of [
        ["occupancy_sensors", "occupancy"],
        ["door_sensors", "door"],
        ["illuminance_sensors", "illuminance"],
        ["media_players", "media_player"],
      ]) {
        if (Array.isArray(meta.attrs[key])) {
          for (const eid of meta.attrs[key]) {
            if (eid) fallback.push({ entity_id: eid, kind });
          }
        }
      }
      if (meta.attrs.weather_entity) {
        fallback.push({ entity_id: meta.attrs.weather_entity, kind: "weather" });
      }
      rawSensors = fallback;
    }

    const idleApps = new Set([
      "none",
      "home",
      "headboard",
      "launcher",
      "backdrop",
      "ambient",
      "screensaver",
      "screen saver",
      "dream",
      "settings",
      "einstellungen",
    ]);

    return rawSensors
      .filter((item) => !!item?.entity_id)
      .map((item) => {
        const entityId = item.entity_id;
        const kind = item.kind || "occupancy";
        const live = this._state(entityId);
        const liveState = live?.state != null ? String(live.state) : null;
        const fallbackState = item.state != null ? String(item.state) : "missing";
        const rawLower = (liveState ?? fallbackState).toLowerCase();
        const available = live
          ? !["unavailable", "unknown", "missing"].includes(rawLower)
          : item.available !== false &&
            !["unavailable", "unknown", "missing"].includes(rawLower);
        const liveApp =
          live?.attributes?.app_name != null
            ? String(live.attributes.app_name).trim()
            : "";

        let isActive = false;
        if (available) {
          if (kind === "occupancy" || kind === "door") {
            isActive = rawLower === "on";
          } else if (kind === "media_player") {
            isActive =
              ["playing", "on", "paused", "buffering"].includes(rawLower) ||
              (rawLower === "idle" &&
                !!liveApp &&
                !idleApps.has(liveApp.toLowerCase()));
          }
        }

        const icon =
          kind === "occupancy"
            ? isActive
              ? "mdi:motion-sensor"
              : "mdi:motion-sensor-off"
            : kind === "door"
              ? isActive
                ? "mdi:door-open"
                : "mdi:door-closed"
              : kind === "illuminance"
                ? "mdi:brightness-6"
                : kind === "media_player"
                  ? "mdi:television"
                  : "mdi:weather-partly-cloudy";

        let stateText;
        if (!available) {
          stateText = t.sensorOffline;
        } else if (kind === "occupancy") {
          stateText = rawLower === "on" ? t.sensorOn : t.sensorOff;
        } else if (kind === "door") {
          stateText = rawLower === "on" ? t.sensorOpen : t.sensorClosed;
        } else if (kind === "illuminance") {
          const num = liveState != null ? Number(liveState) : NaN;
          if (Number.isFinite(num)) {
            const unit = live?.attributes?.unit_of_measurement || "lx";
            stateText = `${Math.round(num)} ${unit}`;
          } else {
            stateText = liveState ?? fallbackState;
          }
        } else if (kind === "media_player") {
          stateText = liveApp && isActive ? liveApp : liveState ?? fallbackState;
        } else if (kind === "weather") {
          const clouds = live?.attributes?.cloud_coverage;
          if (liveState != null && clouds != null && Number.isFinite(Number(clouds))) {
            stateText = `${liveState} · ${Math.round(Number(clouds))}%`;
          } else {
            stateText = liveState ?? fallbackState;
          }
        } else {
          stateText = liveState ?? fallbackState;
        }

        return {
          entity_id: entityId,
          name: item.name || live?.attributes?.friendly_name || entityId,
          kind,
          stateText,
          isActive,
          available,
          icon,
        };
      });
  }

  _roomBrightnessPct(room, meta) {
    if (!meta.lit) return 0;
    if (meta.emergency) return 100;
    if (meta.lightInfo.briSamples.length > 0) {
      const sum = meta.lightInfo.briSamples.reduce((a, b) => a + b, 0);
      return Math.max(1, Math.min(100, Math.round(sum / meta.lightInfo.briSamples.length)));
    }
    const eff = Number(meta.attrs.effective_brightness_pct);
    if (Number.isFinite(eff) && eff > 0) {
      return Math.max(1, Math.min(100, Math.round(eff)));
    }
    if (meta.cooldown) return 40;
    const hs = Number(meta.attrs.harvesting_scale);
    if (Number.isFinite(hs) && hs > 0 && hs < 0.99) {
      return Math.max(1, Math.min(100, Math.round(hs * 100)));
    }
    return 78;
  }

  _roomMeta(room) {
    const e = room.entities || {};
    const stateObj = this._state(e.lighting_state);
    const attrs = stateObj?.attributes || {};
    const roomState = stateObj?.state || attrs.room_state || "off";
    const lit =
      this._isOn(e.room_lights) ||
      roomState === "on" ||
      roomState === "cooldown" ||
      roomState === "emergency" ||
      roomState === "faker";
    const occupied = this._isOn(e.occupied) || attrs.occupied === true;
    const autoOn = e.automation
      ? this._isOn(e.automation)
      : attrs.automation_enabled !== false;
    const moodObj = this._state(e.mood);
    const mood = moodObj?.state || attrs.mood || "auto";
    const moodOptions = Array.isArray(moodObj?.attributes?.options)
      ? moodObj.attributes.options
      : this._discovery?.moods || DEFAULT_MOODS;
    const manual =
      roomState === "manual_override" ||
      this._isOn(e.manual_override) ||
      attrs.manual_override === true;
    const snoozed =
      roomState === "snoozed" ||
      this._isOn(e.snoozed) ||
      attrs.snoozed === true;
    const emergency =
      roomState === "emergency" || attrs.emergency_active === true;
    const faker =
      roomState === "faker" || attrs.faker_lit === true;
    const cooldown =
      roomState === "cooldown" || this._isOn(e.cooldown);
    const daylightOk =
      roomState === "suppressed_daylight" ||
      this._isOn(e.daylight_sufficient) ||
      attrs.daylight_sufficient === true;
    const attention = manual || snoozed || emergency;
    const lightInfo = this._managedLightCounts(room);
    const meta = {
      e,
      attrs,
      roomState,
      lit,
      occupied,
      autoOn,
      mood,
      moodOptions,
      manual,
      snoozed,
      emergency,
      faker,
      cooldown,
      daylightOk,
      attention,
      lightInfo,
    };
    meta.brightnessPct = this._roomBrightnessPct(room, meta);
    meta.visual = moodVisual(mood, attrs.circadian_kelvin, emergency);
    return meta;
  }

  _hubMeta(rooms) {
    const hub = this._discovery?.hub;
    const he = hub?.entities || {};
    const statusState = this._state(he.home_status)?.state;
    const statusAttrs = this._state(he.home_status)?.attributes || {};
    const roomMetas = rooms.map((r) => this._roomMeta(r));
    const emergency =
      this._isOn(he.emergency_mode) ||
      statusState === "emergency" ||
      roomMetas.some((m) => m.emergency);
    const faker =
      this._isOn(he.faker_mode) ||
      statusState === "faker" ||
      statusAttrs.faker_mode === true;
    const fakerSummary = statusAttrs.faker_summary || "";
    const night =
      this._isOn(he.night_mode) ||
      statusState === "night" ||
      (roomMetas.length > 0 && roomMetas.every((m) => m.mood === "night"));
    const anyLit =
      this._isOn(he.all_lights) || roomMetas.some((m) => m.lit);
    const anyAuto = he.all_automation
      ? this._isOn(he.all_automation)
      : roomMetas.length === 0 || roomMetas.some((m) => m.autoOn);
    const needsResume = roomMetas.some((m) => m.attention);
    const moodObj = this._state(he.home_mood);
    const homeMood = moodObj?.state || (night ? "night" : "auto");
    const homeMoodOptions = Array.isArray(moodObj?.attributes?.options)
      ? moodObj.attributes.options
      : this._discovery?.moods || DEFAULT_MOODS;
    const litCount = roomMetas.filter((m) => m.lit).length;
    const occCount = roomMetas.filter((m) => m.occupied).length;
    return {
      hub,
      he,
      emergency,
      faker,
      fakerSummary,
      night,
      anyLit,
      anyAuto,
      needsResume,
      homeMood,
      homeMoodOptions,
      litCount,
      occCount,
      totalCount: roomMetas.length,
      status: emergency
        ? "emergency"
        : faker
          ? "faker"
          : night
            ? "night"
            : !anyAuto && roomMetas.length
              ? "paused"
              : "normal",
    };
  }

  _showToast(message) {
    this._toast = message;
    if (this._toastTimer) clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this._toast = "";
      this._render();
    }, 3200);
    this._render();
  }

  async _callService(domain, service, data, trackEntity = null) {
    if (this._demoMode) {
      this._showToast("Preview mode — connect to HA to control lights.");
      return;
    }
    if (!this._hass?.callService) return;
    if (trackEntity) {
      this._busyEntities.add(trackEntity);
      this._render();
    }
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      this._showToast(this._t().actionError(err?.message || String(err)));
    } finally {
      if (trackEntity) {
        this._busyEntities.delete(trackEntity);
        this._render();
      }
    }
  }

  _openMoreInfo(entityId) {
    if (!entityId || this._demoMode) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      }),
    );
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const t = this._t();
    const lang = this._lang();
    const isDark = !!this._hass.themes?.darkMode;
    this.dataset.theme = isDark ? "dark" : "light";
    this.dataset.style = this._config.style === "native" ? "native" : "vivid";

    const openDetails = new Set(
      [...this.shadowRoot.querySelectorAll("details[open]")].map(
        (el) => el.dataset.detailsKey,
      ),
    );
    const allRooms = this._visibleRooms();
    const hubInfo = this._hubMeta(allRooms);
    const metas = allRooms.map((room) => ({ room, meta: this._roomMeta(room) }));
    const litCount = metas.filter((x) => x.meta.lit).length;
    const occCount = metas.filter((x) => x.meta.occupied).length;
    const autoCount = metas.filter((x) => x.meta.autoOn).length;
    const attentionCount = metas.filter((x) => x.meta.attention).length;

    if (this._filter === "attention" && attentionCount === 0) {
      this._filter = "all";
    }

    const layout = this._config.layout || "full";
    const showHub =
      layout === "hub" || (layout === "full" && this._config.show_home_bar);
    const showRooms = layout !== "hub";

    if (!allRooms.length && !hubInfo.hub && showRooms && !this._loading) {
      updateDashboardDOM(
        this.shadowRoot,
        `<style>${CARD_STYLES}</style>
        <div class="card empty-setup">
          <div class="empty-icon">${iconHTML("mdi:lightbulb-auto-outline")}</div>
          <h3>${escapeHTML(t.emptySetupTitle)}</h3>
          <p>${escapeHTML(t.emptySetupBody)}</p>
          <a class="setup-link" href="/config/integrations/integration/lumina_mood">${escapeHTML(t.emptySetupAction)}${iconHTML("mdi:chevron-right")}</a>
        </div>`,
      );
      return;
    }

    const colStyle =
      this._config.columns && this._config.columns !== "auto"
        ? `--cols: ${Number(this._config.columns) || 3};`
        : "";
    const gridClass =
      layout === "room"
        ? "room-grid is-single"
        : `room-grid ${colStyle ? "has-fixed-cols" : ""}`;
    const sectionTitle =
      this._config.title || (layout === "hub" ? t.homeTitle : t.roomsTitle);

    const visibleMetas = metas.filter(({ meta }) => {
      if (layout === "room" || this._filter === "all") return true;
      if (this._filter === "lit") return meta.lit;
      if (this._filter === "occupied") return meta.occupied;
      if (this._filter === "attention") return meta.attention;
      return true;
    });

    const markup = `<style>${CARD_STYLES}</style>
      <div class="card layout-${escapeHTML(layout)}">
        ${showHub ? this._homeBarHTML(hubInfo, t, layout === "hub") : ""}
        ${
          showRooms
            ? `<section class="rooms-section">
                ${
                  layout === "full" && (allRooms.length > 1 || this._config.title)
                    ? `<div class="section-header">
                        <div class="section-title-group">
                          <h2>${escapeHTML(sectionTitle)}</h2>
                          <span class="section-meta">${escapeHTML(t.roomCount(litCount, allRooms.length, occCount, autoCount))}</span>
                        </div>
                        ${
                          this._config.show_filters && allRooms.length > 1
                            ? `<div class="filters" role="group" aria-label="Filter">
                                ${[
                                  ["all", t.filterAll, allRooms.length],
                                  ["lit", t.filterLit, litCount],
                                  ["occupied", t.filterOccupied, occCount],
                                  ...(attentionCount > 0
                                    ? [["attention", t.filterAttention, attentionCount]]
                                    : []),
                                ]
                                  .map(
                                    ([id, label, count]) =>
                                      `<button type="button" data-action="filter" data-filter="${id}" aria-pressed="${this._filter === id}" class="${id === "attention" ? "is-attn" : ""}">${escapeHTML(label)}<small>${count}</small></button>`,
                                  )
                                  .join("")}
                              </div>`
                            : ""
                        }
                      </div>`
                    : ""
                }
                <div class="${gridClass}" style="${colStyle}">
                  ${visibleMetas.map(({ room, meta }, idx) => this._roomHTML(room, meta, idx, t, lang, openDetails)).join("")}
                </div>
                ${
                  visibleMetas.length === 0
                    ? `<p class="empty-filter">${escapeHTML(t.emptyFilter)}</p>`
                    : ""
                }
              </section>`
            : ""
        }
        ${
          this._toast
            ? `<div class="toast" role="status" aria-live="polite"><span>${escapeHTML(this._toast)}</span><button type="button" data-action="dismiss-toast" aria-label="Close">${iconHTML("mdi:close")}</button></div>`
            : ""
        }
      </div>`;

    updateDashboardDOM(this.shadowRoot, markup);
  }

  _homeBarHTML(hubInfo, t, standalone) {
    const emergencyArmed = Date.now() < this._emergencyArmedUntil;
    const emBusy = this._busyEntities.has("hub:emergency");
    const fakerBusy = this._busyEntities.has("hub:faker");
    const lightsBusy = this._busyEntities.has("hub:lights");
    const autoBusy = this._busyEntities.has("hub:auto");
    const nightBusy = this._busyEntities.has("hub:night");
    const activeMood = hubInfo.night ? "night" : hubInfo.homeMood;
    const quickMoods = HOME_QUICK_MOODS.filter((m) =>
      hubInfo.homeMoodOptions.includes(m),
    );
    const extraMoodSelected = !quickMoods.includes(activeMood);

    const statusLabel = hubInfo.emergency
      ? t.homeStatusEmergency
      : hubInfo.faker
        ? hubInfo.fakerSummary || t.homeStatusFaker
        : hubInfo.night
          ? t.homeStatusNight
          : hubInfo.status === "paused"
            ? t.homeStatusPaused
            : t.homeMeta(hubInfo.litCount, hubInfo.totalCount, hubInfo.occCount);

    const stateCls = hubInfo.emergency
      ? "is-emergency"
      : hubInfo.faker
        ? "is-faker"
        : hubInfo.night
          ? "is-night"
          : hubInfo.anyLit
            ? "is-lit-home"
            : "";

    return `<section class="home-bar ${standalone ? "is-standalone" : ""} ${stateCls}">
      ${
        hubInfo.emergency
          ? `<div class="emergency-banner" role="alert">
              <div class="emergency-banner-text">${iconHTML("mdi:alarm-light")}<span>${escapeHTML(t.emergencyBanner)}</span></div>
              <button type="button" class="emergency-end-btn" data-action="hub-emergency" data-focus="hub-emergency-end" ${emBusy ? "aria-busy=true" : ""}>${escapeHTML(t.emergencyEnd)}</button>
            </div>`
          : hubInfo.faker
            ? `<div class="faker-banner" role="status">
                <div class="faker-banner-text">${iconHTML("mdi:incognito")}<span>${escapeHTML(hubInfo.fakerSummary ? `${t.homeStatusFaker} — ${hubInfo.fakerSummary}` : t.fakerBanner)}</span></div>
                <button type="button" class="faker-end-btn" data-action="hub-faker" data-focus="hub-faker-end" ${fakerBusy ? "aria-busy=true" : ""}>${escapeHTML(t.fakerEnd)}</button>
              </div>`
            : ""
      }
      <div class="home-deck-top">
        <div class="home-identity">
          <span class="home-brand-icon ${hubInfo.status}">${iconHTML(hubInfo.emergency ? "mdi:alarm-light" : hubInfo.faker ? "mdi:incognito" : hubInfo.night ? "mdi:weather-night" : "mdi:home-lightbulb-outline")}</span>
          <div class="home-brand-meta">
            <span class="home-brand-name">${escapeHTML(this._config.title && standalone ? this._config.title : hubInfo.hub?.name || t.brand)}</span>
            <span class="home-status-pill ${hubInfo.status}">${escapeHTML(statusLabel)}</span>
          </div>
          ${
            hubInfo.needsResume
              ? `<button type="button" class="util-pill is-resume" data-action="hub-resume" data-focus="hub-resume">
                  ${iconHTML("mdi:auto-fix")}<span>${escapeHTML(t.resumeAll)}</span>
                </button>`
              : ""
          }
        </div>
        <div class="home-utilities">
          <button type="button" class="util-pill ${hubInfo.anyLit ? "is-lit" : ""}" role="switch" aria-checked="${hubInfo.anyLit}" data-action="hub-lights" data-focus="hub-lights" ${lightsBusy ? "aria-busy=true" : ""}>
            ${iconHTML("mdi:lightbulb-group")}<span>${escapeHTML(t.allLights)}</span>
          </button>
          <button type="button" class="util-pill ${hubInfo.anyAuto ? "is-auto" : ""}" role="switch" aria-checked="${hubInfo.anyAuto}" data-action="hub-auto" data-focus="hub-auto" ${autoBusy ? "aria-busy=true" : ""}>
            ${iconHTML("mdi:home-automation")}<span>${escapeHTML(t.allAuto)}</span>
          </button>
          <button type="button" class="util-pill is-faker-btn ${hubInfo.faker ? "is-faker" : ""}" role="switch" aria-checked="${hubInfo.faker}" data-action="hub-faker" data-focus="hub-faker" ${fakerBusy ? "aria-busy=true" : ""}>
            ${iconHTML(hubInfo.faker ? "mdi:incognito" : "mdi:incognito-off")}<span>${escapeHTML(t.faker)}</span>
          </button>
          ${
            !hubInfo.emergency
              ? `<button type="button" class="util-pill is-emergency-btn ${emergencyArmed ? "is-armed" : ""}" data-action="hub-emergency" data-focus="hub-emergency" ${emBusy ? "aria-busy=true" : ""}>
                  ${iconHTML("mdi:alarm-light-outline")}<span>${escapeHTML(emergencyArmed ? t.emergencyConfirm : t.emergency)}</span>
                </button>`
              : ""
          }
        </div>
      </div>
      <div class="home-scene-ribbon" role="group" aria-label="${escapeHTML(t.homeMood)}">
        ${quickMoods
          .map((m) => {
            const isNight = m === "night";
            const active = isNight ? hubInfo.night : activeMood === m;
            return `<button type="button" class="scene-pill ${isNight ? "is-night-pill" : ""} ${active ? "is-active" : ""}" data-action="${isNight ? "hub-night" : "hub-mood-chip"}" data-mood="${escapeHTML(m)}" data-focus="hub-scene-${escapeHTML(m)}" aria-pressed="${active}" ${isNight && nightBusy ? "aria-busy=true" : ""}>
              ${iconHTML(MOOD_ICONS[m] || "mdi:palette-outline")}<span>${escapeHTML(t.moods[m] || m)}</span>
            </button>`;
          })
          .join("")}
        <label class="scene-more ${extraMoodSelected ? "is-active" : ""}" title="${escapeHTML(t.homeMood)}">
          ${iconHTML(extraMoodSelected ? MOOD_ICONS[activeMood] || "mdi:palette-outline" : "mdi:dots-horizontal")}
          <select data-action="hub-mood" data-focus="hub-mood" aria-label="${escapeHTML(t.homeMood)}">
            ${
              !extraMoodSelected
                ? `<option value="" selected disabled>${escapeHTML(t.moreMoods)}</option>`
                : ""
            }
            ${hubInfo.homeMoodOptions
              .map(
                (opt) =>
                  `<option value="${escapeHTML(opt)}" ${extraMoodSelected && activeMood === opt ? "selected" : ""}>${escapeHTML(t.moods[opt] || opt)}</option>`,
              )
              .join("")}
          </select>
        </label>
      </div>
    </section>`;
  }

  _roomHTML(room, meta, idx, t, lang, openDetails) {
    const e = meta.e;
    const roomKey = room.entry_id;
    const colorSlot = idx % 4;
    const icon = pickRoomIcon(room);
    const lightBusy = this._busyEntities.has(e.room_lights || `room:${roomKey}`);
    const autoBusy = this._busyEntities.has(e.automation || `auto:${roomKey}`);

    const kelvin = meta.attrs.circadian_kelvin;
    const statusInfo = this._roomStatusText(meta, kelvin, t);
    const v = meta.visual;

    const luxRaw =
      meta.attrs.smoothed_natural_lux ??
      this._state(e.natural_lux)?.state ??
      null;
    const luxNum =
      luxRaw !== null && luxRaw !== "" && Number.isFinite(Number(luxRaw))
        ? Math.round(Number(luxRaw))
        : null;
    const dfRaw =
      meta.attrs.daylight_factor_pct ??
      this._state(e.daylight_factor)?.state ??
      null;
    const dfNum =
      dfRaw !== null && dfRaw !== "" && Number.isFinite(Number(dfRaw))
        ? Math.round(Number(dfRaw))
        : null;
    const harvestScale = Number(meta.attrs.harvesting_scale);
    const effBriPct = Number(meta.attrs.effective_brightness_pct);
    const isOnOffFull =
      meta.lightInfo.briSamples.length === 0 &&
      Number.isFinite(effBriPct) &&
      effBriPct >= 99;
    const isHarvesting =
      meta.lit &&
      !isOnOffFull &&
      Number.isFinite(harvestScale) &&
      harvestScale > 0 &&
      harvestScale < 0.99;

    const daylightBadge = meta.daylightOk
      ? { label: t.daylightOk, icon: "mdi:white-balance-sunny", cls: "is-pos" }
      : meta.cooldown
        ? { label: t.dimming, icon: "mdi:timer-sand", cls: "is-warn" }
        : isHarvesting
          ? {
              label: t.harvest(Math.round(harvestScale * 100)),
              icon: "mdi:brightness-auto",
              cls: "is-pos",
            }
          : { label: t.dark, icon: "mdi:weather-night", cls: "" };

    const useChips = this._config.mood_style === "chips";
    const selectOptionLabel = (opt) => {
      const base = t.moods[opt] || opt;
      if (opt === "auto" && kelvin) return `${base} · ${kelvin}K`;
      return base;
    };

    const roomStyleVars = [
      `--mood-glow: ${v.glow}`,
      `--mood-bar: ${v.bar}`,
      `--orb-bg: ${v.orbBg}`,
      `--orb-border: ${v.orbBorder}`,
      `--orb-icon: ${v.orbIcon}`,
      `--orb-shadow: ${v.orbShadow}`,
      `--chip-active-bg: ${v.chipBg}`,
      `--chip-active-text: ${v.chipText}`,
    ].join("; ");

    const detailsOpen = openDetails.has(roomKey);

    return `<article class="room color-${colorSlot} ${meta.lit ? "is-lit" : ""} ${meta.emergency ? "is-emergency" : ""} ${meta.faker ? "is-faker" : ""} ${meta.manual ? "is-manual" : ""}" style="${roomStyleVars}" data-room-card="${escapeHTML(roomKey)}">
      <div class="room-heading">
        <span class="room-icon">${iconHTML(icon)}</span>
        <div class="room-title-wrap">
          <h3>${escapeHTML(room.name)}</h3>
          <span class="room-status ${statusInfo.cls}"><i class="status-dot"></i>${escapeHTML(statusInfo.text)}</span>
        </div>
        <button type="button" class="light-button" role="switch" aria-checked="${meta.lit}" aria-busy="${lightBusy}" aria-label="${escapeHTML(room.name)}" data-action="room-light" data-room="${escapeHTML(roomKey)}" data-focus="${escapeHTML(roomKey)}-light" ${!e.room_lights && !e.toggle_lights ? "disabled" : ""}>
          ${iconHTML(meta.lit ? "mdi:lightbulb-on" : "mdi:lightbulb-outline")}
        </button>
      </div>

      <div class="bri-track ${meta.lit ? "is-on" : ""}" aria-hidden="true">
        <i style="width:${meta.brightnessPct}%"></i>
      </div>

      ${this._attentionBarHTML(roomKey, meta, t, lang)}

      <div class="room-main ${useChips ? "is-chips" : ""}">
        ${
          useChips
            ? `<div class="mood-chips" role="group" aria-label="${escapeHTML(t.mood)}">
                ${meta.moodOptions
                  .map(
                    (opt) =>
                      `<button type="button" class="mood-chip" data-action="room-mood-chip" data-room="${escapeHTML(roomKey)}" data-mood="${escapeHTML(opt)}" data-focus="${escapeHTML(roomKey)}-mood-${escapeHTML(opt)}" aria-pressed="${meta.mood === opt}">${iconHTML(MOOD_ICONS[opt] || "mdi:palette-outline")}<span>${escapeHTML(t.moods[opt] || opt)}</span></button>`,
                  )
                  .join("")}
              </div>`
            : `<label class="mood-select">
                <span class="mood-select-icon">${iconHTML(MOOD_ICONS[meta.mood] || "mdi:palette-outline")}</span>
                <select data-action="room-mood" data-room="${escapeHTML(roomKey)}" data-focus="${escapeHTML(roomKey)}-mood" aria-label="${escapeHTML(room.name)}: ${escapeHTML(t.mood)}" ${!e.mood ? "disabled" : ""}>
                  ${meta.moodOptions
                    .map(
                      (opt) =>
                        `<option value="${escapeHTML(opt)}" ${meta.mood === opt ? "selected" : ""}>${escapeHTML(selectOptionLabel(opt))}</option>`,
                    )
                    .join("")}
                </select>
              </label>`
        }
        <div class="room-readings">
          <button type="button" data-action="info" data-entity="${escapeHTML(e.occupied || e.occupancy_sensors || "")}" class="telemetry-pill ${meta.occupied ? "is-occ" : ""}">
            ${meta.occupied ? `<i class="occ-dot"></i>` : iconHTML("mdi:motion-sensor-off")}
            <span>${escapeHTML(meta.occupied ? t.occupied : t.clear)}</span>
          </button>
          <button type="button" data-action="info" data-entity="${escapeHTML(e.natural_lux || e.daylight_factor || "")}" class="telemetry-pill">
            ${iconHTML("mdi:brightness-6")}
            <span>${escapeHTML(luxNum !== null ? `${luxNum} lx` : dfNum !== null ? `${dfNum}%` : "–")}</span>
          </button>
          ${
            meta.attrs.tv_on === true
              ? `<button type="button" data-action="info" data-entity="${escapeHTML(e.active_sensors || e.lighting_state || "")}" class="telemetry-pill is-tv">
                  ${iconHTML("mdi:television")}
                  <span>${escapeHTML(t.tvOn)}</span>
                </button>`
              : ""
          }
          ${
            meta.faker
              ? `<button type="button" data-action="info" data-entity="${escapeHTML(e.lighting_state || "")}" class="telemetry-pill is-faker">
                  ${iconHTML("mdi:incognito")}
                  <span>${escapeHTML(t.stateFaker)}</span>
                </button>`
              : ""
          }
          ${
            meta.attrs.night_locked === true
              ? `<button type="button" data-action="info" data-entity="${escapeHTML(e.night_lock || e.lighting_state || "")}" class="telemetry-pill is-night-lock">
                  ${iconHTML("mdi:lock")}
                  <span>${escapeHTML(t.nightLocked)}</span>
                </button>`
              : ""
          }
        </div>
      </div>

      <div class="room-footer">
        <div class="auto-control">
          <button type="button" class="toggle" role="switch" aria-checked="${meta.autoOn}" aria-busy="${autoBusy}" aria-label="${escapeHTML(room.name)}: ${escapeHTML(t.automation)}" data-action="room-auto" data-room="${escapeHTML(roomKey)}" data-focus="${escapeHTML(roomKey)}-auto" ${!e.automation ? "disabled" : ""}><span></span></button>
          <span>${escapeHTML(t.automation)}</span>
        </div>
        <div class="footer-right">
          ${
            e.snooze_one_hour
              ? `<button type="button" class="mini-snooze" title="${escapeHTML(t.snooze1hTitle)}" data-action="room-button" data-room="${escapeHTML(roomKey)}" data-key="snooze_one_hour" data-focus="${escapeHTML(roomKey)}-snooze">${iconHTML("mdi:sleep")}<span>${escapeHTML(t.snooze1h)}</span></button>`
              : ""
          }
          <button type="button" class="daylight-badge ${daylightBadge.cls}" data-action="info" data-entity="${escapeHTML(e.decision_reason || e.daylight_sufficient || "")}">
            ${iconHTML(daylightBadge.icon)}<span>${escapeHTML(daylightBadge.label)}</span>
          </button>
        </div>
      </div>

      ${this._config.show_details ? this._detailsDrawerHTML(room, meta, t, detailsOpen) : ""}
    </article>`;
  }

  _roomStatusText(meta, kelvin, t) {
    if (meta.emergency) return { text: t.stateEmergency, cls: "is-emergency" };
    if (meta.faker) {
      const simMood = meta.attrs.faker_mood;
      const moodPart = simMood ? ` · ${t.moods[simMood] || simMood}` : "";
      return { text: `${t.stateFaker}${moodPart}`, cls: "is-faker" };
    }
    if (meta.snoozed) return { text: t.stateSnoozed, cls: "is-snoozed" };
    if (meta.manual) return { text: t.stateManual, cls: "is-manual" };
    if (meta.cooldown) return { text: t.stateCooldown, cls: "is-warn" };
    if (meta.lit) {
      const moodPart =
        meta.mood === "auto" && kelvin
          ? `Auto ${kelvin}K`
          : t.moods[meta.mood] || meta.mood;
      const briPart = meta.brightnessPct ? ` · ${meta.brightnessPct}%` : "";
      return { text: `${t.stateOn} · ${moodPart}${briPart}`, cls: "is-on" };
    }
    if (meta.daylightOk) return { text: t.stateSuppressed, cls: "is-pos" };
    return { text: t.stateOff, cls: "" };
  }

  _attentionBarHTML(roomKey, meta, t, lang) {
    if (!meta.attention) return "";
    if (meta.emergency) {
      return `<div class="attention-bar is-emergency">
        <span>${iconHTML("mdi:alarm-light")}${escapeHTML(t.emergencyRoomBanner)}</span>
      </div>`;
    }
    if (meta.snoozed) {
      const until = formatClock(meta.attrs.snooze_until, lang);
      const label = until ? t.snoozedUntil(until) : t.snoozedBanner;
      return `<div class="attention-bar is-snoozed">
        <span>${iconHTML("mdi:sleep")}${escapeHTML(label)}</span>
        ${
          meta.e.resume_auto
            ? `<button type="button" data-action="room-button" data-room="${escapeHTML(roomKey)}" data-key="resume_auto" data-focus="${escapeHTML(roomKey)}-resume">${escapeHTML(t.resume)}</button>`
            : ""
        }
      </div>`;
    }
    return `<div class="attention-bar is-manual">
      <span>${iconHTML("mdi:hand-back-right")}${escapeHTML(t.manualOverrideBanner)}</span>
      ${
        meta.e.resume_auto
          ? `<button type="button" data-action="room-button" data-room="${escapeHTML(roomKey)}" data-key="resume_auto" data-focus="${escapeHTML(roomKey)}-resume">${escapeHTML(t.resume)}</button>`
          : ""
      }
    </div>`;
  }

  _detailsDrawerHTML(room, meta, t, isOpen) {
    const e = meta.e;
    const roomKey = room.entry_id;
    const { onCount, totalCount, lights } = meta.lightInfo;
    const sensors = this._activeSensorsList(room, meta);

    const behaviorSwitches = [
      ["daylight_control", t.daylightControl, "mdi:weather-partly-cloudy"],
      ["daylight_harvesting", t.daylightHarvesting, "mdi:brightness-auto"],
      ["auto_movie", t.autoMovie, "mdi:movie-open-outline"],
      ["door_entry", t.doorEntry, "mdi:door-open"],
      ["night_lock", t.nightLock, "mdi:lock-outline"],
    ].filter(([key]) => !!e[key]);

    const tuningNumbers = [
      ["occupancy_hold", t.occupancyHold, "s"],
      ["cooldown_duration", t.cooldown, "s"],
      ["dark_threshold", t.darkThreshold, "lx"],
      ["bright_threshold", t.brightThreshold, "lx"],
      ["min_on_dwell", t.minOnDwell, "min"],
    ].filter(([key]) => !!e[key]);

    const learnedLux =
      meta.attrs.estimated_light_lux ??
      this._state(e.learned_light_lux)?.state ??
      null;
    const naturalLux =
      meta.attrs.smoothed_natural_lux ??
      this._state(e.natural_lux)?.state ??
      null;
    const dfPct =
      meta.attrs.daylight_factor_pct ??
      this._state(e.daylight_factor)?.state ??
      null;
    const reason = this._state(e.decision_reason)?.state;

    return `<details class="details-drawer" data-details-key="${escapeHTML(roomKey)}" ${isOpen ? "open" : ""}>
      <summary>
        ${iconHTML("mdi:tune-variant")}
        <span>${escapeHTML(t.details)}</span>
        ${
          totalCount > 0
            ? `<span class="summary-badge">${escapeHTML(t.lightsBadge(onCount, totalCount))}</span>`
            : ""
        }
        <span class="chevron">${iconHTML("mdi:chevron-down")}</span>
      </summary>
      <div class="details-body">
        <div class="drawer-block">
          <div class="drawer-label">${escapeHTML(t.managedLights)}</div>
          ${
            lights.length
              ? `<div class="light-chips">
                  ${lights
                    .map((item) => {
                      const live = this._state(item.entity_id);
                      const liveState = live?.state || item.state || "off";
                      const bri =
                        live?.attributes?.brightness != null
                          ? Math.round((live.attributes.brightness * 100) / 255)
                          : item.brightness_pct;
                      const roleBadge =
                        item.role === "primary"
                          ? "P"
                          : item.role === "secondary"
                            ? "S"
                            : "A";
                      const isOn = liveState === "on";
                      const fillPct = isOn ? (bri != null ? Math.max(8, Math.min(100, bri)) : 100) : 0;
                      const stateTxt = isOn && bri != null ? `${bri}%` : liveState;
                      const tvBadge = item.tv_off
                        ? `<span class="tv-off-tag ${meta.attrs.tv_on ? "is-active" : ""}">${escapeHTML(t.tvOff)}</span>`
                        : "";
                      return `<button type="button" class="light-chip ${isOn ? "is-on" : ""}" data-action="info" data-entity="${escapeHTML(item.entity_id)}" data-light-entity="${escapeHTML(item.entity_id)}">
                        <span class="role-badge role-${roleBadge}">${roleBadge}</span>
                        <span class="light-name">${escapeHTML(item.name || item.entity_id)}</span>
                        <span class="light-state">${escapeHTML(stateTxt)}</span>
                        ${tvBadge}
                        <i class="light-chip-bar" style="width:${fillPct}%"></i>
                      </button>`;
                    })
                    .join("")}
                </div>`
              : `<div class="drawer-empty">${escapeHTML(t.noLights)}</div>`
          }
        </div>

        <div class="drawer-block">
          <div class="drawer-label-row">
            <span class="drawer-label">${escapeHTML(t.activeSensors)}</span>
            ${
              sensors.length && e.active_sensors
                ? `<button type="button" class="summary-badge" data-action="info" data-entity="${escapeHTML(e.active_sensors)}">${sensors.length}</button>`
                : ""
            }
          </div>
          ${
            sensors.length
              ? `<div class="sensor-chips">
                  ${sensors
                    .map(
                      (s) =>
                        `<button type="button" class="sensor-chip kind-${escapeHTML(s.kind)} ${s.isActive ? "is-active" : ""} ${!s.available ? "is-unavail" : ""}" data-action="info" data-entity="${escapeHTML(s.entity_id)}" data-sensor-entity="${escapeHTML(s.entity_id)}" title="${escapeHTML(s.entity_id)}">
                          <span class="sensor-kind-badge kind-${escapeHTML(s.kind)}">${iconHTML(s.icon)}</span>
                          <span class="sensor-name">${escapeHTML(s.name)}</span>
                          <span class="sensor-state">${escapeHTML(s.stateText)}</span>
                          ${s.isActive ? `<i class="sensor-chip-bar"></i>` : ""}
                        </button>`,
                    )
                    .join("")}
                </div>`
              : `<div class="drawer-empty">${escapeHTML(t.noSensors)}</div>`
          }
        </div>

        <div class="drawer-block">
          <div class="drawer-label">${escapeHTML(t.quickActions)}</div>
          <div class="quick-actions">
            ${[
              ["previous_mood", t.previousMood, "mdi:undo-variant"],
              ["snooze_one_hour", t.snoozeShort, "mdi:sleep"],
              ["resume_auto", t.resume, "mdi:auto-fix"],
              ["recalibrate_light_offset", t.recalibrate, "mdi:tune-variant"],
            ]
              .filter(([k]) => !!e[k])
              .map(
                ([k, label, ic]) =>
                  `<button type="button" class="action-chip" data-action="room-button" data-room="${escapeHTML(roomKey)}" data-key="${k}" data-focus="${escapeHTML(roomKey)}-btn-${k}">${iconHTML(ic)}<span>${escapeHTML(label)}</span></button>`,
              )
              .join("")}
          </div>
        </div>

        ${
          behaviorSwitches.length
            ? `<div class="drawer-panel">
                <div class="drawer-label">${escapeHTML(t.controls)}</div>
                <div class="switch-grid">
                  ${behaviorSwitches
                    .map(([k, label, ic]) => {
                      const on = this._isOn(e[k]);
                      return `<div class="switch-row">
                        <span class="switch-row-label">${iconHTML(ic)}${escapeHTML(label)}</span>
                        <button type="button" class="toggle is-sm" role="switch" aria-checked="${on}" data-action="room-switch" data-room="${escapeHTML(roomKey)}" data-key="${k}" data-entity="${escapeHTML(e[k])}" data-focus="${escapeHTML(roomKey)}-sw-${k}"><span></span></button>
                      </div>`;
                    })
                    .join("")}
                </div>
              </div>`
            : ""
        }

        ${
          tuningNumbers.length
            ? `<div class="drawer-panel">
                <div class="drawer-label">${escapeHTML(t.tuning)}</div>
                <div class="number-grid">
                  ${tuningNumbers
                    .map(([k, label, unit]) => {
                      const st = this._state(e[k]);
                      const val = isAvailable(st) ? st.state : "";
                      const min = st?.attributes?.min ?? 0;
                      const max = st?.attributes?.max ?? 1800;
                      const step = st?.attributes?.step ?? 1;
                      return `<label class="num-field">
                        <span>${escapeHTML(label)}</span>
                        <div>
                          <input type="number" data-action="room-number" data-room="${escapeHTML(roomKey)}" data-key="${k}" data-entity="${escapeHTML(e[k])}" data-focus="${escapeHTML(roomKey)}-num-${k}" min="${min}" max="${max}" step="${step}" value="${escapeHTML(val)}">
                          <small>${escapeHTML(unit)}</small>
                        </div>
                      </label>`;
                    })
                    .join("")}
                </div>
              </div>`
            : ""
        }

        <div class="drawer-block">
          <div class="kpi-grid">
            <div class="kpi-tile"><span>${escapeHTML(t.effectiveLux)}</span><strong>${naturalLux != null ? `${Math.round(Number(naturalLux))} lx` : "–"}</strong></div>
            <div class="kpi-tile"><span>${escapeHTML(t.learnedOffset)}</span><strong>${learnedLux != null ? `+${Number(learnedLux).toFixed(1)} lx` : "–"}</strong></div>
            <div class="kpi-tile"><span>${escapeHTML(t.daylightFactor)}</span><strong>${dfPct != null ? `${Math.round(Number(dfPct))}%` : "–"}</strong></div>
          </div>
          <div class="diag-footer">
            <span class="diag-reason"><strong>${escapeHTML(t.decisionReason)}:</strong> ${escapeHTML(formatReason(reason, t))}</span>
            ${
              e.lighting_state
                ? `<button type="button" class="diag-link" data-action="info" data-entity="${escapeHTML(e.lighting_state)}">${iconHTML("mdi:chart-box-outline")}<span>${escapeHTML(t.diagnostics)}</span>${iconHTML("mdi:chevron-right")}</button>`
                : ""
            }
          </div>
        </div>
      </div>
    </details>`;
  }

  async _onClick(event) {
    const el = event.target.closest("[data-action]");
    if (!el || el.disabled) return;
    const { action, entity, room: roomId, key } = el.dataset;

    if (action === "dismiss-toast") {
      this._toast = "";
      this._render();
      return;
    }
    if (action === "info") {
      this._openMoreInfo(entity);
      return;
    }
    if (action === "filter") {
      this._filter = el.dataset.filter || "all";
      this._render();
      return;
    }

    const allRooms = this._visibleRooms();
    const hubInfo = this._hubMeta(allRooms);

    if (action === "hub-night") {
      const next = !hubInfo.night;
      if (hubInfo.he.night_mode) {
        await this._callService(
          "switch",
          next ? "turn_on" : "turn_off",
          { entity_id: hubInfo.he.night_mode },
          "hub:night",
        );
      } else {
        await this._callService(
          "lumina_mood",
          "set_night_mode",
          { enabled: next },
          "hub:night",
        );
      }
      return;
    }

    if (action === "hub-mood-chip" && el.dataset.mood) {
      const option = el.dataset.mood;
      if (hubInfo.he.home_mood) {
        await this._callService("select", "select_option", {
          entity_id: hubInfo.he.home_mood,
          option,
        });
      } else {
        await this._callService("lumina_mood", "set_mood", { mood: option });
      }
      return;
    }

    if (action === "hub-faker") {
      const next = !hubInfo.faker;
      if (hubInfo.he.faker_mode) {
        await this._callService(
          "switch",
          next ? "turn_on" : "turn_off",
          { entity_id: hubInfo.he.faker_mode },
          "hub:faker",
        );
      } else {
        await this._callService(
          "lumina_mood",
          "set_faker_mode",
          { enabled: next },
          "hub:faker",
        );
      }
      return;
    }

    if (action === "hub-emergency") {
      if (hubInfo.emergency) {
        this._emergencyArmedUntil = 0;
        if (this._emergencyTimer) clearTimeout(this._emergencyTimer);
        if (hubInfo.he.emergency_mode) {
          await this._callService(
            "switch",
            "turn_off",
            { entity_id: hubInfo.he.emergency_mode },
            "hub:emergency",
          );
        } else {
          await this._callService(
            "lumina_mood",
            "set_emergency",
            { enabled: false },
            "hub:emergency",
          );
        }
        return;
      }
      if (Date.now() >= this._emergencyArmedUntil) {
        this._emergencyArmedUntil = Date.now() + 4000;
        if (this._emergencyTimer) clearTimeout(this._emergencyTimer);
        this._emergencyTimer = setTimeout(() => {
          this._emergencyArmedUntil = 0;
          this._render();
        }, 4050);
        this._render();
        return;
      }
      this._emergencyArmedUntil = 0;
      if (this._emergencyTimer) clearTimeout(this._emergencyTimer);
      if (hubInfo.he.emergency_mode) {
        await this._callService(
          "switch",
          "turn_on",
          { entity_id: hubInfo.he.emergency_mode },
          "hub:emergency",
        );
      } else {
        await this._callService(
          "lumina_mood",
          "set_emergency",
          { enabled: true },
          "hub:emergency",
        );
      }
      return;
    }

    if (action === "hub-lights") {
      const next = !hubInfo.anyLit;
      if (hubInfo.he.all_lights) {
        await this._callService(
          "switch",
          next ? "turn_on" : "turn_off",
          { entity_id: hubInfo.he.all_lights },
          "hub:lights",
        );
      } else {
        const ids = allRooms.map((r) => r.entities?.room_lights).filter(Boolean);
        if (ids.length) {
          await this._callService(
            "switch",
            next ? "turn_on" : "turn_off",
            { entity_id: ids },
            "hub:lights",
          );
        }
      }
      return;
    }

    if (action === "hub-auto") {
      const next = !hubInfo.anyAuto;
      if (hubInfo.he.all_automation) {
        await this._callService(
          "switch",
          next ? "turn_on" : "turn_off",
          { entity_id: hubInfo.he.all_automation },
          "hub:auto",
        );
      } else {
        const ids = allRooms.map((r) => r.entities?.automation).filter(Boolean);
        if (ids.length) {
          await this._callService(
            "switch",
            next ? "turn_on" : "turn_off",
            { entity_id: ids },
            "hub:auto",
          );
        }
      }
      return;
    }

    if (action === "hub-resume") {
      if (hubInfo.he.resume_auto_all) {
        await this._callService("button", "press", {
          entity_id: hubInfo.he.resume_auto_all,
        });
      } else {
        await this._callService("lumina_mood", "resume_auto", {});
      }
      return;
    }

    const room = allRooms.find((r) => r.entry_id === roomId);
    if (!room) return;
    const e = room.entities || {};

    if (action === "room-light") {
      if (e.room_lights) {
        await this._callService(
          "switch",
          this._isOn(e.room_lights) ? "turn_off" : "turn_on",
          { entity_id: e.room_lights },
          e.room_lights,
        );
      } else if (e.toggle_lights) {
        await this._callService(
          "button",
          "press",
          { entity_id: e.toggle_lights },
          `room:${roomId}`,
        );
      }
      return;
    }

    if (action === "room-auto" && e.automation) {
      await this._callService(
        "switch",
        this._isOn(e.automation) ? "turn_off" : "turn_on",
        { entity_id: e.automation },
        e.automation,
      );
      return;
    }

    if (action === "room-mood-chip" && e.mood && el.dataset.mood) {
      await this._callService(
        "select",
        "select_option",
        { entity_id: e.mood, option: el.dataset.mood },
        e.mood,
      );
      return;
    }

    if (action === "room-button" && e[key]) {
      await this._callService("button", "press", { entity_id: e[key] });
      return;
    }

    if (action === "room-switch" && e[key]) {
      await this._callService(
        "switch",
        this._isOn(e[key]) ? "turn_off" : "turn_on",
        { entity_id: e[key] },
        e[key],
      );
    }
  }

  async _onChange(event) {
    const target = event.target;
    const action = target?.dataset?.action;
    if (!action) return;

    const allRooms = this._visibleRooms();
    const hubInfo = this._hubMeta(allRooms);

    if (action === "hub-mood") {
      const option = target.value;
      if (!option) return;
      if (hubInfo.he.home_mood) {
        await this._callService("select", "select_option", {
          entity_id: hubInfo.he.home_mood,
          option,
        });
      } else {
        await this._callService("lumina_mood", "set_mood", { mood: option });
      }
      return;
    }

    if (action === "room-mood") {
      const room = allRooms.find((r) => r.entry_id === target.dataset.room);
      if (room?.entities?.mood) {
        await this._callService("select", "select_option", {
          entity_id: room.entities.mood,
          option: target.value,
        });
      }
      return;
    }

    if (action === "room-number" && target.dataset.entity) {
      const val = Number(target.value);
      if (Number.isFinite(val)) {
        await this._callService("number", "set_value", {
          entity_id: target.dataset.entity,
          value: val,
        });
      }
    }
  }
}

class LuminaMoodCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._rooms = [];
    this._loaded = false;
    this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
    this.shadowRoot.addEventListener("input", (e) => {
      if (e.target.dataset.field === "title") this._onChange(e, true);
    });
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._loaded) {
      this._loaded = true;
      this._fetchRooms();
    }
    this._render();
  }

  async _fetchRooms() {
    try {
      if (typeof this._hass?.callWS === "function") {
        const payload = await this._hass.callWS({ type: WS_GET_ROOMS });
        this._rooms = payload?.rooms || [];
      } else {
        this._rooms = discoverFromStates(this._hass).rooms;
      }
    } catch (_err) {
      this._rooms = discoverFromStates(this._hass).rooms;
    }
    this._render();
  }

  _t() {
    const lang = String(this._hass?.language || "en").toLowerCase();
    return lang.startsWith("de") ? TEXT.de.editor : TEXT.en.editor;
  }

  _emit(next, skipRender = false) {
    const clean = { ...next };
    if (clean.layout === "full") delete clean.layout;
    if (!clean.room || clean.layout !== "room") delete clean.room;
    if (!Array.isArray(clean.rooms) || !clean.rooms.length) delete clean.rooms;
    if (!clean.title) delete clean.title;
    if (clean.style === "vivid") delete clean.style;
    if (clean.mood_style === "select") delete clean.mood_style;
    if (clean.language === "auto") delete clean.language;
    if (clean.columns === "auto") delete clean.columns;
    if (clean.show_home_bar !== false) delete clean.show_home_bar;
    if (clean.show_filters !== false) delete clean.show_filters;
    if (clean.show_details !== false) delete clean.show_details;
    this._config = clean;
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: clean },
        bubbles: true,
        composed: true,
      }),
    );
    if (!skipRender) this._render();
  }

  _onChange(event, skipRender = false) {
    const el = event.target;
    const field = el.dataset.field;
    if (!field) return;
    const next = { ...this._config };
    if (field === "rooms") {
      const checked = [
        ...this.shadowRoot.querySelectorAll('input[data-field="rooms"]:checked'),
      ].map((n) => n.value);
      next.rooms = checked;
    } else if (el.type === "checkbox") {
      next[field] = el.checked;
    } else if (field === "columns") {
      next.columns = el.value === "auto" ? "auto" : Number(el.value);
    } else {
      next[field] = el.value;
    }
    this._emit(next, skipRender);
  }

  _render() {
    const t = this._t();
    const cfg = this._config || {};
    const layout = cfg.layout || "full";
    const style = cfg.style || "vivid";
    const moodStyle = cfg.mood_style || "select";
    const language = cfg.language || "auto";
    const columns = cfg.columns || "auto";
    const selectedRooms = new Set(Array.isArray(cfg.rooms) ? cfg.rooms : []);

    this.shadowRoot.innerHTML = `<style>
      :host { display: block; font: 14px/1.4 var(--paper-font-body1_-_font-family, "Avenir Next", "Segoe UI", sans-serif); color: var(--primary-text-color, #202124); }
      .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
      .full { grid-column: 1 / -1; }
      label.field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; font-weight: 500; color: var(--secondary-text-color, #4b5563); }
      select, input[type="text"] { font: inherit; font-size: 13px; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--divider-color, #d5dce7); background: var(--card-background-color, #fff); color: var(--primary-text-color, #202124); }
      input[type="checkbox"] { accent-color: var(--primary-color, #1967d2); }
      .toggles { display: flex; flex-direction: column; gap: 8px; padding-top: 4px; }
      .check { display: flex; align-items: center; gap: 8px; font-size: 13px; cursor: pointer; }
      .rooms-list { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
      .rooms-list .check { padding: 6px 10px; border: 1px solid var(--divider-color, #d5dce7); border-radius: 8px; }
      .hint { font-size: 12px; color: var(--secondary-text-color, #6b7280); margin: 0; }
      @media (max-width: 520px) { .grid { grid-template-columns: 1fr; } }
    </style>
    <div class="grid">
      <label class="field">
        <span>${escapeHTML(t.layout)}</span>
        <select data-field="layout">
          <option value="full" ${layout === "full" ? "selected" : ""}>${escapeHTML(t.layoutFull)}</option>
          <option value="room" ${layout === "room" ? "selected" : ""}>${escapeHTML(t.layoutRoom)}</option>
          <option value="hub" ${layout === "hub" ? "selected" : ""}>${escapeHTML(t.layoutHub)}</option>
        </select>
      </label>
      <label class="field">
        <span>${escapeHTML(t.style)}</span>
        <select data-field="style">
          <option value="vivid" ${style === "vivid" ? "selected" : ""}>${escapeHTML(t.styleVivid)}</option>
          <option value="native" ${style === "native" ? "selected" : ""}>${escapeHTML(t.styleNative)}</option>
        </select>
      </label>
      ${
        layout === "room"
          ? `<label class="field full">
              <span>${escapeHTML(t.room)}</span>
              <select data-field="room">
                ${
                  this._rooms.length
                    ? this._rooms
                        .map(
                          (r) =>
                            `<option value="${escapeHTML(r.entry_id)}" ${cfg.room === r.entry_id ? "selected" : ""}>${escapeHTML(r.name)}</option>`,
                        )
                        .join("")
                    : `<option value="">${escapeHTML(t.noRooms)}</option>`
                }
              </select>
            </label>`
          : ""
      }
      ${
        layout === "full"
          ? `<div class="field full">
              <span>${escapeHTML(t.roomsFilter)}</span>
              ${
                this._rooms.length
                  ? `<div class="rooms-list">${this._rooms
                      .map(
                        (r) =>
                          `<label class="check"><input type="checkbox" data-field="rooms" value="${escapeHTML(r.entry_id)}" ${selectedRooms.has(r.entry_id) ? "checked" : ""}><span>${escapeHTML(r.name)}</span></label>`,
                      )
                      .join("")}</div>`
                  : `<p class="hint">${escapeHTML(t.noRooms)}</p>`
              }
            </div>`
          : ""
      }
      <label class="field full">
        <span>${escapeHTML(t.title)}</span>
        <input type="text" data-field="title" value="${escapeHTML(cfg.title || "")}" placeholder="${escapeHTML(t.titlePlaceholder)}">
      </label>
      <label class="field">
        <span>${escapeHTML(t.moodStyle)}</span>
        <select data-field="mood_style">
          <option value="select" ${moodStyle === "select" ? "selected" : ""}>${escapeHTML(t.moodSelect)}</option>
          <option value="chips" ${moodStyle === "chips" ? "selected" : ""}>${escapeHTML(t.moodChips)}</option>
        </select>
      </label>
      <label class="field">
        <span>${escapeHTML(t.language)}</span>
        <select data-field="language">
          <option value="auto" ${language === "auto" ? "selected" : ""}>${escapeHTML(t.langAuto)}</option>
          <option value="de" ${language === "de" ? "selected" : ""}>Deutsch</option>
          <option value="en" ${language === "en" ? "selected" : ""}>English</option>
        </select>
      </label>
      ${
        layout === "full"
          ? `<label class="field">
              <span>${escapeHTML(t.columns)}</span>
              <select data-field="columns">
                <option value="auto" ${columns === "auto" ? "selected" : ""}>${escapeHTML(t.colAuto)}</option>
                ${[1, 2, 3, 4]
                  .map(
                    (n) =>
                      `<option value="${n}" ${Number(columns) === n ? "selected" : ""}>${n}</option>`,
                  )
                  .join("")}
              </select>
            </label>`
          : ""
      }
      <div class="toggles full">
        ${
          layout === "full"
            ? `<label class="check"><input type="checkbox" data-field="show_home_bar" ${cfg.show_home_bar !== false ? "checked" : ""}><span>${escapeHTML(t.showHomeBar)}</span></label>
               <label class="check"><input type="checkbox" data-field="show_filters" ${cfg.show_filters !== false ? "checked" : ""}><span>${escapeHTML(t.showFilters)}</span></label>`
            : ""
        }
        ${
          layout !== "hub"
            ? `<label class="check"><input type="checkbox" data-field="show_details" ${cfg.show_details !== false ? "checked" : ""}><span>${escapeHTML(t.showDetails)}</span></label>`
            : ""
        }
      </div>
    </div>`;
  }
}

const CARD_STYLES = `
  :host {
    --bg: #ffffff;
    --surface: #ffffff;
    --raised: #f1f5fb;
    --control-bg: rgba(255, 255, 255, 0.78);
    --panel-inset: rgba(15, 23, 42, 0.035);
    --line: rgba(15, 23, 42, 0.10);
    --line-strong: rgba(15, 23, 42, 0.16);
    --text: #111827;
    --muted: #526071;
    --accent: #1967d2;
    --google-blue: #4285f4;
    --google-green: #34a853;
    --google-yellow: #fbbc05;
    --google-red: #ea4335;
    --indigo: #4f46e5;
    --warm-text: #9a5b00;
    --pos-text: #15803d;
    --on-accent: #ffffff;
    --shadow-card: 0 1px 2px rgba(15, 23, 42, 0.04), 0 6px 18px -8px rgba(15, 23, 42, 0.08);
    --shadow-lit: 0 2px 6px rgba(15, 23, 42, 0.04), 0 12px 28px -10px var(--mood-glow, rgba(251, 188, 5, 0.30));
    display: block;
    container-type: inline-size;
    color-scheme: light;
    font: 14px/1.45 "Avenir Next", "Segoe UI", system-ui, -apple-system, sans-serif;
    color: var(--text);
  }
  :host([data-theme="dark"]) {
    color-scheme: dark;
    --bg: #14171d;
    --surface: #1a202c;
    --raised: #232b3a;
    --control-bg: rgba(15, 23, 42, 0.48);
    --panel-inset: rgba(255, 255, 255, 0.035);
    --line: rgba(148, 163, 184, 0.16);
    --line-strong: rgba(148, 163, 184, 0.28);
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #60a5fa;
    --indigo: #818cf8;
    --warm-text: #fbbf24;
    --pos-text: #4ade80;
    --on-accent: #0b1220;
    --shadow-card: 0 2px 10px rgba(0, 0, 0, 0.24);
    --shadow-lit: 0 4px 12px rgba(0, 0, 0, 0.28), 0 12px 30px -10px var(--mood-glow, rgba(251, 191, 36, 0.28));
  }
  :host([data-style="native"]) {
    --bg: var(--ha-card-background, var(--card-background-color, #ffffff));
    --surface: var(--ha-card-background, var(--card-background-color, #ffffff));
    --raised: var(--secondary-background-color, #f1f5f9);
    --control-bg: var(--secondary-background-color, #f1f5f9);
    --panel-inset: rgba(127, 127, 127, 0.06);
    --line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --line-strong: var(--divider-color, rgba(0, 0, 0, 0.2));
    --text: var(--primary-text-color, #202124);
    --muted: var(--secondary-text-color, #4b5563);
    --accent: var(--primary-color, #03a9f4);
  }
  * { box-sizing: border-box; }
  button, select, input { font: inherit; color: inherit; }
  button { cursor: pointer; border: 0; background: transparent; }
  button:disabled, select:disabled { opacity: 0.45; cursor: default; }
  button:focus-visible, select:focus-visible, input:focus-visible, summary:focus-visible, a:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  ha-icon {
    --mdc-icon-size: 18px;
    width: 18px;
    height: 18px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .card { position: relative; color: var(--text); }

  /* Whole-Home Control Deck */
  .home-bar {
    position: relative;
    overflow: hidden;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 18px;
    padding: 13px 14px 12px;
    margin-bottom: 18px;
    box-shadow: var(--shadow-card);
    transition: background 0.25s, border-color 0.25s;
  }
  .home-bar.is-standalone { margin-bottom: 0; }
  .home-bar.is-lit-home {
    background:
      radial-gradient(ellipse 65% 85% at 12% 0%, rgba(251, 188, 5, 0.12), transparent 70%),
      var(--surface);
  }
  .home-bar.is-night {
    background:
      radial-gradient(ellipse 70% 95% at 18% 0%, rgba(79, 70, 229, 0.18), transparent 72%),
      var(--surface);
    border-color: color-mix(in srgb, var(--indigo) 38%, var(--line));
  }
  .home-bar.is-emergency {
    background:
      radial-gradient(ellipse 80% 100% at 50% 0%, rgba(239, 68, 68, 0.18), transparent 72%),
      var(--surface);
    border-color: var(--google-red);
  }
  .home-bar.is-faker {
    background:
      radial-gradient(ellipse 75% 95% at 22% 0%, rgba(13, 148, 136, 0.18), transparent 72%),
      var(--surface);
    border-color: color-mix(in srgb, #0d9488 48%, var(--line));
  }
  .faker-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 12px;
    margin-bottom: 10px;
    border-radius: 11px;
    background: linear-gradient(90deg, #0f766e, #0d9488);
    color: #ffffff;
    font-weight: 600;
    font-size: 12.5px;
    box-shadow: 0 4px 14px rgba(13, 148, 136, 0.28);
  }
  .faker-banner-text { display: flex; align-items: center; gap: 8px; min-width: 0; }
  .faker-banner-text span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .faker-end-btn {
    padding: 6px 13px;
    border-radius: 8px;
    background: #ffffff;
    color: #0f766e;
    font-size: 12px;
    font-weight: 700;
    min-height: 32px;
    white-space: nowrap;
  }
  .emergency-banner {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 12px;
    margin-bottom: 10px;
    border-radius: 11px;
    background: linear-gradient(90deg, #dc2626, #ef4444);
    color: #ffffff;
    font-weight: 600;
    font-size: 12.5px;
    box-shadow: 0 4px 14px rgba(220, 38, 38, 0.30);
    animation: lumina-pulse 2s ease-in-out infinite;
  }
  .emergency-banner-text { display: flex; align-items: center; gap: 8px; }
  .emergency-end-btn {
    padding: 6px 13px;
    border-radius: 8px;
    background: #ffffff;
    color: #b91c1c;
    font-size: 12px;
    font-weight: 700;
    min-height: 32px;
    white-space: nowrap;
  }
  @keyframes lumina-pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.88; }
  }

  .home-deck-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
  }
  .home-identity {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    flex-wrap: wrap;
  }
  .home-brand-icon {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border-radius: 11px;
    background: color-mix(in srgb, var(--google-blue) 14%, var(--surface));
    color: var(--accent);
    border: 1px solid color-mix(in srgb, var(--google-blue) 22%, transparent);
    flex-shrink: 0;
  }
  .home-brand-icon.night {
    background: color-mix(in srgb, var(--indigo) 18%, var(--surface));
    color: var(--indigo);
    border-color: color-mix(in srgb, var(--indigo) 30%, transparent);
  }
  .home-brand-icon.emergency {
    background: #ef4444;
    color: #ffffff;
    border-color: #dc2626;
  }
  .home-brand-icon.faker {
    background: color-mix(in srgb, #0d9488 18%, var(--surface));
    color: #0f766e;
    border-color: color-mix(in srgb, #0d9488 38%, transparent);
  }
  :host([data-theme="dark"]) .home-brand-icon.faker { color: #2dd4bf; }
  .home-brand-meta {
    display: flex;
    flex-direction: column;
    gap: 1px;
    min-width: 0;
  }
  .home-brand-name {
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.2px;
    line-height: 1.2;
    white-space: nowrap;
  }
  .home-status-pill {
    font-size: 11.5px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .home-status-pill.night { color: var(--indigo); font-weight: 600; }
  .home-status-pill.faker { color: #0f766e; font-weight: 600; }
  :host([data-theme="dark"]) .home-status-pill.faker { color: #2dd4bf; }
  .home-status-pill.emergency { color: #dc2626; font-weight: 700; }

  .home-utilities {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }
  .util-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 34px;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--line);
    background: var(--raised);
    color: var(--text);
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
    transition: transform 0.12s, background-color 0.15s, border-color 0.15s, box-shadow 0.15s;
  }
  .util-pill:active:not(:disabled),
  .scene-pill:active:not(:disabled),
  .light-button:active:not(:disabled) {
    transform: scale(0.95);
  }
  .util-pill ha-icon { --mdc-icon-size: 15px; width: 15px; height: 15px; color: var(--muted); }
  .util-pill:hover:not(:disabled) { border-color: var(--line-strong); }
  .util-pill.is-lit {
    background: linear-gradient(145deg, #fde68a, #fbbf24);
    border-color: #d97706;
    color: #231700;
    box-shadow: 0 2px 10px rgba(251, 191, 36, 0.28);
  }
  .util-pill.is-lit ha-icon { color: #231700; }
  .util-pill.is-auto {
    background: color-mix(in srgb, var(--google-green) 14%, var(--surface));
    border-color: color-mix(in srgb, var(--google-green) 42%, var(--line));
    color: var(--pos-text);
  }
  .util-pill.is-auto ha-icon { color: var(--pos-text); }
  .util-pill.is-resume {
    background: color-mix(in srgb, var(--accent) 14%, var(--surface));
    border-color: color-mix(in srgb, var(--accent) 55%, var(--line));
    color: var(--accent);
    min-height: 30px;
    padding: 4px 10px;
    font-size: 11.5px;
  }
  .util-pill.is-resume ha-icon { color: var(--accent); --mdc-icon-size: 13px; width: 13px; height: 13px; }
  .util-pill.is-faker-btn.is-faker {
    background: linear-gradient(135deg, #0f766e, #0d9488);
    border-color: #0f766e;
    color: #ffffff;
    box-shadow: 0 2px 10px rgba(13, 148, 136, 0.28);
  }
  .util-pill.is-faker-btn.is-faker ha-icon { color: #ffffff; }
  .util-pill.is-emergency-btn {
    background: transparent;
    border-color: color-mix(in srgb, var(--google-red) 48%, var(--line));
    color: #c5221f;
  }
  :host([data-theme="dark"]) .util-pill.is-emergency-btn { color: #f87171; }
  .util-pill.is-emergency-btn ha-icon { color: currentColor; }
  .util-pill.is-emergency-btn.is-armed {
    background: #ef4444;
    border-color: #dc2626;
    color: #ffffff;
    box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.24);
  }

  /* Row 2: One-Tap Home Scene Ribbon */
  .home-scene-ribbon {
    display: flex;
    align-items: center;
    gap: 5px;
    margin-top: 11px;
    padding-top: 10px;
    border-top: 1px solid var(--line);
    flex-wrap: wrap;
  }
  .scene-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 32px;
    padding: 4px 10px;
    border-radius: 999px;
    border: 1px solid transparent;
    background: var(--panel-inset);
    color: var(--muted);
    font-size: 12px;
    font-weight: 550;
    white-space: nowrap;
    transition: transform 0.12s, background-color 0.15s, color 0.15s, border-color 0.15s, box-shadow 0.15s;
  }
  .scene-pill ha-icon { --mdc-icon-size: 14px; width: 14px; height: 14px; }
  .scene-pill:hover:not(:disabled) {
    background: var(--raised);
    color: var(--text);
    border-color: var(--line);
  }
  .scene-pill.is-active {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--on-accent);
    font-weight: 650;
    box-shadow: 0 2px 10px color-mix(in srgb, var(--accent) 30%, transparent);
  }
  .scene-pill.is-night-pill.is-active {
    background: linear-gradient(135deg, #4f46e5, #6366f1);
    border-color: #4338ca;
    color: #ffffff;
    box-shadow: 0 2px 12px rgba(79, 70, 229, 0.36);
  }
  .scene-more {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    min-height: 32px;
    padding: 4px 8px;
    border-radius: 999px;
    border: 1px dashed var(--line-strong);
    color: var(--muted);
    font-size: 12px;
    font-weight: 550;
    cursor: pointer;
    margin-left: auto;
  }
  .scene-more ha-icon { --mdc-icon-size: 14px; width: 14px; height: 14px; }
  .scene-more.is-active {
    border-style: solid;
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 12%, var(--surface));
    color: var(--accent);
  }
  .scene-more select {
    border: 0;
    background: transparent;
    padding: 0;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    color: inherit;
    max-width: 82px;
  }
  .scene-more option { background: var(--surface); color: var(--text); }

  /* Section Header & Filters */
  .section-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    flex-wrap: wrap;
    gap: 10px;
    margin: 2px 0 12px;
  }
  .section-header h2 {
    margin: 0;
    font-size: 19px;
    font-weight: 680;
    letter-spacing: -0.3px;
    color: var(--primary-text-color, var(--text));
  }
  .section-meta {
    display: block;
    font-size: 12px;
    color: var(--secondary-text-color, var(--muted));
    margin-top: 1px;
    font-variant-numeric: tabular-nums;
  }
  .filters {
    display: flex;
    gap: 2px;
    padding: 3px;
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 12px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  }
  .filters button {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-height: 32px;
    padding: 5px 10px;
    border-radius: 9px;
    color: var(--muted);
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
    transition: background-color 0.15s, color 0.15s;
  }
  .filters button small { font-size: 11px; opacity: 0.78; font-variant-numeric: tabular-nums; }
  .filters button[aria-pressed="true"] {
    background: var(--accent);
    color: var(--on-accent);
  }
  .filters button.is-attn:not([aria-pressed="true"]) { color: var(--warm-text); }

  /* Room Grid */
  .room-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    align-items: start;
  }
  .room-grid.has-fixed-cols {
    grid-template-columns: repeat(var(--cols, 3), minmax(0, 1fr));
  }
  .room-grid.is-single {
    grid-template-columns: minmax(0, 1fr);
  }

  /* Elevated Luminous Room Card */
  .room {
    --room-color: var(--google-blue);
    --room-icon-ink: #1d4ed8;
    position: relative;
    min-width: 0;
    background:
      linear-gradient(165deg, color-mix(in srgb, var(--room-color) 11%, var(--surface)) 0%, var(--surface) 58%);
    border: 1px solid var(--line);
    border-radius: 18px;
    padding: 15px 15px 0;
    overflow: hidden;
    box-shadow: var(--shadow-card);
    transition: border-color 0.22s, box-shadow 0.22s, background 0.22s;
  }
  .room::before {
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    height: 3.5px;
    background: var(--room-color);
    opacity: 0.92;
  }
  .room.color-1 { --room-color: var(--google-green); --room-icon-ink: #15803d; }
  .room.color-2 { --room-color: var(--google-yellow); --room-icon-ink: #b45309; }
  .room.color-3 { --room-color: var(--google-red); --room-icon-ink: #b91c1c; }
  :host([data-theme="dark"]) .room {
    --room-icon-ink: color-mix(in srgb, var(--room-color) 78%, #ffffff);
    background:
      linear-gradient(165deg, color-mix(in srgb, var(--room-color) 16%, var(--surface)) 0%, var(--surface) 60%);
  }
  :host([data-style="native"]) .room {
    background: var(--surface);
    border: 1px solid var(--line);
  }
  .room.is-lit {
    background:
      radial-gradient(circle at 92% 16%, var(--mood-glow, rgba(251, 188, 5, 0.28)) 0%, transparent 56%),
      linear-gradient(165deg, color-mix(in srgb, var(--room-color) 11%, var(--surface)) 0%, var(--surface) 60%);
    border-color: color-mix(in srgb, var(--orb-border, #f59e0b) 40%, var(--line));
    box-shadow: var(--shadow-lit);
  }
  .room.is-emergency {
    border-color: #ef4444;
    box-shadow: 0 0 0 1px #ef4444, 0 10px 26px -8px rgba(239, 68, 68, 0.36);
  }
  .room.is-emergency::before { background: #ef4444; }
  .room.is-faker {
    border-color: color-mix(in srgb, #0d9488 55%, var(--line));
  }
  .room.is-faker::before { background: #0d9488; }

  .room-heading {
    position: relative;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .room-icon {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border-radius: 12px;
    background: color-mix(in srgb, var(--room-color) 16%, var(--surface));
    border: 1px solid color-mix(in srgb, var(--room-color) 28%, transparent);
    color: var(--room-icon-ink);
    flex-shrink: 0;
  }
  :host([data-theme="dark"]) .room-icon {
    background: color-mix(in srgb, var(--room-color) 22%, transparent);
    border-color: color-mix(in srgb, var(--room-color) 36%, transparent);
  }
  .room-icon ha-icon { --mdc-icon-size: 20px; width: 20px; height: 20px; }
  .room-title-wrap { flex: 1; min-width: 0; }
  .room-title-wrap h3 {
    margin: 0;
    font-size: 15.5px;
    font-weight: 660;
    letter-spacing: -0.2px;
    line-height: 1.25;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .room-status {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    color: var(--muted);
    margin-top: 2px;
    font-variant-numeric: tabular-nums;
  }
  .status-dot {
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--muted);
    opacity: 0.45;
  }
  .room-status.is-on { color: var(--warm-text); font-weight: 600; }
  .room-status.is-on .status-dot {
    background: var(--orb-border, #f59e0b);
    opacity: 1;
    box-shadow: 0 0 0 3px var(--mood-glow, rgba(251, 191, 36, 0.25));
  }
  .room-status.is-pos { color: var(--pos-text); }
  .room-status.is-pos .status-dot { background: var(--google-green); opacity: 1; }
  .room-status.is-manual, .room-status.is-warn { color: var(--warm-text); font-weight: 550; }
  .room-status.is-manual .status-dot, .room-status.is-warn .status-dot { background: #f59e0b; opacity: 1; }
  .room-status.is-snoozed { color: var(--indigo); font-weight: 550; }
  .room-status.is-snoozed .status-dot { background: var(--indigo); opacity: 1; }
  .room-status.is-emergency { color: #dc2626; font-weight: 700; }
  :host([data-theme="dark"]) .room-status.is-emergency { color: #f87171; }
  .room-status.is-emergency .status-dot { background: #ef4444; opacity: 1; }
  .room-status.is-faker { color: #0f766e; font-weight: 650; }
  :host([data-theme="dark"]) .room-status.is-faker { color: #2dd4bf; }
  .room-status.is-faker .status-dot { background: #0d9488; opacity: 1; }

  /* Sculpted Power Orb */
  .light-button {
    position: relative;
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border-radius: 50%;
    border: 1px solid var(--line-strong);
    background: var(--control-bg);
    color: var(--muted);
    flex-shrink: 0;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.65);
    transition: transform 0.12s, background 0.2s, border-color 0.2s, box-shadow 0.2s;
  }
  :host([data-theme="dark"]) .light-button {
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
  }
  .light-button:hover:not(:disabled) {
    border-color: var(--accent);
  }
  .light-button[aria-checked="true"] {
    background: var(--orb-bg, linear-gradient(145deg, #fde68a, #fbbf24));
    border-color: var(--orb-border, #b45309);
    color: var(--orb-icon, #231700);
    box-shadow:
      inset 0 1.5px 2px rgba(255, 255, 255, 0.62),
      var(--orb-shadow, 0 0 0 4px rgba(251, 188, 5, 0.24));
  }
  [aria-busy="true"] { cursor: progress !important; }
  .light-button[aria-busy="true"] > ha-icon,
  .toggle[aria-busy="true"] > span { opacity: 0.2; }
  .light-button[aria-busy="true"]::before,
  .toggle[aria-busy="true"]::before {
    content: "";
    position: absolute;
    left: 50%;
    top: 50%;
    width: 13px;
    height: 13px;
    margin: -6.5px 0 0 -6.5px;
    border: 2px solid currentColor;
    border-right-color: transparent;
    border-radius: 50%;
    animation: lumina-spin 0.7s linear infinite;
  }
  @keyframes lumina-spin { to { transform: rotate(360deg); } }

  /* Live Brightness & Warmth Micro-Bar */
  .bri-track {
    height: 2px;
    margin: 12px 0 0;
    border-radius: 999px;
    background: var(--line);
    overflow: hidden;
    transition: height 0.2s;
  }
  .bri-track.is-on {
    height: 4px;
    background: color-mix(in srgb, var(--line) 85%, transparent);
  }
  .bri-track i {
    display: block;
    height: 100%;
    border-radius: 999px;
    background: var(--mood-bar, linear-gradient(90deg, #f59e0b, #fde047));
    transition: width 0.35s ease;
  }

  /* Conditional Attention Bar */
  .attention-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-top: 10px;
    padding: 7px 10px;
    border-radius: 10px;
    font-size: 11.5px;
    font-weight: 600;
  }
  .attention-bar > span { display: inline-flex; align-items: center; gap: 6px; }
  .attention-bar ha-icon { --mdc-icon-size: 14px; width: 14px; height: 14px; }
  .attention-bar.is-manual {
    background: rgba(245, 158, 11, 0.14);
    color: var(--warm-text);
    border: 1px solid rgba(245, 158, 11, 0.36);
  }
  .attention-bar.is-snoozed {
    background: color-mix(in srgb, var(--indigo) 14%, transparent);
    color: var(--indigo);
    border: 1px solid color-mix(in srgb, var(--indigo) 38%, transparent);
  }
  .attention-bar.is-emergency {
    background: #ef4444;
    color: #ffffff;
  }
  .attention-bar button {
    padding: 4px 10px;
    min-height: 26px;
    border-radius: 7px;
    background: var(--surface);
    color: var(--text);
    border: 1px solid var(--line-strong);
    font-size: 11px;
    font-weight: 700;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
  }

  /* Mood & Live Telemetry Row */
  .room-main {
    display: flex;
    align-items: center;
    gap: 8px;
    margin: 12px 0;
  }
  .room-main.is-chips {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }
  .mood-select {
    display: flex;
    align-items: center;
    gap: 7px;
    flex: 1;
    min-width: 0;
    min-height: 40px;
    padding: 5px 10px;
    border-radius: 11px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    transition: border-color 0.15s, box-shadow 0.15s;
  }
  .mood-select:hover {
    border-color: var(--line-strong);
  }
  .mood-select-icon {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--room-icon-ink);
  }
  .mood-select-icon ha-icon { --mdc-icon-size: 16px; width: 16px; height: 16px; }
  .mood-select select {
    flex: 1;
    min-width: 0;
    border: 0;
    background: transparent;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    font-variant-numeric: tabular-nums;
  }
  .mood-select option { background: var(--surface); color: var(--text); }

  .mood-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .mood-chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 5px 10px;
    min-height: 31px;
    border-radius: 999px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    color: var(--muted);
    font-size: 11.5px;
    font-weight: 550;
    transition: transform 0.12s, background 0.15s, border-color 0.15s, color 0.15s;
  }
  .mood-chip:active { transform: scale(0.95); }
  .mood-chip ha-icon { --mdc-icon-size: 13px; width: 13px; height: 13px; }
  .mood-chip[aria-pressed="true"] {
    background: var(--chip-active-bg, var(--accent));
    border-color: transparent;
    color: var(--chip-active-text, var(--on-accent));
    font-weight: 650;
    box-shadow: 0 2px 10px var(--mood-glow, rgba(25, 103, 210, 0.25));
  }

  .room-readings {
    display: flex;
    flex-direction: column;
    gap: 4px;
    flex-shrink: 0;
  }
  .room-main.is-chips .room-readings {
    flex-direction: row;
    gap: 6px;
  }
  .telemetry-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 3px 8px;
    border-radius: 999px;
    background: var(--panel-inset);
    border: 1px solid var(--line);
    font-size: 11px;
    font-weight: 550;
    color: var(--muted);
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }
  .telemetry-pill ha-icon { --mdc-icon-size: 12px; width: 12px; height: 12px; }
  .telemetry-pill.is-occ {
    background: color-mix(in srgb, var(--google-green) 14%, var(--surface));
    border-color: color-mix(in srgb, var(--google-green) 36%, var(--line));
    color: var(--pos-text);
    font-weight: 650;
  }
  .telemetry-pill.is-tv {
    background: color-mix(in srgb, var(--indigo) 14%, var(--surface));
    border-color: color-mix(in srgb, var(--indigo) 38%, var(--line));
    color: var(--indigo);
    font-weight: 650;
  }
  .telemetry-pill.is-night-lock {
    background: color-mix(in srgb, #6366f1 14%, var(--surface));
    border-color: color-mix(in srgb, #6366f1 40%, var(--line));
    color: #4f46e5;
    font-weight: 650;
  }
  :host([data-theme="dark"]) .telemetry-pill.is-night-lock {
    color: #a5b4fc;
  }
  .telemetry-pill.is-faker {
    background: color-mix(in srgb, #0d9488 14%, var(--surface));
    border-color: color-mix(in srgb, #0d9488 40%, var(--line));
    color: #0f766e;
    font-weight: 650;
  }
  :host([data-theme="dark"]) .telemetry-pill.is-faker {
    color: #2dd4bf;
  }
  .occ-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--google-green);
    box-shadow: 0 0 0 2.5px color-mix(in srgb, var(--google-green) 26%, transparent);
    animation: lumina-breathe 2.4s ease-in-out infinite;
  }
  @keyframes lumina-breathe {
    0%, 100% { transform: scale(1); opacity: 1; }
    50% { transform: scale(0.84); opacity: 0.72; }
  }

  /* Footer Row */
  .room-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 10px 0 11px;
    border-top: 1px solid var(--line);
  }
  .auto-control {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    font-weight: 550;
    color: var(--muted);
  }
  .toggle {
    position: relative;
    display: inline-flex;
    align-items: center;
    width: 38px;
    min-width: 38px;
    height: 22px;
    padding: 2px;
    border-radius: 14px;
    background: color-mix(in srgb, var(--muted) 32%, transparent);
    transition: background-color 0.16s;
  }
  .toggle > span {
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: #ffffff;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.24);
    transition: transform 0.16s ease;
  }
  .toggle[aria-checked="true"] { background: var(--accent); }
  .toggle[aria-checked="true"] > span { transform: translateX(16px); }
  .toggle.is-sm { width: 32px; min-width: 32px; height: 19px; padding: 2px; }
  .toggle.is-sm > span { width: 15px; height: 15px; }
  .toggle.is-sm[aria-checked="true"] > span { transform: translateX(13px); }

  .footer-right {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .mini-snooze {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 3px 8px;
    min-height: 26px;
    border-radius: 999px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    font-size: 11px;
    font-weight: 600;
    color: var(--muted);
  }
  .mini-snooze:hover:not(:disabled) {
    border-color: var(--accent);
    color: var(--accent);
  }
  .mini-snooze ha-icon { --mdc-icon-size: 12.5px; width: 12.5px; height: 12.5px; }
  .daylight-badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 3px 8px;
    min-height: 26px;
    border-radius: 999px;
    background: var(--panel-inset);
    font-size: 11px;
    font-weight: 550;
    color: var(--muted);
    white-space: nowrap;
  }
  .daylight-badge.is-pos {
    background: color-mix(in srgb, var(--google-green) 14%, var(--surface));
    color: var(--pos-text);
    font-weight: 650;
  }
  .daylight-badge.is-warn {
    background: rgba(245, 158, 11, 0.14);
    color: var(--warm-text);
    font-weight: 650;
  }
  .daylight-badge ha-icon { --mdc-icon-size: 12.5px; width: 12.5px; height: 12.5px; }

  /* Details Drawer */
  .details-drawer {
    margin: 0 -15px;
    border-top: 1px solid var(--line);
  }
  .details-drawer summary {
    display: flex;
    align-items: center;
    gap: 6px;
    padding: 10px 15px;
    min-height: 42px;
    font-size: 12px;
    font-weight: 600;
    color: var(--muted);
    cursor: pointer;
    list-style: none;
    transition: background-color 0.15s;
  }
  .details-drawer summary:hover { background: var(--panel-inset); }
  .details-drawer summary::-webkit-details-marker { display: none; }
  .details-drawer summary > ha-icon { --mdc-icon-size: 14px; width: 14px; height: 14px; }
  .summary-badge {
    margin-left: auto;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--panel-inset);
    border: 1px solid var(--line);
    font-size: 10.5px;
    font-weight: 600;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .details-drawer .chevron { margin-left: auto; display: flex; transition: transform 0.18s; }
  .details-drawer .summary-badge + .chevron { margin-left: 4px; }
  .details-drawer[open] .chevron { transform: rotate(180deg); }
  .details-body {
    padding: 4px 15px 15px;
    background: var(--panel-inset);
    display: flex;
    flex-direction: column;
    gap: 11px;
  }
  .drawer-panel {
    padding: 10px 11px;
    border-radius: 12px;
    border: 1px solid var(--line);
    background: var(--control-bg);
  }
  .drawer-label {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 7px;
  }
  .drawer-empty { font-size: 12px; color: var(--muted); }
  .light-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .light-chip {
    position: relative;
    overflow: hidden;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 5px 9px 7px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    font-size: 11px;
    max-width: 100%;
  }
  .light-chip.is-on {
    border-color: color-mix(in srgb, var(--orb-border, #d97706) 52%, var(--line));
    background: color-mix(in srgb, var(--google-yellow) 12%, var(--control-bg));
  }
  .light-chip-bar {
    position: absolute;
    left: 0;
    bottom: 0;
    height: 2.5px;
    background: var(--mood-bar, linear-gradient(90deg, #f59e0b, #fde047));
  }
  .role-badge {
    display: inline-grid;
    place-items: center;
    width: 16px;
    height: 16px;
    border-radius: 5px;
    font-size: 9.5px;
    font-weight: 800;
    color: #ffffff;
    background: var(--google-blue);
  }
  .role-badge.role-S { background: var(--google-green); }
  .role-badge.role-A { background: var(--indigo); }
  .light-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 130px; font-weight: 550; }
  .light-state { color: var(--muted); font-variant-numeric: tabular-nums; font-weight: 600; }
  .tv-off-tag {
    padding: 1px 5px;
    border-radius: 5px;
    background: var(--panel-inset);
    border: 1px solid var(--line);
    font-size: 9.5px;
    font-weight: 700;
    color: var(--muted);
    white-space: nowrap;
  }
  .tv-off-tag.is-active {
    background: color-mix(in srgb, var(--indigo) 16%, transparent);
    border-color: color-mix(in srgb, var(--indigo) 42%, transparent);
    color: var(--indigo);
  }
  .drawer-label-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 7px;
  }
  .drawer-label-row .drawer-label { margin-bottom: 0; }
  .sensor-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .sensor-chip {
    position: relative;
    overflow: hidden;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 5px 9px 7px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    font-size: 11px;
    max-width: 100%;
    transition: border-color 0.15s;
  }
  .sensor-chip:hover { border-color: var(--line-strong); }
  .sensor-chip.is-active.kind-occupancy {
    border-color: color-mix(in srgb, var(--google-green) 52%, var(--line));
    background: color-mix(in srgb, var(--google-green) 11%, var(--control-bg));
  }
  .sensor-chip.is-active.kind-door {
    border-color: color-mix(in srgb, #d97706 52%, var(--line));
    background: color-mix(in srgb, #f59e0b 11%, var(--control-bg));
  }
  .sensor-chip.is-active.kind-media_player {
    border-color: color-mix(in srgb, var(--indigo) 52%, var(--line));
    background: color-mix(in srgb, var(--indigo) 11%, var(--control-bg));
  }
  .sensor-chip.is-unavail {
    opacity: 0.56;
    border-style: dashed;
  }
  .sensor-chip-bar {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 2.5px;
    background: var(--google-green);
  }
  .sensor-chip.kind-door .sensor-chip-bar { background: #d97706; }
  .sensor-chip.kind-media_player .sensor-chip-bar { background: var(--indigo); }
  .sensor-kind-badge {
    display: inline-grid;
    place-items: center;
    width: 16px;
    height: 16px;
    border-radius: 5px;
    color: #ffffff;
    background: var(--google-blue);
    flex-shrink: 0;
  }
  .sensor-kind-badge ha-icon { --mdc-icon-size: 11px; width: 11px; height: 11px; }
  .sensor-kind-badge.kind-occupancy { background: var(--google-green); }
  .sensor-kind-badge.kind-door { background: #d97706; }
  .sensor-kind-badge.kind-illuminance { background: #ca8a04; }
  .sensor-kind-badge.kind-media_player { background: var(--indigo); }
  .sensor-kind-badge.kind-weather { background: var(--google-blue); }
  .sensor-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 145px; font-weight: 550; }
  .sensor-state { color: var(--muted); font-variant-numeric: tabular-nums; font-weight: 600; white-space: nowrap; }
  .quick-actions {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 6px;
  }
  .action-chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 4px;
    padding: 6px 8px;
    min-height: 32px;
    border-radius: 9px;
    border: 1px solid var(--line);
    background: var(--control-bg);
    font-size: 11px;
    font-weight: 600;
    white-space: nowrap;
  }
  .action-chip:hover:not(:disabled) { border-color: var(--accent); }
  .action-chip ha-icon { --mdc-icon-size: 13px; width: 13px; height: 13px; color: var(--accent); }
  .switch-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px 14px;
  }
  .switch-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-size: 11.5px;
  }
  .switch-row-label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-weight: 550;
  }
  .switch-row-label ha-icon { --mdc-icon-size: 14px; width: 14px; height: 14px; color: var(--muted); }
  .number-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }
  .num-field { display: flex; flex-direction: column; gap: 3px; font-size: 10.5px; font-weight: 600; color: var(--muted); }
  .num-field > div {
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 5px 8px;
    border-radius: 8px;
    border: 1px solid var(--line);
    background: var(--surface);
  }
  .num-field input {
    width: 100%;
    min-width: 0;
    border: 0;
    background: transparent;
    font-size: 12px;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }
  .num-field small { font-size: 10px; color: var(--muted); }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }
  .kpi-tile {
    padding: 8px 10px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: var(--control-bg);
  }
  .kpi-tile span { display: block; font-size: 10px; color: var(--muted); font-weight: 550; }
  .kpi-tile strong { display: block; font-size: 13px; margin-top: 2px; font-variant-numeric: tabular-nums; }
  .diag-footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-top: 8px;
    flex-wrap: wrap;
    font-size: 11px;
  }
  .diag-reason { color: var(--muted); }
  .diag-reason strong { color: var(--text); font-weight: 600; }
  .diag-link {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 4px 9px;
    border-radius: 999px;
    border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--line));
    background: color-mix(in srgb, var(--accent) 10%, var(--surface));
    color: var(--accent);
    font-size: 11px;
    font-weight: 650;
    white-space: nowrap;
  }
  .diag-link ha-icon { --mdc-icon-size: 13px; width: 13px; height: 13px; }

  /* Empty States & Toast */
  .empty-filter { text-align: center; color: var(--muted); padding: 24px 12px; font-size: 13px; }
  .empty-setup {
    padding: 28px 20px;
    border: 1px dashed var(--line-strong);
    border-radius: 18px;
    background: var(--surface);
    text-align: center;
  }
  .empty-icon {
    display: inline-grid;
    place-items: center;
    width: 48px;
    height: 48px;
    border-radius: 14px;
    background: var(--raised);
    color: var(--accent);
    margin-bottom: 10px;
  }
  .empty-setup h3 { margin: 0 0 6px; font-size: 16px; }
  .empty-setup p { margin: 0 auto 14px; max-width: 380px; color: var(--muted); font-size: 13px; }
  .setup-link {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 9px 16px;
    border-radius: 10px;
    background: var(--accent);
    color: var(--on-accent);
    text-decoration: none;
    font-size: 13px;
    font-weight: 600;
  }
  .toast {
    position: fixed;
    z-index: 20;
    bottom: 18px;
    left: 50%;
    transform: translateX(-50%);
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 14px;
    border-radius: 10px;
    background: var(--text);
    color: var(--bg);
    font-size: 12px;
    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.28);
  }
  .toast button { color: inherit; display: inline-flex; }

  @container (max-width: 960px) {
    .room-grid:not(.is-single):not(.has-fixed-cols) {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  @container (max-width: 600px) {
    .room-grid:not(.is-single):not(.has-fixed-cols) {
      grid-template-columns: minmax(0, 1fr);
    }
    .home-deck-top { flex-direction: column; align-items: stretch; }
    .home-utilities { width: 100%; }
    .util-pill { flex: 1 1 auto; justify-content: center; }
    .scene-more { margin-left: 0; }
    .filters { width: 100%; }
    .filters button { flex: 1; justify-content: center; }
    .quick-actions { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .switch-grid { grid-template-columns: minmax(0, 1fr); }
    .number-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation: none !important; transition: none !important; }
  }
`;

if (!customElements.get("lumina-mood-card")) {
  customElements.define("lumina-mood-card", LuminaMoodCard);
}
if (!customElements.get("lumina-mood-card-editor")) {
  customElements.define("lumina-mood-card-editor", LuminaMoodCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "lumina-mood-card")) {
  window.customCards.push({
    type: "lumina-mood-card",
    name: "Lumina Mood",
    description:
      "Zero-click adaptive room lighting, moods, daylight status, Night Mode & Emergency controls.",
    preview: true,
    documentationURL: "https://github.com/robin-schoch/ha-lumina-mood",
  });
}
