(() => {
  const PATHE = { lat: 52.00850, lon: 4.36331 };
  const WALK_FACTOR = 1.3;
  const WALK_M_PER_MIN = 80;

  const crow = (a, b) => {
    const rad = (d) => (d * Math.PI) / 180;
    const dLat = rad(b.lat - a.lat);
    const dLon = rad(b.lon - a.lon);
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(dLon / 2) ** 2;
    return 2 * 6371000 * Math.asin(Math.sqrt(h));
  };

  const formatDistance = (m) => (m < 1000 ? `${Math.round(m / 10) * 10} m` : `${(m / 1000).toFixed(1).replace(".", ",")} km`);

  const el = (tag, attrs = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else node.setAttribute(key, value);
    }
    for (const child of children.flat()) {
      if (child) node.append(child);
    }
    return node;
  };

  const restaurants = window.RESTAURANTS.map((r) => {
    const walk = crow(PATHE, r) * WALK_FACTOR;
    return { ...r, walk, minutes: Math.max(1, Math.round(walk / WALK_M_PER_MIN)) };
  });

  const price = (level) =>
    el("span", { class: "price", title: ["", "Voordelig", "Gemiddeld", "Wat duurder"][level], "aria-label": `Prijsniveau ${level} van 3` },
      el("span", { class: "on", text: "€".repeat(level) }),
      el("span", { class: "off", text: "€".repeat(3 - level) }));

  const gallery = (r) => {
    const wrap = el("div", { class: "photos" + (r.photos.length > 1 ? " multi" : "") });
    const track = el("div", { class: "track" });
    r.photos.forEach((photo, i) => {
      track.append(el("img", {
        src: photo.src,
        alt: photo.alt || r.name,
        loading: i === 0 ? "eager" : "lazy",
        decoding: "async",
      }));
    });
    wrap.append(track);
    if (r.photos.length > 1) {
      const dots = el("div", { class: "dots", "aria-hidden": "true" }, r.photos.map((_, i) => el("span", { class: i === 0 ? "active" : "" })));
      wrap.append(dots);
      track.addEventListener("scroll", () => {
        const index = Math.round(track.scrollLeft / track.clientWidth);
        [...dots.children].forEach((dot, i) => dot.classList.toggle("active", i === index));
      }, { passive: true });
    }
    return wrap;
  };

  const card = (r, rank) => {
    const links = el("div", { class: "links" },
      el("a", { class: "btn", href: r.site, target: "_blank", rel: "noopener", text: "Website" }),
      r.menu && el("a", { class: "btn alt", href: r.menu, target: "_blank", rel: "noopener", text: "Menukaart" }),
      el("a", {
        class: "btn ghost",
        href: `https://www.google.com/maps/dir/?api=1&origin=${PATHE.lat},${PATHE.lon}&destination=${encodeURIComponent(r.name + ", " + r.address + ", Delft")}&travelmode=walking`,
        target: "_blank",
        rel: "noopener",
        text: "Route",
      }));

    const burgers = r.burgers && r.burgers.length
      ? el("ul", { class: "burgers" }, r.burgers.map((b) => el("li", {}, el("span", { class: "b-name", text: b.name }), b.price && el("span", { class: "b-price", text: b.price })))) : null;

    return el("li", { class: "card" + (r.closed ? " is-closed" : ""), style: `--accent: var(--c${rank % 5})` },
      gallery(r),
      el("div", { class: "body" },
        el("div", { class: "top" },
          el("h2", { text: r.name }),
          price(r.price)),
        el("div", { class: "meta" },
          el("span", { class: "dist", text: `${formatDistance(r.walk)} · ${r.minutes} min lopen` }),
          el("span", { class: "addr", text: r.address }),
          r.hours && el("span", { class: "hours", text: r.hours })),
        r.tags && el("div", { class: "tags" }, r.tags.map((t) => el("span", { class: "tag", text: t }))),
        el("p", { class: "blurb", text: r.blurb }),
        burgers,
        r.closed && el("p", { class: "note closed-note", text: r.closed }),
        r.note && el("p", { class: "note", text: r.note }),
        links));
  };

  const list = document.getElementById("list");
  const closedList = document.getElementById("closed-list");
  const sorters = {
    distance: (a, b) => a.walk - b.walk,
    price: (a, b) => a.price - b.price || a.walk - b.walk,
    name: (a, b) => a.name.localeCompare(b.name, "nl"),
  };

  const render = (key) => {
    const sorted = [...restaurants].sort(sorters[key]);
    list.replaceChildren(...sorted.filter((r) => !r.closed).map((r, i) => card(r, i)));
    closedList.replaceChildren(...sorted.filter((r) => r.closed).map((r, i) => card(r, i + 3)));
    document.querySelectorAll("[data-sort]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.sort === key)));
  };

  document.querySelectorAll("[data-sort]").forEach((button) => button.addEventListener("click", () => render(button.dataset.sort)));
  render("distance");
})();
