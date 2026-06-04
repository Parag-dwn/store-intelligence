/**
 * APEX Store Intelligence — Live Dashboard
 * Utilizes all API endpoints:
 *   GET /stores                        — store list
 *   GET /stores/{id}/metrics           — visitors, conversion, dwell, queue, abandonment
 *   GET /stores/{id}/funnel            — conversion funnel stages
 *   GET /stores/{id}/heatmap           — zone heatmap (frequency + dwell + confidence + total_sessions)
 *   GET /stores/{id}/anomalies         — active store anomalies
 *   GET /health                        — system health + stale feed warnings
 */

const BASE_URL = "http://localhost:8000";
const POLLING_INTERVAL_MS = 5000;

// Application State
let activeStoreId = "ST1008";
let activeDate = "";          // "" = latest available (API default)
let dwellChartInstance = null;
let funnelDoughnutInstance = null;
let isRefreshing = false;
let lastFetchedMetrics = null;   // cache for cross-render use
let aiInsightsLoaded = false;    // prevent redundant AI calls on polling

// ──────────────────────────────────────────────
// Bootstrap
// ──────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
    initializeCharts();
    fetchAvailableStores().then(() => fetchDashboardData());

    // Store selector
    document.getElementById("store-selector")?.addEventListener("change", (e) => {
        activeStoreId = e.target.value;
        aiInsightsLoaded = false;   // force AI refresh on store switch
        fetchDashboardData();
        fetchAIInsights();
        // Update chat panel store label
        const lbl = document.getElementById("ai-chat-store-label");
        if (lbl) lbl.textContent = activeStoreId;
    });

    // Date selector
    document.getElementById("date-selector")?.addEventListener("change", (e) => {
        activeDate = e.target.value;
        fetchDashboardData();
    });

    // Clear date button
    document.getElementById("clear-date-btn")?.addEventListener("click", () => {
        activeDate = "";
        const dateSel = document.getElementById("date-selector");
        if (dateSel) dateSel.value = "";
        fetchDashboardData();
    });

    // AI Chat init
    initAIChat();

    // Load AI insights on start
    fetchAIInsights();

    // AI Refresh button
    document.getElementById("ai-refresh-btn")?.addEventListener("click", () => fetchAIInsights(true));

    setInterval(fetchDashboardData, POLLING_INTERVAL_MS);
});

// ──────────────────────────────────────────────
// 1. Fetch available store IDs  [GET /stores]
// ──────────────────────────────────────────────
async function fetchAvailableStores() {
    try {
        const res = await fetch(`${BASE_URL}/stores`);
        if (!res.ok) throw new Error("Could not fetch stores list");
        const data = await res.json();
        const stores = data.stores || [];

        const storeSelector = document.getElementById("store-selector");
        if (storeSelector && stores.length > 0) {
            const current = activeStoreId;
            storeSelector.innerHTML = "";
            stores.forEach(store => {
                const opt = document.createElement("option");
                opt.value = store;
                opt.innerText = store;
                if (store === current) opt.selected = true;
                storeSelector.appendChild(opt);
            });
            if (!stores.includes(current)) {
                activeStoreId = stores[0];
                storeSelector.value = activeStoreId;
            }
        }
    } catch (err) {
        console.error("Failed to load stores list:", err);
    }
}

