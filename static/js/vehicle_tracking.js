(function () {
  "use strict";

  // ====== CONFIG ======
  const API_BASE = ""; // Flask prefix if any (e.g. "/admin")
  const DEFAULT_CENTER = [12.2958, 76.6394]; // Mysuru
  const DEFAULT_ZOOM = 12;
  const AUTO_FIT_ON_FIRST_LOAD = true;  // set false if you never want auto-fit
  // ====================

  // DOM refs
  const vehicleTable = document.getElementById('vehicleTable');
  const vehicleForm = document.getElementById('vehicleForm');
  const vehicleNumberInput = document.getElementById('vehicle_number');
  const vehicleIdInput = document.getElementById('vehicle_id');
  const vehicleSearch = document.getElementById('vehicleSearch');
  const summaryTable = document.getElementById('summaryTable');

  let currentEditId = null;
  let map = null;

  // One Leaflet marker per vehicle key
  // markers[vehicleKey] = L.Marker
  const markers = Object.create(null);

  // Track if we've fit bounds already
  let didFirstFit = false;

  // ---------- helpers ----------
  function normalizeVehicleNumber(v) {
    if (!v) return v;
    return v.toUpperCase().replace(/\s+/g, '');
  }
  function toast(msg, isError = false) {
    const div = document.createElement('div');
    div.className = `flash ${isError ? 'flash-error' : 'flash-success'}`;
    div.textContent = msg;
    const container = document.querySelector('.flash-messages');
    if (container) {
      container.appendChild(div);
      setTimeout(() => div.remove(), 5000);
    } else {
      // fallback
      console[isError ? 'error' : 'log'](msg);
    }
  }
  function parseTs(ts) {
    // robustly parse timestamps; fallback to 0 if bad
    const t = ts ? Date.parse(ts) : NaN;
    return Number.isFinite(t) ? t : 0;
  }
  function vehicleKeyFrom(gps) {
    // strongest unique id available
    return (
      gps.vehicle_id ??
      gps.custom_vehicle_id ??
      gps.vehicle_number ??
      gps.device_id ??
      gps.imei ??
      gps.id ??
      Math.random().toString(36).slice(2)
    ).toString();
  }
  function popupHtml(gps) {
    return `
      <strong>Vehicle:</strong> ${gps.vehicle_number || gps.custom_vehicle_id || 'N/A'}<br>
      <strong>Time:</strong> ${gps.timestamp || 'N/A'}<br>
      <strong>Speed:</strong> ${gps.speed ?? 'N/A'} km/h<br>
      <strong>Direction:</strong> ${gps.direction ?? 'N/A'}<br>
      <strong>Satellites:</strong> ${gps.satellite_count ?? 'N/A'}<br>
      <strong>Fix Status:</strong> ${gps.fix_status ?? 'N/A'}
    `;
  }

  // ---------- map ----------
  function initMap() {
    map = L.map('map').setView(DEFAULT_CENTER, DEFAULT_ZOOM);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap contributors'
    }).addTo(map);

    fetchGPSData(); // initial
  }

  // ---------- data: vehicles table ----------
  async function fetchVehicles() {
    try {
      const res = await fetch(`${API_BASE}/api/vehicles`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      const data = await res.json();
      renderVehicles(data || []);
    } catch (err) {
      console.error('Vehicles fetch error:', err);
      toast(`Failed to load vehicles: ${err.message}`, true);
    }
  }

  function renderVehicles(vehicles) {
    if (!vehicleTable) return;
    const tbody = vehicleTable.querySelector('tbody');
    tbody.innerHTML = '';
    if (!vehicles.length) {
      tbody.innerHTML = `<tr><td colspan="4">No vehicles found.</td></tr>`;
      return;
    }
    vehicles.forEach(v => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${v.id}</td>
        <td>${v.vehicle_number || ''}</td>
        <td>${v.custom_vehicle_id || ''}</td>
        <td class="action-buttons">
          <button class="btn btn-primary btn-sm" onclick="editVehicle(${v.id}, '${(v.vehicle_number || '').replace(/'/g, "\\'")}')"><i class="fas fa-edit"></i></button>
          <button class="btn btn-danger btn-sm" onclick="deleteVehicle(${v.id})"><i class="fas fa-trash"></i></button>
        </td>
      `;
      tbody.appendChild(tr);
    });
    searchVehicles();
  }

  function searchVehicles() {
    const searchTerm = (vehicleSearch?.value || '').toLowerCase();
    const rows = vehicleTable.querySelectorAll('tbody tr');
    rows.forEach(row => {
      const text = Array.from(row.cells).slice(0, -1).map(cell => cell.textContent.toLowerCase()).join(' ');
      row.style.display = text.includes(searchTerm) ? '' : 'none';
    });
  }

  // ---------- data: gps ----------
  async function fetchGPSData() {
    try {
      const response = await fetch(`${API_BASE}/gps-data`);
      if (!response.ok) throw new Error(`HTTP ${response.status}: ${response.statusText}`);
      const raw = await response.json();

      if (!Array.isArray(raw)) {
        console.error('GPS data is not an array:', raw);
        toast('Invalid GPS data format', true);
        return;
      }

      // Step 1: Choose the latest location per vehicle
      const latestByVehicle = Object.create(null);
      for (const gps of raw) {
        if (gps.latitude == null || gps.longitude == null) continue;
        const key = vehicleKeyFrom(gps);
        const t = parseTs(gps.timestamp);
        const current = latestByVehicle[key];
        if (!current || t >= current._ts) {
          latestByVehicle[key] = { ...gps, _ts: t };
        }
      }

      // Step 2: Update or create markers for vehicles currently present
      const seenKeys = new Set(Object.keys(latestByVehicle));
      for (const [key, gps] of Object.entries(latestByVehicle)) {
        const latLng = [Number(gps.latitude), Number(gps.longitude)];
        if (!Number.isFinite(latLng[0]) || !Number.isFinite(latLng[1])) continue;

        if (markers[key]) {
          // MOVE existing marker instead of creating a new one
          markers[key].setLatLng(latLng).setPopupContent(popupHtml(gps));
        } else {
          // Create once
          markers[key] = L.marker(latLng).addTo(map).bindPopup(popupHtml(gps));
        }
      }

      // Step 3: Remove markers for vehicles not present in this payload
      for (const key of Object.keys(markers)) {
        if (!seenKeys.has(key)) {
          map.removeLayer(markers[key]);
          delete markers[key];
        }
      }

      // Step 4: Fit bounds only on first load (optional)
      if (AUTO_FIT_ON_FIRST_LOAD && !didFirstFit && Object.keys(markers).length) {
        const group = L.featureGroup(Object.values(markers));
        map.fitBounds(group.getBounds().pad(0.2));
        didFirstFit = true;
      }

    } catch (error) {
      console.error("Error fetching GPS data:", error);
      toast(`Failed to load GPS data: ${error.message}`, true);
    }
  }

  // ---------- data: summaries ----------
  async function fetchSummaries() {
    try {
      const res = await fetch(`${API_BASE}/distance_summary`);
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      const data = await res.json();
      renderSummaries(data || []);
    } catch (err) {
      console.error('Summaries fetch error:', err);
      toast(`Failed to load summaries: ${err.message}`, true);
    }
  }

  function renderSummaries(summaries) {
    if (!summaryTable) return;
    const tbody = summaryTable.querySelector('tbody');
    tbody.innerHTML = '';
    const vehicleMap = {};
    summaries.forEach(s => {
      if (!vehicleMap[s.vehicle_number]) {
        vehicleMap[s.vehicle_number] = { daily: 0, weekly: 0, monthly: 0 };
      }
      vehicleMap[s.vehicle_number][s.period] = Number(s.total_distance_km || 0);
    });
    if (!Object.keys(vehicleMap).length) {
      tbody.innerHTML = `<tr><td colspan="4">No distance summaries available.</td></tr>`;
      return;
    }
    Object.entries(vehicleMap).forEach(([vehicle_number, distances]) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${vehicle_number}</td>
        <td>${distances.daily.toFixed(2)}</td>
        <td>${distances.weekly.toFixed(2)}</td>
        <td>${distances.monthly.toFixed(2)}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  // ---------- CRUD vehicles ----------
  async function addVehicle() {
    vehicleNumberInput.value = normalizeVehicleNumber(vehicleNumberInput.value);
    const formData = new FormData(vehicleForm);
    try {
      const res = await fetch(`${API_BASE}/add_vehicle`, { method: 'POST', body: formData });
      const json = await res.json().catch(() => ({}));
      if (res.ok && json.success) {
        toast("Vehicle added!");
        vehicleForm.reset();
        fetchVehicles();
        fetchSummaries();
      } else {
        toast(json.message || `Add failed (HTTP ${res.status})`, true);
      }
    } catch (err) {
      console.error('Add vehicle error:', err);
      toast("Network error", true);
    }
  }

  function editVehicle(id, number) {
    currentEditId = id;
    vehicleIdInput.value = id;
    vehicleNumberInput.value = (number || '').toUpperCase();
    document.getElementById('addBtn').textContent = 'Save Changes';
    document.getElementById('updateBtn').style.display = 'none';
    vehicleForm.action = '/update_vehicle';
  }

  async function updateVehicle() {
    if (!currentEditId) return toast("Select a vehicle to update!", true);
    vehicleNumberInput.value = normalizeVehicleNumber(vehicleNumberInput.value);
    const formData = new FormData(vehicleForm);
    try {
      const res = await fetch(`${API_BASE}/update_vehicle`, { method: 'POST', body: formData });
      const json = await res.json().catch(() => ({}));
      if (res.ok && json.success) {
        toast("Vehicle updated!");
        vehicleForm.reset();
        currentEditId = null;
        document.getElementById('addBtn').textContent = 'Add Vehicle';
        document.getElementById('updateBtn').style.display = 'inline-block';
        vehicleForm.action = '/add_vehicle';
        fetchVehicles();
        fetchSummaries();
      } else {
        toast(json.message || `Update failed (HTTP ${res.status})`, true);
      }
    } catch (err) {
      console.error('Update vehicle error:', err);
      toast("Network error", true);
    }
  }

  async function deleteVehicle(id) {
    if (!confirm("Are you sure you want to delete this vehicle?")) return;
    const formData = new FormData();
    formData.append('id', id);
    try {
      const res = await fetch(`${API_BASE}/delete_vehicle`, { method: 'POST', body: formData });
      const json = await res.json().catch(() => ({}));
      if (res.ok && json.success) {
        toast("Vehicle deleted!");
        fetchVehicles();
        fetchSummaries();
      } else {
        toast(json.message || `Delete failed (HTTP ${res.status})`, true);
      }
    } catch (err) {
      console.error('Delete vehicle error:', err);
      toast("Network error", true);
    }
  }

  // ---------- wire up ----------
  if (vehicleForm) {
    vehicleForm.addEventListener('submit', (e) => {
      e.preventDefault();
      if (currentEditId) updateVehicle();
      else addVehicle();
    });
  }
  if (vehicleSearch) vehicleSearch.addEventListener('input', searchVehicles);

  // expose for inline onclicks in table
  window.editVehicle = editVehicle;
  window.deleteVehicle = deleteVehicle;
  window.searchVehicles = searchVehicles;
  window.updateVehicle = updateVehicle;

  // ---------- boot ----------
  initMap();
  fetchVehicles();
  fetchSummaries();

  // periodic refresh
  setInterval(fetchGPSData, 10000);   // move markers every 10s
  setInterval(fetchVehicles, 30000);
  setInterval(fetchSummaries, 60000);
})();
