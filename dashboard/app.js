let activeStoreId = "ST1008";
const BASE_URL = "http://localhost:8000";
const POLLING_INTERVAL_MS = 5000;

// Application State
let chartInstance = null;
let isRefreshing = false;

document.addEventListener("DOMContentLoaded", () => {
    // Initial Render
    initializeChart();
    
    // Fetch available store IDs and populate selector
    fetchAvailableStores().then(() => {
        fetchDashboardData();
    });

    // Handle change of store
    const storeSelector = document.getElementById("store-selector");
    if (storeSelector) {
        storeSelector.addEventListener("change", (e) => {
            activeStoreId = e.target.value;
            fetchDashboardData();
        });
    }

    // Set polling loop
    setInterval(fetchDashboardData, POLLING_INTERVAL_MS);
});

async function fetchAvailableStores() {
    try {
        const res = await fetch(`${BASE_URL}/stores`);
        if (!res.ok) throw new Error("Could not fetch stores list");
        
        const data = await res.json();
        const stores = data.stores || [];
        
        const storeSelector = document.getElementById("store-selector");
        if (storeSelector && stores.length > 0) {
            const currentSel = activeStoreId;
            storeSelector.innerHTML = "";
            
            stores.forEach(store => {
                const opt = document.createElement("option");
                opt.value = store;
                opt.innerText = store;
                if (store === currentSel) {
                    opt.selected = true;
                }
                storeSelector.appendChild(opt);
            });
            
            if (!stores.includes(currentSel)) {
                activeStoreId = stores[0];
                storeSelector.value = activeStoreId;
            }
        }
    } catch (err) {
        console.error("Failed to load stores list:", err);
    }
}

// Initialize Chart.js
function initializeChart() {
    const ctx = document.getElementById("dwellChart").getContext("2d");
    
    chartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: [],
            datasets: [{
                label: 'Dwell Time (seconds)',
                data: [],
                backgroundColor: 'rgba(99, 102, 241, 0.4)',
                borderColor: '#6366f1',
                borderWidth: 2,
                borderRadius: 6,
                hoverBackgroundColor: 'rgba(6, 182, 212, 0.5)',
                hoverBorderColor: '#06b6d4'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: 'rgba(15, 23, 42, 0.9)',
                    titleFont: { family: 'Outfit', size: 13, weight: 'bold' },
                    bodyFont: { family: 'Outfit', size: 12 },
                    padding: 10,
                    borderColor: 'rgba(255, 255, 255, 0.08)',
                    borderWidth: 1,
                    displayColors: false,
                    callbacks: {
                        label: function(context) {
                            return ` Dwell Time: ${context.parsed.y}s`;
                        }
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8', font: { family: 'Outfit', size: 11 } }
                },
                y: {
                    grid: { color: 'rgba(255, 255, 255, 0.04)' },
                    ticks: { color: '#94a3b8', font: { family: 'Outfit', size: 11 } },
                    border: { dash: [5, 5] }
                }
            }
        }
    });
}