// ──────────────────────────────────────────────
// 2. Chart Initialization
// ──────────────────────────────────────────────
function initializeCharts() {
    // Dwell Time Bar Chart
    const ctxBar = document.getElementById("dwellChart")?.getContext("2d");
    if (ctxBar) {
        dwellChartInstance = new Chart(ctxBar, {
            type: 'bar',
            data: {
                labels: [],
                datasets: [{
                    label: 'Dwell Time (seconds)',
                    data: [],
                    backgroundColor: 'rgba(99, 102, 241, 0.35)',
                    borderColor: '#6366f1',
                    borderWidth: 2,
                    borderRadius: 7,
                    hoverBackgroundColor: 'rgba(6, 182, 212, 0.45)',
                    hoverBorderColor: '#06b6d4'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(15, 23, 42, 0.92)',
                        titleFont: { family: 'Outfit', size: 13, weight: 'bold' },
                        bodyFont: { family: 'Outfit', size: 12 },
                        padding: 12,
                        borderColor: 'rgba(255,255,255,0.08)',
                        borderWidth: 1,
                        displayColors: false,
                        callbacks: {
                            label: ctx => ` Avg Dwell: ${ctx.parsed.y}s`
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { color: '#94a3b8', font: { family: 'Outfit', size: 11 } }
                    },
                    y: {
                        grid: { color: 'rgba(255,255,255,0.04)' },
                        ticks: { color: '#94a3b8', font: { family: 'Outfit', size: 11 } },
                        border: { dash: [5, 5] }
                    }
                }
            }
        });
    }

    // Funnel Doughnut Chart
    const ctxDonut = document.getElementById("funnelDoughnutChart")?.getContext("2d");
    if (ctxDonut) {
        funnelDoughnutInstance = new Chart(ctxDonut, {
            type: 'doughnut',
            data: {
                labels: [],
                datasets: [{
                    data: [],
                    backgroundColor: [
                        'rgba(6, 182, 212, 0.75)',
                        'rgba(99, 102, 241, 0.75)',
                        'rgba(168, 85, 247, 0.75)',
                        'rgba(16, 185, 129, 0.75)'
                    ],
                    borderColor: [
                        '#06b6d4', '#6366f1', '#a855f7', '#10b981'
                    ],
                    borderWidth: 2,
                    hoverOffset: 8
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: '68%',
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: 'rgba(15, 23, 42, 0.92)',
                        titleFont: { family: 'Outfit', size: 13, weight: 'bold' },
                        bodyFont: { family: 'Outfit', size: 12 },
                        padding: 12,
                        borderColor: 'rgba(255,255,255,0.08)',
                        borderWidth: 1,
                        displayColors: false,
                        callbacks: {
                            label: ctx => ` ${ctx.label}: ${ctx.parsed} visitors`
                        }
                    }
                }
            }
        });
    }
}

// ──────────────────────────────────────────────
// 3. Main Data Fetch — all endpoints in parallel
// ──────────────────────────────────────────────
async function fetchDashboardData() {
    if (isRefreshing) return;
    isRefreshing = true;

    const syncIcon = document.getElementById("sync-icon");
    if (syncIcon) syncIcon.classList.add("refreshing");

    // Build query string with optional date filter
    const dateQuery = activeDate ? `?date=${activeDate}` : "";

    try {
        const [metricsRes, funnelRes, heatmapRes, anomaliesRes, healthRes] = await Promise.all([
            fetch(`${BASE_URL}/stores/${activeStoreId}/metrics${dateQuery}`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/funnel${dateQuery}`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/heatmap${dateQuery}`),
            fetch(`${BASE_URL}/stores/${activeStoreId}/anomalies`),
            fetch(`${BASE_URL}/health`)
        ]);

        if (!metricsRes.ok || !funnelRes.ok || !heatmapRes.ok || !anomaliesRes.ok || !healthRes.ok) {
            throw new Error("One or more API endpoints returned non-200 responses.");
        }

        const [metrics, funnel, heatmap, anomalies, health] = await Promise.all([
            metricsRes.json(),
            funnelRes.json(),
            heatmapRes.json(),
            anomaliesRes.json(),
            healthRes.json()
        ]);

        lastFetchedMetrics = metrics;

        // Update all UI sections
        updateStatusBar(true, "Connected");
        updateHealthPanel(health);
        updateMetricsCards(metrics, funnel, heatmap);
        updateFunnel(funnel);
        updateFunnelDoughnut(funnel);
        updateHeatmap(heatmap);
        updateDwellChart(metrics);
        updateAnomalies(anomalies);
        updateFooterDate(metrics);

        // Timestamp
        document.getElementById("last-updated").innerText =
            `Updated at ${new Date().toLocaleTimeString()}`;

    } catch (error) {
        console.error("Dashboard fetch error:", error);
        updateStatusBar(false, "Offline / Connection Lost");
    } finally {
        isRefreshing = false;
        setTimeout(() => syncIcon?.classList.remove("refreshing"), 600);
    }
}

// ──────────────────────────────────────────────
// 4. Status Bar
// ──────────────────────────────────────────────
function updateStatusBar(isOnline, message) {
    const bar = document.getElementById("status-bar");
    const text = document.getElementById("status-text");
    const pulse = document.getElementById("live-pulse");

    if (isOnline) {
        bar.className = "status-online";
        text.innerHTML = "";
        if (pulse) pulse.style.background = "var(--color-success)";
    } else {
        bar.className = "status-offline";
        text.innerHTML = `<i class="fa-solid fa-circle-exclamation"></i> ${message} — Retrying in ${POLLING_INTERVAL_MS / 1000}s...`;
        if (pulse) pulse.style.background = "var(--color-danger)";
    }
}

// ──────────────────────────────────────────────
// 5. Health Panel  [GET /health]
//    Shows: status, database state, stale feed warnings
// ──────────────────────────────────────────────
function updateHealthPanel(health) {
    const panel = document.getElementById("health-panel");
    const dbBadge = document.getElementById("health-db-badge");
    const statusBadge = document.getElementById("health-status-badge");
    const warningsList = document.getElementById("health-warnings");

    if (!panel) return;

    const warnings = health.warnings || [];
    const isHealthy = health.status === "ok" && warnings.length === 0;

    // Only show panel if there's something worth showing (error or warnings)
    if (isHealthy) {
        panel.style.display = "none";
        return;
    }

    panel.style.display = "flex";

    // DB status badge
    if (dbBadge) {
        const isDbOk = health.database === "connected";
        dbBadge.className = `health-badge health-badge-${isDbOk ? "ok" : "error"}`;
        dbBadge.innerHTML = `<i class="fa-solid fa-database"></i> DB: ${health.database}`;
    }

    // Overall status badge
    if (statusBadge) {
        const isStatusOk = health.status === "ok";
        statusBadge.className = `health-badge health-badge-${isStatusOk ? "ok" : "error"}`;
        statusBadge.innerHTML = `<i class="fa-solid fa-circle-${isStatusOk ? "check" : "xmark"}"></i> ${health.status.toUpperCase()}`;
    }

    // Warnings list
    if (warningsList) {
        warningsList.innerHTML = warnings.map(w => `
            <div class="health-warning-item">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <span>${w}</span>
            </div>
        `).join("");
    }
}

// ──────────────────────────────────────────────
// 6. KPI Cards  [GET /metrics + /heatmap + /funnel]
//    Shows: visitors, sessions, POS count, conversion, queue, abandonment
// ──────────────────────────────────────────────
function updateMetricsCards(metrics, funnel, heatmap) {
    // Visitors
    animateValue("kpi-visitors", metrics.unique_visitors ?? 0);

    // Total Sessions from heatmap.total_sessions
    animateValue("kpi-sessions", heatmap.total_sessions ?? 0);

    // POS Transactions (derived: funnel's last stage = Purchase count)
    const funnelList = funnel.funnel || [];
    const purchaseStage = funnelList.find(s => s.stage === "Purchase");
    const txCount = purchaseStage ? purchaseStage.count : 0;
    animateValue("kpi-transactions", txCount);

    // Conversion Rate
    animatePercentage("kpi-conversion", (metrics.conversion_rate ?? 0) * 100);

    // Queue Depth
    animateValue("kpi-queue", metrics.queue_depth ?? 0);

    // Abandonment Rate
    animatePercentage("kpi-abandon", (metrics.abandonment_rate ?? 0) * 100);
}

// ──────────────────────────────────────────────
// 7. Funnel Bars  [GET /stores/{id}/funnel]
// ──────────────────────────────────────────────
function updateFunnel(funnelData) {
    const container = document.getElementById("funnel-bars-container");
    if (!container) return;

    container.innerHTML = "";
    const funnelList = funnelData.funnel || [];

    if (funnelList.length === 0) {
        container.innerHTML = `<p class="empty-state-text">No visitor session records found for this date.</p>`;
        return;
    }

    const maxCount = Math.max(...funnelList.map(i => i.count), 1);
    const colors = ["#06b6d4", "#6366f1", "#a855f7", "#10b981"];

    funnelList.forEach((item, idx) => {
        const pct = (item.count / maxCount) * 100;
        const isWarning = item.drop_off_pct > 60;
        const dropText = item.stage === "Entry" ? "—" : `-${item.drop_off_pct}%`;
        const dropClass = isWarning ? "funnel-drop drop-warning" : "funnel-drop";
        const color = colors[idx % colors.length];

        const row = document.createElement("div");
        row.className = "funnel-row";
        row.innerHTML = `
            <div class="funnel-label">${item.stage}</div>
            <div class="funnel-bar-outer">
                <div class="funnel-bar-inner" style="width:${pct}%; background: linear-gradient(90deg, ${color}cc, ${color});">
                </div>
                <div class="funnel-value">${item.count.toLocaleString()}</div>
            </div>
            <div class="${dropClass}" title="${isWarning ? 'Critical drop-off warning' : 'Drop-off rate'}">
                ${dropText} ${isWarning ? '<i class="fa-solid fa-circle-chevron-down"></i>' : ''}
            </div>
        `;
        container.appendChild(row);
    });
}

// ──────────────────────────────────────────────
// 8. Funnel Doughnut Chart  [GET /stores/{id}/funnel]
// ──────────────────────────────────────────────
function updateFunnelDoughnut(funnelData) {
    if (!funnelDoughnutInstance) return;
    const funnelList = funnelData.funnel || [];

    funnelDoughnutInstance.data.labels = funnelList.map(i => i.stage);
    funnelDoughnutInstance.data.datasets[0].data = funnelList.map(i => i.count);
    funnelDoughnutInstance.update();

    // Custom legend
    const legend = document.getElementById("funnel-legend");
    if (legend && funnelList.length > 0) {
        const palette = ["#06b6d4", "#6366f1", "#a855f7", "#10b981"];
        legend.innerHTML = funnelList.map((item, i) => `
            <div class="legend-item">
                <span class="legend-dot" style="background:${palette[i % palette.length]}"></span>
                <span class="legend-label">${item.stage}</span>
                <span class="legend-value">${item.count.toLocaleString()}</span>
            </div>
        `).join("");
    }
}

// ──────────────────────────────────────────────
// 9. Heatmap  [GET /stores/{id}/heatmap]
//    Shows: zones sorted by score, frequency, avg dwell, normalized bar
//    Also shows: total_sessions & data_confidence badge
// ──────────────────────────────────────────────
function updateHeatmap(heatmapData) {
    const container = document.getElementById("heatmap-list");
    const badge = document.getElementById("confidence-badge");
    const sessionLabel = document.getElementById("heatmap-sessions-label");

    if (!container) return;
    container.innerHTML = "";

    // Total sessions label
    if (sessionLabel) {
        sessionLabel.innerText = `${heatmapData.total_sessions ?? 0} sessions tracked`;
    }

    // Confidence badge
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
        container.innerHTML = `<p class="empty-state-text">No zone dwell logs recorded yet.</p>`;
        return;
    }

    // Sort by normalized score desc
    zones.sort((a, b) => b.normalized_score - a.normalized_score);

    zones.forEach((zone, idx) => {
        const avgSecs = zone.avg_dwell_ms ? (zone.avg_dwell_ms / 1000).toFixed(1) : "0.0";
        const freq = zone.frequency ?? 0;

        // Heatmap color: gradient from cool to hot based on rank
        const hue = Math.max(0, 200 - (idx / zones.length) * 200); // 200=blue → 0=red
        const fillColor = `hsl(${hue}, 90%, 58%)`;

        const row = document.createElement("div");
        row.className = "heatmap-row";
        row.innerHTML = `
            <div class="heatmap-label-row">
                <div class="heatmap-zone-info">
                    <span class="heatmap-zone-rank">#${idx + 1}</span>
                    <span class="heatmap-zone-name">${zone.zone_id}</span>
                </div>
                <div class="heatmap-zone-stats">
                    <span class="heatmap-stat-chip"><i class="fa-solid fa-eye"></i> ${freq} visits</span>
                    <span class="heatmap-stat-chip dwell-chip"><i class="fa-solid fa-clock"></i> ${avgSecs}s avg</span>
                </div>
            </div>
            <div class="heatmap-progress-bar">
                <div class="heatmap-fill" style="width:${zone.normalized_score}%; background: linear-gradient(90deg, ${fillColor}99, ${fillColor});"></div>
                <span class="heatmap-score-label">${zone.normalized_score}%</span>
            </div>
        `;
        container.appendChild(row);
    });
}

