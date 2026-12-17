(() => {
  "use strict";

  const PAGE_SIZE = 50;
  const DEFAULT_MAP_ORIGIN = "ONMANTIN, Ho Man Tin, Hong Kong";
  const SHEUNG_WAN_MAP_ORIGIN = "Sheung Wan MTR Station, Hong Kong";
  const MAP_ORIGIN_STORAGE_KEY = "hk_badminton_map_origin";

  const QUICK_CHIPS = [
    { label: "初中", terms: ["初中", "lower-inter", "li-", "li/", "li ", " li", "li."] },
    { label: "初高", terms: ["初高", "hi-inter", "upper-inter"] },
    { label: "Inter", terms: ["inter", "中級"] },
    { label: "官涌", terms: ["官涌", "kwun chung"] },
    { label: "香港公園", terms: ["香港公園", "hk park", "hong kong park"] },
    { label: "伊利沙伯", terms: ["伊利沙伯", "queen elizabeth", "qes"] },
    { label: "界限街", terms: ["界限街", "boundary street", "boundary st"] },
    { label: "彩虹道", terms: ["彩虹道", "choi hung"] },
  ];

  const GROUP_ORDER = [
    { key: "discuss", label: "Discuss" },
    { key: "meetup", label: "Meetup" },
    { key: "godaball", label: "去打波" },
    { key: "badmintonhk", label: "街場約戰" },
    { key: "chiyik", label: "今日有局" },
  ];

  const REGION_ORDER = [
    { key: "港島", label: "港島 HK Island" },
    { key: "九龍", label: "九龍 Kowloon" },
    { key: "新界", label: "新界 NT" },
  ];

  const state = {
    data: null,
    search: "",
    sourceGroup: "all", // "all" | "discuss" | "meetup" | "godaball" | "chiyik"
    subSource: "all",
    dateFilter: "all", // "all" | "today" | "tomorrow" | "weekend" | "YYYY-MM-DD"
    region: "all", // "all" | "港島" | "九龍" | "新界"
    district: "all",
    activeChip: null,
    showFull: false,
    visibleLimit: PAGE_SIZE,
  };

  const els = {
    updatedTime: document.getElementById("updated-time"),
    refreshBtn: document.getElementById("refresh-btn"),
    searchInput: document.getElementById("search-input"),
    clearSearch: document.getElementById("clear-search"),
    sourceFilters: document.getElementById("source-filters"),
    subsourceFilters: document.getElementById("subsource-filters"),
    dateFilters: document.getElementById("date-filters"),
    datePicker: document.getElementById("date-picker"),
    regionFilters: document.getElementById("region-filters"),
    districtFilters: document.getElementById("district-filters"),
    keywordChips: document.getElementById("keyword-chips"),
    resultsSummary: document.getElementById("results-summary"),
    resetFiltersBtn: document.getElementById("reset-filters-btn"),
    showFullToggle: document.getElementById("show-full-toggle"),
    fullCountBadge: document.getElementById("full-count-badge"),
    feedList: document.getElementById("feed-list"),
    sourcesDetails: document.getElementById("sources-details"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;

  function showToast(message) {
    els.toast.textContent = message;
    els.toast.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      els.toast.hidden = true;
    }, 2200);
  }

  function buildInquiryMessage(title) {
    return `你好，我想報名「${title}」，請問還有名額嗎？謝謝。`;
  }

  function buildDiscussReplyMessage(title) {
    return `你好，我想報名「${title}」，+1，謝謝。`;
  }

  function buildDiscussPmMessage(title) {
    return `你好，我想報名「${title}」，請問還有名額嗎？謝謝。`;
  }

  function buildWhatsAppUrl(number, title) {
    const cleanNum = String(number).replace(/\D/g, "");
    const text = buildInquiryMessage(title);
    return `https://wa.me/852${cleanNum}?text=${encodeURIComponent(text)}`;
  }

  function getMapOrigin() {
    try {
      const saved = window.localStorage && window.localStorage.getItem(MAP_ORIGIN_STORAGE_KEY);
      if (saved && saved.trim()) return saved.trim();
    } catch (_) {
      // Ignore storage access errors in private browsing
    }
    return DEFAULT_MAP_ORIGIN;
  }

  function cleanMapVenue(venue) {
    if (!venue) return "";
    return String(venue)
      .replace(/^WiFi\s+Hotspot,\s*/i, "")
      .trim();
  }

  function buildGoogleMapsRouteUrl(item, originOverride, mode) {
    const venueClean = cleanMapVenue(item.venue);
    const destCore = venueClean || item.district;
    if (!destCore) return null;
    const destination = /hong\s*kong|香港/i.test(destCore)
      ? destCore
      : `${destCore}, Hong Kong`;
    const origin = originOverride || getMapOrigin();
    const travelMode = mode === "walk" ? "walking" : "transit";
    return (
      "https://www.google.com/maps/dir/?api=1" +
      `&origin=${encodeURIComponent(origin)}` +
      `&destination=${encodeURIComponent(destination)}` +
      `&travelmode=${travelMode}`
    );
  }

  function formatTransitPill(originLabel, info) {
    if (!info) return { text: `🚇 ${originLabel} ↗`, mode: null };
    // Support both { minutes, mode } and legacy numeric values
    const mins = typeof info === "number" ? info : info.minutes;
    const mode = typeof info === "object" ? info.mode : null;
    const minPart = typeof mins === "number" ? ` ~${mins}m` : "";
    if (mode === "walk") {
      return { text: `🚶 ${originLabel}${minPart} · Walk ↗`, mode };
    }
    if (mode === "mtr_bus") {
      return { text: `🚇+🚌 ${originLabel}${minPart} · MTR+Bus ↗`, mode };
    }
    if (mode === "mtr") {
      return { text: `🚇 ${originLabel}${minPart} · MTR ↗`, mode };
    }
    return { text: `🚇 ${originLabel}${minPart} ↗`, mode };
  }

  function formatDisplayUrl(rawUrl) {
    if (!rawUrl) return "";
    let cleaned = String(rawUrl)
      .replace(/^https?:\/\/(?:www\.)?/i, "")
      .replace(/\/$/, "");
    try {
      cleaned = decodeURIComponent(cleaned);
    } catch (_) {
      // Keep raw string if malformed percent-encoding
    }
    return cleaned;
  }

  function getHktDateString(dateObj) {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Hong_Kong",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(dateObj);
    const map = {};
    for (const p of parts) map[p.type] = p.value;
    return `${map.year}-${map.month}-${map.day}`;
  }

  function addDaysToIsoDate(isoDate, days) {
    const dt = new Date(`${isoDate}T12:00:00+08:00`);
    dt.setUTCDate(dt.getUTCDate() + days);
    return getHktDateString(dt);
  }

  function getHktTodayIso() {
    if (state.data && state.data.generated_at) {
      const m = String(state.data.generated_at).match(/^(\d{4}-\d{2}-\d{2})/);
      if (m) return m[1];
    }
    return getHktDateString(new Date());
  }

  function getUpcomingWeekendDates(todayIso) {
    const dt = new Date(`${todayIso}T12:00:00+08:00`);
    const dayOfWeek = dt.getUTCDay(); // 0=Sun, 6=Sat (at 12:00 HKT == 04:00 UTC same day)
    if (dayOfWeek === 6) {
      return [todayIso, addDaysToIsoDate(todayIso, 1)];
    }
    if (dayOfWeek === 0) {
      return [todayIso];
    }
    const daysToSat = 6 - dayOfWeek;
    return [addDaysToIsoDate(todayIso, daysToSat), addDaysToIsoDate(todayIso, daysToSat + 1)];
  }

  function formatShortDayPill(isoDate) {
    const dt = new Date(`${isoDate}T12:00:00+08:00`);
    if (Number.isNaN(dt.getTime())) return isoDate;
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Hong_Kong",
      weekday: "short",
      day: "numeric",
      month: "short",
    }).format(dt);
  }

  async function copyText(text, label) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        showToast(label || "Copied message");
        return;
      }
    } catch (_) {
      // Fallback below
    }

    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      showToast(label || "Copied message");
    } catch (_) {
      showToast("Could not copy automatically");
    }
    document.body.removeChild(ta);
  }

  function formatHktTimestamp(isoString) {
    if (!isoString) return "Updated recently";
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return isoString;
    const fmt = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Hong_Kong",
      day: "numeric",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
    return `Updated ${fmt.format(dt)} HKT`;
  }

  function formatDateBadge(item) {
    if (item.event_time_text) return item.event_time_text;
    if (item.event_date) {
      return formatShortDayPill(item.event_date);
    }
    return "Date in title";
  }

  function itemSearchHaystack(item) {
    return [
      item.title,
      item.venue,
      item.district,
      item.region,
      item.source_label,
      item.excerpt,
      item.url,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
  }

  function matchesDateFilter(item) {
    if (state.dateFilter === "all") return true;
    const evDate = item.event_date;
    if (!evDate) return false;
    const todayIso = getHktTodayIso();
    if (state.dateFilter === "today") return evDate === todayIso;
    if (state.dateFilter === "tomorrow") return evDate === addDaysToIsoDate(todayIso, 1);
    if (state.dateFilter === "weekend") {
      return getUpcomingWeekendDates(todayIso).includes(evDate);
    }
    return evDate === state.dateFilter;
  }

  function matchesFilters(item, includeFull) {
    if (!includeFull && item.is_full) return false;
    if (state.sourceGroup !== "all" && item.source_group !== state.sourceGroup) return false;
    if (
      state.sourceGroup === "meetup" &&
      state.subSource !== "all" &&
      item.source !== state.subSource
    ) {
      return false;
    }
    if (!matchesDateFilter(item)) return false;
    if (state.region !== "all" && item.region !== state.region) return false;
    if (state.region !== "all" && state.district !== "all" && item.district !== state.district) {
      return false;
    }

    const hay = itemSearchHaystack(item);

    if (state.activeChip) {
      const chip = QUICK_CHIPS.find((c) => c.label === state.activeChip);
      if (chip) {
        const matched = chip.terms.some((term) => hay.includes(term.toLowerCase()));
        if (!matched) return false;
      }
    }

    const q = state.search.trim().toLowerCase();
    if (q) {
      const tokens = q.split(/\s+/).filter(Boolean);
      for (const token of tokens) {
        if (!hay.includes(token)) return false;
      }
    }

    return true;
  }

  function hasActiveFilters() {
    return (
      state.search.trim().length > 0 ||
      state.sourceGroup !== "all" ||
      state.subSource !== "all" ||
      state.dateFilter !== "all" ||
      state.region !== "all" ||
      state.district !== "all" ||
      state.activeChip !== null
    );
  }

  function resetAllFilters() {
    state.search = "";
    state.sourceGroup = "all";
    state.subSource = "all";
    state.dateFilter = "all";
    state.region = "all";
    state.district = "all";
    state.activeChip = null;
    state.visibleLimit = PAGE_SIZE;
    els.searchInput.value = "";
    els.clearSearch.hidden = true;
    if (els.datePicker) {
      els.datePicker.value = "";
      if (els.datePicker.parentElement) {
        els.datePicker.parentElement.classList.remove("active");
      }
    }
    renderAllControls();
    renderFeed();
  }

  function renderSourceFilters() {
    els.sourceFilters.innerHTML = "";
    const listings = state.data ? state.data.listings : [];
    const groupCounts = {};
    for (const item of listings) {
      groupCounts[item.source_group] = (groupCounts[item.source_group] || 0) + 1;
    }

    const pills = [{ key: "all", label: `All (${listings.length})` }];
    for (const g of GROUP_ORDER) {
      const cnt = groupCounts[g.key] || 0;
      if (cnt > 0) {
        pills.push({ key: g.key, label: `${g.label} (${cnt})` });
      }
    }

    for (const p of pills) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.sourceGroup === p.key ? " active" : ""}`;
      btn.textContent = p.label;
      btn.addEventListener("click", () => {
        state.sourceGroup = p.key;
        state.subSource = "all";
        state.visibleLimit = PAGE_SIZE;
        renderSourceFilters();
        renderFeed();
      });
      els.sourceFilters.appendChild(btn);
    }

    if (els.subsourceFilters) {
      els.subsourceFilters.innerHTML = "";
      if (state.sourceGroup === "meetup" && state.data) {
        const meetupSources = (state.data.sources || []).filter(
          (s) => s.source_group === "meetup" && s.status === "ok" && s.count > 0
        );
        if (meetupSources.length > 1) {
          els.subsourceFilters.hidden = false;
          const totalMeetup = groupCounts.meetup || 0;
          const subPills = [{ id: "all", label: `All Meetup (${totalMeetup})` }];
          for (const s of meetupSources) {
            const shortLabel = s.label.replace(/^Meetup · /, "");
            subPills.push({ id: s.id, label: `${shortLabel} (${s.count})` });
          }
          for (const sp of subPills) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = `filter-pill${state.subSource === sp.id ? " active" : ""}`;
            btn.textContent = sp.label;
            btn.addEventListener("click", () => {
              state.subSource = sp.id;
              state.visibleLimit = PAGE_SIZE;
              renderSourceFilters();
              renderFeed();
            });
            els.subsourceFilters.appendChild(btn);
          }
        } else {
          els.subsourceFilters.hidden = true;
        }
      } else {
        els.subsourceFilters.hidden = true;
      }
    }
  }

  function renderDateFilters() {
    if (!els.dateFilters) return;
    els.dateFilters.innerHTML = "";
    const listings = state.data ? state.data.listings : [];
    const todayIso = getHktTodayIso();
    const tomorrowIso = addDaysToIsoDate(todayIso, 1);
    const weekendDates = getUpcomingWeekendDates(todayIso);

    const byDate = {};
    for (const item of listings) {
      if (item.event_date) {
        byDate[item.event_date] = (byDate[item.event_date] || 0) + 1;
      }
    }

    const weekendCount = weekendDates.reduce((acc, d) => acc + (byDate[d] || 0), 0);
    const pills = [{ key: "all", label: "All dates" }];
    if (byDate[todayIso]) pills.push({ key: "today", label: `Today (${byDate[todayIso]})` });
    if (byDate[tomorrowIso]) pills.push({ key: "tomorrow", label: `Tomorrow (${byDate[tomorrowIso]})` });
    if (weekendCount > 0) pills.push({ key: "weekend", label: `Weekend (${weekendCount})` });

    const upcomingDates = Object.keys(byDate)
      .filter((d) => d > tomorrowIso)
      .sort()
      .slice(0, 8);
    for (const d of upcomingDates) {
      pills.push({ key: d, label: `${formatShortDayPill(d)} (${byDate[d]})` });
    }

    // If user picked a custom date via calendar picker not in quick pills, show it
    const isCustomDate =
      /^\d{4}-\d{2}-\d{2}$/.test(state.dateFilter) &&
      !pills.some((p) => p.key === state.dateFilter);
    if (isCustomDate) {
      pills.push({
        key: state.dateFilter,
        label: `${formatShortDayPill(state.dateFilter)} (${byDate[state.dateFilter] || 0})`,
      });
    }

    for (const p of pills) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.dateFilter === p.key ? " active" : ""}`;
      btn.textContent = p.label;
      btn.addEventListener("click", () => {
        state.dateFilter = p.key;
        state.visibleLimit = PAGE_SIZE;
        if (els.datePicker) {
          els.datePicker.value = /^\d{4}-\d{2}-\d{2}$/.test(p.key) ? p.key : "";
          if (els.datePicker.parentElement) {
            els.datePicker.parentElement.classList.toggle("active", Boolean(els.datePicker.value));
          }
        }
        renderDateFilters();
        renderFeed();
      });
      els.dateFilters.appendChild(btn);
    }
  }

  function renderRegionFilters() {
    if (!els.regionFilters) return;
    els.regionFilters.innerHTML = "";
    const listings = state.data ? state.data.listings : [];
    const regionCounts = {};
    const districtCountsByRegion = {};
    for (const item of listings) {
      if (item.region) {
        regionCounts[item.region] = (regionCounts[item.region] || 0) + 1;
        if (item.district) {
          if (!districtCountsByRegion[item.region]) districtCountsByRegion[item.region] = {};
          districtCountsByRegion[item.region][item.district] =
            (districtCountsByRegion[item.region][item.district] || 0) + 1;
        }
      }
    }

    const pills = [{ key: "all", label: "All regions" }];
    for (const r of REGION_ORDER) {
      const cnt = regionCounts[r.key] || 0;
      if (cnt > 0) {
        pills.push({ key: r.key, label: `${r.label} (${cnt})` });
      }
    }

    for (const p of pills) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.region === p.key ? " active" : ""}`;
      btn.textContent = p.label;
      btn.addEventListener("click", () => {
        state.region = p.key;
        state.district = "all";
        state.visibleLimit = PAGE_SIZE;
        renderRegionFilters();
        renderFeed();
      });
      els.regionFilters.appendChild(btn);
    }

    // Secondary district pills when a region is active
    if (els.districtFilters) {
      els.districtFilters.innerHTML = "";
      if (state.region !== "all" && districtCountsByRegion[state.region]) {
        const distEntries = Object.entries(districtCountsByRegion[state.region]).sort(
          (a, b) => b[1] - a[1]
        );
        if (distEntries.length > 1) {
          els.districtFilters.hidden = false;
          const subPills = [{ key: "all", label: `All ${state.region} (${regionCounts[state.region] || 0})` }];
          for (const [dName, dCnt] of distEntries) {
            subPills.push({ key: dName, label: `${dName} (${dCnt})` });
          }
          for (const sp of subPills) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = `filter-pill${state.district === sp.key ? " active" : ""}`;
            btn.textContent = sp.label;
            btn.addEventListener("click", () => {
              state.district = sp.key;
              state.visibleLimit = PAGE_SIZE;
              renderRegionFilters();
              renderFeed();
            });
            els.districtFilters.appendChild(btn);
          }
        } else {
          els.districtFilters.hidden = true;
        }
      } else {
        els.districtFilters.hidden = true;
      }
    }
  }

  function renderKeywordChips() {
    els.keywordChips.innerHTML = "";
    for (const chip of QUICK_CHIPS) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `keyword-chip${state.activeChip === chip.label ? " active" : ""}`;
      btn.textContent = chip.label;
      btn.setAttribute("aria-pressed", state.activeChip === chip.label ? "true" : "false");
      btn.addEventListener("click", () => {
        state.activeChip = state.activeChip === chip.label ? null : chip.label;
        state.visibleLimit = PAGE_SIZE;
        renderKeywordChips();
        renderFeed();
      });
      els.keywordChips.appendChild(btn);
    }
  }

  function renderAllControls() {
    renderSourceFilters();
    renderDateFilters();
    renderRegionFilters();
    renderKeywordChips();
  }

  function openLinkLabel(item) {
    if (item.source_group === "godaball") return "Open GoDaBall ↗";
    if (item.source_group === "badmintonhk") return "Open BadmintonHK ↗";
    if (item.source_group === "chiyik") return "Open 今日有局 ↗";
    return "Open Meetup ↗";
  }

  function buildCard(item) {
    const article = document.createElement("article");
    article.className = `card${item.is_full ? " is-full" : ""}`;

    // Meta row
    const meta = document.createElement("div");
    meta.className = "card-meta";

    const srcBadge = document.createElement("span");
    const groupCls =
      item.source_group === "discuss" ||
      item.source_group === "godaball" ||
      item.source_group === "badmintonhk" ||
      item.source_group === "chiyik"
        ? ` ${item.source_group}`
        : "";
    srcBadge.className = `badge badge-source${groupCls}`;
    srcBadge.textContent = item.source_label;
    meta.appendChild(srcBadge);

    const timeBadge = document.createElement("span");
    timeBadge.className = "badge badge-time";
    timeBadge.textContent = formatDateBadge(item);
    meta.appendChild(timeBadge);

    if (item.is_full) {
      const fullBadge = document.createElement("span");
      fullBadge.className = "badge badge-full";
      fullBadge.textContent = "FULL / 已滿";
      meta.appendChild(fullBadge);
    } else if (typeof item.spots_open === "number" && item.spots_open > 0) {
      const spotsBadge = document.createElement("span");
      spotsBadge.className = "badge badge-spots";
      spotsBadge.textContent = `餘 ${item.spots_open} 位`;
      meta.appendChild(spotsBadge);
    } else if (typeof item.going_count === "number") {
      const spotsBadge = document.createElement("span");
      spotsBadge.className = "badge badge-spots";
      spotsBadge.textContent =
        typeof item.max_spots === "number"
          ? `${item.going_count}/${item.max_spots} going`
          : `${item.going_count} going`;
      meta.appendChild(spotsBadge);
    }

    article.appendChild(meta);

    // Original raw title
    const h2 = document.createElement("h2");
    h2.className = "card-title";
    h2.textContent = item.title;
    article.appendChild(h2);

    if (item.region || item.district || item.venue) {
      const venue = document.createElement("p");
      venue.className = "card-venue";
      const locParts = [];
      if (item.region) locParts.push(item.region);
      if (item.district && item.district !== item.region) locParts.push(item.district);
      if (item.venue) locParts.push(item.venue);
      venue.textContent = `📍 ${locParts.join(" · ")}`;
      article.appendChild(venue);

      const tMin = item.transit_min;
      const onmInfo = tMin ? tMin.onmantin : null;
      const swInfo = tMin ? tMin.sheung_wan : null;
      const onmPill = formatTransitPill("ONMANTIN", onmInfo);
      const swPill = formatTransitPill("Sheung Wan", swInfo);
      const onmantinUrl = buildGoogleMapsRouteUrl(item, getMapOrigin(), onmPill.mode);
      const sheungWanUrl = buildGoogleMapsRouteUrl(item, SHEUNG_WAN_MAP_ORIGIN, swPill.mode);
      if (onmantinUrl && sheungWanUrl) {
        const transitRow = document.createElement("div");
        transitRow.className = "card-transit-row";

        const onmLink = document.createElement("a");
        onmLink.className = `map-route-link${onmPill.mode ? ` mode-${onmPill.mode}` : ""}`;
        onmLink.href = onmantinUrl;
        onmLink.target = "_blank";
        onmLink.rel = "noopener noreferrer";
        onmLink.title = `Google Maps route from ${getMapOrigin()}`;
        onmLink.textContent = onmPill.text;
        transitRow.appendChild(onmLink);

        const swLink = document.createElement("a");
        swLink.className = `map-route-link${swPill.mode ? ` mode-${swPill.mode}` : ""}`;
        swLink.href = sheungWanUrl;
        swLink.target = "_blank";
        swLink.rel = "noopener noreferrer";
        swLink.title = `Google Maps route from ${SHEUNG_WAN_MAP_ORIGIN}`;
        swLink.textContent = swPill.text;
        transitRow.appendChild(swLink);

        article.appendChild(transitRow);
      }
    }

    // Direct source link shown clearly on every post card
    if (item.url) {
      const srcLink = document.createElement("a");
      srcLink.className = "card-source-link";
      srcLink.href = item.url;
      srcLink.target = "_blank";
      srcLink.rel = "noopener noreferrer";
      srcLink.textContent = `🔗 ${formatDisplayUrl(item.url)} ↗`;
      article.appendChild(srcLink);
    }

    if (item.excerpt) {
      const excerpt = document.createElement("p");
      excerpt.className = "card-excerpt";
      excerpt.textContent = item.excerpt;
      article.appendChild(excerpt);
    }

    // Actions
    const actions = document.createElement("div");
    actions.className = "card-actions";

    if (item.source_group === "discuss") {
      const replyBtn = document.createElement("button");
      replyBtn.type = "button";
      replyBtn.className = "btn btn-primary";
      replyBtn.textContent = "Copy signup reply";
      replyBtn.addEventListener("click", () =>
        copyText(buildDiscussReplyMessage(item.title), "Copied signup reply")
      );
      actions.appendChild(replyBtn);

      const pmBtn = document.createElement("button");
      pmBtn.type = "button";
      pmBtn.className = "btn btn-secondary";
      pmBtn.textContent = "Copy PM";
      pmBtn.addEventListener("click", () =>
        copyText(buildDiscussPmMessage(item.title), "Copied PM template")
      );
      actions.appendChild(pmBtn);

      const openLink = document.createElement("a");
      openLink.className = "btn btn-ghost";
      openLink.href = item.url;
      openLink.target = "_blank";
      openLink.rel = "noopener noreferrer";
      openLink.textContent = "Open thread ↗";
      actions.appendChild(openLink);

      if (item.whatsapp_number) {
        const waLink = document.createElement("a");
        waLink.className = "btn btn-whatsapp";
        waLink.href = buildWhatsAppUrl(item.whatsapp_number, item.title);
        waLink.target = "_blank";
        waLink.rel = "noopener noreferrer";
        waLink.textContent = `WhatsApp ${item.whatsapp_number}`;
        actions.appendChild(waLink);
      }
    } else {
      if (item.whatsapp_number) {
        const waLink = document.createElement("a");
        waLink.className = "btn btn-whatsapp";
        waLink.href = buildWhatsAppUrl(item.whatsapp_number, item.title);
        waLink.target = "_blank";
        waLink.rel = "noopener noreferrer";
        waLink.textContent = `WhatsApp ${item.whatsapp_number}`;
        actions.appendChild(waLink);

        const openLink = document.createElement("a");
        openLink.className = "btn btn-secondary";
        openLink.href = item.url;
        openLink.target = "_blank";
        openLink.rel = "noopener noreferrer";
        openLink.textContent = openLinkLabel(item);
        actions.appendChild(openLink);
      } else {
        const openLink = document.createElement("a");
        openLink.className = "btn btn-primary";
        openLink.href = item.url;
        openLink.target = "_blank";
        openLink.rel = "noopener noreferrer";
        openLink.textContent = openLinkLabel(item);
        actions.appendChild(openLink);
      }

      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "btn btn-ghost";
      copyBtn.textContent = "Copy msg";
      copyBtn.addEventListener("click", () =>
        copyText(buildInquiryMessage(item.title), "Copied inquiry message")
      );
      actions.appendChild(copyBtn);
    }

    article.appendChild(actions);
    return article;
  }

  function renderFeed() {
    if (!state.data) return;
    const allListings = state.data.listings || [];
    const matchingIncludingFull = allListings.filter((item) => matchesFilters(item, true));
    const visible = state.showFull
      ? matchingIncludingFull
      : matchingIncludingFull.filter((item) => !item.is_full);
    const hiddenFullCount = matchingIncludingFull.length - visible.length;

    els.resultsSummary.textContent = `${visible.length} ${visible.length === 1 ? "game" : "games"}`;
    els.fullCountBadge.textContent =
      !state.showFull && hiddenFullCount > 0 ? `(${hiddenFullCount} hidden)` : "";
    if (els.resetFiltersBtn) {
      els.resetFiltersBtn.hidden = !hasActiveFilters();
    }

    els.feedList.innerHTML = "";

    if (visible.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty-state";
      const p = document.createElement("p");
      if (!state.showFull && hiddenFullCount > 0) {
        p.textContent = `No open games match right now (${hiddenFullCount} FULL hidden).`;
        empty.appendChild(p);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = `Show ${hiddenFullCount} FULL games`;
        btn.addEventListener("click", () => {
          state.showFull = true;
          els.showFullToggle.checked = true;
          renderFeed();
        });
        empty.appendChild(btn);
      } else {
        p.textContent = "No games match your current filters.";
        empty.appendChild(p);
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = "Reset filters";
        btn.addEventListener("click", resetAllFilters);
        empty.appendChild(btn);
      }
      els.feedList.appendChild(empty);
      return;
    }

    const slice = visible.slice(0, state.visibleLimit);
    const frag = document.createDocumentFragment();
    for (const item of slice) {
      frag.appendChild(buildCard(item));
    }

    if (visible.length > slice.length) {
      const moreWrap = document.createElement("div");
      moreWrap.className = "load-more-wrap";
      const moreBtn = document.createElement("button");
      moreBtn.type = "button";
      moreBtn.className = "btn btn-secondary";
      moreBtn.textContent = `Show more (${slice.length} of ${visible.length})`;
      moreBtn.addEventListener("click", () => {
        state.visibleLimit += PAGE_SIZE;
        renderFeed();
      });
      moreWrap.appendChild(moreBtn);
      frag.appendChild(moreWrap);
    }

    els.feedList.appendChild(frag);
  }

  function renderSourcesPanel() {
    els.sourcesDetails.innerHTML = "";
    const sources = (state.data && state.data.sources) || [];
    for (const src of sources) {
      const row = document.createElement("div");
      row.className = "source-row";

      const left = document.createElement("div");
      const link = document.createElement("a");
      link.href = src.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = `${src.label} ↗`;
      left.appendChild(link);

      if (src.note) {
        const note = document.createElement("p");
        note.className = "source-note";
        note.textContent = src.note;
        left.appendChild(note);
      }

      const right = document.createElement("span");
      right.textContent = src.status === "ok" ? `${src.count} games` : src.status;

      row.appendChild(left);
      row.appendChild(right);
      els.sourcesDetails.appendChild(row);
    }
  }

  async function loadFeed() {
    els.updatedTime.textContent = "Refreshing…";
    try {
      const res = await fetch(`./games.json?t=${Date.now()}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.data = await res.json();
      els.updatedTime.textContent = formatHktTimestamp(state.data.generated_at);
      renderAllControls();
      renderFeed();
      renderSourcesPanel();
    } catch (err) {
      els.updatedTime.textContent = "Failed to load feed";
      els.feedList.innerHTML = "";
      const empty = document.createElement("div");
      empty.className = "empty-state";
      empty.innerHTML = `<p>Could not load games.json (${String(err.message || err)}).</p>`;
      els.feedList.appendChild(empty);
    }
  }

  els.searchInput.addEventListener("input", (e) => {
    state.search = e.target.value;
    state.visibleLimit = PAGE_SIZE;
    els.clearSearch.hidden = state.search.length === 0;
    renderFeed();
  });

  els.clearSearch.addEventListener("click", () => {
    state.search = "";
    state.visibleLimit = PAGE_SIZE;
    els.searchInput.value = "";
    els.clearSearch.hidden = true;
    els.searchInput.focus();
    renderFeed();
  });

  if (els.datePicker) {
    els.datePicker.addEventListener("change", (e) => {
      const picked = e.target.value;
      state.dateFilter = picked || "all";
      state.visibleLimit = PAGE_SIZE;
      if (els.datePicker.parentElement) {
        els.datePicker.parentElement.classList.toggle("active", Boolean(picked));
      }
      renderDateFilters();
      renderFeed();
    });
  }

  if (els.resetFiltersBtn) {
    els.resetFiltersBtn.addEventListener("click", resetAllFilters);
  }

  els.showFullToggle.addEventListener("change", (e) => {
    state.showFull = Boolean(e.target.checked);
    state.visibleLimit = PAGE_SIZE;
    renderFeed();
  });

  els.refreshBtn.addEventListener("click", () => {
    loadFeed();
  });

  if (typeof window !== "undefined") {
    window.__HK_BADMINTON__ = {
      buildInquiryMessage,
      buildDiscussReplyMessage,
      buildDiscussPmMessage,
      buildWhatsAppUrl,
      buildGoogleMapsRouteUrl,
      formatDisplayUrl,
      QUICK_CHIPS,
    };
  }

  loadFeed();
})();