// Fetch all dashboard data concurrently
async function fetchDashboardData() {
    if (isRefreshing) return;
    isRefreshing = true;

    // Trigger visual spinning sync indicator
    const syncIcon = document.getElementById("sync-icon");
    if (syncIcon) syncIcon.classList.add("refreshing");

    try {
        const [metricsRes, funnelRes, heatmapRes, anomaliesRes, healthRes] = await Promise.all([
            fetch(`${BASE_URL}/stores/${activeStoreId}/metrics`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/funnel`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/heatmap`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/anomalies`),
            fetch(`${BASE_URL}/health`)
        ]);

        // Throw if any endpoint is down
        if (!metricsRes.ok || !funnelRes.ok || !heatmapRes.ok || !anomaliesRes.ok || !healthRes.ok) {
            throw new Error("One or more API endpoints returned non-200 responses.");
        }

        const metrics = await metricsRes.json();
        const funnel = await funnelRes.json();
        const heatmap = await heatmapRes.json();
        const anomalies = await anomaliesRes.json();
        const health = await healthRes.json();

        // Update UI
        updateStatusBar(true, "Connected");
        updateMetricsCards(metrics);
        updateFunnel(funnel);
        updateHeatmap(heatmap);
        updateDwellChart(metrics);
        updateAnomalies(anomalies);
        
        // Update last refreshed stamp
        const now = new Date();
        document.getElementById("last-updated").innerText = `Updated at ${now.toLocaleTimeString()}`;

    } catch (error) {
        console.error("Dashboard fetch error:", error);
        updateStatusBar(false, "Offline / Connection Lost");
    } finally {
        isRefreshing = false;
        if (syncIcon) {
            // Delay removal slightly for smooth spin animation
            setTimeout(() => syncIcon.classList.remove("refreshing"), 600);
        }
    }
}

// Handle Status bar connection notifications
function updateStatusBar(isOnline, message) {
    const statusBar = document.getElementById("status-bar");
    const statusText = document.getElementById("status-text");

    if (isOnline) {
        statusBar.className = "status-online";
        statusText.innerHTML = "";
    } else {
        statusBar.className = "status-offline";
        statusText.innerHTML = `<i class="fa-solid fa-circle-exclamation"></i> ${message} — Retrying connections in 5s...`;
    }
}

// Update Top KPI Cards
function updateMetricsCards(metrics) {
    animateValue("kpi-visitors", metrics.unique_visitors);
    
    // Percentage Values
    animatePercentage("kpi-conversion", metrics.conversion_rate * 100);
    animateValue("kpi-queue", metrics.queue_depth);
    animatePercentage("kpi-abandon", metrics.abandonment_rate * 100);
}

// Smoothly animate counting numbers
function animateValue(id, targetVal) {
    const el = document.getElementById(id);
    if (!el) return;

    const startVal = parseInt(el.innerText) || 0;
    if (startVal === targetVal) return;

    const duration = 800; // ms
    const startTime = performance.now();

    function update(now) {
        const elapsed = now - startTime;
        const progress = Math.min(elapsed / duration, 1);
        
        // Ease out quadratic
        const easeProgress = progress * (2 - progress);
        const currentVal = Math.round(startVal + (targetVal - startVal) * easeProgress);
        
        el.innerText = currentVal;

        if (progress < 1) {
            requestAnimationFrame(update);
        } else {
            el.innerText = targetVal;
        }
    }
    requestAnimationFrame(update);
}

function animatePercentage(id, targetVal) {
    const el = document.getElementById(id);
    if (!el) return;

    const startVal = parseFloat(el.innerText) || 0;
    if (startVal === targetVal) return;

    const duration = 800;
    const startTime = performance.now();

    function update(now) {
        const elapsed = now - startTime;
        const progress = Math.min(elapsed / duration, 1);
        const easeProgress = progress * (2 - progress);
        const currentVal = (startVal + (targetVal - startVal) * easeProgress).toFixed(2);
        
        el.innerText = `${currentVal}%`;

        if (progress < 1) {
            requestAnimationFrame(update);
        } else {
            el.innerText = `${targetVal.toFixed(2)}%`;
        }
    }
    requestAnimationFrame(update);
}

// Render horizontal Conversion Funnel
function updateFunnel(funnelData) {
    const container = document.getElementById("funnel-bars-container");
    if (!container) return;

    container.innerHTML = "";
    
    const funnelList = funnelData.funnel || [];
    if (funnelList.length === 0) {
        container.innerHTML = `<p class="kpi-meta text-center py-4">No visitor session records found today.</p>`;
        return;
    }

    const maxCount = Math.max(...funnelList.map(item => item.count)) || 1;

    funnelList.forEach(item => {
        const row = document.createElement("div");
        row.className = "funnel-row";

        // Calculate fill percentage relative to maximum stage
        const pctWidth = (item.count / maxCount) * 100;
        
        // Drop-off warning if drop is above 60%
        const isWarning = item.drop_off_pct > 60;
        const dropText = item.stage === "Entry" ? "—" : `-${item.drop_off_pct}%`;
        const dropClass = isWarning ? "funnel-drop drop-warning" : "funnel-drop";

        row.innerHTML = `
            <div class="funnel-label">${item.stage}</div>
            <div class="funnel-bar-outer">
                <div class="funnel-bar-inner" style="width: ${pctWidth}%"></div>
                <div class="funnel-value">${item.count}</div>
            </div>
            <div class="${dropClass}" title="${isWarning ? 'Critical drop-off warning' : 'Drop-off rate'}">
                ${dropText} ${isWarning ? '<i class="fa-solid fa-circle-chevron-down"></i>' : ''}
            </div>
        `;
        container.appendChild(row);
    });
}

// Render Heatmap List with Normalized Scores
function updateHeatmap(heatmapData) {
    const container = document.getElementById("heatmap-list");
    const badge = document.getElementById("confidence-badge");
    if (!container) return;

    container.innerHTML = "";

    // Render Data Confidence Badge
    if (badge) {
        if (heatmapData.data_confidence) {
            badge.innerText = "High Confidence";
            badge.className = "card-tag heatmap-confidence-high";
        } else {
            badge.innerText = "Low Data / Calibrating";
            badge.className = "card-tag heatmap-confidence-low";
        }
    }

    const zones = heatmapData.zones || [];
    if (zones.length === 0) {
        container.innerHTML = `<p class="kpi-meta text-center py-4">No zone dwell logs recorded yet.</p>`;
        return;
    }

    // Sort zones by normalized score descending
    zones.sort((a, b) => b.normalized_score - a.normalized_score);

    zones.forEach(zone => {
        const row = document.createElement("div");
        row.className = "heatmap-row";

        // Convert ms to seconds for clear user reading
        const avgSecs = (zone.avg_dwell_ms / 1000).toFixed(1);

        row.innerHTML = `
            <div class="heatmap-label-row">
                <span class="heatmap-zone-name">${zone.zone_id}</span>
                <span class="heatmap-stats"> Lingered: <span>${avgSecs}s</span> average</span>
            </div>
            <div class="heatmap-progress-bar">
                <div class="heatmap-fill" style="width: ${zone.normalized_score}%"></div>
            </div>
        `;
        container.appendChild(row);
    });
}

// Update Chart.js Dwell Times Graph
function updateDwellChart(metrics) {
    if (!chartInstance) return;

    const dwells = metrics.avg_dwell_per_zone || {};
    const labels = Object.keys(dwells);
    
    // Map ms to seconds for bar heights
    const data = Object.values(dwells).map(ms => parseFloat((ms / 1000).toFixed(1)));

    chartInstance.data.labels = labels;
    chartInstance.data.datasets[0].data = data;
    chartInstance.update();
}

// Render anomalies list with matching borders and icons
function updateAnomalies(anomaliesData) {
    const container = document.getElementById("anomalies-container");
    const badge = document.getElementById("anomaly-badge");
    if (!container) return;

    container.innerHTML = "";
    const list = anomaliesData.anomalies || [];
    
    // Update Badge styling
    if (badge) {
        badge.innerText = `${list.length} Alerts`;
        if (list.length === 0) {
            badge.className = "anomalies-count no-anomalies";
        } else {
            badge.className = "anomalies-count";
        }
    }

    if (list.length === 0) {
        container.innerHTML = `
            <div class="anomaly-empty">
                <i class="fa-solid fa-circle-check text-success"></i>
                <p>All store operations running smoothly. No active anomalies.</p>
            </div>
        `;
        return;
    }

    list.forEach(item => {
        const el = document.createElement("div");
        
        let borderClass = "anomaly-info-border";
        let iconClass = "fa-solid fa-circle-info info";
        
        if (item.severity === "WARN") {
            borderClass = "anomaly-warn-border";
            iconClass = "fa-solid fa-triangle-exclamation warn";
        } else if (item.severity === "CRITICAL") {
            borderClass = "anomaly-critical-border";
            iconClass = "fa-solid fa-radiation critical";
        }

        el.className = `anomaly-item ${borderClass}`;
        el.innerHTML = `
            <i class="anomaly-icon ${iconClass}"></i>
            <div class="anomaly-info">
                <span class="anomaly-title">${item.type.replace(/_/g, " ")}</span>
                <p class="anomaly-desc">${item.description}</p>
                <p class="anomaly-action"><i class="fa-solid fa-circle-play"></i> Suggested: ${item.suggested_action}</p>
            </div>
        `;
        container.appendChild(el);
    });
}