// ──────────────────────────────────────────────
// 10. Dwell Chart  [GET /stores/{id}/metrics → avg_dwell_per_zone]
// ──────────────────────────────────────────────
function updateDwellChart(metrics) {
    if (!dwellChartInstance) return;
    const dwells = metrics.avg_dwell_per_zone || {};
    const labels = Object.keys(dwells);
    const data = Object.values(dwells).map(ms => parseFloat((ms / 1000).toFixed(1)));

    // Color each bar based on dwell time magnitude
    const maxDwell = Math.max(...data, 1);
    const bgColors = data.map(v => {
        const intensity = v / maxDwell;
        return `hsla(${Math.round(200 - intensity * 200)}, 85%, 58%, 0.55)`;
    });
    const borderColors = data.map(v => {
        const intensity = v / maxDwell;
        return `hsl(${Math.round(200 - intensity * 200)}, 85%, 58%)`;
    });

    dwellChartInstance.data.labels = labels;
    dwellChartInstance.data.datasets[0].data = data;
    dwellChartInstance.data.datasets[0].backgroundColor = bgColors;
    dwellChartInstance.data.datasets[0].borderColor = borderColors;
    dwellChartInstance.update();
}

// ──────────────────────────────────────────────
// 11. Anomalies  [GET /stores/{id}/anomalies]
//     Shows: severity, type, description, suggested_action
// ──────────────────────────────────────────────
function updateAnomalies(anomaliesData) {
    const container = document.getElementById("anomalies-container");
    const badge = document.getElementById("anomaly-badge");
    if (!container) return;

    container.innerHTML = "";
    const list = anomaliesData.anomalies || [];

    if (badge) {
        badge.innerText = `${list.length} Alert${list.length !== 1 ? "s" : ""}`;
        badge.className = list.length === 0 ? "anomalies-count no-anomalies" : "anomalies-count";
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

    // Sort: CRITICAL first, WARN second, INFO last
    const severityOrder = { "CRITICAL": 0, "WARN": 1, "INFO": 2 };
    list.sort((a, b) => (severityOrder[a.severity] ?? 3) - (severityOrder[b.severity] ?? 3));

    list.forEach(item => {
        const el = document.createElement("div");

        let borderClass = "anomaly-info-border";
        let iconClass = "fa-solid fa-circle-info info";
        let severityLabel = "INFO";

        if (item.severity === "WARN") {
            borderClass = "anomaly-warn-border";
            iconClass = "fa-solid fa-triangle-exclamation warn";
            severityLabel = "WARN";
        } else if (item.severity === "CRITICAL") {
            borderClass = "anomaly-critical-border";
            iconClass = "fa-solid fa-radiation critical";
            severityLabel = "CRITICAL";
        }

        el.className = `anomaly-item ${borderClass}`;
        el.innerHTML = `
            <i class="anomaly-icon ${iconClass}"></i>
            <div class="anomaly-info">
                <div class="anomaly-title-row">
                    <span class="anomaly-title">${item.type.replace(/_/g, " ")}</span>
                    <span class="anomaly-severity-chip severity-${item.severity.toLowerCase()}">${severityLabel}</span>
                </div>
                <p class="anomaly-desc">${item.description}</p>
                <p class="anomaly-action">
                    <i class="fa-solid fa-circle-play"></i>
                    Suggested: ${item.suggested_action}
                </p>
            </div>
        `;
        container.appendChild(el);
    });
}

// ──────────────────────────────────────────────
// 12. Footer date indicator
// ──────────────────────────────────────────────
function updateFooterDate(metrics) {
    const el = document.getElementById("footer-data-date");
    if (!el) return;
    if (activeDate) {
        el.innerText = `📅 Viewing data for: ${activeDate}`;
    } else {
        el.innerText = `📅 Showing latest available day`;
    }
}

// ──────────────────────────────────────────────
// 13. AI Insights  [GET /stores/{id}/ai/insights]
// ──────────────────────────────────────────────
async function fetchAIInsights(force = false) {
    if (aiInsightsLoaded && !force) return;

    const loading   = document.getElementById("ai-loading");
    const noKey     = document.getElementById("ai-no-key");
    const grid      = document.getElementById("ai-insights-grid");
    const priority  = document.getElementById("ai-priority-action");
    const priorityText = document.getElementById("ai-priority-text");
    const dateLabel = document.getElementById("ai-context-date");
    const btn       = document.getElementById("ai-refresh-btn");

    // Show loading
    if (loading)  { loading.style.display  = "flex"; }
    if (noKey)    { noKey.style.display    = "none"; }
    if (grid)     { grid.style.display     = "none"; }
    if (priority) { priority.style.display = "none"; }
    if (btn)      { btn.disabled = true; btn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Analysing...'; }

    try {
        const res = await fetch(`${BASE_URL}/stores/${activeStoreId}/ai/insights`);
        const data = await res.json();

        if (!res.ok) {
            if (res.status === 503) {
                // Missing or invalid API key
                if (loading) loading.style.display = "none";
                if (noKey) {
                    const hint = (data.detail && data.detail.hint) ? data.detail.hint : "Set GEMINI_API_KEY in your environment.";
                    noKey.querySelector("p:last-child").innerHTML = hint + ' Get a correct key (starts with <code>AIza</code>) at <a href="https://aistudio.google.com" target="_blank">aistudio.google.com</a>.';
                    noKey.style.display = "flex";
                }
            } else if (res.status === 429) {
                // Rate limited — show countdown
                const retryAfter = (data.detail && data.detail.retry_after_seconds) ? data.detail.retry_after_seconds : 60;
                if (loading) {
                    loading.innerHTML = `<i class="fa-solid fa-clock" style="color:var(--color-warning);font-size:1.4rem;"></i><p style="color:var(--color-warning);">All Gemini models rate-limited. Retrying in <span id="ai-countdown">${retryAfter}</span>s...</p>`;
                    loading.style.display = "flex";
                }
                startCountdown(retryAfter, "ai-countdown", () => fetchAIInsights(true));
            } else {
                throw new Error((data.detail && data.detail.error) || data.detail || "AI endpoint error");
            }
            return;
        }

        // Date label + model badge
        if (dateLabel && data.data_date) {
            dateLabel.textContent = `📅 ${data.data_date}${data.model_used ? ' · ' + data.model_used : ''}`;
        }

        // Render insight cards
        const insights = data.insights || [];
        if (grid && insights.length > 0) {
            const severityIcon = { info: "fa-circle-info", warn: "fa-triangle-exclamation", critical: "fa-radiation" };
            const severityColor = { info: "ai-insight-info", warn: "ai-insight-warn", critical: "ai-insight-critical" };

            grid.innerHTML = insights.map((ins, i) => `
                <div class="ai-insight-item ${severityColor[ins.severity] || 'ai-insight-info'}">
                    <div class="ai-insight-header">
                        <span class="ai-insight-number">${String(i + 1).padStart(2, '0')}</span>
                        <i class="fa-solid ${severityIcon[ins.severity] || 'fa-circle-info'} ai-insight-icon"></i>
                        <span class="ai-insight-title">${ins.title}</span>
                    </div>
                    <p class="ai-insight-detail">${ins.detail}</p>
                </div>
            `).join("");
            grid.style.display = "grid";
        }

        // Priority action
        if (priority && priorityText && data.priority_action) {
            priorityText.textContent = data.priority_action;
            priority.style.display = "flex";
        }

        if (loading) loading.style.display = "none";
        aiInsightsLoaded = true;

    } catch (err) {
        console.error("AI insights error:", err);
        if (loading) {
            loading.innerHTML = `<i class="fa-solid fa-circle-exclamation" style="color:var(--color-danger);font-size:1.4rem;"></i><p style="color:var(--color-danger);">Could not load AI analysis. ${err.message}</p>`;
        }
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = '<i class="fa-solid fa-wand-magic-sparkles"></i> Refresh Analysis';
        }
    }
}

// ──────────────────────────────────────────────
// 14. AI Chat Panel
// ──────────────────────────────────────────────
function initAIChat() {
    const fab       = document.getElementById("ai-chat-fab");
    const panel     = document.getElementById("ai-chat-panel");
    const closeBtn  = document.getElementById("ai-chat-close");
    const form      = document.getElementById("ai-chat-form");
    const input     = document.getElementById("ai-chat-input");
    const messages  = document.getElementById("ai-chat-messages");
    const storeLabel = document.getElementById("ai-chat-store-label");
    if (storeLabel) storeLabel.textContent = activeStoreId;

    let isOpen = false;

    function openPanel() {
        isOpen = true;
        panel?.classList.add("ai-chat-panel-open");
        fab?.classList.add("ai-chat-fab-active");
        document.getElementById("ai-fab-icon")?.classList.replace("fa-comment-dots", "fa-xmark");
        input?.focus();
    }

    function closePanel() {
        isOpen = false;
        panel?.classList.remove("ai-chat-panel-open");
        fab?.classList.remove("ai-chat-fab-active");
        document.getElementById("ai-fab-icon")?.classList.replace("fa-xmark", "fa-comment-dots");
    }

    fab?.addEventListener("click", () => isOpen ? closePanel() : openPanel());
    closeBtn?.addEventListener("click", closePanel);

    // Close on outside click
    document.addEventListener("click", (e) => {
        if (isOpen && !panel?.contains(e.target) && e.target !== fab && !fab?.contains(e.target)) {
            closePanel();
        }
    });

    function appendMessage(role, text, isTyping = false) {
        const wrap = document.createElement("div");
        wrap.className = `ai-chat-bubble ai-chat-bubble-${role}`;
        if (role === "ai") {
            wrap.innerHTML = `<span class="ai-bubble-avatar">✨</span><div class="ai-bubble-text">${isTyping ? '<span class="ai-typing-indicator"><span></span><span></span><span></span></span>' : escapeHtml(text)}</div>`;
        } else {
            wrap.innerHTML = `<div class="ai-bubble-text">${escapeHtml(text)}</div><span class="ai-bubble-avatar user-avatar"><i class="fa-solid fa-user"></i></span>`;
        }
        messages?.appendChild(wrap);
        messages?.scrollTo({ top: messages.scrollHeight, behavior: "smooth" });
        return wrap;
    }

    form?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const question = input?.value.trim();
        if (!question) return;

        input.value = "";
        input.disabled = true;
        document.getElementById("ai-chat-send").disabled = true;

        // Show user message
        appendMessage("user", question);

        // Show typing indicator
        const typingBubble = appendMessage("ai", "", true);

        try {
            const res = await fetch(`${BASE_URL}/stores/${activeStoreId}/ai/chat`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ question })
            });
            const data = await res.json();

            // Replace typing indicator with real answer
            const bubbleText = typingBubble.querySelector(".ai-bubble-text");
            if (bubbleText) {
                if (res.ok) {
                    bubbleText.textContent = data.answer || "I couldn't generate a response.";
                } else if (res.status === 503) {
                    const hint = data.detail && data.detail.hint ? data.detail.hint : 'GEMINI_API_KEY not configured.';
                    bubbleText.innerHTML = `⚠️ ${escapeHtml(hint)} <a href="https://aistudio.google.com" target="_blank">Get a free key here</a>.`;
                } else if (res.status === 429) {
                    const retryAfter = data.detail && data.detail.retry_after_seconds ? data.detail.retry_after_seconds : 60;
                    bubbleText.textContent = `All Gemini models are rate-limited right now. Please try again in ~${retryAfter}s.`;
                } else {
                    bubbleText.textContent = "Sorry, I ran into an error. Please try again.";
                }
            }
        } catch (err) {
            const bubbleText = typingBubble.querySelector(".ai-bubble-text");
            if (bubbleText) bubbleText.textContent = "Connection error. Is the API server running?";
        } finally {
            input.disabled = false;
            document.getElementById("ai-chat-send").disabled = false;
            input.focus();
            messages?.scrollTo({ top: messages.scrollHeight, behavior: "smooth" });
        }
    });
}

