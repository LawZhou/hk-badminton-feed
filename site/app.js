(() => {
  "use strict";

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

  const state = {
    data: null,
    search: "",
    source: "all",
    activeChip: null,
    showFull: false,
  };

  const els = {
    updatedTime: document.getElementById("updated-time"),
    refreshBtn: document.getElementById("refresh-btn"),
    searchInput: document.getElementById("search-input"),
    clearSearch: document.getElementById("clear-search"),
    sourceFilters: document.getElementById("source-filters"),
    keywordChips: document.getElementById("keyword-chips"),
    resultsSummary: document.getElementById("results-summary"),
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
    return `你好，我想問「${title}」仲有冇位？我想報名，唔該。`;
  }

  function buildDiscussReplyMessage(title) {
    return `你好，我想報名「${title}」+1，已PM電話，唔該。`;
  }

  function buildDiscussPmMessage(title) {
    return `你好，我啱啱跟帖報名「${title}」，我電話係 ___，唔該。`;
  }

  function buildWhatsAppUrl(number, title) {
    const cleanNum = String(number).replace(/\D/g, "");
    const text = buildInquiryMessage(title);
    return `https://wa.me/852${cleanNum}?text=${encodeURIComponent(text)}`;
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
      const dt = new Date(`${item.event_date}T12:00:00+08:00`);
      if (!Number.isNaN(dt.getTime())) {
        return new Intl.DateTimeFormat("en-GB", {
          timeZone: "Asia/Hong_Kong",
          weekday: "short",
          day: "numeric",
          month: "short",
        }).format(dt);
      }
      return item.event_date;
    }
    return "Date in title";
  }

  function itemSearchHaystack(item) {
    return [item.title, item.venue, item.source_label, item.excerpt]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
  }

  function matchesFilters(item, includeFull) {
    if (!includeFull && item.is_full) return false;
    if (state.source !== "all" && item.source !== state.source) return false;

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

  function renderSourceFilters() {
    els.sourceFilters.innerHTML = "";
    const listings = state.data ? state.data.listings : [];
    const activeSources = (state.data ? state.data.sources : []).filter(
      (s) => s.status === "ok" && s.count > 0
    );

    const pills = [{ id: "all", label: `All (${listings.length})` }];
    for (const s of activeSources) {
      const shortLabel = s.label.replace(/^Meetup · /, "").replace(/^Discuss · /, "Discuss ");
      pills.push({ id: s.id, label: `${shortLabel} (${s.count})` });
    }

    for (const p of pills) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `filter-pill${state.source === p.id ? " active" : ""}`;
      btn.textContent = p.label;
      btn.addEventListener("click", () => {
        state.source = p.id;
        renderSourceFilters();
        renderFeed();
      });
      els.sourceFilters.appendChild(btn);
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
        renderKeywordChips();
        renderFeed();
      });
      els.keywordChips.appendChild(btn);
    }
  }

  function buildCard(item) {
    const article = document.createElement("article");
    article.className = `card${item.is_full ? " is-full" : ""}`;

    // Meta row
    const meta = document.createElement("div");
    meta.className = "card-meta";

    const srcBadge = document.createElement("span");
    srcBadge.className = `badge badge-source${item.source_group === "discuss" ? " discuss" : ""}`;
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

    if (item.venue) {
      const venue = document.createElement("p");
      venue.className = "card-venue";
      venue.textContent = `📍 ${item.venue}`;
      article.appendChild(venue);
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
        openLink.textContent = "Open Meetup ↗";
        actions.appendChild(openLink);
      } else {
        const openLink = document.createElement("a");
        openLink.className = "btn btn-primary";
        openLink.href = item.url;
        openLink.target = "_blank";
        openLink.rel = "noopener noreferrer";
        openLink.textContent = "Open Meetup ↗";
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
        btn.addEventListener("click", () => {
          state.search = "";
          state.source = "all";
          state.activeChip = null;
          els.searchInput.value = "";
          els.clearSearch.hidden = true;
          renderSourceFilters();
          renderKeywordChips();
          renderFeed();
        });
        empty.appendChild(btn);
      }
      els.feedList.appendChild(empty);
      return;
    }

    const frag = document.createDocumentFragment();
    for (const item of visible) {
      frag.appendChild(buildCard(item));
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
      renderSourceFilters();
      renderKeywordChips();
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
    els.clearSearch.hidden = state.search.length === 0;
    renderFeed();
  });

  els.clearSearch.addEventListener("click", () => {
    state.search = "";
    els.searchInput.value = "";
    els.clearSearch.hidden = true;
    els.searchInput.focus();
    renderFeed();
  });

  els.showFullToggle.addEventListener("change", (e) => {
    state.showFull = Boolean(e.target.checked);
    renderFeed();
  });

  els.refreshBtn.addEventListener("click", () => {
    loadFeed();
  });

  // Expose pure helpers for automated testing in Node/browser
  if (typeof window !== "undefined") {
    window.__HK_BADMINTON__ = {
      buildInquiryMessage,
      buildDiscussReplyMessage,
      buildDiscussPmMessage,
      buildWhatsAppUrl,
      QUICK_CHIPS,
    };
  }

  loadFeed();
})();
