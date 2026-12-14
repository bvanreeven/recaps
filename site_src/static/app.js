(function () {
  var store = {
    get: function (key) {
      try { return JSON.parse(localStorage.getItem(key)); } catch (e) { return null; }
    },
    set: function (key, value) {
      try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) {}
    }
  };

  var systemDark = window.matchMedia("(prefers-color-scheme: dark)");

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme || (systemDark.matches ? "dark" : "light");
  }

  systemDark.addEventListener("change", function () { applyTheme(store.get("theme")); });

  document.addEventListener("click", function (event) {
    if (!event.target.closest(".theme-toggle")) return;
    var theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    store.set("theme", theme);
    applyTheme(theme);
  });

  var watched = store.get("watched") || {};
  var follows = store.get("follows") || {};
  follows.competitions = follows.competitions || {};
  follows.clubs = follows.clubs || {};

  function isFollowed(kind, id) {
    return kind === "competition" ? follows.competitions[id] !== false : !!follows.clubs[id];
  }

  function setFollowed(kind, id, value) {
    if (kind === "competition") follows.competitions[id] = value;
    else if (value) follows.clubs[id] = true;
    else delete follows.clubs[id];
    store.set("follows", follows);
  }

  function applyFollows() {
    document.querySelectorAll("[data-follow]").forEach(function (button) {
      var parts = button.dataset.follow.split(":");
      var on = isFollowed(parts[0], parts.slice(1).join(":"));
      button.setAttribute("aria-pressed", on ? "true" : "false");
      button.querySelector(".follow-label").textContent = on ? "Volgend" : "Volgen";
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-follow]");
    if (!button) return;
    event.preventDefault();
    var parts = button.dataset.follow.split(":");
    var kind = parts[0], id = parts.slice(1).join(":");
    setFollowed(kind, id, !isFollowed(kind, id));
    applyFollows();
    updateTimeBased();
  });

  function markWatched(videoId) {
    watched[videoId] = Date.now();
    store.set("watched", watched);
    applyWatched();
  }

  function applyWatched() {
    document.querySelectorAll("[data-video]").forEach(function (button) {
      button.classList.toggle("watched", !!watched[button.dataset.video]);
    });
    document.querySelectorAll("[data-race-videos]").forEach(function (tile) {
      var ids = tile.dataset.raceVideos.split(" ").filter(Boolean);
      tile.classList.toggle("watched", ids.some(function (id) { return watched[id]; }));
    });
    document.querySelectorAll("[data-latest-videos]").forEach(function (league) {
      var groups = league.dataset.latestVideos.split("|").filter(Boolean);
      var badge = league.querySelector(".league-badge");
      var fresh = groups.filter(function (group) {
        return !group.split(" ").some(function (id) { return watched[id]; });
      }).length;
      badge.hidden = !groups.length;
      badge.classList.toggle("seen", !fresh);
      badge.textContent = fresh ? fresh + " nieuw" : "✓ gezien";
    });
  }

  function onVideoClick(event) {
    var link = event.target.closest("[data-video]");
    if (link) markWatched(link.dataset.video);
  }

  document.addEventListener("click", onVideoClick);
  document.addEventListener("auxclick", onVideoClick);

  function applyLimits() {
    document.querySelectorAll("[data-limit]").forEach(function (box) {
      var limit = Number(box.dataset.limit);
      var expanded = box.classList.contains("expanded");
      var rows = box.querySelectorAll(".hub-row");
      rows.forEach(function (row, index) { row.classList.toggle("over", !expanded && index >= limit); });
      if (rows.length <= limit) return;
      var more = box.querySelector(".more");
      if (!more) {
        more = document.createElement("button");
        more.type = "button";
        more.className = "more";
        box.appendChild(more);
      }
      more.textContent = expanded ? "Toon minder" : "Toon alle " + rows.length;
    });
  }

  document.addEventListener("click", function (event) {
    var more = event.target.closest(".more");
    if (!more) return;
    more.closest("[data-limit]").classList.toggle("expanded");
    applyLimits();
  });

  function markPending() {
    var now = Date.now();
    document.querySelectorAll(".pending[data-start]").forEach(function (el) {
      var future = Date.parse(el.dataset.start) > now;
      el.classList.toggle("future", future);
      el.title = future ? "Nog niet gespeeld" : "Nog geen samenvatting gevonden";
    });
  }

  function scrollToToday() {
    if (location.hash) return;
    var today = new Date();
    var iso = today.getFullYear() + "-" + String(today.getMonth() + 1).padStart(2, "0") + "-" + String(today.getDate()).padStart(2, "0");
    var blocks = document.querySelectorAll(".stage [data-date]");
    if (!blocks.length) return;
    var target = null;
    blocks.forEach(function (el) { if (el.dataset.date <= iso) target = el; });
    if (target && target !== blocks[0]) target.scrollIntoView({ block: "start" });
  }

  var MINUTE = 60000, HOUR = 60 * MINUTE, DAY = 24 * HOUR;

  function relative(ms) {
    if (ms < HOUR) return "over " + Math.max(1, Math.round(ms / MINUTE)) + " min";
    if (ms < DAY) return "over " + Math.round(ms / HOUR) + " uur";
    var days = Math.round(ms / DAY);
    return "over " + days + (days === 1 ? " dag" : " dagen");
  }

  function updateCountdowns(now) {
    document.querySelectorAll(".countdown[data-start]").forEach(function (el) {
      var diff = Date.parse(el.dataset.start) - now;
      el.textContent = diff > 0 ? relative(diff) : diff > -2 * HOUR ? "nu bezig" : "";
      el.classList.toggle("live", diff <= 0 && diff > -2 * HOUR);
    });
  }

  var nextFormat = new Intl.DateTimeFormat("nl-NL", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Amsterdam" });

  function nextLabel(ms) {
    var parts = {};
    nextFormat.formatToParts(new Date(ms)).forEach(function (part) { parts[part.type] = part.value; });
    return parts.weekday.replace(".", "") + " " + parts.day + " " + parts.month.replace(".", "") + " " + parts.hour + ":" + parts.minute;
  }

  function updateNext(now) {
    document.querySelectorAll(".league-next[data-starts]").forEach(function (el) {
      var starts = el.dataset.starts.split(" ").filter(Boolean).map(Date.parse);
      var live = starts.some(function (start) { return start <= now && start > now - 2 * HOUR; });
      var next = starts.filter(function (start) { return start > now; })[0];
      var dd = el.querySelector("dd");
      dd.classList.toggle("live", live);
      if (live) dd.textContent = "Nu bezig";
      else if (next) dd.textContent = nextLabel(next) + " · " + relative(next - now);
      else dd.textContent = "Geen wedstrijden gepland";
    });
  }

  function updateFeatures(now) {
    var features = Array.prototype.slice.call(document.querySelectorAll(".feature[data-end]"));
    if (!features.length) return;
    var next = null, last = null;
    features.forEach(function (feature) {
      if (!next && Date.parse(feature.dataset.end) + 3 * HOUR > now) next = feature;
      if (feature.dataset.hasVideo === "true" && Date.parse(feature.dataset.start) < now) last = feature;
      feature.hidden = true;
    });
    if (last && last !== next) {
      last.hidden = false;
      last.querySelector(".kicker").textContent = "Laatste weekend";
    }
    if (next) {
      next.hidden = false;
      next.querySelector(".kicker").textContent = Date.parse(next.dataset.start) <= now ? "Dit weekend" : "Volgend weekend";
    }
  }

  function updateTiles(now) {
    var done = 0;
    var tiles = document.querySelectorAll(".tile[data-end]");
    tiles.forEach(function (tile) {
      var finished = Date.parse(tile.dataset.end) + 2 * HOUR < now;
      tile.classList.toggle("upcoming", !finished);
      if (finished) done++;
    });
    var progress = document.querySelector(".progress[data-total]");
    if (progress && tiles.length) {
      var left = tiles.length - done;
      progress.textContent = done + " van " + tiles.length + " races verreden" + (left ? " · nog " + left + " te gaan" : "");
    }
  }

  function updateClubNext(now) {
    var shown = false;
    document.querySelectorAll(".club-next").forEach(function (card) {
      var start = Date.parse(card.dataset.start);
      var show = !shown && start + 2 * HOUR > now;
      card.hidden = !show;
      if (!show) return;
      shown = true;
      card.querySelector(".kicker").textContent = start <= now ? "Nu bezig" : "Volgende wedstrijd";
    });
  }

  var watchlist = document.querySelector("[data-watchlist]");

  function rowState(row, now) {
    if (row.hasAttribute("data-off")) return "off";
    var ids = row.dataset.videos.split(" ").filter(Boolean);
    if (ids.length) return ids.some(function (id) { return watched[id]; }) ? "watched" : "unseen";
    var start = Date.parse(row.dataset.start);
    if (start > now) return "upcoming";
    return now - start < 2 * DAY ? "pending" : "missing";
  }

  function rowVisible(card, row) {
    if (isFollowed("competition", card.dataset.competition)) return true;
    return (row.dataset.clubs || "").split(" ").some(function (id) { return id && isFollowed("club", id); });
  }

  function updateFollowSummary() {
    var summary = watchlist.querySelector(".follow-summary");
    var ids = watchlist.dataset.competitions.split(" ");
    var count = ids.filter(function (id) { return isFollowed("competition", id); }).length;
    var clubs = Object.keys(follows.clubs).length;
    var text = count === ids.length ? "Je volgt alle " + ids.length + " competities" : "Je volgt " + count + " van " + ids.length + " competities";
    if (clubs) text += " en " + clubs + (clubs === 1 ? " club" : " clubs");
    summary.textContent = text;
    summary.hidden = false;
  }

  function summarize(card, now) {
    var counts = { unseen: 0, watched: 0, pending: 0, upcoming: 0, missing: 0, off: 0 };
    var latestUnseen = 0, latestPlayed = 0, latest = 0, nextStart = Infinity, shown = 0;
    card.querySelectorAll(".watch-row").forEach(function (row) {
      var visible = rowVisible(card, row);
      row.hidden = !visible;
      if (!visible) return;
      shown++;
      var state = rowState(row, now);
      var start = Date.parse(row.dataset.start);
      counts[state]++;
      if (state === "off") return;
      latest = Math.max(latest, start);
      if (state === "unseen") latestUnseen = Math.max(latestUnseen, start);
      if (state === "upcoming") nextStart = Math.min(nextStart, start);
      else latestPlayed = Math.max(latestPlayed, start);
    });
    var section = null, sortKey = 0;
    if (!shown) return { section: null };
    if (counts.unseen) { section = now - latestUnseen < 5 * DAY ? "nieuw" : "eerder"; sortKey = -latestUnseen; }
    else if (counts.pending || (counts.upcoming && (counts.watched || counts.missing))) { section = "onderweg"; sortKey = -latestPlayed; }
    else if (counts.upcoming) { section = nextStart - now < 7 * DAY ? "binnenkort" : null; sortKey = nextStart; }
    else if (counts.watched) { section = "gezien"; sortKey = -latest; }
    return { section: section, sortKey: sortKey, counts: counts, nextStart: nextStart };
  }

  function badgeText(summary, now) {
    var counts = summary.counts;
    if (summary.section === "nieuw" || summary.section === "eerder") return counts.unseen + " nieuw";
    if (summary.section === "onderweg") return counts.pending ? counts.pending + " verwacht" : "volgende " + nextLabel(summary.nextStart);
    if (summary.section === "binnenkort") return relative(summary.nextStart - now);
    return "✓ gezien";
  }

  function updateWatchlist(now) {
    if (!watchlist) return;
    updateFollowSummary();
    var buckets = {};
    watchlist.querySelectorAll(".watch-card").forEach(function (card) {
      var summary = summarize(card, now);
      card.hidden = !summary.section;
      if (!summary.section) return;
      if (card.dataset.section !== summary.section) {
        card.open = summary.section === "nieuw" || summary.section === "onderweg";
        card.dataset.section = summary.section;
      }
      var counts = summary.counts;
      var total = counts.unseen + counts.watched + counts.pending + counts.upcoming + counts.missing;
      var available = counts.unseen + counts.watched;
      card.querySelector(".watch-progress").textContent = available ? " · " + available + " van " + total + (total === 1 ? " samenvatting" : " samenvattingen") : "";
      var badge = card.querySelector(".watch-badge");
      badge.hidden = false;
      badge.textContent = badgeText(summary, now);
      badge.dataset.state = summary.section;
      (buckets[summary.section] = buckets[summary.section] || []).push({ card: card, key: summary.sortKey });
    });
    var any = false;
    watchlist.querySelectorAll(".watch-section").forEach(function (section) {
      var items = (buckets[section.dataset.section] || []).sort(function (a, b) { return a.key - b.key; });
      var list = section.querySelector(".watch-cards");
      items.forEach(function (item) { list.appendChild(item.card); });
      section.hidden = !items.length;
      section.querySelector(".count").textContent = items.length;
      if (items.length) any = true;
    });
    watchlist.querySelector(".watch-empty").hidden = any;
  }

  function updateTimeBased() {
    var now = Date.now();
    markPending();
    updateCountdowns(now);
    updateNext(now);
    updateFeatures(now);
    updateTiles(now);
    updateClubNext(now);
    updateWatchlist(now);
  }

  function fold(text) {
    return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  var clubSearch = document.querySelector("[data-club-search]");

  function filterClubs() {
    var query = fold(clubSearch.value.trim());
    var found = false;
    document.querySelectorAll(".club-section").forEach(function (section) {
      var visible = 0;
      section.querySelectorAll(".club-tile").forEach(function (tile) {
        var match = !query || fold(tile.dataset.name).indexOf(query) !== -1;
        tile.hidden = !match;
        if (match) visible++;
      });
      section.hidden = !visible;
      section.querySelector(".count").textContent = visible;
      if (visible) found = true;
    });
    document.querySelector(".club-empty").hidden = found;
    queueContext();
  }

  if (clubSearch) clubSearch.addEventListener("input", filterClubs);

  var activeNav = document.querySelector(".subnav [aria-current]");
  if (activeNav) {
    var bar = activeNav.parentElement;
    bar.scrollLeft = activeNav.offsetLeft - (bar.clientWidth - activeNav.offsetWidth) / 2;
  }

  function measurePageHead() {
    var head = document.querySelector(".page-head");
    if (head) document.documentElement.style.setProperty("--page-head-h", head.offsetHeight + "px");
  }

  var context = document.querySelector(".page-context");
  var contextQueued = false;

  function updateContext() {
    contextQueued = false;
    if (!context) return;
    var limit = document.querySelector(".page-head").getBoundingClientRect().bottom + 40;
    var current = null;
    document.querySelectorAll("[data-context]").forEach(function (el) {
      if (el.offsetParent !== null && el.getBoundingClientRect().top <= limit) current = el;
    });
    context.textContent = current ? current.dataset.context : context.dataset.default;
    context.classList.toggle("scrolled", !!current);
  }

  function queueContext() {
    if (contextQueued) return;
    contextQueued = true;
    requestAnimationFrame(updateContext);
  }

  var updatedUrl = new URL("../updated.json", document.currentScript.src);
  var updatedFormat = new Intl.DateTimeFormat("nl-NL", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Amsterdam" });

  function showUpdated() {
    fetch(updatedUrl, { cache: "no-cache" })
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data || !data.updated) return;
        var parts = {};
        updatedFormat.formatToParts(new Date(data.updated)).forEach(function (part) { parts[part.type] = part.value; });
        var footer = document.querySelector("footer");
        var time = footer.querySelector("time");
        time.dateTime = data.updated;
        time.textContent = parts.day + "-" + parts.month + "-" + parts.year + " " + parts.hour + ":" + parts.minute;
        footer.hidden = false;
      })
      .catch(function () {});
  }

  measurePageHead();
  window.addEventListener("resize", function () { measurePageHead(); queueContext(); });
  window.addEventListener("scroll", queueContext, { passive: true });
  applyWatched();
  applyFollows();
  applyLimits();
  updateTimeBased();
  scrollToToday();
  updateContext();
  showUpdated();
  setInterval(updateTimeBased, MINUTE);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") updateTimeBased();
  });
})();