// ──────────────────────────────────────────────
// Utility: Rate-limit countdown timer
// ──────────────────────────────────────────────
function startCountdown(seconds, elementId, onComplete) {
    let remaining = seconds;
    const interval = setInterval(() => {
        remaining--;
        const el = document.getElementById(elementId);
        if (el) el.textContent = remaining;
        if (remaining <= 0) {
            clearInterval(interval);
            if (onComplete) onComplete();
        }
    }, 1000);
}

function escapeHtml(text) {
    return text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// ──────────────────────────────────────────────
// Utility: Animate integer counter
// ──────────────────────────────────────────────
function animateValue(id, targetVal) {
    const el = document.getElementById(id);
    if (!el) return;
    const startVal = parseInt(el.innerText.replace(/[^0-9]/g, "")) || 0;
    if (startVal === targetVal) return;

    const duration = 800;
    const startTime = performance.now();
    function update(now) {
        const progress = Math.min((now - startTime) / duration, 1);
        const ease = progress * (2 - progress);
        el.innerText = Math.round(startVal + (targetVal - startVal) * ease).toLocaleString();
        if (progress < 1) requestAnimationFrame(update);
        else el.innerText = targetVal.toLocaleString();
    }
    requestAnimationFrame(update);
}

// ──────────────────────────────────────────────
// Utility: Animate percentage counter
// ──────────────────────────────────────────────
function animatePercentage(id, targetVal) {
    const el = document.getElementById(id);
    if (!el) return;
    const startVal = parseFloat(el.innerText) || 0;
    if (Math.abs(startVal - targetVal) < 0.01) return;

    const duration = 800;
    const startTime = performance.now();
    function update(now) {
        const progress = Math.min((now - startTime) / duration, 1);
        const ease = progress * (2 - progress);
        const cur = (startVal + (targetVal - startVal) * ease).toFixed(2);
        el.innerText = `${cur}%`;
        if (progress < 1) requestAnimationFrame(update);
        else el.innerText = `${targetVal.toFixed(2)}%`;
    }
    requestAnimationFrame(update);
}
