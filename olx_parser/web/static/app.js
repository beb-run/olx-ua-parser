(() => {
  "use strict";

  const LISTING_AGE_STOPS = [
    { hours: 0, label: "0m" },
    { hours: 1, label: "1h" },
    { hours: 3, label: "3h" },
    { hours: 6, label: "6h" },
    { hours: 12, label: "12h" },
    { hours: 24, label: "24h" },
    { hours: 48, label: "2d" },
    { hours: 72, label: "3d" },
    { hours: 120, label: "5d" },
    { hours: 168, label: "7d" },
    { hours: 336, label: "14d" },
    { hours: 720, label: "30d" },
    { hours: 1440, label: "60d" },
    { hours: 2160, label: "90d" },
    { hours: null, label: "Any" },
  ];

  const ACCOUNT_AGE_STOPS = [
    { days: null, label: "Any" },
    { days: 7, label: "≥ 7d" },
    { days: 30, label: "≥ 30d" },
    { days: 90, label: "≥ 3m" },
    { days: 180, label: "≥ 6m" },
    { days: 365, label: "≥ 1y" },
    { days: 730, label: "≥ 2y" },
    { days: 1095, label: "≥ 3y" },
    { days: 1825, label: "≥ 5y" },
    { days: 2920, label: "≥ 8y" },
  ];

  const state = {
    inputMode: "keyword", // 'keyword' | 'url'
    rawOffers: [],
    filteredOffers: [],
    sourceLabel: "",
    minAgeIdx: 0,
    maxAgeIdx: LISTING_AGE_STOPS.length - 1,
    ageBasis: "created", // 'created' | 'refreshed'
    minAccountIdx: 0,
    sortBy: "account_age_desc",
    onlyNew: false,
    hidePromoted: false,
    deliveryOnly: false,
    sellerType: "all",
    condition: "all",
    quickFilter: "",
    isLoading: false,
  };

  // DOM refs
  const els = {
    tabKeyword: document.getElementById("tabKeyword"),
    tabUrl: document.getElementById("tabUrl"),
    keywordModeFields: document.getElementById("keywordModeFields"),
    urlModeFields: document.getElementById("urlModeFields"),
    toggleAdvancedBtn: document.getElementById("toggleAdvancedBtn"),
    advancedFields: document.getElementById("advancedFields"),
    searchForm: document.getElementById("searchForm"),
    queryInput: document.getElementById("queryInput"),
    cityInput: document.getElementById("cityInput"),
    priceMinInput: document.getElementById("priceMinInput"),
    priceMaxInput: document.getElementById("priceMaxInput"),
    excludeWordsInput: document.getElementById("excludeWordsInput"),
    urlInput: document.getElementById("urlInput"),
    proxyInput: document.getElementById("proxyInput"),
    categoryIdInput: document.getElementById("categoryIdInput"),
    olxSortSelect: document.getElementById("olxSortSelect"),
    maxPagesInput: document.getElementById("maxPagesInput"),
    maxItemsInput: document.getElementById("maxItemsInput"),
    delayInput: document.getElementById("delayInput"),
    fetchBtn: document.getElementById("fetchBtn"),
    loadSampleBtn: document.getElementById("loadSampleBtn"),
    recentRunsSelect: document.getElementById("recentRunsSelect"),
    sourceMeta: document.getElementById("sourceMeta"),
    statusBanner: document.getElementById("statusBanner"),

    listingAgeMinSlider: document.getElementById("listingAgeMinSlider"),
    listingAgeMaxSlider: document.getElementById("listingAgeMaxSlider"),
    listingAgeFill: document.getElementById("listingAgeFill"),
    listingAgeReadout: document.getElementById("listingAgeReadout"),
    basisCreatedBtn: document.getElementById("basisCreatedBtn"),
    basisRefreshedBtn: document.getElementById("basisRefreshedBtn"),
    presetChips: Array.from(document.querySelectorAll(".preset-chip")),

    minAccountAgeSlider: document.getElementById("minAccountAgeSlider"),
    accountAgeFill: document.getElementById("accountAgeFill"),
    accountAgeReadout: document.getElementById("accountAgeReadout"),
    sortSelect: document.getElementById("sortSelect"),

    chipOnlyNew: document.getElementById("chipOnlyNew"),
    chipHidePromoted: document.getElementById("chipHidePromoted"),
    chipDeliveryOnly: document.getElementById("chipDeliveryOnly"),
    sellerTypeFilter: document.getElementById("sellerTypeFilter"),
    conditionFilter: document.getElementById("conditionFilter"),
    quickFilterInput: document.getElementById("quickFilterInput"),
    exportCsvBtn: document.getElementById("exportCsvBtn"),
    exportJsonBtn: document.getElementById("exportJsonBtn"),

    statMatching: document.getElementById("statMatching"),
    statNew: document.getElementById("statNew"),
    statMedianPrice: document.getElementById("statMedianPrice"),
    statAvgAccountAge: document.getElementById("statAvgAccountAge"),

    emptyState: document.getElementById("emptyState"),
    tableWrap: document.getElementById("tableWrap"),
    resultsBody: document.getElementById("resultsBody"),
    sortableHeaders: Array.from(document.querySelectorAll("th.sortable")),
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatListingAge(hours) {
    if (hours === null || hours === undefined || Number.isNaN(hours)) return "Unknown";
    if (hours < 0) return "0m";
    if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`;
    if (hours < 48) {
      const wholeH = Math.floor(hours);
      const remM = Math.round((hours - wholeH) * 60);
      if (wholeH < 6 && remM >= 5) return `${wholeH}h ${remM}m`;
      return `${wholeH}h`;
    }
    const days = hours / 24;
    if (days < 60) return `${Math.round(days)}d`;
    const months = days / 30;
    if (months < 24) return `${months.toFixed(1)}mo`;
    return `${(days / 365).toFixed(1)}y`;
  }

  function formatAccountAge(days) {
    if (days === null || days === undefined || Number.isNaN(days)) return "Unknown";
    if (days < 1) return "<1d";
    const total = Math.floor(days);
    if (total < 30) return `${total}d`;
    if (total < 365) {
      const months = Math.floor(total / 30);
      const rem = total % 30;
      return months < 3 && rem >= 5 ? `${months}m ${rem}d` : `${months}m`;
    }
    const years = Math.floor(total / 365);
    const months = Math.floor((total % 365) / 30);
    return months > 0 ? `${years}y ${months}m` : `${years}y`;
  }

  function formatNumber(n) {
    return Math.round(n).toLocaleString("uk-UA");
  }

  function showBanner(kind, message) {
    if (!message) {
      els.statusBanner.className = "banner hidden";
      els.statusBanner.textContent = "";
      return;
    }
    els.statusBanner.className = `banner ${kind}`;
    els.statusBanner.textContent = message;
  }

  function setLoading(loading) {
    state.isLoading = loading;
    els.fetchBtn.disabled = loading;
    els.loadSampleBtn.disabled = loading;
    els.fetchBtn.querySelector(".btn-label").textContent = loading ? "Fetching…" : "Fetch Listings";
  }

  function setInputMode(mode) {
    state.inputMode = mode;
    const isKeyword = mode === "keyword";
    els.tabKeyword.classList.toggle("active", isKeyword);
    els.tabKeyword.setAttribute("aria-selected", String(isKeyword));
    els.tabUrl.classList.toggle("active", !isKeyword);
    els.tabUrl.setAttribute("aria-selected", String(!isKeyword));
    els.keywordModeFields.classList.toggle("hidden", !isKeyword);
    els.urlModeFields.classList.toggle("hidden", isKeyword);
  }

  function syncSlidersUI() {
    const maxStop = LISTING_AGE_STOPS.length - 1;
    els.listingAgeMinSlider.value = String(state.minAgeIdx);
    els.listingAgeMaxSlider.value = String(state.maxAgeIdx);

    const minPct = (state.minAgeIdx / maxStop) * 100;
    const maxPct = (state.maxAgeIdx / maxStop) * 100;
    els.listingAgeFill.style.left = `${minPct}%`;
    els.listingAgeFill.style.width = `${Math.max(0, maxPct - minPct)}%`;

    const minLabel = LISTING_AGE_STOPS[state.minAgeIdx].label;
    const maxLabel = LISTING_AGE_STOPS[state.maxAgeIdx].label;
    if (state.minAgeIdx === 0 && state.maxAgeIdx === maxStop) {
      els.listingAgeReadout.textContent = "Any age";
    } else if (state.minAgeIdx === 0) {
      els.listingAgeReadout.textContent = `≤ ${maxLabel}`;
    } else if (state.maxAgeIdx === maxStop) {
      els.listingAgeReadout.textContent = `≥ ${minLabel}`;
    } else {
      els.listingAgeReadout.textContent = `${minLabel} – ${maxLabel}`;
    }

    els.presetChips.forEach((chip) => {
      const pMin = Number(chip.dataset.min);
      const pMax = Number(chip.dataset.max);
      chip.classList.toggle("active", pMin === state.minAgeIdx && pMax === state.maxAgeIdx);
    });

    const accMaxStop = ACCOUNT_AGE_STOPS.length - 1;
    els.minAccountAgeSlider.value = String(state.minAccountIdx);
    const accPct = (state.minAccountIdx / accMaxStop) * 100;
    els.accountAgeFill.style.left = "0%";
    els.accountAgeFill.style.width = `${accPct}%`;
    els.accountAgeReadout.textContent = ACCOUNT_AGE_STOPS[state.minAccountIdx].label;
  }

  function offerAgeHours(offer) {
    if (state.ageBasis === "refreshed") {
      return offer.refreshed_age_hours ?? offer.listing_age_hours;
    }
    return offer.listing_age_hours;
  }

  function applyClientFiltersAndSort() {
    const minAgeHours = LISTING_AGE_STOPS[state.minAgeIdx].hours;
    const maxAgeHours = LISTING_AGE_STOPS[state.maxAgeIdx].hours;
    const minAccountDays = ACCOUNT_AGE_STOPS[state.minAccountIdx].days;
    const q = state.quickFilter.trim().toLowerCase();

    const filtered = state.rawOffers.filter((o) => {
      const ageH = offerAgeHours(o);
      if (minAgeHours !== null && minAgeHours > 0) {
        if (ageH === null || ageH === undefined || ageH < minAgeHours) return false;
      }
      if (maxAgeHours !== null) {
        if (ageH === null || ageH === undefined || ageH > maxAgeHours) return false;
      }
      if (minAccountDays !== null) {
        if (
          o.seller_account_age_days === null ||
          o.seller_account_age_days === undefined ||
          o.seller_account_age_days < minAccountDays
        ) {
          return false;
        }
      }
      if (state.onlyNew && !o.is_new) return false;
      if (state.hidePromoted && o.is_promoted) return false;
      if (state.deliveryOnly && !o.delivery_available) return false;
      if (state.sellerType !== "all" && o.seller_type !== state.sellerType) return false;
      if (state.condition !== "all" && o.condition !== state.condition) return false;
      if (q) {
        const hay = `${o.title || ""} ${o.city || ""} ${o.region || ""} ${o.seller_name || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const tieCreatedDesc = (a, b) => {
      const ta = a.created_time ? Date.parse(a.created_time) : -Infinity;
      const tb = b.created_time ? Date.parse(b.created_time) : -Infinity;
      if (tb !== ta) return tb - ta;
      return a.offer_id - b.offer_id;
    };

    filtered.sort((a, b) => {
      if (state.sortBy === "account_age_desc" || state.sortBy === "account_age_asc") {
        const aNull = a.seller_account_age_days === null || a.seller_account_age_days === undefined;
        const bNull = b.seller_account_age_days === null || b.seller_account_age_days === undefined;
        if (aNull !== bNull) return aNull ? 1 : -1;
        if (!aNull && a.seller_account_age_days !== b.seller_account_age_days) {
          return state.sortBy === "account_age_desc"
            ? b.seller_account_age_days - a.seller_account_age_days
            : a.seller_account_age_days - b.seller_account_age_days;
        }
        return tieCreatedDesc(a, b);
      }

      if (state.sortBy === "listing_age_asc" || state.sortBy === "listing_age_desc") {
        const ha = offerAgeHours(a);
        const hb = offerAgeHours(b);
        const aNull = ha === null || ha === undefined;
        const bNull = hb === null || hb === undefined;
        if (aNull !== bNull) return aNull ? 1 : -1;
        if (!aNull && ha !== hb) {
          return state.sortBy === "listing_age_asc" ? ha - hb : hb - ha;
        }
        return a.offer_id - b.offer_id;
      }

      if (state.sortBy === "price_asc" || state.sortBy === "price_desc") {
        const aNull = a.price === null || a.price === undefined;
        const bNull = b.price === null || b.price === undefined;
        if (aNull !== bNull) return aNull ? 1 : -1;
        if (!aNull && a.price !== b.price) {
          return state.sortBy === "price_asc" ? a.price - b.price : b.price - a.price;
        }
        return tieCreatedDesc(a, b);
      }

      return 0;
    });

    state.filteredOffers = filtered;
    renderStats();
    renderTable();
    syncSortHeaders();
  }

  function syncSortHeaders() {
    els.sortSelect.value = state.sortBy;
    els.sortableHeaders.forEach((th) => {
      const group = th.dataset.sort;
      const active = state.sortBy.startsWith(group);
      th.classList.toggle("active-sort", active);
      const baseText = th.dataset.baseLabel || th.textContent.replace(/[▲▼]/g, "").trim();
      th.dataset.baseLabel = baseText;
      if (!active) {
        th.textContent = baseText;
      } else {
        const arrow = state.sortBy.endsWith("_desc") ? "▼" : "▲";
        th.textContent = `${baseText} ${arrow}`;
      }
    });
  }

  function renderStats() {
    const total = state.rawOffers.length;
    const shown = state.filteredOffers.length;
    els.statMatching.textContent = `${shown} / ${total}`;
    els.statNew.textContent = String(state.filteredOffers.filter((o) => o.is_new).length);

    const prices = state.filteredOffers
      .filter((o) => typeof o.price === "number" && !Number.isNaN(o.price))
      .map((o) => ({ price: o.price, cur: o.currency || "UAH" }))
      .sort((a, b) => a.price - b.price);

    if (prices.length > 0) {
      const mid = Math.floor(prices.length / 2);
      const med = prices.length % 2 === 1 ? prices[mid].price : (prices[mid - 1].price + prices[mid].price) / 2;
      const cur = prices[mid].cur;
      els.statMedianPrice.textContent = `${formatNumber(med)} ${cur}`;
    } else {
      els.statMedianPrice.textContent = "—";
    }

    const accountAges = state.filteredOffers
      .map((o) => o.seller_account_age_days)
      .filter((d) => typeof d === "number" && !Number.isNaN(d));

    if (accountAges.length > 0) {
      const avg = accountAges.reduce((acc, v) => acc + v, 0) / accountAges.length;
      els.statAvgAccountAge.textContent = formatAccountAge(avg);
    } else {
      els.statAvgAccountAge.textContent = "—";
    }

    const hasFiltered = shown > 0;
    els.exportCsvBtn.disabled = !hasFiltered;
    els.exportJsonBtn.disabled = !hasFiltered;
  }

  function accountTrustClass(days) {
    if (days === null || days === undefined) return "account-unknown";
    if (days >= 730) return "account-veteran";
    if (days >= 30) return "account-mid";
    return "account-fresh";
  }

  function renderTable() {
    if (state.rawOffers.length === 0) {
      els.tableWrap.classList.add("hidden");
      els.emptyState.classList.remove("hidden");
      els.emptyState.innerHTML = `
        <h2>No listings loaded yet</h2>
        <p>Run a search above or click <strong>Load Sample Dataset</strong> to explore interactive listing-age filtering and account-age sorting.</p>
      `;
      return;
    }

    if (state.filteredOffers.length === 0) {
      els.tableWrap.classList.add("hidden");
      els.emptyState.classList.remove("hidden");
      els.emptyState.innerHTML = `
        <h2>No listings match the current sliders or filters</h2>
        <p>Widen the <strong>Listing Age Threshold</strong> slider, lower the <strong>Min Seller Account Age</strong>, or clear active filter chips.</p>
      `;
      return;
    }

    els.emptyState.classList.add("hidden");
    els.tableWrap.classList.remove("hidden");

    const rowsHtml = state.filteredOffers
      .map((o) => {
        const thumbHtml = o.thumbnail_url
          ? `<img class="thumb" src="${escapeHtml(o.thumbnail_url)}" alt="" loading="lazy" />`
          : `<span class="thumb-placeholder">OLX</span>`;

        const priceMain = o.free
          ? "Free"
          : o.exchange
            ? "Exchange"
            : typeof o.price === "number"
              ? `${formatNumber(o.price)} ${escapeHtml(o.currency || "UAH")}`
              : escapeHtml(o.price_display || "—");

        const priceSubs = [];
        if (o.negotiable) priceSubs.push("Negotiable");
        if (typeof o.price_delta === "number" && Math.abs(o.price_delta) > 0) {
          const sign = o.price_delta > 0 ? "+" : "";
          const cls = o.price_delta < 0 ? "delta-drop" : "delta-rise";
          priceSubs.push(`<span class="${cls}">${sign}${formatNumber(o.price_delta)} ${escapeHtml(o.currency || "")}</span>`);
        }

        const primaryAge = offerAgeHours(o);
        let ageSub = "";
        if (
          state.ageBasis === "created" &&
          typeof o.listing_age_hours === "number" &&
          typeof o.refreshed_age_hours === "number" &&
          o.listing_age_hours - o.refreshed_age_hours >= 12
        ) {
          ageSub = `Bumped ${formatListingAge(o.refreshed_age_hours)} ago`;
        } else if (o.created_time) {
          ageSub = o.created_time.slice(0, 10);
        }

        const accClass = accountTrustClass(o.seller_account_age_days);
        const accLabel = formatAccountAge(o.seller_account_age_days);
        const joinedLabel = o.seller_created_at ? `Since ${o.seller_created_at.slice(0, 7)}` : "Join date hidden";

        const signals = [];
        if (o.is_new) signals.push(`<span class="signal-pill signal-new">NEW</span>`);
        if (o.delivery_available) signals.push(`<span class="signal-pill signal-delivery">OLX Delivery</span>`);
        if (o.is_promoted) signals.push(`<span class="signal-pill signal-promo">TOP</span>`);

        const condText = o.condition_label || (o.condition ? o.condition : "");
        const locationMain = o.city || "—";
        const locationSub = o.district || o.region || "";

        return `
          <tr>
            <td>
              <div class="listing-cell">
                ${thumbHtml}
                <div>
                  <a class="listing-title" href="${escapeHtml(o.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(o.title)}</a>
                  <div class="listing-sub">ID ${o.offer_id}${condText ? ` · ${escapeHtml(condText)}` : ""}</div>
                </div>
              </div>
            </td>
            <td>
              <div class="price-main">${priceMain}</div>
              ${priceSubs.length ? `<div class="price-sub">${priceSubs.join(" · ")}</div>` : ""}
            </td>
            <td>
              <div class="age-primary">${escapeHtml(formatListingAge(primaryAge))}</div>
              ${ageSub ? `<div class="age-sub">${escapeHtml(ageSub)}</div>` : ""}
            </td>
            <td>
              <span class="account-badge ${accClass}">${escapeHtml(accLabel)}</span>
              <div class="age-sub">${escapeHtml(joinedLabel)}</div>
            </td>
            <td>
              <div class="seller-name">${escapeHtml(o.seller_name || "Unknown")}</div>
              <div class="seller-kind">${escapeHtml(o.seller_type)}${o.company_name ? ` · ${escapeHtml(o.company_name)}` : ""}</div>
            </td>
            <td>
              <div class="seller-name">${escapeHtml(locationMain)}</div>
              ${locationSub ? `<div class="age-sub">${escapeHtml(locationSub)}</div>` : ""}
            </td>
            <td>
              <div class="signals-wrap">${signals.join("") || '<span class="age-sub">—</span>'}</div>
            </td>
          </tr>
        `;
      })
      .join("");

    els.resultsBody.innerHTML = rowsHtml;
  }

  function handleSearchResponse(data) {
    state.rawOffers = Array.isArray(data.offers) ? data.offers : [];
    state.sourceLabel = data.source_label || "";
    const runTag = data.run_id ? `Run #${data.run_id} · ` : "";
    els.sourceMeta.innerHTML = `<strong>${escapeHtml(runTag + state.sourceLabel)}</strong> — ${data.total_fetched} fetched (${data.new_count} new)`;

    if (Array.isArray(data.warnings) && data.warnings.length > 0) {
      showBanner("info", data.warnings.join(" "));
    } else {
      showBanner("", "");
    }

    applyClientFiltersAndSort();
    refreshRecentRuns();
  }

  async function refreshRecentRuns() {
    try {
      const resp = await fetch("/api/runs?limit=20");
      if (!resp.ok) return;
      const runs = await resp.json();
      const prevVal = els.recentRunsSelect.value;
      els.recentRunsSelect.innerHTML = '<option value="">Recent saved runs…</option>';
      runs.forEach((r) => {
        const opt = document.createElement("option");
        opt.value = String(r.run_id);
        const dt = String(r.created_at || "").slice(0, 16).replace("T", " ");
        const label = r.source_label.length > 32 ? `${r.source_label.slice(0, 31).trimEnd()}…` : r.source_label;
        opt.textContent = `#${r.run_id} · ${label} (${r.total_fetched} ads · ${dt})`;
        els.recentRunsSelect.appendChild(opt);
      });
      if (prevVal) els.recentRunsSelect.value = prevVal;
    } catch {
      // ignore background refresh error
    }
  }

  async function submitLiveSearch(evt) {
    evt.preventDefault();
    if (state.isLoading) return;

    const payload = {
      olx_sort: els.olxSortSelect.value,
      max_pages: Number(els.maxPagesInput.value) || 5,
      max_items: Number(els.maxItemsInput.value) || 200,
      delay_seconds: Number(els.delayInput.value) || 0.6,
      proxy: els.proxyInput.value.trim() || null,
    };

    if (state.inputMode === "url") {
      payload.url = els.urlInput.value.trim() || null;
      if (!payload.url) {
        showBanner("error", "Please paste an olx.ua search or category URL.");
        return;
      }
    } else {
      payload.query = els.queryInput.value.trim() || null;
      payload.city = els.cityInput.value.trim() || null;
      if (els.priceMinInput.value !== "") payload.price_min = Number(els.priceMinInput.value);
      if (els.priceMaxInput.value !== "") payload.price_max = Number(els.priceMaxInput.value);
      if (els.categoryIdInput.value !== "") payload.category_id = Number(els.categoryIdInput.value);
      const rawExcl = els.excludeWordsInput.value.trim();
      if (rawExcl) {
        payload.exclude_words = rawExcl.split(",").map((w) => w.trim()).filter(Boolean);
      }
      if (!payload.query && !payload.category_id) {
        showBanner("error", "Enter a search query or Category ID, or switch to Paste OLX.ua URL.");
        return;
      }
    }

    setLoading(true);
    showBanner("info", "Fetching listings from OLX.ua…");

    try {
      const resp = await fetch("/api/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showBanner("error", body.detail || `Request failed with HTTP ${resp.status}`);
        return;
      }
      handleSearchResponse(body);
    } catch (err) {
      showBanner("error", `Network error: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  async function loadSampleDataset() {
    if (state.isLoading) return;
    setLoading(true);
    showBanner("info", "Loading sample OLX.ua dataset…");
    try {
      const resp = await fetch("/api/sample", { method: "POST" });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showBanner("error", body.detail || `Failed to load sample dataset (${resp.status})`);
        return;
      }
      handleSearchResponse(body);
    } catch (err) {
      showBanner("error", `Error loading sample dataset: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  async function loadSavedRun(runId) {
    if (!runId || state.isLoading) return;
    setLoading(true);
    try {
      const resp = await fetch(`/api/runs/${encodeURIComponent(runId)}`);
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        showBanner("error", body.detail || "Could not load saved run.");
        return;
      }
      handleSearchResponse(body);
    } catch (err) {
      showBanner("error", `Error loading saved run: ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  async function exportCurrent(format) {
    if (!state.filteredOffers.length) return;
    try {
      const resp = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format, offers: state.filteredOffers }),
      });
      if (!resp.ok) {
        showBanner("error", `Export failed (HTTP ${resp.status})`);
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `olx-ua-listings.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showBanner("error", `Export error: ${err.message}`);
    }
  }

  // Event bindings
  els.tabKeyword.addEventListener("click", () => setInputMode("keyword"));
  els.tabUrl.addEventListener("click", () => setInputMode("url"));

  els.toggleAdvancedBtn.addEventListener("click", () => {
    const isHidden = els.advancedFields.classList.toggle("hidden");
    els.toggleAdvancedBtn.setAttribute("aria-expanded", String(!isHidden));
  });

  els.searchForm.addEventListener("submit", submitLiveSearch);
  els.loadSampleBtn.addEventListener("click", loadSampleDataset);
  els.recentRunsSelect.addEventListener("change", (e) => {
    if (e.target.value) loadSavedRun(e.target.value);
  });

  // Dual-thumb listing age slider
  els.listingAgeMinSlider.addEventListener("input", () => {
    const maxStop = LISTING_AGE_STOPS.length - 1;
    let val = Number(els.listingAgeMinSlider.value);
    if (val >= maxStop) val = maxStop - 1;
    if (val > state.maxAgeIdx) {
      state.maxAgeIdx = val;
    }
    state.minAgeIdx = val;
    syncSlidersUI();
    applyClientFiltersAndSort();
  });

  els.listingAgeMaxSlider.addEventListener("input", () => {
    let val = Number(els.listingAgeMaxSlider.value);
    if (val < state.minAgeIdx) {
      state.minAgeIdx = val;
    }
    state.maxAgeIdx = val;
    syncSlidersUI();
    applyClientFiltersAndSort();
  });

  // Quick age presets
  els.presetChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      state.minAgeIdx = Number(chip.dataset.min);
      state.maxAgeIdx = Number(chip.dataset.max);
      syncSlidersUI();
      applyClientFiltersAndSort();
    });
  });

  // Timestamp basis toggle (Posted vs Refreshed)
  [els.basisCreatedBtn, els.basisRefreshedBtn].forEach((btn) => {
    btn.addEventListener("click", () => {
      state.ageBasis = btn.dataset.basis;
      els.basisCreatedBtn.classList.toggle("active", state.ageBasis === "created");
      els.basisRefreshedBtn.classList.toggle("active", state.ageBasis === "refreshed");
      applyClientFiltersAndSort();
    });
  });

  // Min seller account age slider
  els.minAccountAgeSlider.addEventListener("input", () => {
    state.minAccountIdx = Number(els.minAccountAgeSlider.value);
    syncSlidersUI();
    applyClientFiltersAndSort();
  });

  // Sort dropdown & clickable table headers
  els.sortSelect.addEventListener("change", (e) => {
    state.sortBy = e.target.value;
    applyClientFiltersAndSort();
  });

  els.sortableHeaders.forEach((th) => {
    th.addEventListener("click", () => {
      const group = th.dataset.sort;
      if (state.sortBy === `${group}_desc`) {
        state.sortBy = `${group}_asc`;
      } else if (state.sortBy === `${group}_asc`) {
        state.sortBy = `${group}_desc`;
      } else {
        state.sortBy = group === "account_age" ? "account_age_desc" : `${group}_asc`;
      }
      applyClientFiltersAndSort();
    });
  });

  // Quick marketplace toggle chips
  function bindToggleChip(el, key) {
    el.addEventListener("click", () => {
      state[key] = !state[key];
      el.setAttribute("aria-pressed", String(state[key]));
      applyClientFiltersAndSort();
    });
  }
  bindToggleChip(els.chipOnlyNew, "onlyNew");
  bindToggleChip(els.chipHidePromoted, "hidePromoted");
  bindToggleChip(els.chipDeliveryOnly, "deliveryOnly");

  els.sellerTypeFilter.addEventListener("change", (e) => {
    state.sellerType = e.target.value;
    applyClientFiltersAndSort();
  });
  els.conditionFilter.addEventListener("change", (e) => {
    state.condition = e.target.value;
    applyClientFiltersAndSort();
  });
  els.quickFilterInput.addEventListener("input", (e) => {
    state.quickFilter = e.target.value;
    applyClientFiltersAndSort();
  });

  els.exportCsvBtn.addEventListener("click", () => exportCurrent("csv"));
  els.exportJsonBtn.addEventListener("click", () => exportCurrent("json"));

  // Initial state
  syncSlidersUI();
  syncSortHeaders();
  refreshRecentRuns();
})();
