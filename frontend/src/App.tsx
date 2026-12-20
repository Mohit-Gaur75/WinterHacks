import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { FrostCharts } from './components/FrostCharts';
import {
  createPlot,
  deletePlot,
  fetchAlerts,
  fetchForecast,
  fetchMonitorStatus,
  fetchPlots,
  fetchPresets,
  generateWorkspaceId,
  getOwnerId,
  getSavedWorkspaces,
  removeSavedWorkspace,
  runMonitorBatch,
  saveWorkspaceEntry,
  setOwnerId,
  simulateColdWave,
  type SavedWorkspace,
} from './api';
import type { AlertRecord, CropType, DistrictPreset, HourlyPoint, MonitorStatus, Plot } from './types';

export function App() {
  const formHeadingId = useId();
  const switchPanelId = useId();
  const farmerInputRef = useRef<HTMLInputElement | null>(null);
  const [presets, setPresets] = useState<DistrictPreset[]>([]);
  const [plots, setPlots] = useState<Plot[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [selectedPlotId, setSelectedPlotId] = useState<string>('');
  const [timeline, setTimeline] = useState<HourlyPoint[]>([]);
  const [peak, setPeak] = useState<HourlyPoint | null>(null);
  const [agentSummary, setAgentSummary] = useState<string>('');
  const [statusMsg, setStatusMsg] = useState<string>('Ready. Register a farm plot or simulate a cold wave.');
  const [busy, setBusy] = useState<boolean>(false);
  const [ownerId, setOwnerIdState] = useState<string>(() => getOwnerId());
  const [workspaceInput, setWorkspaceInput] = useState<string>(() => getOwnerId());
  const [savedWorkspaces, setSavedWorkspaces] = useState<SavedWorkspace[]>(() => getSavedWorkspaces());
  const [switchOpen, setSwitchOpen] = useState<boolean>(false);
  const [monitorStatus, setMonitorStatus] = useState<MonitorStatus | null>(null);

  // Form state
  const [farmerName, setFarmerName] = useState('');
  const [locationName, setLocationName] = useState('Ludhiana, Punjab');
  const [lat, setLat] = useState('30.9010');
  const [lon, setLon] = useState('75.8573');
  const [cropType, setCropType] = useState<CropType>('potato');
  const [growthStage, setGrowthStage] = useState('vegetative');
  const [contact, setContact] = useState('');

  async function refreshAll() {
    const [presetList, plotList, alertList] = await Promise.all([
      fetchPresets(),
      fetchPlots(),
      fetchAlerts(),
    ]);
    setPresets(presetList);
    setPlots(plotList);
    setAlerts(alertList);
    const firstId = plotList[0]?.plotId || '';
    setSelectedPlotId(firstId);
    if (firstId) {
      try {
        const fc = await fetchForecast(firstId);
        setPeak(fc.peak);
        setTimeline(fc.timeline);
        setAgentSummary(
          `Live Open-Meteo forecast for ${fc.plot.locationName}: peak risk ${fc.peak.riskScore}/100 (${fc.peak.severity}).`
        );
      } catch {
        // Ignore transient forecast error on initial load
      }
    }
  }

  async function switchWorkspace(nextId: string) {
    const saved = setOwnerId(nextId);
    setOwnerIdState(saved);
    setWorkspaceInput(saved);
    setSwitchOpen(false);
    setPeak(null);
    setTimeline([]);
    setAgentSummary('');
    try {
      await refreshAll();
      setStatusMsg(`Switched to workspace: ${saved}`);
    } catch (err) {
      setStatusMsg(`Backend unreachable: ${(err as Error).message}`);
    }
  }

  async function startNewPrivateWorkspace() {
    const freshId = generateWorkspaceId('ws');
    const saved = setOwnerId(freshId);
    setOwnerIdState(saved);
    setWorkspaceInput(saved);
    setSwitchOpen(false);
    setPlots([]);
    setAlerts([]);
    setSelectedPlotId('');
    setPeak(null);
    setTimeline([]);
    setAgentSummary('');
    setFarmerName('');
    setContact('');
    setStatusMsg(`New private workspace (${saved}) ready. Fill in the form to register a new plot.`);
    setTimeout(() => farmerInputRef.current?.focus(), 0);
  }

  useEffect(() => {
    refreshAll().catch((err) => setStatusMsg(`Backend unreachable: ${err.message}`));
    fetchMonitorStatus().then(setMonitorStatus).catch(() => {});

    const timer = window.setInterval(() => {
      fetchAlerts().then(setAlerts).catch(() => {});
      fetchMonitorStatus().then(setMonitorStatus).catch(() => {});
    }, 20000);

    return () => window.clearInterval(timer);
  }, []);

  function applyPreset(p: DistrictPreset) {
    setLocationName(p.locationName);
    setLat(String(p.lat));
    setLon(String(p.lon));
    setCropType(p.defaultCrop);
  }

  async function handleCreatePlot(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      // Assign a unique Workspace ID for each newly registered plot
      let plotWorkspaceId = ownerId;
      if (plots.length > 0 || ownerId === 'demo-farmer') {
        plotWorkspaceId = generateWorkspaceId('ws');
        setOwnerId(plotWorkspaceId);
        setOwnerIdState(plotWorkspaceId);
        setWorkspaceInput(plotWorkspaceId);
      }

      const plot = await createPlot({
        farmerName: farmerName.trim(),
        cropType,
        growthStage,
        locationName: locationName.trim(),
        lat: Number(lat),
        lon: Number(lon),
        contact: contact.trim(),
        language: 'hi',
      });
      const updatedWorkspaces = saveWorkspaceEntry(
        plotWorkspaceId,
        `${plot.farmerName} · ${plot.cropType} (${plot.locationName})`
      );
      setSavedWorkspaces(updatedWorkspaces);
      setFarmerName('');
      setContact('');
      setSelectedPlotId(plot.plotId);
      setStatusMsg(
        `Registered plot for ${plot.farmerName} under Workspace ID ${plotWorkspaceId}. Use "Switch ID" anytime to view all your plots.`
      );
      const [plotList, alertList, forecast] = await Promise.all([
        fetchPlots(),
        fetchAlerts(),
        fetchForecast(plot.plotId),
      ]);
      setPlots(plotList);
      setAlerts(alertList);
      setPeak(forecast.peak);
      setTimeline(forecast.timeline);
      setAgentSummary('Live 12-hour Open-Meteo overnight frost forecast loaded.');
    } catch (err) {
      setStatusMsg(`Error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunMonitor() {
    setBusy(true);
    try {
      const summary = await runMonitorBatch(false);
      setAlerts(await fetchAlerts());
      setStatusMsg(
        `EventBridge Monitor checked ${summary.checked} plot(s): ${summary.alertsSent} alert(s) sent, ${summary.skippedDuplicate} duplicate(s) skipped, ${summary.noActionNeeded} safe.`
      );
    } catch (err) {
      setStatusMsg(`Monitor error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleDeletePlot(plotId: string, name: string) {
    setBusy(true);
    try {
      await deletePlot(plotId);
      const updated = await fetchPlots();
      setPlots(updated);
      if (updated.length === 0) {
        setSavedWorkspaces(removeSavedWorkspace(ownerId));
      }
      if (selectedPlotId === plotId) {
        setSelectedPlotId(updated[0]?.plotId || '');
        setPeak(null);
        setTimeline([]);
      }
      setStatusMsg(`Removed plot for ${name}.`);
    } catch (err) {
      setStatusMsg(`Delete error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleLiveForecast(plotId: string) {
    setBusy(true);
    setSelectedPlotId(plotId);
    try {
      const data = await fetchForecast(plotId);
      setPeak(data.peak);
      setTimeline(data.timeline);
      setAgentSummary(`Live Open-Meteo forecast for ${data.plot.locationName}: peak risk ${data.peak.riskScore}/100 (${data.peak.severity}).`);
      setStatusMsg(`Loaded live overnight forecast for ${data.plot.locationName}.`);
    } catch (err) {
      setStatusMsg(`Forecast error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleSimulateColdWave(plotId: string) {
    setBusy(true);
    setSelectedPlotId(plotId);
    try {
      const res = await simulateColdWave(plotId);
      setPeak(res.peak);
      setTimeline(res.timeline);
      setAgentSummary(res.agentSummary);
      setAlerts(await fetchAlerts());
      setStatusMsg(
        `Cold wave simulated for ${res.locationName} — Strands Agent decision: ${res.decision} (${res.peak.riskScore}/100).`
      );
    } catch (err) {
      setStatusMsg(`Simulation error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="header">
        <div>
          <h1 className="brand-title">
            <span className="brand-icon" aria-hidden="true">❄</span>
            FrostWatch
          </h1>
          <p className="subtitle">
            Autonomous Cold-Wave &amp; Radiation Frost Action Agent for North Indian Farmers
          </p>
        </div>
      </header>

      <div className="workspace-bar">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.55rem', flexWrap: 'wrap' }}>
          <span style={{ fontWeight: 600, fontSize: '0.88rem' }}>Active Workspace ID:</span>
          <code className="workspace-badge">{ownerId}</code>
          {monitorStatus?.active && (
            <span className="pill" title="Autonomous background weather monitor">
              Auto-Monitor: {monitorStatus.lastRunAt ? `Checked ${monitorStatus.lastRunAt.slice(11, 16)}` : 'Active'}
            </span>
          )}
        </div>
        <div className="workspace-controls">
          <button
            type="button"
            className="btn btn-sm"
            aria-expanded={switchOpen}
            aria-controls={switchPanelId}
            onClick={() => setSwitchOpen((v) => !v)}
          >
            Switch ID ({savedWorkspaces.length})
          </button>
          <button type="button" className="btn btn-sm" onClick={() => switchWorkspace('demo-farmer')}>
            Demo Workspace
          </button>
          <button type="button" className="btn btn-sm btn-primary-outline" onClick={startNewPrivateWorkspace}>
            + New Private ID
          </button>
        </div>
      </div>

      {switchOpen && (
        <div id={switchPanelId} className="card switch-panel">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.75rem' }}>
            <strong>Your Registered Plot Workspaces</strong>
            <span className="muted">Tap any workspace ID below to view its plot, forecast, and alerts</span>
          </div>

          {savedWorkspaces.length === 0 ? (
            <p className="muted" style={{ margin: '0 0 0.75rem' }}>
              No custom plots registered on this device yet. Register a plot or click &ldquo;+ New Private ID&rdquo; to create one.
            </p>
          ) : (
            <div className="workspace-list">
              {savedWorkspaces.map((ws) => (
                <button
                  key={ws.workspaceId}
                  type="button"
                  className={`workspace-item ${ws.workspaceId === ownerId ? 'active' : ''}`}
                  onClick={() => switchWorkspace(ws.workspaceId)}
                >
                  <code>{ws.workspaceId}</code>
                  <span>{ws.label}</span>
                </button>
              ))}
            </div>
          )}

          <div className="workspace-manual-row">
            <label htmlFor="workspaceInput" className="muted">Or enter a Workspace ID from another device:</label>
            <input
              id="workspaceInput"
              type="text"
              className="workspace-input"
              value={workspaceInput}
              onChange={(e) => setWorkspaceInput(e.target.value)}
            />
            <button type="button" className="btn btn-sm" onClick={() => switchWorkspace(workspaceInput)}>
              Load ID
            </button>
          </div>
        </div>
      )}

      <div className="status-banner" role="status" aria-live="polite">
        {statusMsg}
      </div>

      <main className="grid">
        <section>
          <div className="card">
            <h2 id={formHeadingId}>Register Farm Plot</h2>
            <div className="preset-row" aria-label="District quick presets">
              {presets.map((p) => (
                <button
                  key={p.locationName}
                  type="button"
                  className="preset-chip"
                  onClick={() => applyPreset(p)}
                >
                  {p.locationName}
                </button>
              ))}
            </div>

            <form onSubmit={handleCreatePlot} aria-labelledby={formHeadingId}>
              <div className="form-field">
                <label htmlFor="farmerName">Farmer Name</label>
                <input
                  ref={farmerInputRef}
                  id="farmerName"
                  name="farmerName"
                  type="text"
                  required
                  placeholder="e.g. Harpreet Singh"
                  value={farmerName}
                  onChange={(e) => setFarmerName(e.target.value)}
                />
              </div>

              <div className="form-field">
                <label htmlFor="locationName">Village / District</label>
                <input
                  id="locationName"
                  name="locationName"
                  type="text"
                  required
                  value={locationName}
                  onChange={(e) => setLocationName(e.target.value)}
                />
              </div>

              <div className="form-field">
                <label htmlFor="cropType">Winter Crop</label>
                <select
                  id="cropType"
                  name="cropType"
                  value={cropType}
                  onChange={(e) => setCropType(e.target.value as CropType)}
                >
                  <option value="potato">Potato (आलू) — Critical &le; 2.0&deg;C</option>
                  <option value="mustard">Mustard (सरसों) — Critical &le; 1.5&deg;C</option>
                  <option value="peas">Peas (मटर) — Critical &le; 1.8&deg;C</option>
                  <option value="wheat">Wheat Seedlings (गेहूं) — Critical &le; 0.5&deg;C</option>
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="growthStage">Crop Growth Stage</label>
                <select
                  id="growthStage"
                  name="growthStage"
                  value={growthStage}
                  onChange={(e) => setGrowthStage(e.target.value)}
                >
                  <option value="seedling">Seedling / Emergence</option>
                  <option value="vegetative">Vegetative</option>
                  <option value="flowering">Flowering / Podding (Frost Sensitive)</option>
                  <option value="tuber">Tuber Bulking</option>
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="contact">Alert Contact (ntfy topic or Email)</label>
                <input
                  id="contact"
                  name="contact"
                  type="text"
                  placeholder="ntfy:ramesh-farm or farmer@example.com"
                  value={contact}
                  onChange={(e) => setContact(e.target.value)}
                />
              </div>

              <button type="submit" className="btn btn-primary" disabled={busy} style={{ width: '100%' }}>
                Register Plot &amp; Check Tonight
              </button>
            </form>
          </div>

          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
              <h2 style={{ margin: 0 }}>Registered Plots ({plots.length})</h2>
              <button
                type="button"
                className="btn"
                disabled={busy || plots.length === 0}
                onClick={handleRunMonitor}
              >
                Run EventBridge Check
              </button>
            </div>
            {plots.length === 0 ? (
              <p className="muted">No plots yet. Register one above to start monitoring.</p>
            ) : (
              plots.map((p) => (
                <div
                  key={p.plotId}
                  className={`plot-item ${selectedPlotId === p.plotId ? 'selected' : ''}`}
                >
                  <strong>{p.farmerName}</strong> &middot; <span className="muted">{p.cropType} ({p.growthStage || 'vegetative'})</span>
                  <div className="muted">{p.locationName} ({p.lat.toFixed(2)}, {p.lon.toFixed(2)})</div>
                  <div className="plot-actions">
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busy}
                      onClick={() => handleLiveForecast(p.plotId)}
                    >
                      Live Forecast
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      disabled={busy}
                      onClick={() => handleSimulateColdWave(p.plotId)}
                    >
                      Simulate Cold Wave
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={busy}
                      onClick={() => handleDeletePlot(p.plotId, p.farmerName)}
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        <section>
          <div className="card">
            <h2>Overnight Frost Risk Timeline</h2>
            {!peak ? (
              <div className="empty-hero">
                <p className="muted" style={{ marginTop: 0 }}>
                  Register a plot on the left (or click <strong>Demo Workspace</strong>) to load live 12-hour temperature curves, risk distribution charts, and hourly frost scoring.
                </p>
                <div className="crop-ref-grid">
                  <div className="crop-ref-card">
                    <strong>Potato (आलू)</strong>
                    <span className="muted">Critical &le; 2.0&deg;C</span>
                  </div>
                  <div className="crop-ref-card">
                    <strong>Peas (मटर)</strong>
                    <span className="muted">Critical &le; 1.8&deg;C</span>
                  </div>
                  <div className="crop-ref-card">
                    <strong>Mustard (सरसों)</strong>
                    <span className="muted">Critical &le; 1.5&deg;C</span>
                  </div>
                  <div className="crop-ref-card">
                    <strong>Wheat (गेहूं)</strong>
                    <span className="muted">Critical &le; 0.5&deg;C</span>
                  </div>
                </div>
                <div className="pipeline-steps">
                  <div className="pipeline-step"><strong>1. Live Telemetry</strong><span>Open-Meteo Temp, Dew Point &amp; Wind</span></div>
                  <div className="pipeline-step"><strong>2. AWS Strands Agent</strong><span>Crop &amp; Growth-Stage Risk Reasoning</span></div>
                  <div className="pipeline-step"><strong>3. Bilingual Alert</strong><span>SNS + ntfy.sh Prevention (EN / HI)</span></div>
                </div>
              </div>
            ) : (
              <>
                <div className="kpi-grid">
                  <div className="kpi-box">
                    <div className="kpi-label">Peak Risk</div>
                    <div className="kpi-value">
                      {peak.riskScore}/100{' '}
                      <span className={`severity-badge sev-${peak.severity}`}>{peak.severity}</span>
                    </div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Min Temp</div>
                    <div className="kpi-value">{peak.tempC.toFixed(1)}&deg;C</div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Dew Point</div>
                    <div className="kpi-value">{peak.dewPointC.toFixed(1)}&deg;C</div>
                  </div>
                  <div className="kpi-box">
                    <div className="kpi-label">Wind ({peak.time.slice(11, 16)})</div>
                    <div className="kpi-value">{peak.windKmh.toFixed(1)} km/h</div>
                  </div>
                </div>
                {agentSummary && (
                  <div className="agent-box">
                    <strong>AWS Strands Agent:</strong> {agentSummary}
                  </div>
                )}
                <FrostCharts timeline={timeline} peak={peak} />
                <div className="timeline-grid" style={{ marginTop: '0.9rem' }}>
                  {timeline.map((pt) => (
                    <div key={pt.time} className={`hour-box ${pt.time === peak.time ? 'peak-hour' : ''}`}>
                      <div><strong>{pt.time.slice(11, 16)}</strong></div>
                      <div>{pt.tempC.toFixed(1)}&deg;C (Dew {pt.dewPointC.toFixed(1)}&deg;C)</div>
                      <div>Wind {pt.windKmh.toFixed(1)} km/h</div>
                      <div className="risk-bar-track" aria-hidden="true">
                        <div
                          className={`risk-bar-fill sev-${pt.severity}`}
                          style={{ width: `${pt.riskScore}%` }}
                        />
                      </div>
                      <div>
                        <span className={`severity-badge sev-${pt.severity}`}>Risk {pt.riskScore}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="card">
            <h2>Bilingual Alert Feed ({alerts.length})</h2>
            {alerts.length === 0 ? (
              <p className="muted">No frost alerts dispatched yet. Click &ldquo;Simulate Cold Wave&rdquo; to test the full pipeline.</p>
            ) : (
              alerts.map((a) => (
                <article key={`${a.plotId}-${a.alertTimestamp}`} className={`alert-card alert-${a.severity}`}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                    <div>
                      <span className={`severity-badge sev-${a.severity}`}>{a.severity}</span>{' '}
                      <strong>{a.locationName}</strong> ({a.cropType})
                    </div>
                    <span className="muted">
                      {a.simulated ? 'Simulated Demo' : 'Live'} &middot; Score {a.riskScore}/100
                    </span>
                  </div>
                  {a.agentSummary && <p style={{ margin: '0.6rem 0 0' }}>{a.agentSummary}</p>}
                  <div className="bilingual-grid">
                    <div className="lang-box">
                      <strong>Actions (EN)</strong>
                      <ul style={{ margin: '0.35rem 0 0', paddingInlineStart: '1.15rem' }}>
                        {a.actionsEn.map((act, i) => <li key={i}>{act}</li>)}
                      </ul>
                    </div>
                    <div className="lang-box">
                      <strong>सुझाव (HI)</strong>
                      <ul style={{ margin: '0.35rem 0 0', paddingInlineStart: '1.15rem' }}>
                        {a.actionsHi.map((act, i) => <li key={i}>{act}</li>)}
                      </ul>
                    </div>
                  </div>
                </article>
              ))
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
export default App;
