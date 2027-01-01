(() => {
  const cfg = window.SYNCROMOVE;
  const $ = (s) => document.querySelector(s);
  const byName = new Map(cfg.locations.map((l) => [l.name.toLowerCase(), l]));
  let mode = "manual";
  let gps = null;
  let map = null, layer = null;
  const colors = ["#0f766e", "#2e90fa", "#f59e0b"];

  // ----- tabs -----
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
    mode = t.dataset.tab;
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
    document.querySelectorAll(".tabpane").forEach((p) => p.classList.toggle("hidden", p.dataset.pane !== mode));
  }));

  $("#when-mode").addEventListener("change", (e) => {
    const custom = e.target.value === "custom";
    $("#when-input").classList.toggle("hidden", !custom);
    if (custom && !$("#when-input").value) {
      const d = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);
      $("#when-input").value = d.toISOString().slice(0, 16);
    }
  });

  // ----- live location -----
  $("#gps-btn").addEventListener("click", () => {
    const status = $("#gps-status");
    if (!navigator.geolocation) { status.textContent = "This browser doesn't support geolocation."; return; }
    if (!window.isSecureContext) {
      status.textContent = "Live location needs HTTPS or localhost. Open the app at http://localhost:5000 or enter your location instead.";
      return;
    }
    status.textContent = "Waiting for permission…";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        gps = { lat: pos.coords.latitude, lng: pos.coords.longitude, acc: pos.coords.accuracy };
        status.textContent = `Got it: ${gps.lat.toFixed(5)}, ${gps.lng.toFixed(5)} (±${Math.round(gps.acc)} m). Click Predict.`;
      },
      (err) => {
        gps = null;
        status.textContent = err.code === 1
          ? "Permission denied. Allow location access in your browser, or enter your location instead."
          : "Couldn't get your location: " + err.message;
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 }
    );
  });

  function payload() {
    const p = {};
    if (cfg.username) p.username = cfg.username;
    if (mode === "gps") {
      if (!gps) throw new Error("Click “Get my location” first.");
      p.lat = gps.lat; p.lng = gps.lng;
    } else {
      const v = $("#loc-input").value.trim();
      const loc = byName.get(v.toLowerCase());
      if (!v) throw new Error("Enter your current location.");
      if (loc) p.location_id = loc.id; else p.location = v;
    }
    if ($("#when-mode").value === "custom" && $("#when-input").value) p.when = $("#when-input").value;
    return p;
  }

  async function post(url, body) {
    const r = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": cfg.csrf },
      body: JSON.stringify(body),
    });
    const data = await r.json().catch(() => ({ error: "Server error" }));
    if (!r.ok) throw new Error(data.error || "Request failed");
    return data;
  }

  function showError(msg) {
    const e = $("#error");
    e.textContent = msg || "";
    e.classList.toggle("hidden", !msg);
  }

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function render(data) {
    const res = $("#results");
    res.innerHTML = data.predictions.map((p, i) => `
      <div class="pred">
        <div class="rank r${i + 1}">${i + 1}</div>
        <div>
          <div class="name">${esc(p.name)}</div>
          <div class="sub">${esc(p.area)} · ${esc(p.category.replace("_", " "))} · ${p.distance_km} km away${p.visits_from_here ? ` · gone here ${p.visits_from_here}× from this spot` : ""}</div>
          <div class="bar"><span class="r${i + 1}" style="width:${Math.max(2, p.probability * 100).toFixed(1)}%"></span></div>
        </div>
        <div class="pct">${(p.probability * 100).toFixed(1)}%</div>
      </div>`).join("");
    const c = data.current;
    const where = c.mode === "gps" ? `live location → snapped to <strong>${esc(c.name)}</strong> (${c.snapped_km} km)` : `<strong>${esc(c.name)}</strong>`;
    $("#meta").innerHTML = `From ${where} at ${esc(data.when.slice(0, 16))} IST` +
      (data.previous ? ` · came from ${esc(data.previous)}` : "") +
      ` · ${data.history_visits} visits in history · ${esc(data.model)}`;
    drawMap(data);
  }

  function drawMap(data) {
    if (typeof L === "undefined") return;
    if (!map) {
      $("#map").innerHTML = "";
      map = L.map("map").setView([12.9716, 77.5946], 11);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18, attribution: "&copy; OpenStreetMap contributors",
      }).addTo(map);
    }
    if (layer) layer.remove();
    layer = L.layerGroup().addTo(map);
    const c = data.current;
    const pts = [[c.lat, c.lng]];
    L.circleMarker([c.lat, c.lng], { radius: 10, color: "#1b1f24", fillColor: "#1b1f24", fillOpacity: 0.9 })
      .bindTooltip("You: " + c.name, { permanent: true, direction: "top" }).addTo(layer);
    if (c.gps) L.circleMarker(c.gps, { radius: 5, color: "#b42318" }).bindTooltip("GPS fix").addTo(layer);
    data.predictions.forEach((p, i) => {
      pts.push([p.lat, p.lng]);
      L.polyline([[c.lat, c.lng], [p.lat, p.lng]], { color: colors[i], weight: 4 - i, dashArray: i ? "6 6" : null }).addTo(layer);
      L.circleMarker([p.lat, p.lng], { radius: 9, color: colors[i], fillColor: colors[i], fillOpacity: 0.85 })
        .bindTooltip(`${i + 1}. ${p.name} (${(p.probability * 100).toFixed(0)}%)`, { permanent: i === 0, direction: "top" })
        .addTo(layer);
    });
    map.fitBounds(pts, { padding: [40, 40], maxZoom: 13 });
  }

  $("#predict-btn").addEventListener("click", async () => {
    showError("");
    const btn = $("#predict-btn");
    try {
      const body = payload();
      btn.disabled = true; btn.textContent = "Predicting…";
      render(await post("/api/predict", body));
    } catch (e) { showError(e.message); }
    finally { btn.disabled = false; btn.textContent = "Predict next location"; }
  });

  const checkin = $("#checkin-btn");
  if (checkin) checkin.addEventListener("click", async () => {
    showError("");
    try {
      const body = payload(); delete body.when;
      const r = await post("/api/checkin", body);
      checkin.textContent = "Checked in at " + r.location;
      setTimeout(() => (checkin.textContent = "Check in here"), 2500);
    } catch (e) { showError(e.message); }
  });
})();
